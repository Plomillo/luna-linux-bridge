"""Compact bilingual LSA semantic classifier for UF M01.

The model is trained from the checked-in corpus using TF-IDF and truncated
latent-semantic analysis (SVD). No pretrained model, network access or lexical
category fallback is used at inference time.
"""
from __future__ import annotations

import hashlib
import json
import math
import os
import re
import unicodedata
from collections import Counter
from functools import lru_cache
from pathlib import Path
from typing import Any

os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")
os.environ.setdefault("OMP_NUM_THREADS", "1")
os.environ.setdefault("MKL_NUM_THREADS", "1")

import numpy as np

CORPUS_FILE = "m01_training_corpus.json"
MODEL_ID = "UF-M01-LSA-001"
MODEL_REVISION = "1"
MAX_CORPUS_BYTES = 100_000
MAX_RECORDS = 256
MAX_VOCABULARY = 512
MAX_DIMENSION = 32
MINIMUM_SCORE = 0.10
MINIMUM_MARGIN = 0.01
MAXIMUM_OOV_RATIO = 0.60
MINIMUM_JOINT_VALIDATION_ACCURACY = 0.70
MINIMUM_VALIDATION_COVERAGE = 0.50

INTENTS = {"CREATE", "VALIDATE", "TRANSFORM", "INTEGRATE", "DIAGNOSE", "TRAIN", "ANALYZE", "DEPLOY"}
FAMILIES = {f"F{i:02d}" for i in range(1, 15)}
STOPWORDS = {
    "a", "an", "the", "and", "or", "of", "to", "in", "for", "with", "on", "into",
    "from", "by", "as", "is", "are", "be", "this", "that", "it", "its", "their",
    "using", "use", "and", "y", "o", "de", "del", "la", "el", "los", "las", "un",
    "una", "unos", "unas", "en", "para", "con", "por", "como", "desde", "que",
    "se", "su", "sus", "al", "es", "son", "ser", "pueda", "pueden",
}


class SemanticClassifierError(RuntimeError):
    """Raised when M01 cannot establish a trustworthy semantic result."""


def _sha256(value: bytes) -> str:
    return hashlib.sha256(value).hexdigest()


def _tokenize(text: str) -> list[str]:
    normalized = unicodedata.normalize("NFKC", text).casefold()
    return [
        token for token in re.findall(r"[^\W_]+", normalized, flags=re.UNICODE)
        if len(token) > 1 and token not in STOPWORDS
    ]


def _load_corpus() -> tuple[list[dict[str, str]], str]:
    path = Path(__file__).with_name(CORPUS_FILE)
    if path.is_symlink() or not path.is_file() or path.stat().st_size > MAX_CORPUS_BYTES:
        raise SemanticClassifierError("M01 bilingual training corpus is missing, linked or oversized")
    raw = path.read_bytes()
    try:
        corpus = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise SemanticClassifierError(f"M01 bilingual training corpus is invalid: {exc}") from exc
    if not isinstance(corpus, list) or not 100 <= len(corpus) <= MAX_RECORDS:
        raise SemanticClassifierError("M01 corpus must contain 100..256 labeled records")
    expected = {"sample_id", "text", "intent", "family", "split"}
    ids = set()
    checked = []
    for index, item in enumerate(corpus):
        if not isinstance(item, dict) or set(item) != expected:
            raise SemanticClassifierError(f"M01 corpus record {index} has an invalid schema")
        sample_id, text, intent, family, split = (
            item[key] for key in ("sample_id", "text", "intent", "family", "split")
        )
        if (
            not isinstance(sample_id, str) or not re.fullmatch(r"[A-Za-z0-9._-]{1,96}", sample_id)
            or sample_id in ids or not isinstance(text, str) or not text.strip() or len(text) > 2048
            or not isinstance(intent, str) or intent not in INTENTS
            or not isinstance(family, str) or family not in FAMILIES
            or not isinstance(split, str) or split not in {"TRAIN", "VALIDATION"}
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
    if {item["intent"] for item in training} != INTENTS or {item["family"] for item in training} != FAMILIES:
        raise SemanticClassifierError("M01 training corpus does not cover all intent and family classes")
    if any(item["intent"] not in {x["intent"] for x in training} or item["family"] not in {x["family"] for x in training} for item in validation):
        raise SemanticClassifierError("M01 validation corpus contains a label absent from training")
    return checked, _sha256(raw)


def _normalize(vector: np.ndarray) -> np.ndarray:
    norm = float(np.linalg.norm(vector))
    if not math.isfinite(norm) or norm <= 1e-12:
        return np.zeros_like(vector, dtype=np.float64)
    return np.asarray(vector, dtype=np.float64) / norm


def _rank(query: np.ndarray, examples: dict[str, list[np.ndarray]]) -> list[dict[str, Any]]:
    ranked = []
    for category, vectors in examples.items():
        scores = sorted(
            (float(np.dot(query, vector)) for vector in vectors),
            reverse=True,
        )
        count = min(2, len(scores))
        ranked.append({
            "category": category,
            "confidence": round(sum(scores[:count]) / count, 6),
        })
    ranked.sort(key=lambda item: (-item["confidence"], item["category"]))
    return ranked


def _accepted(ranked: list[dict[str, Any]]) -> bool:
    return bool(
        ranked
        and ranked[0]["confidence"] >= MINIMUM_SCORE
        and (len(ranked) == 1 or ranked[0]["confidence"] - ranked[1]["confidence"] >= MINIMUM_MARGIN)
    )


def _tfidf_row(tokens: list[str], vocabulary: dict[str, int], idf: np.ndarray) -> tuple[np.ndarray, int, int]:
    counts = Counter(token for token in tokens if token in vocabulary)
    known = sum(counts.values())
    total = len(tokens)
    row = np.zeros(len(vocabulary), dtype=np.float64)
    for token, count in counts.items():
        index = vocabulary[token]
        row[index] = (1.0 + math.log(count)) * idf[index]
    norm = float(np.linalg.norm(row))
    if norm > 0:
        row /= norm
    return row, known, total


@lru_cache(maxsize=1)
def _corpus_model() -> dict[str, Any]:
    corpus, corpus_sha = _load_corpus()
    training = [item for item in corpus if item["split"] == "TRAIN"]
    validation = [item for item in corpus if item["split"] == "VALIDATION"]
    tokenized = [_tokenize(item["text"]) for item in training]
    document_frequency = Counter()
    for tokens in tokenized:
        document_frequency.update(set(tokens))
    ordered = sorted(
        document_frequency,
        key=lambda token: (-document_frequency[token], token),
    )[:MAX_VOCABULARY]
    if len(ordered) < 32:
        raise SemanticClassifierError("M01 corpus vocabulary is too small for semantic factorization")
    vocabulary = {token: index for index, token in enumerate(ordered)}
    document_count = len(training)
    idf = np.asarray([
        math.log((document_count + 1) / (document_frequency[token] + 1)) + 1.0
        for token in ordered
    ], dtype=np.float64)
    matrix = np.zeros((document_count, len(vocabulary)), dtype=np.float64)
    for row_index, tokens in enumerate(tokenized):
        row, _, _ = _tfidf_row(tokens, vocabulary, idf)
        matrix[row_index] = row
    if not np.isfinite(matrix).all() or np.count_nonzero(matrix) == 0:
        raise SemanticClassifierError("M01 TF-IDF training matrix is empty or non-finite")
    try:
        _, singular_values, right_vectors = np.linalg.svd(matrix, full_matrices=False)
    except np.linalg.LinAlgError as exc:
        raise SemanticClassifierError(f"M01 latent-semantic factorization failed: {exc}") from exc
    dimension = min(MAX_DIMENSION, len(singular_values) - 1, len(vocabulary))
    if dimension < 8:
        raise SemanticClassifierError("M01 latent-semantic rank is insufficient")
    components = np.asarray(right_vectors[:dimension, :].T, dtype=np.float64)
    for column in range(dimension):
        pivot = int(np.argmax(np.abs(components[:, column])))
        if components[pivot, column] < 0:
            components[:, column] *= -1.0
    training_vectors = [_normalize(matrix[index] @ components) for index in range(document_count)]
    intent_examples: dict[str, list[np.ndarray]] = {}
    family_examples: dict[str, list[np.ndarray]] = {}
    for item, vector in zip(training, training_vectors):
        intent_examples.setdefault(item["intent"], []).append(vector)
        family_examples.setdefault(item["family"], []).append(vector)

    intent_correct = family_correct = joint_correct = 0
    intent_covered = family_covered = 0
    for item in validation:
        row, _, _ = _tfidf_row(_tokenize(item["text"]), vocabulary, idf)
        query = _normalize(row @ components)
        intent_ranked = _rank(query, intent_examples)
        family_ranked = _rank(query, family_examples)
        intent_ok = intent_ranked[0]["category"] == item["intent"]
        family_ok = family_ranked[0]["category"] == item["family"]
        intent_correct += int(intent_ok)
        family_correct += int(family_ok)
        joint_correct += int(intent_ok and family_ok)
        intent_covered += int(_accepted(intent_ranked))
        family_covered += int(_accepted(family_ranked))
    validation_count = len(validation)
    metrics = {
        "sample_count": validation_count,
        "intent_accuracy": intent_correct / validation_count,
        "family_accuracy": family_correct / validation_count,
        "joint_accuracy": joint_correct / validation_count,
        "intent_coverage": intent_covered / validation_count,
        "family_coverage": family_covered / validation_count,
    }
    if (
        metrics["joint_accuracy"] < MINIMUM_JOINT_VALIDATION_ACCURACY
        or metrics["intent_coverage"] < MINIMUM_VALIDATION_COVERAGE
        or metrics["family_coverage"] < MINIMUM_VALIDATION_COVERAGE
    ):
        raise SemanticClassifierError(
            "M01 LSA held-out quality gate failed: "
            f"joint_accuracy={metrics['joint_accuracy']:.4f}, "
            f"intent_coverage={metrics['intent_coverage']:.4f}, "
            f"family_coverage={metrics['family_coverage']:.4f}"
        )
    model_config = {
        "algorithm": "TFIDF_LSA_SVD",
        "max_dimension": MAX_DIMENSION,
        "max_vocabulary": MAX_VOCABULARY,
        "minimum_similarity": MINIMUM_SCORE,
        "minimum_margin": MINIMUM_MARGIN,
        "numpy_version": np.__version__,
    }
    artifact_sha = _sha256((corpus_sha + json.dumps(model_config, sort_keys=True)).encode("utf-8"))
    return {
        "vocabulary": vocabulary,
        "idf": idf,
        "components": components,
        "intent_examples": intent_examples,
        "family_examples": family_examples,
        "corpus_sha256": corpus_sha,
        "artifact_sha256": artifact_sha,
        "dimension": dimension,
        "training_sample_count": len(training),
        "validation_sample_count": len(validation),
        "metrics": metrics,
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
    model = _corpus_model()
    clauses = _split_clauses(request.strip())
    clause_evidence = []
    intent_scores: dict[str, float] = {}
    family_scores: dict[str, float] = {}
    for clause in clauses:
        row, known, total = _tfidf_row(_tokenize(clause), model["vocabulary"], model["idf"])
        query = _normalize(row @ model["components"])
        oov_ratio = 1.0 if total == 0 else 1.0 - (known / total)
        intent_ranked = _rank(query, model["intent_examples"])
        family_ranked = _rank(query, model["family_examples"])

        def decision(ranked: list[dict[str, Any]]) -> tuple[str, float]:
            margin = ranked[0]["confidence"] - ranked[1]["confidence"]
            if known == 0 or oov_ratio > MAXIMUM_OOV_RATIO or ranked[0]["confidence"] < MINIMUM_SCORE:
                return "UNCLASSIFIED", margin
            if margin < MINIMUM_MARGIN:
                return "AMBIGUOUS", margin
            return "CLASSIFIED", margin

        intent_status, intent_margin = decision(intent_ranked)
        family_status, family_margin = decision(family_ranked)
        for item in intent_ranked:
            intent_scores[item["category"]] = max(intent_scores.get(item["category"], -1.0), item["confidence"])
        for item in family_ranked:
            family_scores[item["category"]] = max(family_scores.get(item["category"], -1.0), item["confidence"])
        clause_evidence.append({
            "clause": clause,
            "intent_top": intent_ranked[0],
            "intent_status": intent_status,
            "intent_margin": round(intent_margin, 6),
            "family_top": family_ranked[0],
            "family_status": family_status,
            "family_margin": round(family_margin, 6),
            "known_token_count": known,
            "token_count": total,
            "out_of_vocabulary_ratio": round(oov_ratio, 6),
        })
    intent_ranked = sorted(
        [{"category": key, "confidence": value} for key, value in intent_scores.items()],
        key=lambda item: (-item["confidence"], item["category"]),
    )
    family_ranked = sorted(
        [{"category": key, "confidence": value} for key, value in family_scores.items()],
        key=lambda item: (-item["confidence"], item["category"]),
    )
    selected_intents = {
        item["intent_top"]["category"] for item in clause_evidence
        if item["intent_status"] == "CLASSIFIED"
    }
    selected_families = {
        item["family_top"]["category"] for item in clause_evidence
        if item["family_status"] == "CLASSIFIED"
    }
    statuses = {
        item["intent_status"] for item in clause_evidence
    } | {
        item["family_status"] for item in clause_evidence
    }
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
        "classification_method": "TFIDF_LSA_DISTRIBUTIONAL_COSINE",
        "semantic_model": {
            "model_id": MODEL_ID,
            "revision": MODEL_REVISION,
            "algorithm": "TFIDF_LSA_SVD",
            "numpy_version": np.__version__,
            "artifact_sha256": model["artifact_sha256"],
            "corpus_sha256": model["corpus_sha256"],
            "embedding_dimension": model["dimension"],
            "vocabulary_size": len(model["vocabulary"]),
            "training_sample_count": model["training_sample_count"],
            "validation_sample_count": model["validation_sample_count"],
            "validation_metrics": model["metrics"],
            "external_model_download": False,
        },
        "thresholds": {
            "minimum_similarity": MINIMUM_SCORE,
            "minimum_top_two_margin": MINIMUM_MARGIN,
            "maximum_oov_ratio": MAXIMUM_OOV_RATIO,
        },
    }
