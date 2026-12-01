"""Deterministic D09 ML probe implementations for source-bound synthetic fixtures."""
from __future__ import annotations

import random
from datetime import date


def _reject(case_id: str, variant: str, reason: str) -> dict:
    return {"case_id": case_id, "variant": variant, "rejected": True, "reason": reason}


def _binary_confusion(labels: list[int], scores: list[float], threshold: float) -> dict:
    predicted = [int(score >= threshold) for score in scores]
    return {
        "tp": sum(y == 1 and p == 1 for y, p in zip(labels, predicted)),
        "fp": sum(y == 0 and p == 1 for y, p in zip(labels, predicted)),
        "tn": sum(y == 0 and p == 0 for y, p in zip(labels, predicted)),
        "fn": sum(y == 1 and p == 0 for y, p in zip(labels, predicted)),
    }


def d09_ml_probe(case_id: str, variant: str, fixture: dict) -> dict:
    if not isinstance(fixture, dict) or variant not in {"normal", "negative", "boundary"}:
        return _reject(str(case_id), str(variant), "invalid_fixture_or_variant")

    if case_id == "MGL5-INF-0401":
        labels, scores, threshold = fixture["labels"], fixture["scores"], fixture["threshold"]
        if len(labels) != 100 or len(scores) != 100 or any(y not in (0, 1) for y in labels):
            return _reject(case_id, variant, "binary_fixture_shape_invalid")
        if not isinstance(threshold, (int, float)) or isinstance(threshold, bool) or not 0 <= threshold <= 1:
            return _reject(case_id, variant, "threshold_out_of_range")
        cm = _binary_confusion(labels, scores, float(threshold))
        return {"case_id": case_id, "variant": variant, "rejected": False,
                "confusion_matrix": cm, "accuracy": (cm["tp"] + cm["tn"]) / len(labels),
                "threshold": float(threshold), "sample_count": len(labels)}

    if case_id == "MGL5-INF-0402":
        labels, predictions = fixture["labels"], fixture["predictions"]
        classes = fixture["classes"]
        if not labels or len(labels) != len(predictions) or set(labels + predictions) - set(classes):
            return _reject(case_id, variant, "multiclass_fixture_invalid")
        matrix = [[sum(y == actual and p == predicted for y, p in zip(labels, predictions))
                   for predicted in classes] for actual in classes]
        per_class = {}
        for index, label in enumerate(classes):
            tp = matrix[index][index]
            fp = sum(matrix[row][index] for row in range(len(classes)) if row != index)
            fn = sum(matrix[index][col] for col in range(len(classes)) if col != index)
            per_class[str(label)] = {
                "precision": tp / (tp + fp) if tp + fp else 0.0,
                "recall": tp / (tp + fn) if tp + fn else 0.0,
            }
        return {"case_id": case_id, "variant": variant, "rejected": False,
                "classes": classes, "confusion_matrix": matrix, "per_class": per_class,
                "accuracy": sum(matrix[i][i] for i in range(len(classes))) / len(labels)}

    if case_id == "MGL5-INF-0403":
        labels, predictions = fixture["labels"], fixture["predictions"]
        requested = fixture["metrics_requested"]
        required = {"accuracy", "balanced_accuracy", "macro_recall"}
        if not labels or len(labels) != len(predictions) or not required.issubset(set(requested)):
            return _reject(case_id, variant, "accuracy_only_not_allowed")
        classes = sorted(set(labels))
        counts = {str(label): labels.count(label) for label in classes}
        recalls = {
            str(label): sum(y == label and p == label for y, p in zip(labels, predictions)) / labels.count(label)
            for label in classes
        }
        accuracy = sum(y == p for y, p in zip(labels, predictions)) / len(labels)
        macro = sum(recalls.values()) / len(recalls)
        return {"case_id": case_id, "variant": variant, "rejected": False,
                "class_counts": counts, "majority_baseline": max(counts.values()) / len(labels),
                "accuracy": accuracy, "per_class_recall": recalls,
                "macro_recall": macro, "balanced_accuracy": macro,
                "metrics_reported": sorted(required)}

    if case_id == "MGL5-INF-0404":
        features = fixture["features"]
        leaked = sorted(item["name"] for item in features if item.get("derived_from_label") is True)
        valid = sorted(item["name"] for item in features if item.get("derived_from_label") is not True)
        return {"case_id": case_id, "variant": variant, "rejected": False,
                "leakage_detected": bool(leaked), "leaked_features": leaked,
                "valid_feature_names": valid, "contaminated_model_valid": not bool(leaked)}

    if case_id == "MGL5-INF-0405":
        samples = fixture["samples"]
        ratios = fixture.get("ratios", [0.6, 0.2, 0.2])
        if len(ratios) != 3 or abs(sum(ratios) - 1.0) > 1e-9 or not samples:
            return _reject(case_id, variant, "split_parameters_invalid")
        groups = {}
        for sample in samples:
            groups.setdefault(sample["label"], []).append(sample["id"])
        rng = random.Random(fixture.get("seed", 405))
        splits = {"train": [], "validation": [], "test": []}
        counts = {}
        for label in sorted(groups):
            values = list(groups[label])
            rng.shuffle(values)
            n = len(values)
            train_n = int(n * ratios[0])
            validation_n = int(n * ratios[1])
            chunks = {
                "train": values[:train_n],
                "validation": values[train_n:train_n + validation_n],
                "test": values[train_n + validation_n:],
            }
            for name, ids in chunks.items():
                splits[name].extend(ids)
            counts[str(label)] = {name: len(ids) for name, ids in chunks.items()}
        if fixture.get("force_overlap") and splits["train"]:
            splits["validation"].append(splits["train"][0])
        sets = {name: set(ids) for name, ids in splits.items()}
        overlap = bool((sets["train"] & sets["validation"]) or (sets["train"] & sets["test"]) or (sets["validation"] & sets["test"]))
        return {"case_id": case_id, "variant": variant, "rejected": False,
                "split_counts_by_class": counts, "overlap_detected": overlap,
                "split_valid": not overlap, "split_sizes": {name: len(ids) for name, ids in splits.items()}}

    if case_id == "MGL5-INF-0406":
        events = sorted(fixture["events"], key=lambda item: item["date"])
        n = len(events)
        if n < 3:
            return _reject(case_id, variant, "temporal_fixture_too_small")
        train_end = max(1, int(n * 0.6))
        validation_end = max(train_end + 1, int(n * 0.8))
        train = list(events[:train_end])
        validation = list(events[train_end:validation_end])
        test = list(events[validation_end:])
        if fixture.get("inject_future_into_train"):
            train.append(events[-1])
        max_train = max(item["date"] for item in train)
        min_validation = min(item["date"] for item in validation)
        min_test = min(item["date"] for item in test)
        valid = max_train < min_validation < min_test
        return {"case_id": case_id, "variant": variant, "rejected": False,
                "max_train_date": max_train, "min_validation_date": min_validation,
                "min_test_date": min_test, "temporal_leakage_detected": not valid,
                "split_valid": valid, "split_sizes": {"train": len(train), "validation": len(validation), "test": len(test)}}

    if case_id == "MGL5-INF-0407":
        train_error, test_error, threshold = fixture["train_error"], fixture["test_error"], fixture["gap_threshold"]
        if not all(isinstance(value, (int, float)) and not isinstance(value, bool) for value in (train_error, test_error, threshold)):
            return _reject(case_id, variant, "error_metrics_invalid")
        gap = round(float(test_error) - float(train_error), 8)
        return {"case_id": case_id, "variant": variant, "rejected": False,
                "train_error": float(train_error), "test_error": float(test_error),
                "generalization_gap": gap, "overfitting_detected": gap >= float(threshold)}

    if case_id == "MGL5-INF-0408":
        candidates = fixture["candidates"]
        if fixture.get("selection_source") != "validation":
            return _reject(case_id, variant, "test_set_used_for_selection")
        if not candidates:
            return _reject(case_id, variant, "regularization_candidates_missing")
        selected = min(candidates, key=lambda item: (item["validation_loss"], item["lambda"]))
        best_loss = min(item["validation_loss"] for item in candidates)
        return {"case_id": case_id, "variant": variant, "rejected": False,
                "selected_lambda": selected["lambda"], "selected_by": "validation",
                "test_set_touched_during_selection": False,
                "selected_test_loss": selected["test_loss"],
                "validation_tie_count": sum(item["validation_loss"] == best_loss for item in candidates)}

    if case_id == "MGL5-INF-0409":
        if fixture.get("input_kind") != "probabilities":
            return _reject(case_id, variant, "hard_labels_not_probabilities")
        labels, probabilities = fixture["labels"], fixture["probabilities"]
        if not labels or len(labels) != len(probabilities) or any(not 0 <= p <= 1 for p in probabilities):
            return _reject(case_id, variant, "probability_fixture_invalid")
        brier = sum((float(p) - int(y)) ** 2 for y, p in zip(labels, probabilities)) / len(labels)
        bins = []
        for low, high, include_high in ((0.0, 0.5, False), (0.5, 1.0, True)):
            selected = [(int(y), float(p)) for y, p in zip(labels, probabilities)
                        if low <= p and (p <= high if include_high else p < high)]
            bins.append({"lower": low, "upper": high, "count": len(selected),
                         "mean_probability": sum(p for _, p in selected) / len(selected) if selected else None,
                         "observed_frequency": sum(y for y, _ in selected) / len(selected) if selected else None})
        return {"case_id": case_id, "variant": variant, "rejected": False,
                "brier_score": round(brier, 8), "reliability_bins": bins,
                "probability_count": len(probabilities)}

    if case_id == "MGL5-INF-0410":
        labels, scores, thresholds = fixture["labels"], fixture["scores"], fixture["thresholds"]
        if not thresholds or any(not isinstance(t, (int, float)) or isinstance(t, bool) or not 0 <= t <= 1 for t in thresholds):
            return _reject(case_id, variant, "threshold_out_of_range")
        if len(labels) != len(scores) or not labels:
            return _reject(case_id, variant, "threshold_fixture_invalid")
        metrics = []
        for threshold in thresholds:
            cm = _binary_confusion(labels, scores, float(threshold))
            precision = cm["tp"] / (cm["tp"] + cm["fp"]) if cm["tp"] + cm["fp"] else 0.0
            recall = cm["tp"] / (cm["tp"] + cm["fn"]) if cm["tp"] + cm["fn"] else 0.0
            metrics.append({"threshold": float(threshold), "confusion_matrix": cm,
                            "precision": precision, "recall": recall})
        return {"case_id": case_id, "variant": variant, "rejected": False,
                "metrics_by_threshold": metrics}
    raise KeyError(case_id)
