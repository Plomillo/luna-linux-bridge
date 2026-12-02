"""Source-bound normal fixtures for D14 cases INF-0651–0660."""
from __future__ import annotations

from metagente_luna_s4.d14_adaptive_batch2 import CASES2

_PAIRS = [{"size": n, "time": 100 - n, "target": 55} for n in range(1, 101)]
_TRAIN = _PAIRS[:80]
_TEST = _PAIRS[80:]

CASES = [
    {
        "case_id": "MGL5-INF-0651", "capability_id": "d14_0651",
        "arguments": {"case_id": "MGL5-INF-0651", "variant": "normal", "fixture": {"ordered": True, "values": [1, 3, 5, 7, 9], "target": 7}},
        "fixture_provenance": "SOURCE_DERIVED_TYPED_MINIMAL",
        "negative_fixture": {"case_id": "MGL5-INF-0651", "variant": "negative", "fixture": {"ordered": True, "values": [4, 1, 3], "target": 1}},
        "boundary_fixture": {"case_id": "MGL5-INF-0651", "variant": "boundary", "fixture": {"ordered": True, "values": [1], "target": 1}},
    },
    {
        "case_id": "MGL5-INF-0652", "capability_id": "d14_0652",
        "arguments": {"case_id": "MGL5-INF-0652", "variant": "normal", "fixture": {"calibrated": True, "measurements": [{"size": 10, "linear_cost": 10, "binary_cost": 4}, {"size": 10000, "linear_cost": 10000, "binary_cost": 14}, {"size": 10000000, "linear_cost": 10000000, "binary_cost": 24}]}},
        "fixture_provenance": "SOURCE_LITERAL: sizes 10,10000,10000000",
        "negative_fixture": {"case_id": "MGL5-INF-0652", "variant": "negative", "fixture": {"calibrated": False, "measurements": [{"size": 10, "linear_cost": 10, "binary_cost": 4}]}},
        "boundary_fixture": {"case_id": "MGL5-INF-0652", "variant": "boundary", "fixture": {"calibrated": True, "measurements": [{"size": 1, "linear_cost": 1, "binary_cost": 1}]}},
    },
    {
        "case_id": "MGL5-INF-0653", "capability_id": "d14_0653",
        "arguments": {"case_id": "MGL5-INF-0653", "variant": "normal", "fixture": {"memory_budget": 64, "strategies": [{"name": "fast", "memory": 96, "time": 1}, {"name": "balanced", "memory": 48, "time": 4}, {"name": "low-memory", "memory": 16, "time": 8}]}},
        "fixture_provenance": "SOURCE_DERIVED_TYPED_MINIMAL",
        "negative_fixture": {"case_id": "MGL5-INF-0653", "variant": "negative", "fixture": {"memory_budget": 8, "strategies": [{"name": "fast", "memory": 96, "time": 1}, {"name": "balanced", "memory": 48, "time": 4}]}},
        "boundary_fixture": {"case_id": "MGL5-INF-0653", "variant": "boundary", "fixture": {"memory_budget": 16, "strategies": [{"name": "minimum", "memory": 16, "time": 5}]}},
    },
    {
        "case_id": "MGL5-INF-0654", "capability_id": "d14_0654",
        "arguments": {"case_id": "MGL5-INF-0654", "variant": "normal", "fixture": {"max_error": 0.01, "exact": {"cost": 10}, "approximate": {"error": 0.005, "cost": 3}}},
        "fixture_provenance": "SOURCE_DERIVED_TYPED_MINIMAL",
        "negative_fixture": {"case_id": "MGL5-INF-0654", "variant": "negative", "fixture": {"max_error": 0.001, "exact": {"cost": 1}, "approximate": {"error": -0.02, "cost": 0.1}}},
        "boundary_fixture": {"case_id": "MGL5-INF-0654", "variant": "boundary", "fixture": {"max_error": 0.01, "exact": {"cost": 10}, "approximate": {"error": 0.01, "cost": 9}}},
    },
    {
        "case_id": "MGL5-INF-0655", "capability_id": "d14_0655",
        "arguments": {"case_id": "MGL5-INF-0655", "variant": "normal", "fixture": {"deadline_ms": 100, "methods": [{"name": "average-fast", "p95_ms": 5, "p99_ms": 150}, {"name": "tail-safe", "p95_ms": 20, "p99_ms": 90}]}},
        "fixture_provenance": "SOURCE_DERIVED_TYPED_MINIMAL",
        "negative_fixture": {"case_id": "MGL5-INF-0655", "variant": "negative", "fixture": {"deadline_ms": 10, "methods": [{"name": "over-tail", "p95_ms": 5, "p99_ms": 20}]}},
        "boundary_fixture": {"case_id": "MGL5-INF-0655", "variant": "boundary", "fixture": {"deadline_ms": 10, "methods": [{"name": "exact-tail", "p95_ms": 5, "p99_ms": 10}]}},
    },
    {
        "case_id": "MGL5-INF-0656", "capability_id": "d14_0656",
        "arguments": {"case_id": "MGL5-INF-0656", "variant": "normal", "fixture": {"energy_budget_mj": 0.5, "measurements": [{"name": "A", "energy_mj": 30, "operations": 100, "unit": "mJ", "uncertainty": 0.03}, {"name": "B", "energy_mj": 40, "operations": 100, "unit": "mJ", "uncertainty": 0.05}]}},
        "fixture_provenance": "SYNTHETIC_MEASUREMENTS_NOT_PLATFORM_ENERGY",
        "negative_fixture": {"case_id": "MGL5-INF-0656", "variant": "negative", "fixture": {"energy_budget_mj": 1, "measurements": [{"name": "A", "energy_mj": 3, "operations": 1, "unit": "J"}]}},
        "boundary_fixture": {"case_id": "MGL5-INF-0656", "variant": "boundary", "fixture": {"energy_budget_mj": 0.3, "measurements": [{"name": "A", "energy_mj": 3, "operations": 10, "unit": "mJ", "uncertainty": 0}]}},
    },
    {
        "case_id": "MGL5-INF-0657", "capability_id": "d14_0657",
        "arguments": {"case_id": "MGL5-INF-0657", "variant": "normal", "fixture": {"train": _TRAIN, "test": _TEST, "candidate_thresholds": [20, 40, 45, 60], "baseline_threshold": 1000, "split_id": "D14-0657-80-20-fixed-seed"}},
        "fixture_provenance": "SOURCE_LITERAL: 100 synthetic pairs, 80 train / 20 held-out",
        "negative_fixture": {"case_id": "MGL5-INF-0657", "variant": "negative", "fixture": {"train": _TRAIN, "test": _TEST, "candidate_thresholds": [20, 40], "baseline_threshold": 1000, "split_id": "test-leak", "test_seen_during_training": ["test-leak"]}},
        "boundary_fixture": {"case_id": "MGL5-INF-0657", "variant": "boundary", "fixture": {"train": _TRAIN, "test": [_TEST[0]], "candidate_thresholds": [81], "baseline_threshold": 81, "split_id": "D14-0657-boundary"}},
    },
    {
        "case_id": "MGL5-INF-0658", "capability_id": "d14_0658",
        "arguments": {"case_id": "MGL5-INF-0658", "variant": "normal", "fixture": {"failed_strategy": "binary-search", "condition": "unsorted-input", "counterexample": {"values": [3, 1, 2], "target": 1}, "repeat_condition": "unsorted-input"}},
        "fixture_provenance": "SOURCE_DERIVED_TYPED_MINIMAL",
        "negative_fixture": {"case_id": "MGL5-INF-0658", "variant": "negative", "fixture": {"failed_strategy": "binary-search", "condition": "unsorted-input", "counterexample": {}, "repeat_condition": "unsorted-input"}},
        "boundary_fixture": {"case_id": "MGL5-INF-0658", "variant": "boundary", "fixture": {"failed_strategy": "binary-search", "condition": "unsorted-input", "counterexample": {"values": [2, 1], "target": 2}, "repeat_condition": "unsorted-input"}},
    },
    {
        "case_id": "MGL5-INF-0659", "capability_id": "d14_0659",
        "arguments": {"case_id": "MGL5-INF-0659", "variant": "normal", "fixture": {"source_structure": "vector", "target_structure": "linked-list", "strategy": "binary-search", "preconditions": {"operation_preserved": False, "complexity_preserved": False, "representation_adapter": False}}},
        "fixture_provenance": "SOURCE_DERIVED_TYPED_MINIMAL",
        "negative_fixture": {"case_id": "MGL5-INF-0659", "variant": "negative", "fixture": {"source_structure": "vector", "target_structure": "linked-list", "strategy": "binary-search", "preconditions": "malformed"}},
        "boundary_fixture": {"case_id": "MGL5-INF-0659", "variant": "boundary", "fixture": {"source_structure": "vector", "target_structure": "linked-list", "strategy": "linear-search", "preconditions": {"operation_preserved": True, "complexity_preserved": True, "representation_adapter": True}}},
    },
    {
        "case_id": "MGL5-INF-0660", "capability_id": "d14_0660",
        "arguments": {"case_id": "MGL5-INF-0660", "variant": "normal", "fixture": {"strategies": [{"name": "A", "mean": 10, "interval": [8, 12]}, {"name": "B", "mean": 11, "interval": [9, 13]}]}},
        "fixture_provenance": "SOURCE_DERIVED_TYPED_MINIMAL",
        "negative_fixture": {"case_id": "MGL5-INF-0660", "variant": "negative", "fixture": {"strategies": [{"name": "A", "mean": 1, "interval": [2, 1]}, {"name": "B", "mean": 2, "interval": [1, 1]}]}},
        "boundary_fixture": {"case_id": "MGL5-INF-0660", "variant": "boundary", "fixture": {"strategies": [{"name": "A", "mean": 1, "interval": [0, 1]}, {"name": "B", "mean": 1, "interval": [1, 2]}]}},
    },
]

CASES_FIRST = CASES
CASES = CASES_FIRST + CASES2
