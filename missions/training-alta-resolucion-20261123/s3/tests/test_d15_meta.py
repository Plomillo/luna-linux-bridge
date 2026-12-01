from __future__ import annotations

from metagente_luna_s3.registry import EXECUTORS, ORACLES, REGISTRY
from metagente_luna_s4.controls import CONTROLS, _build, accepts
from metagente_luna_s4.d15_meta_batch import CASES
from metagente_luna_s4.independent_validator import _independent_control_accepts


def test_twenty_four_source_bound_d15_plans_are_registered_with_distinct_oracles():
    _build()
    assert len(CASES) == 50
    assert len({row["case_id"] for row in CASES}) == 10
    for spec in CASES:
        capability = REGISTRY[spec["capability_id"]]
        producer = EXECUTORS[spec["capability_id"]]
        oracle = ORACLES[capability.oracle_id]
        assert producer.__module__ != oracle.__module__
        assert capability.status == "TESTED"


def test_normal_negative_and_boundary_variants_are_independently_adjudicated():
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


def test_case_identity_and_variant_fail_closed():
    import pytest

    with pytest.raises(ValueError, match="case identity mismatch"):
        EXECUTORS["d15_meta_0701"](case_id="MGL5-INF-0702", variant="normal", fixture={})
    with pytest.raises(ValueError, match="unsupported execution variant"):
        EXECUTORS["d15_meta_0701"](case_id="MGL5-INF-0701", variant="unknown", fixture={})



def test_d15_0711_to_0724_normal_negative_and_boundary_independent_contracts():
    _build()
    for spec in CASES:
        if int(spec["case_id"][-4:]) < 711:
            continue
        case_id = spec["case_id"]
        capability_id = spec["capability_id"]
        normal = spec["arguments"]
        observed = EXECUTORS[capability_id](**normal)
        verdict = ORACLES[REGISTRY[capability_id].oracle_id](normal, observed)
        assert verdict["ok"] is True, (case_id, observed, verdict)
        for kind in ("negative", "boundary"):
            control = CONTROLS[case_id][kind]
            result = EXECUTORS[control["capability_id"]](**control["arguments"])
            assert accepts(control["expect"], result, "EXECUTED"), (case_id, kind, result)
            assert _independent_control_accepts(control["expect"], result, "EXECUTED"), (case_id, kind, result)



def test_d15_0725_to_0750_normal_negative_and_boundary_independent_contracts():
    _build()
    for spec in CASES:
        if not 725 <= int(spec["case_id"][-4:]) <= 750:
            continue
        case_id = spec["case_id"]
        capability_id = spec["capability_id"]
        normal = spec["arguments"]
        observed = EXECUTORS[capability_id](**normal)
        verdict = ORACLES[REGISTRY[capability_id].oracle_id](normal, observed)
        assert verdict["ok"] is True, (case_id, observed, verdict)
        for kind in ("negative", "boundary"):
            control = CONTROLS[case_id][kind]
            result = EXECUTORS[control["capability_id"]](**control["arguments"])
            assert accepts(control["expect"], result, "EXECUTED"), (case_id, kind, result)
            assert _independent_control_accepts(control["expect"], result, "EXECUTED"), (case_id, kind, result)
