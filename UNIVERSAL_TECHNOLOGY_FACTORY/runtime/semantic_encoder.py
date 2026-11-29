"""Deterministic, bounded distributional-semantic encoder for UF M01.

The encoder is trained from an explicit, hashed corpus with a small skip-gram
negative-sampling implementation using only the Python standard library.
It is intentionally domain-trained and is not represented as a general LLM.
"""
from __future__ import annotations

import base64
import binascii
import bisect
import hashlib
import json
import math
import random
import re
import unicodedata
from functools import lru_cache
from pathlib import Path
from collections import Counter, defaultdict
from typing import Any

MAX_CORPUS = 256
MAX_CORPUS_CHARS = 100_000
MAX_TRAINING_TOKENS = 12_000
MAX_PAIRS = 20_000
MAX_VOCAB = 512
MAX_ARTIFACT_BYTES = 1_300_000
_TOKEN_RE = re.compile(r"[\w]+(?:['’\-][\w]+)*", re.UNICODE)
_INTENTS = {"CREATE", "VALIDATE", "TRANSFORM", "INTEGRATE", "DIAGNOSE", "TRAIN", "ANALYZE", "DEPLOY"}
_FAMILIES = {f"F{i:02d}" for i in range(1, 15)}


class SemanticEncoderError(ValueError):
    """Raised when the bounded encoder or its content-addressed model is invalid."""


def _canonical(value: Any) -> bytes:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False).encode("utf-8")


def _sha(value: bytes) -> str:
    return hashlib.sha256(value).hexdigest()


def _tokens(text: str) -> list[str]:
    normalized = unicodedata.normalize("NFKC", text).casefold()
    return [item for item in _TOKEN_RE.findall(normalized) if any(char.isalnum() for char in item)]


def _unit(vector: list[float]) -> list[float]:
    norm = math.sqrt(sum(item * item for item in vector))
    if norm <= 1e-15:
        return [0.0] * len(vector)
    return [item / norm for item in vector]


def _encode(text: str, vocabulary: dict[str, int], embeddings: list[list[float]], dimension: int) -> tuple[list[float], int, int]:
    words = _tokens(text)
    selected = [vocabulary[word] for word in words if word in vocabulary]
    if not selected:
        return [0.0] * dimension, 0, len(words)
    accum = [0.0] * dimension
    for index in selected:
        vector = embeddings[index]
        for position in range(dimension):
            accum[position] += vector[position]
    return _unit([item / len(selected) for item in accum]), len(selected), len(words)


def _validate_training_payload(payload: Any) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    if not isinstance(payload, dict) or set(payload) != {"operation", "corpus", "training"}:
        raise SemanticEncoderError("M01 TRAIN_DISTRIBUTIONAL_ENCODER requires operation, corpus and training")
    if payload.get("operation") != "TRAIN_DISTRIBUTIONAL_ENCODER":
        raise SemanticEncoderError("M01 operation must be TRAIN_DISTRIBUTIONAL_ENCODER")
    corpus = payload["corpus"]
    if not isinstance(corpus, list) or not 6 <= len(corpus) <= MAX_CORPUS:
        raise SemanticEncoderError(f"M01 corpus must contain 6..{MAX_CORPUS} labeled records")
    expected = {"sample_id", "text", "intent", "family", "split"}
    ids: set[str] = set()
    checked: list[dict[str, Any]] = []
    total_chars = 0
    for index, item in enumerate(corpus):
        if not isinstance(item, dict) or set(item) != expected:
            raise SemanticEncoderError(f"M01 corpus[{index}] has an invalid schema")
        sample_id, text, intent, family, split = (item[key] for key in ("sample_id", "text", "intent", "family", "split"))
        if (not isinstance(sample_id, str) or not re.fullmatch(r"[A-Za-z0-9._-]{1,96}", sample_id)
                or sample_id in ids or not isinstance(text, str) or not text.strip() or len(text) > 2048
                or not isinstance(intent, str) or intent not in _INTENTS
                or not isinstance(family, str) or family not in _FAMILIES
                or not isinstance(split, str) or split not in {"TRAIN", "VALIDATION"}):
            raise SemanticEncoderError(f"M01 corpus[{index}] has invalid identity, text, label or split")
        ids.add(sample_id)
        total_chars += len(text)
        checked.append({
            "sample_id": sample_id,
            "text": unicodedata.normalize("NFKC", text).strip(),
            "intent": intent,
            "family": family,
            "split": split,
        })
    if total_chars > MAX_CORPUS_CHARS:
        raise SemanticEncoderError("M01 corpus exceeds 100000 total text characters")
    training_samples = [item for item in checked if item["split"] == "TRAIN"]
    validation_samples = [item for item in checked if item["split"] == "VALIDATION"]
    train_intents = {item["intent"] for item in training_samples}
    train_families = {item["family"] for item in training_samples}
    if len(training_samples) < 4 or len(train_intents) < 2 or len(train_families) < 2:
        raise SemanticEncoderError("M01 requires at least four training samples and two categories per label kind")
    if not validation_samples:
        raise SemanticEncoderError("M01 requires held-out VALIDATION samples for real evaluation")
    if ({item["intent"] for item in validation_samples} - train_intents
            or {item["family"] for item in validation_samples} - train_families):
        raise SemanticEncoderError("M01 validation labels must already exist in the training split")
    training = payload["training"]
    expected_training = {"dimension", "window", "epochs", "min_count", "negative_samples", "learning_rate", "seed"}
    if not isinstance(training, dict) or set(training) != expected_training:
        raise SemanticEncoderError("M01 training parameters have an invalid schema")
    integer_limits = {
        "dimension": (8, 64), "window": (1, 4), "epochs": (1, 5),
        "min_count": (1, 5), "negative_samples": (1, 3), "seed": (0, 2**32 - 1),
    }
    for key, (minimum, maximum) in integer_limits.items():
        value = training[key]
        if isinstance(value, bool) or not isinstance(value, int) or not minimum <= value <= maximum:
            raise SemanticEncoderError(f"M01 training.{key} must be an integer in [{minimum}, {maximum}]")
    learning_rate = training["learning_rate"]
    if (isinstance(learning_rate, bool) or not isinstance(learning_rate, (int, float))
            or not math.isfinite(learning_rate) or not 0.005 <= learning_rate <= 0.1):
        raise SemanticEncoderError("M01 learning_rate must be finite and in [0.005, 0.1]")
    total_tokens = sum(len(_tokens(item["text"])) for item in training_samples)
    if not 8 <= total_tokens <= MAX_TRAINING_TOKENS:
        raise SemanticEncoderError(f"M01 training corpus token count must be 8..{MAX_TRAINING_TOKENS}")
    normalized_training = dict(training)
    normalized_training["learning_rate"] = float(learning_rate)
    return checked, normalized_training


def _train_vectors(samples: list[dict[str, Any]], config: dict[str, Any]) -> tuple[list[str], list[list[float]], dict[str, int], dict[str, Any]]:
    tokenized = [_tokens(item["text"]) for item in samples]
    counts = Counter(token for document in tokenized for token in document)
    vocabulary_words = [
        word for word, count in sorted(counts.items(), key=lambda entry: (-entry[1], entry[0]))
        if count >= config["min_count"]
    ][:MAX_VOCAB]
    if len(vocabulary_words) < 4:
        raise SemanticEncoderError("M01 training corpus produced fewer than four vocabulary terms")
    vocabulary = {word: index for index, word in enumerate(vocabulary_words)}
    sequences = [[vocabulary[word] for word in document if word in vocabulary] for document in tokenized]
    pairs: list[tuple[int, int]] = []
    window = config["window"]
    for sequence in sequences:
        for position, target in enumerate(sequence):
            left = max(0, position - window)
            right = min(len(sequence), position + window + 1)
            for context_position in range(left, right):
                if context_position != position:
                    pairs.append((target, sequence[context_position]))
    if not pairs:
        raise SemanticEncoderError("M01 corpus has no usable token-context pairs")
    rng = random.Random(config["seed"])
    if len(pairs) > MAX_PAIRS:
        pairs = rng.sample(pairs, MAX_PAIRS)
    dimension = config["dimension"]
    scale = 0.5 / dimension
    input_vectors = [
        [rng.uniform(-scale, scale) for _ in range(dimension)]
        for _ in vocabulary_words
    ]
    output_vectors = [[0.0] * dimension for _ in vocabulary_words]
    counts_by_index = [counts[word] for word in vocabulary_words]
    weights = [count ** 0.75 for count in counts_by_index]
    total_weight = sum(weights)
    cumulative: list[float] = []
    running = 0.0
    for weight in weights:
        running += weight / total_weight
        cumulative.append(running)
    total_steps = len(pairs) * config["epochs"]
    step = 0
    learning_rate = config["learning_rate"]
    for _epoch in range(config["epochs"]):
        rng.shuffle(pairs)
        for target, context in pairs:
            step += 1
            rate = learning_rate * (1.0 - 0.7 * (step - 1) / max(1, total_steps))
            negatives = [context]
            for _ in range(config["negative_samples"]):
                candidate = bisect.bisect_left(cumulative, rng.random())
                if candidate >= len(cumulative):
                    candidate = len(cumulative) - 1
                if candidate != context:
                    negatives.append(candidate)
            for negative_index, sampled in enumerate(negatives):
                label = 1.0 if negative_index == 0 else 0.0
                left = input_vectors[target]
                right = output_vectors[sampled]
                score = sum(a * b for a, b in zip(left, right))
                if score >= 8.0:
                    prediction = 0.9996646499
                elif score <= -8.0:
                    prediction = 0.0003353501
                else:
                    prediction = 1.0 / (1.0 + math.exp(-score))
                gradient = (label - prediction) * rate
                for index in range(dimension):
                    old_left = left[index]
                    old_right = right[index]
                    left[index] = old_left + gradient * old_right
                    right[index] = old_right + gradient * old_left
    embeddings = [_unit(vector) for vector in input_vectors]
    metadata = {
        "pair_count": len(pairs),
        "vocabulary_size": len(vocabulary_words),
        "training_token_count": sum(counts_by_index),
        "epochs": config["epochs"],
        "dimension": dimension,
        "objective": "SKIP_GRAM_NEGATIVE_SAMPLING",
    }
    return vocabulary_words, embeddings, vocabulary, metadata


def _prototype_records(samples: list[dict[str, Any]], vocabulary: dict[str, int],
                       embeddings: list[list[float]], dimension: int) -> list[dict[str, Any]]:
    groups: dict[tuple[str, str], list[dict[str, Any]]] = defaultdict(list)
    for sample in samples:
        groups[("intent", sample["intent"])].append(sample)
        groups[("family", sample["family"])].append(sample)
    prototypes: list[dict[str, Any]] = []
    for (kind, label), records in sorted(groups.items()):
        vectors = [_encode(item["text"], vocabulary, embeddings, dimension)[0] for item in records]
        accumulated = [0.0] * dimension
        for vector in vectors:
            for index, value in enumerate(vector):
                accumulated[index] += value
        prototype = _unit([value / len(vectors) for value in accumulated])
        source_manifest = [
            {"sample_id": item["sample_id"], "text_sha256": _sha(item["text"].encode("utf-8"))}
            for item in sorted(records, key=lambda record: record["sample_id"])
        ]
        prototypes.append({
            "prototype_id": f"{kind}-{label.lower()}",
            "kind": kind,
            "label": label,
            "embedding": prototype,
            "source_count": len(records),
            "source_sha256": _sha(_canonical(source_manifest)),
        })
    return prototypes


def _classify_vector(vector: list[float], kind: str, prototypes: list[dict[str, Any]]) -> tuple[str | None, list[dict[str, Any]]]:
    records = [item for item in prototypes if item["kind"] == kind]
    scores = [
        {"label": item["label"], "similarity": sum(left * right for left, right in zip(vector, item["embedding"]))}
        for item in records
    ]
    scores.sort(key=lambda item: (-item["similarity"], item["label"]))
    return (scores[0]["label"] if scores else None), scores


def train_distributional_encoder(payload: Any) -> dict[str, Any]:
    corpus, config = _validate_training_payload(payload)
    train_samples = [item for item in corpus if item["split"] == "TRAIN"]
    validation_samples = [item for item in corpus if item["split"] == "VALIDATION"]
    vocabulary_words, embeddings, vocabulary, training_metadata = _train_vectors(train_samples, config)
    dimension = config["dimension"]
    prototypes = _prototype_records(train_samples, vocabulary, embeddings, dimension)
    validation_results = []
    intent_correct = family_correct = joint_correct = 0
    intent_covered = family_covered = 0
    for sample in validation_samples:
        vector, known, total = _encode(sample["text"], vocabulary, embeddings, dimension)
        predicted_intent, intent_scores = _classify_vector(vector, "intent", prototypes)
        predicted_family, family_scores = _classify_vector(vector, "family", prototypes)
        intent_winner = intent_scores[0]["similarity"] if intent_scores else -1.0
        family_winner = family_scores[0]["similarity"] if family_scores else -1.0
        intent_second = intent_scores[1]["similarity"] if len(intent_scores) > 1 else -1.0
        family_second = family_scores[1]["similarity"] if len(family_scores) > 1 else -1.0
        intent_ok = predicted_intent == sample["intent"]
        family_ok = predicted_family == sample["family"]
        intent_correct += int(intent_ok)
        family_correct += int(family_ok)
        joint_correct += int(intent_ok and family_ok)
        intent_covered += int(known > 0 and intent_winner >= 0.1 and intent_winner - intent_second >= 0.03)
        family_covered += int(known > 0 and family_winner >= 0.1 and family_winner - family_second >= 0.03)
        validation_results.append({
            "sample_id": sample["sample_id"],
            "intent_expected": sample["intent"], "intent_predicted": predicted_intent,
            "intent_correct": intent_ok,
            "family_expected": sample["family"], "family_predicted": predicted_family,
            "family_correct": family_ok, "known_tokens": known, "token_count": total,
        })
    validation_count = len(validation_samples)
    metrics = {
        "sample_count": validation_count,
        "intent_accuracy": intent_correct / validation_count,
        "family_accuracy": family_correct / validation_count,
        "joint_accuracy": joint_correct / validation_count,
        "intent_coverage_at_0_10_similarity_0_03_margin": intent_covered / validation_count,
        "family_coverage_at_0_10_similarity_0_03_margin": family_covered / validation_count,
        "validated_sample_results": validation_results,
    }
    corpus_manifest = [
        {"sample_id": item["sample_id"], "split": item["split"], "text_sha256": _sha(item["text"].encode("utf-8")),
         "intent": item["intent"], "family": item["family"]}
        for item in sorted(corpus, key=lambda record: record["sample_id"])
    ]
    corpus_sha256 = _sha(_canonical(corpus_manifest))
    revision_material = _canonical({"corpus_sha256": corpus_sha256, "training": config})
    revision = _sha(revision_material)[:40]
    model = {
        "schema_version": "1.0",
        "architecture": "UF-DISTRIBUTIONAL-SGNS-V1",
        "model_id": "uf/domain-word-encoder-sgns",
        "revision": revision,
        "dimension": dimension,
        "normalization": "L2_UNIT",
        "training": config,
        "training_metadata": training_metadata,
        "corpus_sha256": corpus_sha256,
        "corpus_sample_count": len(corpus),
        "training_sample_count": len(train_samples),
        "validation_metrics": metrics,
        "training_evidence_provenance": "IN_PROCESS_CORPUS_HASHED_NOT_INDEPENDENTLY_ATTESTED",
        "vocabulary": vocabulary_words,
        "embeddings": embeddings,
        "prototypes": prototypes,
    }
    artifact = _canonical(model)
    if len(artifact) > MAX_ARTIFACT_BYTES:
        raise SemanticEncoderError("M01 trained encoder artifact exceeds the 1.3 MB limit")
    artifact_sha256 = _sha(artifact)
    descriptor = {
        "model_id": model["model_id"],
        "revision": revision,
        "artifact_sha256": artifact_sha256,
        "dimension": dimension,
        "normalization": "L2_UNIT",
    }
    return {
        "engine_id": "M01",
        "operation": "TRAIN_DISTRIBUTIONAL_ENCODER",
        "encoder_descriptor": descriptor,
        "encoder_sha256": _sha(_canonical(descriptor)),
        "model_artifact_base64": base64.b64encode(artifact).decode("ascii"),
        "model_artifact_sha256": artifact_sha256,
        "model_artifact_bytes": len(artifact),
        "training_metadata": training_metadata,
        "training_corpus_sha256": corpus_sha256,
        "validation_metrics": metrics,
        "training_evidence_provenance": "IN_PROCESS_CORPUS_HASHED_NOT_INDEPENDENTLY_ATTESTED",
        "encoder_training_performed": True,
        "execution_authorized": False,
        "certification_status": "NOT_CERTIFIED",
        "limitations": [
            "This is a bounded corpus-trained distributional word encoder, not a pretrained multilingual transformer or general LLM.",
            "Classification quality is limited by corpus coverage, sample labels and held-out validation performance.",
            "OOV tokens are ignored; the caller must review measured accuracy and coverage before deployment.",
        ],
    }


def classify_text_with_encoder(payload: Any) -> dict[str, Any]:
    expected = {"operation", "encoder_artifact_base64", "encoder_artifact_sha256", "request_text", "decision_thresholds"}
    if not isinstance(payload, dict) or set(payload) != expected or payload.get("operation") != "CLASSIFY_TEXT":
        raise SemanticEncoderError("M01 CLASSIFY_TEXT has an invalid schema")
    encoded = payload["encoder_artifact_base64"]
    supplied_sha = payload["encoder_artifact_sha256"]
    if not isinstance(encoded, str) or not 1 <= len(encoded) <= 2_000_000:
        raise SemanticEncoderError("M01 encoder artifact base64 is missing or exceeds the 2 MB input limit")
    try:
        artifact = base64.b64decode(encoded, validate=True)
    except (ValueError, binascii.Error) as exc:
        raise SemanticEncoderError("M01 encoder artifact is not valid base64") from exc
    if len(artifact) > MAX_ARTIFACT_BYTES or not isinstance(supplied_sha, str) or _sha(artifact) != supplied_sha:
        raise SemanticEncoderError("M01 encoder artifact size or SHA-256 verification failed")
    def unique_object(pairs):
        result = {}
        for key, value in pairs:
            if key in result:
                raise SemanticEncoderError("M01 encoder artifact contains duplicate JSON keys")
            result[key] = value
        return result

    def reject_constant(value):
        raise SemanticEncoderError(f"M01 encoder artifact contains non-finite JSON value {value}")

    try:
        model = json.loads(
            artifact.decode("utf-8"),
            object_pairs_hook=unique_object,
            parse_constant=reject_constant,
        )
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise SemanticEncoderError("M01 encoder artifact is not valid strict UTF-8 JSON") from exc
    required_model = {
        "schema_version", "architecture", "model_id", "revision", "dimension", "normalization",
        "training", "training_metadata", "corpus_sha256", "corpus_sample_count",
        "training_sample_count", "validation_metrics", "training_evidence_provenance", "vocabulary", "embeddings", "prototypes",
    }
    if not isinstance(model, dict) or set(model) != required_model:
        raise SemanticEncoderError("M01 encoder model artifact has an invalid schema")
    if _canonical(model) != artifact:
        raise SemanticEncoderError("M01 encoder artifact is not in canonical content-addressed JSON form")
    if model.get("training_evidence_provenance") != "IN_PROCESS_CORPUS_HASHED_NOT_INDEPENDENTLY_ATTESTED":
        raise SemanticEncoderError("M01 encoder training provenance marker is invalid")
    metrics = model.get("validation_metrics")
    metric_keys = {
        "sample_count", "intent_accuracy", "family_accuracy", "joint_accuracy",
        "intent_coverage_at_0_10_similarity_0_03_margin",
        "family_coverage_at_0_10_similarity_0_03_margin", "validated_sample_results",
    }
    if not isinstance(metrics, dict) or set(metrics) != metric_keys:
        raise SemanticEncoderError("M01 encoder validation metrics have an invalid schema")
    if (isinstance(metrics["sample_count"], bool) or not isinstance(metrics["sample_count"], int)
            or not 1 <= metrics["sample_count"] <= MAX_CORPUS
            or not isinstance(metrics["validated_sample_results"], list)
            or len(metrics["validated_sample_results"]) != metrics["sample_count"]):
        raise SemanticEncoderError("M01 encoder validation sample evidence is malformed")
    for key in (
        "intent_accuracy", "family_accuracy", "joint_accuracy",
        "intent_coverage_at_0_10_similarity_0_03_margin",
        "family_coverage_at_0_10_similarity_0_03_margin",
    ):
        value = metrics[key]
        if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value) or not 0 <= value <= 1:
            raise SemanticEncoderError(f"M01 encoder metric {key} must be finite and in [0, 1]")
    for record in metrics["validated_sample_results"]:
        if (not isinstance(record, dict)
                or set(record) != {"sample_id", "intent_expected", "intent_predicted", "intent_correct",
                                   "family_expected", "family_predicted", "family_correct", "known_tokens", "token_count"}
                or not isinstance(record["sample_id"], str)
                or not isinstance(record["intent_expected"], str) or record["intent_expected"] not in _INTENTS
                or (record["intent_predicted"] is not None and
                    (not isinstance(record["intent_predicted"], str) or record["intent_predicted"] not in _INTENTS))
                or not isinstance(record["family_expected"], str) or record["family_expected"] not in _FAMILIES
                or (record["family_predicted"] is not None and
                    (not isinstance(record["family_predicted"], str) or record["family_predicted"] not in _FAMILIES))
                or not isinstance(record["intent_correct"], bool)
                or not isinstance(record["family_correct"], bool)
                or isinstance(record["known_tokens"], bool) or not isinstance(record["known_tokens"], int)
                or isinstance(record["token_count"], bool) or not isinstance(record["token_count"], int)
                or not 0 <= record["known_tokens"] <= record["token_count"] <= 4096):
            raise SemanticEncoderError("M01 encoder validation record is malformed")
    dimension = model["dimension"]
    if (model["schema_version"] != "1.0" or model["architecture"] != "UF-DISTRIBUTIONAL-SGNS-V1"
            or model["model_id"] != "uf/domain-word-encoder-sgns"
            or not isinstance(model["revision"], str) or not re.fullmatch(r"[0-9a-f]{40}", model["revision"])
            or isinstance(dimension, bool) or not isinstance(dimension, int) or not 8 <= dimension <= 64
            or model["normalization"] != "L2_UNIT" or not isinstance(model["corpus_sha256"], str)
            or not re.fullmatch(r"[0-9a-f]{64}", model["corpus_sha256"])):
        raise SemanticEncoderError("M01 encoder model identity or architecture is invalid")
    words, vectors = model["vocabulary"], model["embeddings"]
    if (not isinstance(words, list) or not 4 <= len(words) <= MAX_VOCAB
            or any(not isinstance(word, str) or not word for word in words) or len(set(words)) != len(words)
            or not isinstance(vectors, list) or len(vectors) != len(words)):
        raise SemanticEncoderError("M01 encoder vocabulary or embedding table is malformed")
    checked_vectors: list[list[float]] = []
    for row_index, row in enumerate(vectors):
        if not isinstance(row, list) or len(row) != dimension:
            raise SemanticEncoderError(f"M01 encoder embedding row {row_index} has an invalid dimension")
        checked = []
        for number in row:
            if isinstance(number, bool) or not isinstance(number, (int, float)) or not math.isfinite(number):
                raise SemanticEncoderError("M01 encoder embedding contains a non-finite or non-numeric value")
            checked.append(float(number))
        norm = math.sqrt(sum(number * number for number in checked))
        if abs(norm - 1.0) > 0.01:
            raise SemanticEncoderError("M01 encoder embedding rows must be L2-normalized")
        checked_vectors.append(checked)
    prototypes = model["prototypes"]
    if not isinstance(prototypes, list) or not 2 <= len(prototypes) <= 512:
        raise SemanticEncoderError("M01 encoder prototype set is empty or oversized")
    vocabulary = {word: index for index, word in enumerate(words)}
    request_text = payload["request_text"]
    if not isinstance(request_text, str) or not request_text.strip() or len(request_text) > 16384:
        raise SemanticEncoderError("M01 request_text must be non-empty and bounded")
    request_vector, known, total = _encode(request_text, vocabulary, checked_vectors, dimension)
    thresholds = payload["decision_thresholds"]
    if not isinstance(thresholds, dict) or set(thresholds) != {"min_similarity", "min_margin"}:
        raise SemanticEncoderError("M01 decision_thresholds must contain min_similarity and min_margin")
    descriptor = {
        "model_id": model["model_id"],
        "revision": model["revision"],
        "artifact_sha256": supplied_sha,
        "dimension": dimension,
        "normalization": "L2_UNIT",
    }
    encoder_sha = _sha(_canonical(descriptor))
    request = {"text": request_text, "embedding": request_vector, "encoder_sha256": encoder_sha}
    prepared_prototypes = []
    for index, item in enumerate(prototypes):
        if not isinstance(item, dict) or set(item) != {"prototype_id", "kind", "label", "embedding", "source_count", "source_sha256"}:
            raise SemanticEncoderError(f"M01 encoder prototype {index} has an invalid schema")
        prepared_prototypes.append({**item, "encoder_sha256": encoder_sha})
    return {
        "encoder": descriptor,
        "encoder_sha256": encoder_sha,
        "request": request,
        "prototypes": prepared_prototypes,
        "decision_thresholds": thresholds,
        "known_token_count": known,
        "request_token_count": total,
        "out_of_vocabulary_ratio": 1.0 if total == 0 else 1.0 - known / total,
        "model_validation_metrics": model["validation_metrics"],
        "training_evidence_provenance": model["training_evidence_provenance"],
        "corpus_sha256": model["corpus_sha256"],
    }


_DEFAULT_TRAINING = {
    "dimension": 64,
    "window": 2,
    "epochs": 5,
    "min_count": 1,
    "negative_samples": 3,
    "learning_rate": 0.05,
    "seed": 42,
}
_DEFAULT_MIN_SIMILARITY = 0.10
_DEFAULT_MIN_MARGIN = 0.03
_DEFAULT_MAX_OOV_RATIO = 0.60
_DEFAULT_MIN_JOINT_ACCURACY = 0.70
_DEFAULT_MIN_INTENT_COVERAGE = 0.50
_DEFAULT_MIN_FAMILY_COVERAGE = 0.50


@lru_cache(maxsize=1)
def _default_encoder_training() -> dict[str, Any]:
    """Train the reproducible, bounded M01 model from its checked-in bilingual corpus."""
    corpus_path = Path(__file__).with_name("m01_training_corpus.json")
    if corpus_path.is_symlink() or not corpus_path.is_file():
        raise SemanticEncoderError("M01 semantic training corpus is missing or is a symbolic link")
    if corpus_path.stat().st_size > 100_000:
        raise SemanticEncoderError("M01 semantic training corpus exceeds 100 KB")
    try:
        corpus = json.loads(corpus_path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise SemanticEncoderError(f"M01 semantic training corpus cannot be read: {exc}") from exc
    trained = train_distributional_encoder({
        "operation": "TRAIN_DISTRIBUTIONAL_ENCODER",
        "corpus": corpus,
        "training": dict(_DEFAULT_TRAINING),
    })
    trained["corpus_sample_count"] = len(corpus)
    trained["training_sample_count"] = sum(item["split"] == "TRAIN" for item in corpus)
    metrics = trained["validation_metrics"]
    if (
        metrics["joint_accuracy"] < _DEFAULT_MIN_JOINT_ACCURACY
        or metrics["intent_coverage_at_0_10_similarity_0_03_margin"] < _DEFAULT_MIN_INTENT_COVERAGE
        or metrics["family_coverage_at_0_10_similarity_0_03_margin"] < _DEFAULT_MIN_FAMILY_COVERAGE
    ):
        raise SemanticEncoderError(
            "M01 default encoder failed its held-out quality gate: "
            f"joint_accuracy={metrics['joint_accuracy']:.4f}, "
            f"intent_coverage={metrics['intent_coverage_at_0_10_similarity_0_03_margin']:.4f}, "
            f"family_coverage={metrics['family_coverage_at_0_10_similarity_0_03_margin']:.4f}"
        )
    return trained


def _rank_default_prototypes(prepared: dict[str, Any], kind: str) -> list[dict[str, Any]]:
    vector = prepared["request"]["embedding"]
    grouped: dict[str, list[float]] = {}
    for prototype in prepared["prototypes"]:
        if prototype["kind"] != kind:
            continue
        similarity = sum(
            left * right for left, right in zip(vector, prototype["embedding"])
        )
        grouped[prototype["label"]] = max(
            grouped.get(prototype["label"], -1.0),
            max(-1.0, min(1.0, similarity)),
        )
    ranked = [
        {"category": label, "confidence": round(score, 6)}
        for label, score in grouped.items()
    ]
    ranked.sort(key=lambda item: (-item["confidence"], item["category"]))
    if len(ranked) < 2:
        raise SemanticEncoderError(f"M01 default corpus does not cover at least two {kind} categories")
    return ranked


def _default_clause_result(request_text: str, trained: dict[str, Any]) -> dict[str, Any]:
    prepared = classify_text_with_encoder({
        "operation": "CLASSIFY_TEXT",
        "encoder_artifact_base64": trained["model_artifact_base64"],
        "encoder_artifact_sha256": trained["model_artifact_sha256"],
        "request_text": request_text,
        "decision_thresholds": {
            "min_similarity": _DEFAULT_MIN_SIMILARITY,
            "min_margin": _DEFAULT_MIN_MARGIN,
        },
    })
    intent_ranked = _rank_default_prototypes(prepared, "intent")
    family_ranked = _rank_default_prototypes(prepared, "family")
    known = prepared["known_token_count"]
    total = prepared["request_token_count"]
    oov_ratio = prepared["out_of_vocabulary_ratio"]

    def decision(ranked: list[dict[str, Any]]) -> tuple[str, float]:
        margin = ranked[0]["confidence"] - ranked[1]["confidence"]
        if known == 0 or oov_ratio > _DEFAULT_MAX_OOV_RATIO or ranked[0]["confidence"] < _DEFAULT_MIN_SIMILARITY:
            return "UNCLASSIFIED", margin
        if margin < _DEFAULT_MIN_MARGIN:
            return "AMBIGUOUS", margin
        return "CLASSIFIED", margin

    intent_decision, intent_margin = decision(intent_ranked)
    family_decision, family_margin = decision(family_ranked)
    if intent_decision == family_decision == "CLASSIFIED":
        status = "CLASSIFIED"
    elif "AMBIGUOUS" in {intent_decision, family_decision}:
        status = "AMBIGUOUS"
    else:
        status = "UNCLASSIFIED"
    return {
        "intent_candidates": intent_ranked[:5],
        "family_candidates": family_ranked[:5],
        "intent_decision": intent_decision,
        "family_decision": family_decision,
        "intent_margin": round(intent_margin, 6),
        "family_margin": round(family_margin, 6),
        "known_token_count": known,
        "token_count": total,
        "out_of_vocabulary_ratio": round(oov_ratio, 6),
        "classification_status": status,
    }


def classify_default_text(request_text: str) -> dict[str, Any]:
    """Classify natural-language requests using the checked-in local SGNS encoder."""
    if not isinstance(request_text, str) or not request_text.strip() or len(request_text) > 16384:
        raise SemanticEncoderError("M01 request text must be non-empty and bounded")
    trained = _default_encoder_training()
    clauses = [
        part.strip(" \t,;:")
        for part in re.split(r"\s+\b(?:and|y|also|además)\b\s+", request_text.strip(), flags=re.IGNORECASE)
        if part.strip(" \t,;:")
    ]
    if not clauses or len(clauses) > 8:
        clauses = [request_text.strip()]
    clause_results = []
    for clause in clauses:
        clause_result = _default_clause_result(clause, trained)
        clause_results.append({"clause": clause, **clause_result})

    intent_scores: dict[str, float] = {}
    family_scores: dict[str, float] = {}
    for item in clause_results:
        for candidate in item["intent_candidates"]:
            intent_scores[candidate["category"]] = max(
                intent_scores.get(candidate["category"], -1.0), candidate["confidence"]
            )
        for candidate in item["family_candidates"]:
            family_scores[candidate["category"]] = max(
                family_scores.get(candidate["category"], -1.0), candidate["confidence"]
            )
    intent_ranked = sorted(
        [{"category": key, "confidence": value} for key, value in intent_scores.items()],
        key=lambda item: (-item["confidence"], item["category"]),
    )
    family_ranked = sorted(
        [{"category": key, "confidence": value} for key, value in family_scores.items()],
        key=lambda item: (-item["confidence"], item["category"]),
    )
    selected_intents = {
        item["intent_candidates"][0]["category"]
        for item in clause_results
        if item["intent_decision"] == "CLASSIFIED"
    }
    selected_families = {
        item["family_candidates"][0]["category"]
        for item in clause_results
        if item["family_decision"] == "CLASSIFIED"
    }
    multi_action = len(selected_intents) > 1 or len(selected_families) > 1
    clause_statuses = {item["classification_status"] for item in clause_results}
    if multi_action or "AMBIGUOUS" in clause_statuses:
        overall = "AMBIGUOUS"
    elif clause_statuses == {"CLASSIFIED"}:
        overall = "CLASSIFIED"
    else:
        overall = "UNCLASSIFIED"

    descriptor = trained["encoder_descriptor"]
    metrics = trained["validation_metrics"]
    return {
        "intent_candidates": intent_ranked[:5],
        "family_candidates": family_ranked[:5],
        "clause_evidence": [
            {
                "clause": item["clause"],
                "intent_top": item["intent_candidates"][0],
                "intent_decision": item["intent_decision"],
                "intent_margin": item["intent_margin"],
                "family_top": item["family_candidates"][0],
                "family_decision": item["family_decision"],
                "family_margin": item["family_margin"],
                "known_token_count": item["known_token_count"],
                "token_count": item["token_count"],
                "out_of_vocabulary_ratio": item["out_of_vocabulary_ratio"],
            }
            for item in clause_results
        ],
        "classification_status": overall,
        "classification_method": "LOCAL_DISTRIBUTIONAL_SGNS_COSINE",
        "semantic_model": {
            "model_id": descriptor["model_id"],
            "revision": descriptor["revision"],
            "artifact_sha256": descriptor["artifact_sha256"],
            "corpus_sha256": trained["training_corpus_sha256"],
            "architecture": "UF-DISTRIBUTIONAL-SGNS-V1",
            "dimension": descriptor["dimension"],
            "training_sample_count": trained["training_sample_count"],
            "corpus_sample_count": trained["corpus_sample_count"],
            "validation_metrics": {
                "sample_count": metrics["sample_count"],
                "intent_accuracy": metrics["intent_accuracy"],
                "family_accuracy": metrics["family_accuracy"],
                "joint_accuracy": metrics["joint_accuracy"],
                "intent_coverage": metrics["intent_coverage_at_0_10_similarity_0_03_margin"],
                "family_coverage": metrics["family_coverage_at_0_10_similarity_0_03_margin"],
            },
            "training_evidence_provenance": trained["training_evidence_provenance"],
            "inference_provenance": "LOCAL_MODEL_ARTIFACT_SHA256_VERIFIED",
            "external_model_download": False,
        },
        "thresholds": {
            "minimum_similarity": _DEFAULT_MIN_SIMILARITY,
            "minimum_top_two_margin": _DEFAULT_MIN_MARGIN,
            "maximum_oov_ratio": _DEFAULT_MAX_OOV_RATIO,
        },
    }
