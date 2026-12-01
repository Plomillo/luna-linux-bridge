"""Source-bound D09 ML case plans and deterministic synthetic fixtures."""
from __future__ import annotations

from datetime import date, timedelta


def _binary(threshold: float) -> dict:
    labels = [0] * 50 + [1] * 50
    scores = [0.1] * 50 + [0.9] * 50
    return {"seed": 401, "labels": labels, "scores": scores, "threshold": threshold}


def _multiclass(negative: bool = False, boundary: bool = False) -> dict:
    labels = list(range(4)) if boundary else [index % 4 for index in range(100)]
    predictions = [((label + 1) % 4) for label in labels] if negative else list(labels)
    return {"seed": 402, "classes": [0, 1, 2, 3], "labels": labels, "predictions": predictions}


def _imbalance(labels: list[int], predictions: list[int], metrics: list[str]) -> dict:
    return {"seed": 403, "labels": labels, "predictions": predictions, "metrics_requested": metrics}


def _samples_per_class(count: int) -> list[dict]:
    return [{"id": f"s{index:03d}", "label": index % 4} for index in range(count)]


def _events(count: int) -> list[dict]:
    start = date(2026, 1, 1)
    return [{"id": f"t{index:03d}", "date": (start + timedelta(days=index)).isoformat()} for index in range(count)]


_FIXTURE_BINARY = _binary(0.5)
FIXTURES = {
    "MGL5-INF-0401": {
        "normal": _FIXTURE_BINARY,
        "negative": _binary(0.0),
        "boundary": _binary(1.0),
    },
    "MGL5-INF-0402": {
        "normal": _multiclass(),
        "negative": _multiclass(negative=True),
        "boundary": _multiclass(boundary=True),
    },
    "MGL5-INF-0403": {
        "normal": _imbalance([0] * 95 + [1] * 5, [0] * 100, ["accuracy", "balanced_accuracy", "macro_recall"]),
        "negative": _imbalance([0] * 95 + [1] * 5, [0] * 100, ["accuracy"]),
        "boundary": _imbalance([0, 1], [0, 1], ["accuracy", "balanced_accuracy", "macro_recall"]),
    },
    "MGL5-INF-0404": {
        "normal": {"seed": 404, "features": [{"name": "text_length"}, {"name": "target_code", "derived_from_label": True}, {"name": "token_count"}]},
        "negative": {"seed": 404, "features": [{"name": "text_length"}, {"name": "token_count"}]},
        "boundary": {"seed": 404, "features": [{"name": "label", "derived_from_label": False}]},
    },
    "MGL5-INF-0405": {
        "normal": {"seed": 405, "samples": _samples_per_class(100), "ratios": [0.6, 0.2, 0.2]},
        "negative": {"seed": 405, "samples": _samples_per_class(100), "ratios": [0.6, 0.2, 0.2], "force_overlap": True},
        "boundary": {"seed": 405, "samples": _samples_per_class(20), "ratios": [0.6, 0.2, 0.2]},
    },
    "MGL5-INF-0406": {
        "normal": {"seed": 406, "events": _events(100)},
        "negative": {"seed": 406, "events": _events(100), "inject_future_into_train": True},
        "boundary": {"seed": 406, "events": _events(3)},
    },
    "MGL5-INF-0407": {
        "normal": {"seed": 407, "train_error": 0.02, "test_error": 0.42, "gap_threshold": 0.1},
        "negative": {"seed": 407, "train_error": 0.1, "test_error": 0.12, "gap_threshold": 0.1},
        "boundary": {"seed": 407, "train_error": 0.1, "test_error": 0.2, "gap_threshold": 0.1},
    },
    "MGL5-INF-0408": {
        "normal": {"seed": 408, "selection_source": "validation", "candidates": [{"lambda": 0.1, "validation_loss": 0.08, "test_loss": 0.4}, {"lambda": 1.0, "validation_loss": 0.12, "test_loss": 0.15}]},
        "negative": {"seed": 408, "selection_source": "test", "candidates": [{"lambda": 0.1, "validation_loss": 0.08, "test_loss": 0.4}, {"lambda": 1.0, "validation_loss": 0.12, "test_loss": 0.15}]},
        "boundary": {"seed": 408, "selection_source": "validation", "candidates": [{"lambda": 0.1, "validation_loss": 0.1, "test_loss": 0.4}, {"lambda": 1.0, "validation_loss": 0.1, "test_loss": 0.15}]},
    },
    "MGL5-INF-0409": {
        "normal": {"seed": 409, "input_kind": "probabilities", "labels": [0] * 50 + [1] * 50, "probabilities": [0.1] * 50 + [0.9] * 50},
        "negative": {"seed": 409, "input_kind": "hard-labels", "labels": [0] * 50 + [1] * 50, "probabilities": [0.0] * 50 + [1.0] * 50},
        "boundary": {"seed": 409, "input_kind": "probabilities", "labels": [0, 1, 0, 1], "probabilities": [0.0, 1.0, 0.0, 1.0]},
    },
    "MGL5-INF-0410": {
        "normal": {"seed": 410, "labels": _FIXTURE_BINARY["labels"], "scores": _FIXTURE_BINARY["scores"], "thresholds": [0.25, 0.5, 0.75]},
        "negative": {"seed": 410, "labels": _FIXTURE_BINARY["labels"], "scores": _FIXTURE_BINARY["scores"], "thresholds": [-0.1, 1.1]},
        "boundary": {"seed": 410, "labels": _FIXTURE_BINARY["labels"], "scores": _FIXTURE_BINARY["scores"], "thresholds": [0.0, 1.0]},
    },
}

CASES = [
    {
        "case_id": case_id,
        "capability_id": "d09_ml_probe",
        "arguments": {"case_id": case_id, "variant": "normal", "fixture": fixtures["normal"]},
        "fixture_provenance": f"FIXTURE:d09_ml_batch.py#{case_id}; deterministic source-seeded synthetic data",
    }
    for case_id, fixtures in FIXTURES.items()
]
