from __future__ import annotations

from metagente_luna_s3.d14_adaptive_exec import EXECUTORS
from metagente_luna_s3.d14_adaptive_oracle import ORACLES
from metagente_luna_s3.registry import REGISTRY
from metagente_luna_s4.controls import CONTROLS, _build, accepts
from metagente_luna_s4.d14_adaptive_batch import CASES, CASES_FIRST
from metagente_luna_s4.independent_validator import _independent_control_accepts


def test_d14_first_ten_plans_have_distinct_registered_independent_pairs():
    _build()
    assert len(CASES_FIRST) == 10 and len({c["case_id"] for c in CASES_FIRST}) == 10
    assert len(CASES) == 30 and len({c["case_id"] for c in CASES}) == 30
    for spec in CASES_FIRST:
        capability = REGISTRY[spec["capability_id"]]
        assert capability.status == "TESTED"
        oracle_id = capability.oracle_id
        assert EXECUTORS[spec["capability_id"]].__module__ != ORACLES[oracle_id].__module__


def test_d14_normal_fixtures_pass_independent_oracles():
    for spec in CASES_FIRST:
        result = EXECUTORS[spec["capability_id"]](**spec["arguments"])
        verdict = ORACLES[REGISTRY[spec["capability_id"]].oracle_id](spec["arguments"], result)
        assert verdict["ok"], (spec["case_id"], result, verdict)


def test_d14_negative_and_boundary_controls_are_independently_adjudicated():
    _build()
    for spec in CASES_FIRST:
        controls = CONTROLS[spec["case_id"]]
        for kind in ("negative", "boundary"):
            item = controls[kind]
            result = EXECUTORS[item["capability_id"]](**item["arguments"])
            status = "EXECUTED" if not result.get("rejected") else "FAIL"
            assert accepts(item["expect"], result, status), (spec["case_id"], kind, result)
            assert _independent_control_accepts(item["expect"], result, status), (spec["case_id"], kind, result)


def test_d14_controls_do_not_short_circuit_the_full_control_builder():
    _build()
    assert "MGL5-INF-0001" in CONTROLS
    assert set(CONTROLS["MGL5-INF-0001"]) == {"negative", "boundary"}
    for spec in CASES:
        assert set(CONTROLS[spec["case_id"]]) == {"negative", "boundary"}
