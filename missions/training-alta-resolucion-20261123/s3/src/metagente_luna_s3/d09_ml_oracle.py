"""Independent reference calculations for D09 synthetic ML probes."""
from __future__ import annotations


def _cm(labels, scores, threshold):
    predicted = [1 if float(score) >= float(threshold) else 0 for score in scores]
    return {
        "tp": sum(1 for y, p in zip(labels, predicted) if y == 1 and p == 1),
        "fp": sum(1 for y, p in zip(labels, predicted) if y == 0 and p == 1),
        "tn": sum(1 for y, p in zip(labels, predicted) if y == 0 and p == 0),
        "fn": sum(1 for y, p in zip(labels, predicted) if y == 1 and p == 0),
    }


def _matches(observed, expected):
    return isinstance(observed, dict) and all(observed.get(key) == value for key, value in expected.items())


def d09_ml_oracle(arguments: dict, observed: dict) -> dict:
    case_id = arguments.get("case_id")
    variant = arguments.get("variant")
    fixture = arguments.get("fixture") or {}
    expected = {"case_id": case_id, "variant": variant}
    if case_id == "MGL5-INF-0401":
        labels, scores, threshold = fixture["labels"], fixture["scores"], fixture["threshold"]
        if not 0 <= threshold <= 1:
            expected.update({"rejected": True, "reason": "threshold_out_of_range"})
        else:
            cm = _cm(labels, scores, threshold)
            expected.update({"rejected": False, "confusion_matrix": cm,
                             "accuracy": (cm["tp"] + cm["tn"]) / len(labels),
                             "threshold": float(threshold), "sample_count": len(labels)})
    elif case_id == "MGL5-INF-0402":
        labels, predictions, classes = fixture["labels"], fixture["predictions"], fixture["classes"]
        if not labels or len(labels) != len(predictions) or set(labels + predictions) - set(classes):
            expected.update({"rejected": True, "reason": "multiclass_fixture_invalid"})
        else:
            matrix = [[sum(1 for y, p in zip(labels, predictions) if y == actual and p == predicted)
                       for predicted in classes] for actual in classes]
            per_class = {}
            for index, label in enumerate(classes):
                tp = matrix[index][index]
                fp = sum(matrix[row][index] for row in range(len(classes)) if row != index)
                fn = sum(matrix[index][col] for col in range(len(classes)) if col != index)
                per_class[str(label)] = {"precision": tp / (tp + fp) if tp + fp else 0.0,
                                         "recall": tp / (tp + fn) if tp + fn else 0.0}
            expected.update({"rejected": False, "classes": classes, "confusion_matrix": matrix,
                             "per_class": per_class,
                             "accuracy": sum(matrix[i][i] for i in range(len(classes))) / len(labels)})
    elif case_id == "MGL5-INF-0403":
        labels, predictions = fixture["labels"], fixture["predictions"]
        required = {"accuracy", "balanced_accuracy", "macro_recall"}
        if not required.issubset(set(fixture.get("metrics_requested", []))):
            expected.update({"rejected": True, "reason": "accuracy_only_not_allowed"})
        else:
            classes = sorted(set(labels))
            counts = {str(label): labels.count(label) for label in classes}
            recalls = {str(label): sum(y == label and p == label for y, p in zip(labels, predictions)) / labels.count(label)
                       for label in classes}
            macro = sum(recalls.values()) / len(recalls)
            expected.update({"rejected": False, "class_counts": counts,
                             "majority_baseline": max(counts.values()) / len(labels),
                             "accuracy": sum(y == p for y, p in zip(labels, predictions)) / len(labels),
                             "per_class_recall": recalls, "macro_recall": macro,
                             "balanced_accuracy": macro, "metrics_reported": sorted(required)})
    elif case_id == "MGL5-INF-0404":
        features = fixture["features"]
        leaked = sorted(item["name"] for item in features if item.get("derived_from_label") is True)
        expected.update({"rejected": False, "leakage_detected": bool(leaked),
                         "leaked_features": leaked,
                         "valid_feature_names": sorted(item["name"] for item in features if item.get("derived_from_label") is not True),
                         "contaminated_model_valid": not bool(leaked)})
    elif case_id == "MGL5-INF-0405":
        samples = fixture["samples"]
        labels = sorted({item["label"] for item in samples})
        counts = {}
        for label in labels:
            n = sum(item["label"] == label for item in samples)
            train_n = int(n * fixture["ratios"][0])
            validation_n = int(n * fixture["ratios"][1])
            counts[str(label)] = {"train": train_n, "validation": validation_n,
                                  "test": n - train_n - validation_n}
        overlap = bool(fixture.get("force_overlap"))
        expected.update({"rejected": False, "split_counts_by_class": counts,
                         "overlap_detected": overlap, "split_valid": not overlap,
                         "split_sizes": {name: sum(item[name] for item in counts.values())
                                         for name in ("train", "validation", "test")}})
    elif case_id == "MGL5-INF-0406":
        events = sorted(fixture["events"], key=lambda item: item["date"])
        n = len(events)
        train_end = max(1, int(n * 0.6))
        validation_end = max(train_end + 1, int(n * 0.8))
        train, validation, test = events[:train_end], events[train_end:validation_end], events[validation_end:]
        if fixture.get("inject_future_into_train"):
            train = list(train) + [events[-1]]
        max_train = max(item["date"] for item in train)
        min_validation = min(item["date"] for item in validation)
        min_test = min(item["date"] for item in test)
        valid = max_train < min_validation < min_test
        expected.update({"rejected": False, "max_train_date": max_train,
                         "min_validation_date": min_validation, "min_test_date": min_test,
                         "temporal_leakage_detected": not valid, "split_valid": valid,
                         "split_sizes": {"train": len(train), "validation": len(validation), "test": len(test)}})
    elif case_id == "MGL5-INF-0407":
        train_error, test_error = float(fixture["train_error"]), float(fixture["test_error"])
        gap = round(test_error - train_error, 8)
        expected.update({"rejected": False, "train_error": train_error, "test_error": test_error,
                         "generalization_gap": gap, "overfitting_detected": gap >= float(fixture["gap_threshold"])})
    elif case_id == "MGL5-INF-0408":
        candidates = fixture["candidates"]
        if fixture.get("selection_source") != "validation" or not candidates:
            expected.update({"rejected": True, "reason": "test_set_used_for_selection" if fixture.get("selection_source") != "validation" else "regularization_candidates_missing"})
        else:
            selected = min(candidates, key=lambda item: (item["validation_loss"], item["lambda"]))
            best = min(item["validation_loss"] for item in candidates)
            expected.update({"rejected": False, "selected_lambda": selected["lambda"],
                             "selected_by": "validation", "test_set_touched_during_selection": False,
                             "selected_test_loss": selected["test_loss"],
                             "validation_tie_count": sum(item["validation_loss"] == best for item in candidates)})
    elif case_id == "MGL5-INF-0409":
        if fixture.get("input_kind") != "probabilities":
            expected.update({"rejected": True, "reason": "hard_labels_not_probabilities"})
        else:
            labels, probabilities = fixture["labels"], fixture["probabilities"]
            if not labels or len(labels) != len(probabilities) or any(not 0 <= p <= 1 for p in probabilities):
                expected.update({"rejected": True, "reason": "probability_fixture_invalid"})
            else:
                brier = sum((float(p) - int(y)) ** 2 for y, p in zip(labels, probabilities)) / len(labels)
                bins = []
                for low, high, inclusive in ((0.0, 0.5, False), (0.5, 1.0, True)):
                    group = [(int(y), float(p)) for y, p in zip(labels, probabilities)
                             if low <= p and (p <= high if inclusive else p < high)]
                    bins.append({"lower": low, "upper": high, "count": len(group),
                                 "mean_probability": sum(p for _, p in group) / len(group) if group else None,
                                 "observed_frequency": sum(y for y, _ in group) / len(group) if group else None})
                expected.update({"rejected": False, "brier_score": round(brier, 8),
                                 "reliability_bins": bins, "probability_count": len(probabilities)})
    elif case_id == "MGL5-INF-0410":
        thresholds = fixture["thresholds"]
        if not thresholds or any(not isinstance(t, (int, float)) or isinstance(t, bool) or not 0 <= t <= 1 for t in thresholds):
            expected.update({"rejected": True, "reason": "threshold_out_of_range"})
        else:
            labels, scores = fixture["labels"], fixture["scores"]
            metrics = []
            for threshold in thresholds:
                cm = _cm(labels, scores, threshold)
                precision = cm["tp"] / (cm["tp"] + cm["fp"]) if cm["tp"] + cm["fp"] else 0.0
                recall = cm["tp"] / (cm["tp"] + cm["fn"]) if cm["tp"] + cm["fn"] else 0.0
                metrics.append({"threshold": float(threshold), "confusion_matrix": cm,
                                "precision": precision, "recall": recall})
            expected.update({"rejected": False, "metrics_by_threshold": metrics})
    else:
        return {"ok": False, "result": "FAIL", "detail": {"unknown_case": case_id}}
    return {"ok": _matches(observed, expected), "result": "PASS" if _matches(observed, expected) else "FAIL",
            "method": "independent-d09-reference-recomputation", "expected": expected}


