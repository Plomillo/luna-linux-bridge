"""D14 adaptive meta-dataset and objective-switch cases INF-0661–0670."""
from __future__ import annotations

import math


def run(case_id: str, variant: str, fixture: dict) -> dict:
    try:
        if case_id == "MGL5-INF-0661":
            records = fixture.get("records")
            if not isinstance(records, list) or not records:
                return {"case_id": case_id, "variant": variant, "rejected": True, "reason": "empty-or-invalid-meta-dataset"}
            seen, split_ids = set(), {"train": set(), "test": set()}
            for row in records:
                if not isinstance(row, dict) or not all(isinstance(row.get(k), str) and row[k] for k in ("task_id", "family", "source", "split")) or row.get("split") not in split_ids or "target" not in row or "features" not in row:
                    return {"case_id": case_id, "variant": variant, "rejected": True, "reason": "record-fields-invalid"}
                if row["task_id"] in seen:
                    return {"case_id": case_id, "variant": variant, "rejected": True, "reason": "duplicate-task-id"}
                seen.add(row["task_id"]); split_ids[row["split"]].add(row["task_id"])
            return {"case_id": case_id, "variant": variant, "rejected": False, "count": len(records), "task_ids": sorted(seen), "train_ids": sorted(split_ids["train"]), "test_ids": sorted(split_ids["test"]), "provenance_complete": all(bool(row["source"]) for row in records), "split_disjoint": not (split_ids["train"] & split_ids["test"])}
        if case_id == "MGL5-INF-0662":
            vectors = fixture.get("vectors")
            if not isinstance(vectors, list) or not vectors or any(not isinstance(v, list) or not v for v in vectors):
                return {"case_id": case_id, "variant": variant, "rejected": True, "reason": "invalid-vector-dataset"}
            dimensions = {len(v) for v in vectors}
            if len(dimensions) != 1 or any(not isinstance(x, (int, float)) or not math.isfinite(x) for v in vectors for x in v):
                return {"case_id": case_id, "variant": variant, "rejected": True, "reason": "dimension-or-value-invalid"}
            n, d = len(vectors), len(vectors[0])
            flat = [x for v in vectors for x in v]
            sparse = sum(x == 0 for x in flat) / len(flat)
            means = [sum(v[j] for v in vectors) / n for j in range(d)]
            variances = [sum((v[j] - means[j]) ** 2 for v in vectors) / n for j in range(d)]
            return {"case_id": case_id, "variant": variant, "rejected": False, "n": n, "d": d, "sparsity": sparse, "means": means, "variances": variances}
        if case_id == "MGL5-INF-0663":
            tasks = fixture.get("tasks")
            required = fixture.get("difficulty_levels")
            if not isinstance(tasks, list) or not tasks or not isinstance(required, list) or not required:
                return {"case_id": case_id, "variant": variant, "rejected": True, "reason": "invalid-bias-audit-fixture"}
            if any(not isinstance(t, dict) or t.get("difficulty") not in {"easy", "medium", "hard"} for t in tasks):
                return {"case_id": case_id, "variant": variant, "rejected": True, "reason": "difficulty-label-invalid"}
            counts = {level: sum(t["difficulty"] == level for t in tasks) for level in ("easy", "medium", "hard")}
            missing = [level for level in required if counts.get(level, 0) == 0]
            return {"case_id": case_id, "variant": variant, "rejected": False, "counts": counts, "coverage": {k: counts[k] / len(tasks) for k in counts}, "generalization": "LIMITED" if missing else "COVERED", "missing_levels": missing, "bias_detected": bool(missing)}
        if case_id == "MGL5-INF-0664":
            train, test = fixture.get("train"), fixture.get("test")
            if not isinstance(train, list) or not train or not isinstance(test, list) or not test or any(not isinstance(r, dict) or not isinstance(r.get("family"), str) or not isinstance(r.get("accuracy"), (int, float)) for r in train + test):
                return {"case_id": case_id, "variant": variant, "rejected": True, "reason": "invalid-family-split"}
            train_families, test_families = {r["family"] for r in train}, {r["family"] for r in test}
            if train_families & test_families:
                return {"case_id": case_id, "variant": variant, "rejected": True, "reason": "family-leakage"}
            train_mean = sum(r["accuracy"] for r in train) / len(train)
            test_mean = sum(r["accuracy"] for r in test) / len(test)
            gap = train_mean - test_mean
            return {"case_id": case_id, "variant": variant, "rejected": False, "train_accuracy": train_mean, "test_accuracy": test_mean, "generalization_gap": gap, "overfit_flag": gap > fixture.get("max_gap", 0.1), "family_disjoint": True}
        if case_id == "MGL5-INF-0665":
            examples, test = fixture.get("few_shot_examples"), fixture.get("test")
            baseline, adapted = fixture.get("baseline_accuracy"), fixture.get("adapted_accuracy")
            if not isinstance(examples, list) or len(examples) != 5 or not isinstance(test, list) or not test or not isinstance(baseline, (int, float)) or not isinstance(adapted, (int, float)):
                return {"case_id": case_id, "variant": variant, "rejected": True, "reason": "few-shot-fixture-invalid"}
            if {x.get("id") for x in examples if isinstance(x, dict)} & {x.get("id") for x in test if isinstance(x, dict)}:
                return {"case_id": case_id, "variant": variant, "rejected": True, "reason": "few-shot-test-leakage"}
            return {"case_id": case_id, "variant": variant, "rejected": False, "example_count": 5, "baseline_accuracy": baseline, "adapted_accuracy": adapted, "improvement": adapted - baseline, "improved": adapted > baseline, "test_disjoint": True}
        if case_id == "MGL5-INF-0666":
            samples = fixture.get("unlabeled_samples")
            assumptions = fixture.get("assumptions")
            if not isinstance(samples, list) or not samples or not isinstance(assumptions, list) or not assumptions or any(not isinstance(s, dict) or "label" in s for s in samples):
                return {"case_id": case_id, "variant": variant, "rejected": True, "reason": "labels-used-or-assumptions-missing"}
            feature_names = sorted(set().union(*(s.keys() for s in samples)))
            if any(not isinstance(s.get(k), (int, float)) or not math.isfinite(s[k]) for s in samples for k in feature_names):
                return {"case_id": case_id, "variant": variant, "rejected": True, "reason": "unlabeled-feature-invalid"}
            means = {k: sum(s[k] for s in samples) / len(samples) for k in feature_names}
            return {"case_id": case_id, "variant": variant, "rejected": False, "sample_count": len(samples), "means": means, "labels_used": False, "assumptions": assumptions}
        if case_id == "MGL5-INF-0667":
            train, sample, threshold = fixture.get("train_vectors"), fixture.get("sample"), fixture.get("threshold")
            if not isinstance(train, list) or not train or not isinstance(sample, list) or not isinstance(threshold, (int, float)) or not train or any(len(v) != len(sample) for v in train) or not sample:
                return {"case_id": case_id, "variant": variant, "rejected": True, "reason": "ood-fixture-invalid"}
            if any(not isinstance(x, (int, float)) or not math.isfinite(x) for v in train + [sample] for x in v):
                return {"case_id": case_id, "variant": variant, "rejected": True, "reason": "ood-nonfinite"}
            center = [sum(v[i] for v in train) / len(train) for i in range(len(sample))]
            distance = math.sqrt(sum((sample[i] - center[i]) ** 2 for i in range(len(sample))))
            return {"case_id": case_id, "variant": variant, "rejected": False, "distance": distance, "threshold": threshold, "ood": distance > threshold, "confidence": "REDUCED" if distance > threshold else "IN_DISTRIBUTION"}
        if case_id == "MGL5-INF-0668":
            methods, objective = fixture.get("methods"), fixture.get("objective")
            if not isinstance(methods, list) or not methods or objective not in {"speed", "memory"} or any(not isinstance(m, dict) or not isinstance(m.get("name"), str) or not isinstance(m.get("latency"), (int, float)) or not isinstance(m.get("memory_mb"), (int, float)) for m in methods):
                return {"case_id": case_id, "variant": variant, "rejected": True, "reason": "objective-fixture-invalid"}
            selected = min(methods, key=lambda m: (m["latency"] if objective == "speed" else m["memory_mb"], m["name"]))
            return {"case_id": case_id, "variant": variant, "rejected": False, "objective": objective, "selected": selected["name"], "ranking": [m["name"] for m in sorted(methods, key=lambda m: (m["latency"] if objective == "speed" else m["memory_mb"], m["name"]))]}
        if case_id == "MGL5-INF-0669":
            methods = fixture.get("methods")
            if not isinstance(methods, list) or not methods or any(not isinstance(m, dict) or not all(isinstance(m.get(k), (int, float)) and math.isfinite(m[k]) for k in ("latency", "memory_mb", "accuracy")) or m["latency"] < 0 or m["memory_mb"] < 0 or not 0 <= m["accuracy"] <= 1 for m in methods):
                return {"case_id": case_id, "variant": variant, "rejected": True, "reason": "pareto-fixture-invalid"}
            frontier = []
            for candidate in methods:
                dominated = any(other is not candidate and other["latency"] <= candidate["latency"] and other["memory_mb"] <= candidate["memory_mb"] and other["accuracy"] >= candidate["accuracy"] and (other["latency"] < candidate["latency"] or other["memory_mb"] < candidate["memory_mb"] or other["accuracy"] > candidate["accuracy"]) for other in methods)
                if not dominated:
                    frontier.append(candidate["name"])
            return {"case_id": case_id, "variant": variant, "rejected": False, "frontier": sorted(frontier), "candidate_count": len(methods)}
        if case_id == "MGL5-INF-0670":
            candidates, limit = fixture.get("candidates"), fixture.get("memory_limit_mb")
            if not isinstance(candidates, list) or not candidates or not isinstance(limit, (int, float)) or limit <= 0 or any(not isinstance(c, dict) or not isinstance(c.get("name"), str) or not isinstance(c.get("memory_mb"), (int, float)) or not isinstance(c.get("score"), (int, float)) for c in candidates):
                return {"case_id": case_id, "variant": variant, "rejected": True, "reason": "hard-constraint-fixture-invalid"}
            feasible = [c for c in candidates if c["memory_mb"] <= limit]
            if not feasible:
                return {"case_id": case_id, "variant": variant, "rejected": True, "reason": "no-hard-constraint-feasible-candidate"}
            selected = max(feasible, key=lambda c: (c["score"], -c["memory_mb"], c["name"]))
            return {"case_id": case_id, "variant": variant, "rejected": False, "selected": selected["name"], "feasible": sorted(c["name"] for c in feasible), "limit_mb": limit, "memory_mb": selected["memory_mb"]}
    except (TypeError, ValueError, KeyError, OverflowError):
        return {"case_id": case_id, "variant": variant, "rejected": True, "reason": "fixture-type-or-value-error"}
    return {"case_id": case_id, "variant": variant, "rejected": True, "reason": "unsupported-case"}


def _wrap(expected_case_id: str):
    def executor(case_id: str, variant: str, fixture: dict) -> dict:
        if case_id != expected_case_id:
            raise ValueError(f"case identity mismatch: expected {expected_case_id}")
        return run(expected_case_id, variant, fixture)
    executor.__name__ = f"d14_{expected_case_id[-4:]}"
    return executor

EXECUTORS = {f"d14_{n:04d}": _wrap(f"MGL5-INF-{n:04d}") for n in range(661, 671)}
