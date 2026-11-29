"""Bounded multilingual E5 semantic classifier for UF M01.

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

MODEL_NAME = "UF/multilingual-e5-small-qint8-avx2"
MODEL_REPOSITORY = "deepfile/multilingual-e5-small-onnx-qint8"
MODEL_REVISION = "953f3cb"
MODEL_SHA256 = "7486bedf9a52c6bab73586272c5bdc866ac077a77d6aac4ff1d8f3bdb02c7610"
TOKENIZER_SHA256 = "cd98e5698b201ba914efb8c18b6709fa8735ab71dcad8d2b431e52e8bf68d932"
EMBEDDING_DIMENSION = 384
MINIMUM_SCORE = 0.42
MINIMUM_MARGIN = 0.015
MAXIMUM_OOV_RATIO = 0.60
MINIMUM_JOINT_VALIDATION_ACCURACY = 0.70
MINIMUM_VALIDATION_COVERAGE = 0.50
CORPUS_FILE = "m01_training_corpus.json"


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
    model_file = root / "onnx" / "model_quint8_avx2.onnx"
    tokenizer_file = root / "tokenizer.json"
    if model_file.is_symlink() or tokenizer_file.is_symlink():
        raise SemanticClassifierError("M01 model assets must not be symbolic links")
    if not model_file.is_file() or not tokenizer_file.is_file():
        raise SemanticClassifierError("M01 ONNX model or tokenizer is missing")
    if model_file.stat().st_size > 125_000_000 or tokenizer_file.stat().st_size > 20_000_000:
        raise SemanticClassifierError("M01 model assets exceed their bounded size limits")
    if _sha256_file(model_file) != MODEL_SHA256:
        raise SemanticClassifierError("M01 ONNX model SHA-256 does not match the pinned artifact")
    if _sha256_file(tokenizer_file) != TOKENIZER_SHA256:
        raise SemanticClassifierError("M01 tokenizer SHA-256 does not match the pinned artifact")
    return root


@lru_cache(maxsize=1)
def _load_model(model_dir: str):
    os.environ.setdefault("OMP_NUM_THREADS", "1")
    os.environ.setdefault("MKL_NUM_THREADS", "1")
    try:
        from fastembed import TextEmbedding
        from fastembed.common.model_description import ModelSource, PoolingType
    except ImportError as exc:
        raise SemanticClassifierError("FastEmbed==0.9.1 is required for M01") from exc

    registered = {item["model"].lower() for item in TextEmbedding.list_supported_models()}
    if MODEL_NAME.lower() not in registered:
        TextEmbedding.add_custom_model(
            model=MODEL_NAME,
            pooling=PoolingType.MEAN,
            normalization=True,
            sources=ModelSource(hf=MODEL_REPOSITORY),
            dim=EMBEDDING_DIMENSION,
            model_file="onnx/model_quint8_avx2.onnx",
            additional_files=[
                "tokenizer.json",
                "tokenizer_config.json",
                "config.json",
                "special_tokens_map.json",
            ],
            description="UF pinned multilingual E5 small INT8 semantic classifier",
            license="MIT",
            size_in_gb=0.118,
        )
    try:
        return TextEmbedding(
            model_name=MODEL_NAME,
            specific_model_path=model_dir,
            threads=1,
            cuda=False,
            enable_cpu_mem_arena=False,
            max_batch_tokens=128,
        )
    except Exception as exc:
        raise SemanticClassifierError(f"could not initialize pinned M01 embedding model: {exc}") from exc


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
        train_vectors = list(model.embed([f"passage: {item['text']}" for item in training], batch_size=4))
        validation_vectors = list(model.embed([f"query: {item['text']}" for item in validation], batch_size=4))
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
    try:
        query_vectors = list(model.embed([f"query: {clause}" for clause in clauses], batch_size=4))
    except Exception as exc:
        raise SemanticClassifierError(f"M01 request embedding failed: {exc}") from exc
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
        "classification_method": "MULTILINGUAL_E5_CORPUS_PROTOTYPE_COSINE",
        "semantic_model": {
            "repository": MODEL_REPOSITORY,
            "revision": MODEL_REVISION,
            "model_sha256": MODEL_SHA256,
            "tokenizer_sha256": TOKENIZER_SHA256,
            "corpus_sha256": corpus_model["corpus_sha256"],
            "embedding_dimension": EMBEDDING_DIMENSION,
            "training_sample_count": corpus_model["training_sample_count"],
            "validation_sample_count": corpus_model["validation_sample_count"],
            "validation_metrics": corpus_model["metrics"],
            "runtime": "FastEmbed/ONNX-CPU",
            "quantization": "QUINT8_AVX2",
        },
        "thresholds": {
            "minimum_similarity": MINIMUM_SCORE,
            "minimum_top_two_margin": MINIMUM_MARGIN,
            "maximum_oov_ratio": MAXIMUM_OOV_RATIO,
        },
    }
