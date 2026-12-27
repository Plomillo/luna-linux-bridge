from __future__ import annotations

import pytest

from metagente_luna_s3.registry import EXECUTORS, ORACLES, REGISTRY
from metagente_luna_s4.controls import CONTROLS, _build, accepts
from metagente_luna_s4.d16_eval_batch import CASES
from metagente_luna_s4.independent_validator import _independent_control_accepts


def test_ten_source_bound_d16_plans_have_registered_independent_oracles():
    _build()
    assert len(CASES) == 10
    assert len({row["case_id"] for row in CASES}) == 10
    for spec in CASES:
        capability = REGISTRY[spec["capability_id"]]
        producer = EXECUTORS[spec["capability_id"]]
        oracle = ORACLES[capability.oracle_id]
        assert producer.__module__ != oracle.__module__
        assert capability.status == "TESTED"


def test_d16_normal_negative_and_boundary_cases_are_independently_adjudicated():
    _build()
    for spec in CASES:
        case_id = spec["case_id"]
        capability_id = spec["capability_id"]
        normal = spec["arguments"]
        observed = EXECUTORS[capability_id](**normal)
        verdict = ORACLES[REGISTRY[capability_id].oracle_id](normal, observed)
        assert verdict["ok"] is True, (case_id, observed, verdict)

        for kind in ("negative", "boundary"):
            control = CONTROLS[case_id][kind]
            control_observed = EXECUTORS[control["capability_id"]](**control["arguments"])
            assert accepts(control["expect"], control_observed, "EXECUTED"), (case_id, kind, control_observed)
            assert _independent_control_accepts(control["expect"], control_observed, "EXECUTED"), (case_id, kind, control_observed)


def test_d16_case_identity_and_variant_fail_closed():
    with pytest.raises(ValueError, match="case identity mismatch"):
        EXECUTORS["d16_eval_0751"](case_id="MGL5-INF-0752", variant="normal", fixture={})
    with pytest.raises(ValueError, match="unsupported execution variant"):
        EXECUTORS["d16_eval_0751"](case_id="MGL5-INF-0751", variant="arbitrary", fixture={})


def test_d16_0755_oracle_detects_two_normal_balance_violations():
    _build()
    spec = next(row for row in CASES if row["case_id"] == "MGL5-INF-0755")
    observed = EXECUTORS[spec["capability_id"]](**spec["arguments"])
    verdict = ORACLES[REGISTRY[spec["capability_id"]].oracle_id](spec["arguments"], observed)
    assert observed["violations"] == ["R07", "R17"]
    assert verdict["ok"] is True


def test_d16_0756_reproduces_divergence_over_one_thousand_inputs():
    _build()
    spec = next(row for row in CASES if row["case_id"] == "MGL5-INF-0756")
    observed = EXECUTORS[spec["capability_id"]](**spec["arguments"])
    assert observed["input_count"] == 1000
    assert observed["mismatch_indices"] == [641]
    assert ORACLES[REGISTRY[spec["capability_id"]].oracle_id](spec["arguments"], observed)["ok"] is True
