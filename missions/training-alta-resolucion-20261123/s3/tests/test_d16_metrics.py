from __future__ import annotations

import pytest

from metagente_luna_s3.registry import EXECUTORS, ORACLES, REGISTRY
from metagente_luna_s4.controls import CONTROLS, _build, accepts
from metagente_luna_s4.d16_metrics_batch import CASES
from metagente_luna_s4.independent_validator import _independent_control_accepts


def test_seven_source_bound_d16_metric_plans_have_independent_oracles():
    _build()
    assert len(CASES) == 7
    assert len({row["case_id"] for row in CASES}) == 7
    for spec in CASES:
        capability = REGISTRY[spec["capability_id"]]
        producer = EXECUTORS[spec["capability_id"]]
        oracle = ORACLES[capability.oracle_id]
        assert producer.__module__ != oracle.__module__
        assert capability.status == "TESTED"


def test_d16_metric_normal_negative_and_boundary_variants_are_adjudicated():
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


def test_d16_metric_case_identity_and_variant_fail_closed():
    with pytest.raises(ValueError, match="case identity mismatch"):
        EXECUTORS["d16_metrics_0761"](case_id="MGL5-INF-0762", variant="normal", fixture={})
    with pytest.raises(ValueError, match="unsupported execution variant"):
        EXECUTORS["d16_metrics_0761"](case_id="MGL5-INF-0761", variant="unexpected", fixture={})


def test_d16_0761_exposes_single_repetition_drift():
    spec = next(row for row in CASES if row["case_id"] == "MGL5-INF-0761")
    arguments = dict(spec["arguments"])
    fixture = dict(arguments["fixture"], fault_at=37, delta=0.01)
    arguments["fixture"] = fixture
    observed = EXECUTORS[spec["capability_id"]](**arguments)
    assert observed["stable"] is False
    assert observed["divergent_run_indexes"] == [38]
    assert ORACLES[REGISTRY[spec["capability_id"]].oracle_id](arguments, observed)["ok"] is True


def test_d16_0770_reports_coverage_and_width_separately():
    spec = next(row for row in CASES if row["case_id"] == "MGL5-INF-0770")
    observed = EXECUTORS[spec["capability_id"]](**spec["arguments"])
    assert observed["empirical_coverage"] == 0.9
    assert observed["mean_interval_width"] == 2
