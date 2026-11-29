"""Bounded hs-embed-1 multilingual ONNX semantic classifier for UF M01.

Runtime memory is acceptance-gated at 256 MiB; heavier candidates are rejected.

Training examples are drawn from a checked-in bilingual corpus. Only TRAIN
records form class exemplars; VALIDATION records are held out and scored before
the classifier is allowed to serve requests. No lexical category fallback.
"""
from __future__ import annotations

import hashlib
import json
import math
import os
import re
from functools import lru_cache
from pathlib import Path
from typing import Any

MODEL_REPOSITORY = "hindsight-ai/hs-embed-1"
MODEL_REVISION = "3164caa"
MODEL_SHA256 = "ad880bb19889113774d139ca02c20d4eeda936ebefb3e0d647492b20968ce432"
EMBEDDING_DIMENSION = 384
MINIMUM_SCORE = 0.42
MINIMUM_MARGIN = 0.010
MINIMUM_JOINT_VALIDATION_ACCURACY = 0.70
MINIMUM_VALIDATION_COVERAGE = 0.50
CORPUS_FILE = "m01_training_corpus.json"
MODEL_FILE = "onnx/model.onnx"
TOKENIZER_FILE = "tokenizer.json"
MANIFEST_FILE = "model_manifest.json"


class SemanticClassifierError(RuntimeError):
    """Raised when M01 cannot establish a trustworthy semantic result."""


def _sha256_bytes(value: bytes) -> str:
    return hashlib.sha256(value).hexdigest()


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _model_directory() -> Path:
    configured = os.environ.get("UF_M01_MODEL_DIR", "").strip()
    if not configured:
        raise SemanticClassifierError("UF_M01_MODEL_DIR is not configured; M01 semantic inference is unavailable")
    root = Path(configured).expanduser()
    if root.is_symlink() or not root.is_dir():
        raise SemanticClassifierError("M01 model directory must be a regular provisioned directory")
    root = root.resolve()
    model_file = root / MODEL_FILE
    tokenizer_file = root / TOKENIZER_FILE
    manifest_file = root / MANIFEST_FILE
    if any(path.is_symlink() for path in (model_file, tokenizer_file, manifest_file)):
        raise SemanticClassifierError("M01 model assets must not be symbolic links")
    if not all(path.is_file() for path in (model_file, tokenizer_file, manifest_file)):
        raise SemanticClassifierError("M01 ONNX model, tokenizer or manifest is missing")
    if model_file.stat().st_size > 160_000_000 or tokenizer_file.stat().st_size > 40_000_000:
        raise SemanticClassifierError("M01 model assets exceed their bounded size limits")
    try:
        manifest = json.loads(manifest_file.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise SemanticClassifierError(f"M01 model manifest is invalid: {exc}") from exc
    if manifest.get("repository") != MODEL_REPOSITORY or manifest.get("revision") != MODEL_REVISION:
        raise SemanticClassifierError("M01 model manifest repository or revision does not match the pinned release")
    files = manifest.get("files")
    if not isinstance(files, dict) or MODEL_FILE not in files or TOKENIZER_FILE not in files:
        raise SemanticClassifierError("M01 model manifest does not declare the required assets")
    model_sha = _sha256_file(model_file)
    tokenizer_sha = _sha256_file(tokenizer_file)
    if model_sha != MODEL_SHA256 or files[MODEL_FILE].get("sha256") != MODEL_SHA256:
        raise SemanticClassifierError("M01 ONNX model SHA-256 does not match the pinned artifact")
    if tokenizer_sha != files[TOKENIZER_FILE].get("sha256"):
        raise SemanticClassifierError("M01 tokenizer SHA-256 does not match its pinned-revision manifest")
    if files[MODEL_FILE].get("size_bytes") != model_file.stat().st_size:
        raise SemanticClassifierError("M01 ONNX model size does not match its manifest")
    if files[TOKENIZER_FILE].get("size_bytes") != tokenizer_file.stat().st_size:
        raise SemanticClassifierError("M01 tokenizer size does not match its manifest")
    return root


@lru_cache(maxsize=1)
def _load_model(model_dir: str):
    try:
        import onnxruntime as ort
        from tokenizers import Tokenizer
    except ImportError as exc:
        raise SemanticClassifierError(
            "onnxruntime==1.22.0 and tokenizers==0.22.1 are required for M01"
        ) from exc
    root = Path(model_dir)
    options = ort.SessionOptions()
    options.intra_op_num_threads = 1
    options.inter_op_num_threads = 1
    options.execution_mode = ort.ExecutionMode.ORT_SEQUENTIAL
    options.graph_optimization_level = ort.GraphOptimizationLevel.ORT_ENABLE_BASIC
    options.enable_cpu_mem_arena = False
    options.enable_mem_pattern = False
    options.add_session_config_entry("session.intra_op.allow_spinning", "0")
    options.add_session_config_entry("session.inter_op.allow_spinning", "0")
    try:
        session = ort.InferenceSession(
            str(root / MODEL_FILE),
            sess_options=options,
            providers=["CPUExecutionProvider"],
        )
        tokenizer = Tokenizer.from_file(str(root / TOKENIZER_FILE))
    except Exception as exc:
        raise SemanticClassifierError(f"could not initialize pinned M01 ONNX model: {exc}") from exc
    padding = tokenizer.padding
    if padding is None:
        pad_token = "[PAD]" if tokenizer.token_to_id("[PAD]") is not None else "<pad>"
        pad_id = tokenizer.token_to_id(pad_token)
        if pad_id is None:
            raise SemanticClassifierError("M01 tokenizer does not declare a recognized padding token")
        tokenizer.enable_padding(direction="right", pad_id=pad_id, pad_token=pad_token)
    tokenizer.enable_truncation(max_length=128)
    input_names = {item.name for item in session.get_inputs()}
    if not {"input_ids", "attention_mask"}.issubset(input_names):
        raise SemanticClassifierError(f"M01 ONNX input contract is unsupported: {sorted(input_names)}")
    output_names = {item.name for item in session.get_outputs()}
    output_name = "sentence_embedding" if "sentence_embedding" in output_names else ("last_hidden_state" if "last_hidden_state" in output_names else None)
    if output_name is None:
        raise SemanticClassifierError(f"M01 ONNX output contract is unsupported: {sorted(output_names)}")
    return {
        "session": session,
        "tokenizer": tokenizer,
        "input_names": input_names,
        "output_name": output_name,
    }


def _embed_texts(texts: list[str], model: dict[str, Any]) -> list[list[float]]:
    if not texts:
        return []
    import numpy as np

    vectors = []
    for offset in range(0, len(texts), 4):
        batch = texts[offset : offset + 4]
        encodings = model["tokenizer"].encode_batch(batch)
        input_ids = np.asarray([item.ids for item in encodings], dtype=np.int64)
        attention_mask = np.asarray([item.attention_mask for item in encodings], dtype=np.int64)
        feed = {
            "input_ids": input_ids,
            "attention_mask": attention_mask,
        }
        if "token_type_ids" in model["input_names"]:
            feed["token_type_ids"] = np.asarray([item.type_ids for item in encodings], dtype=np.int64)
        if "position_ids" in model["input_names"]:
            feed["position_ids"] = np.tile(
                np.arange(input_ids.shape[1], dtype=np.int64),
                (input_ids.shape[0], 1),
            )
        unknown = model["input_names"] - set(feed)
        if unknown:
            raise SemanticClassifierError(f"M01 ONNX input names are unsupported: {sorted(unknown)}")
        try:
            output = model["session"].run([model["output_name"]], feed)[0]
        except Exception as exc:
            raise SemanticClassifierError(f"M01 ONNX inference failed: {exc}") from exc
        if getattr(output, "ndim", 0) == 3:
            if (
                output.shape[0] != len(batch)
                or output.shape[1] != attention_mask.shape[1]
                or output.shape[2] != EMBEDDING_DIMENSION
            ):
                raise SemanticClassifierError("M01 ONNX model returned an invalid token-embedding shape")
            mask = attention_mask.astype(np.float32)[:, :, None]
            denominator = np.maximum(mask.sum(axis=1), 1.0)
            output = (output.astype(np.float32, copy=False) * mask).sum(axis=1) / denominator
        if getattr(output, "ndim", 0) != 2 or output.shape[0] != len(batch) or output.shape[1] != EMBEDDING_DIMENSION:
            raise SemanticClassifierError("M01 ONNX model returned an invalid sentence-embedding shape")
        for row in output:
            vector = [float(value) for value in row]
            norm = math.sqrt(sum(value * value for value in vector))
            if norm <= 0 or not math.isfinite(norm):
                raise SemanticClassifierError("M01 ONNX model returned a non-finite or zero embedding")
            vectors.append([value / norm for value in vector])
    return vectors


def _load_corpus() -> tuple[list[dict[str, str]], str]:
    path = Path(__file__).with_name(CORPUS_FILE)
    if path.is_symlink() or not path.is_file() or path.stat().st_size > 100_000:
        raise SemanticClassifierError("M01 bilingual training corpus is missing, linked or oversized")
    raw = path.read_bytes()
    try:
        corpus = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise SemanticClassifierError(f"M01 bilingual training corpus is invalid: {exc}") from exc
    if not isinstance(corpus, list) or not 100 <= len(corpus) <= 256:
        raise SemanticClassifierError("M01 corpus must contain 100..256 labeled records")
    expected = {"sample_id", "text", "intent", "family", "split"}
    ids = set()
    checked = []
    for index, item in enumerate(corpus):
        if not isinstance(item, dict) or set(item) != expected:
            raise SemanticClassifierError(f"M01 corpus record {index} has an invalid schema")
        sample_id, text, intent, family, split = (item[key] for key in ("sample_id", "text", "intent", "family", "split"))
        if (
            not isinstance(sample_id, str) or not re.fullmatch(r"[A-Za-z0-9._-]{1,96}", sample_id)
            or sample_id in ids or not isinstance(text, str) or not text.strip() or len(text) > 2048
            or not isinstance(intent, str) or intent not in {"CREATE", "VALIDATE", "TRANSFORM", "INTEGRATE", "DIAGNOSE", "TRAIN", "ANALYZE", "DEPLOY"}
            or not isinstance(family, str) or family not in {f"F{i:02d}" for i in range(1, 15)}
            or split not in {"TRAIN", "VALIDATION"}
        ):
            raise SemanticClassifierError(f"M01 corpus record {index} has invalid identity, text, label or split")
        ids.add(sample_id)
        checked.append({
            "sample_id": sample_id,
            "text": text.strip(),
            "intent": intent,
            "family": family,
            "split": split,
        })
    training = [item for item in checked if item["split"] == "TRAIN"]
    validation = [item for item in checked if item["split"] == "VALIDATION"]
    if len(training) < 40 or len(validation) < 40:
        raise SemanticClassifierError("M01 requires at least 40 TRAIN and 40 held-out VALIDATION records")
    if {item["intent"] for item in training} != {"CREATE", "VALIDATE", "TRANSFORM", "INTEGRATE", "DIAGNOSE", "TRAIN", "ANALYZE", "DEPLOY"}:
        raise SemanticClassifierError("M01 training corpus does not cover all eight intent classes")
    if {item["family"] for item in training} != {f"F{i:02d}" for i in range(1, 15)}:
        raise SemanticClassifierError("M01 training corpus does not cover all fourteen product families")
    if any(item["intent"] not in {x["intent"] for x in training} or item["family"] not in {x["family"] for x in training} for item in validation):
        raise SemanticClassifierError("M01 validation corpus contains a label absent from training")
    return checked, _sha256_bytes(raw)


def _unit_mean(vectors: list[Any]) -> list[float]:
    if not vectors:
        raise SemanticClassifierError("M01 cannot create an empty semantic prototype")
    mean = [sum(float(vector[index]) for vector in vectors) / len(vectors) for index in range(EMBEDDING_DIMENSION)]
    norm = math.sqrt(sum(value * value for value in mean))
    if norm <= 0 or not math.isfinite(norm):
        raise SemanticClassifierError("M01 semantic prototype has an invalid norm")
    return [value / norm for value in mean]


def _dot(left: Any, right: Any) -> float:
    if len(left) != EMBEDDING_DIMENSION or len(right) != EMBEDDING_DIMENSION:
        raise SemanticClassifierError("M01 embedding dimension mismatch")
    return max(-1.0, min(1.0, sum(float(a) * float(b) for a, b in zip(left, right))))


def _rank(query: Any, examples: dict[str, list[Any]]) -> list[dict[str, Any]]:
    ranked = []
    for category, vectors in examples.items():
        scores = sorted((_dot(query, vector) for vector in vectors), reverse=True)
        score = sum(scores[: min(2, len(scores))]) / min(2, len(scores))
        ranked.append({"category": category, "confidence": round(score, 6)})
    ranked.sort(key=lambda item: (-item["confidence"], item["category"]))
    return ranked


def _accepted(ranked: list[dict[str, Any]]) -> bool:
    return bool(
        ranked and ranked[0]["confidence"] >= MINIMUM_SCORE
        and (len(ranked) == 1 or ranked[0]["confidence"] - ranked[1]["confidence"] >= MINIMUM_MARGIN)
    )


@lru_cache(maxsize=1)
def _corpus_model(model_dir: str):
    model = _load_model(model_dir)
    corpus, corpus_sha = _load_corpus()
    training = [item for item in corpus if item["split"] == "TRAIN"]
    validation = [item for item in corpus if item["split"] == "VALIDATION"]
    try:
        train_vectors = _embed_texts([item["text"] for item in training], model)
        validation_vectors = _embed_texts([item["text"] for item in validation], model)
    except Exception as exc:
        raise SemanticClassifierError(f"M01 corpus embedding failed: {exc}") from exc
    if len(train_vectors) != len(training) or len(validation_vectors) != len(validation):
        raise SemanticClassifierError("M01 embedding model returned an incomplete corpus vector set")
    if any(len(vector) != EMBEDDING_DIMENSION for vector in train_vectors + validation_vectors):
        raise SemanticClassifierError("M01 embedding model returned an invalid vector dimension")

    intent_examples: dict[str, list[Any]] = {}
    family_examples: dict[str, list[Any]] = {}
    for item, vector in zip(training, train_vectors):
        intent_examples.setdefault(item["intent"], []).append(vector)
        family_examples.setdefault(item["family"], []).append(vector)

    validation_intent_correct = 0
    validation_family_correct = 0
    validation_joint_correct = 0
    intent_covered = 0
    family_covered = 0
    validation_results = []
    for item, vector in zip(validation, validation_vectors):
        intent_ranked = _rank(vector, intent_examples)
        family_ranked = _rank(vector, family_examples)
        intent_ok = intent_ranked[0]["category"] == item["intent"]
        family_ok = family_ranked[0]["category"] == item["family"]
        intent_accept = _accepted(intent_ranked)
        family_accept = _accepted(family_ranked)
        validation_intent_correct += int(intent_ok)
        validation_family_correct += int(family_ok)
        validation_joint_correct += int(intent_ok and family_ok)
        intent_covered += int(intent_accept)
        family_covered += int(family_accept)
        validation_results.append({
            "sample_id": item["sample_id"],
            "intent_expected": item["intent"],
            "intent_predicted": intent_ranked[0]["category"],
            "intent_correct": intent_ok,
            "family_expected": item["family"],
            "family_predicted": family_ranked[0]["category"],
            "family_correct": family_ok,
            "intent_accepted": intent_accept,
            "family_accepted": family_accept,
        })
    count = len(validation)
    metrics = {
        "sample_count": count,
        "intent_accuracy": validation_intent_correct / count,
        "family_accuracy": validation_family_correct / count,
        "joint_accuracy": validation_joint_correct / count,
        "intent_coverage": intent_covered / count,
        "family_coverage": family_covered / count,
        "validation_results": validation_results,
    }
    if (
        metrics["joint_accuracy"] < MINIMUM_JOINT_VALIDATION_ACCURACY
        or metrics["intent_coverage"] < MINIMUM_VALIDATION_COVERAGE
        or metrics["family_coverage"] < MINIMUM_VALIDATION_COVERAGE
    ):
        raise SemanticClassifierError(
            "M01 held-out corpus quality gate failed: "
            f"joint_accuracy={metrics['joint_accuracy']:.4f}, "
            f"intent_coverage={metrics['intent_coverage']:.4f}, "
            f"family_coverage={metrics['family_coverage']:.4f}"
        )
    return {
        "intent_examples": intent_examples,
        "family_examples": family_examples,
        "metrics": {
            key: value for key, value in metrics.items() if key != "validation_results"
        },
        "corpus_sha256": corpus_sha,
        "training_sample_count": len(training),
        "validation_sample_count": len(validation),
    }


def _split_clauses(request: str) -> list[str]:
    clauses = [
        part.strip(" \t,;:")
        for part in re.split(r"\s+\b(?:and|y|also|además)\b\s+", request, flags=re.IGNORECASE)
        if part.strip(" \t,;:")
    ]
    if not clauses or len(clauses) > 8:
        return [request.strip()]
    return clauses


def classify_request(request: str) -> dict[str, Any]:
    if not isinstance(request, str) or not request.strip() or len(request) > 16384:
        raise SemanticClassifierError("M01 request must be non-empty text and no longer than 16384 characters")
    model_dir = str(_model_directory())
    model = _load_model(model_dir)
    corpus_model = _corpus_model(model_dir)
    clauses = _split_clauses(request.strip())
    query_vectors = _embed_texts(clauses, model)
    if len(query_vectors) != len(clauses) or any(len(vector) != EMBEDDING_DIMENSION for vector in query_vectors):
        raise SemanticClassifierError("M01 request embedding has an invalid shape")

    clause_evidence = []
    intent_scores: dict[str, float] = {}
    family_scores: dict[str, float] = {}
    for clause, vector in zip(clauses, query_vectors):
        intent_ranked = _rank(vector, corpus_model["intent_examples"])
        family_ranked = _rank(vector, corpus_model["family_examples"])
        intent_ok = _accepted(intent_ranked)
        family_ok = _accepted(family_ranked)
        for item in intent_ranked:
            intent_scores[item["category"]] = max(intent_scores.get(item["category"], -1.0), item["confidence"])
        for item in family_ranked:
            family_scores[item["category"]] = max(family_scores.get(item["category"], -1.0), item["confidence"])
        clause_evidence.append({
            "clause": clause,
            "intent_top": intent_ranked[0],
            "intent_margin": round(intent_ranked[0]["confidence"] - intent_ranked[1]["confidence"], 6),
            "intent_status": "CLASSIFIED" if intent_ok else ("AMBIGUOUS" if intent_ranked[0]["confidence"] >= MINIMUM_SCORE else "UNCLASSIFIED"),
            "family_top": family_ranked[0],
            "family_margin": round(family_ranked[0]["confidence"] - family_ranked[1]["confidence"], 6),
            "family_status": "CLASSIFIED" if family_ok else ("AMBIGUOUS" if family_ranked[0]["confidence"] >= MINIMUM_SCORE else "UNCLASSIFIED"),
        })
    intent_ranked = sorted(
        [{"category": key, "confidence": value} for key, value in intent_scores.items()],
        key=lambda item: (-item["confidence"], item["category"]),
    )
    family_ranked = sorted(
        [{"category": key, "confidence": value} for key, value in family_scores.items()],
        key=lambda item: (-item["confidence"], item["category"]),
    )
    selected_intents = {item["intent_top"]["category"] for item in clause_evidence if item["intent_status"] == "CLASSIFIED"}
    selected_families = {item["family_top"]["category"] for item in clause_evidence if item["family_status"] == "CLASSIFIED"}
    statuses = {item["intent_status"] for item in clause_evidence} | {item["family_status"] for item in clause_evidence}
    if len(selected_intents) > 1 or len(selected_families) > 1 or "AMBIGUOUS" in statuses:
        status = "AMBIGUOUS"
    elif statuses == {"CLASSIFIED"}:
        status = "SEMANTIC_CLASSIFIED"
    else:
        status = "UNCLASSIFIED"
    return {
        "intent_candidates": intent_ranked[:5],
        "family_candidates": family_ranked[:5],
        "clause_evidence": clause_evidence,
        "classification_status": status,
        "classification_method": "HS_EMBED_1_CORPUS_PROTOTYPE_COSINE",
        "semantic_model": {
            "repository": MODEL_REPOSITORY,
            "revision": MODEL_REVISION,
            "model_sha256": MODEL_SHA256,
            "tokenizer_sha256": _sha256_file(Path(model_dir) / TOKENIZER_FILE),
            "corpus_sha256": corpus_model["corpus_sha256"],
            "embedding_dimension": EMBEDDING_DIMENSION,
            "training_sample_count": corpus_model["training_sample_count"],
            "validation_sample_count": corpus_model["validation_sample_count"],
            "validation_metrics": corpus_model["metrics"],
            "runtime": "ONNXRuntime/CPU",
            "quantization": "INT8_EMBEDDING_TABLE",
        },
        "thresholds": {
            "minimum_similarity": MINIMUM_SCORE,
            "minimum_top_two_margin": MINIMUM_MARGIN,
        },
    }
