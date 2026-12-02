from __future__ import annotations

import pytest

from metagente_luna_s3.registry import EXECUTORS, ORACLES, REGISTRY
from metagente_luna_s4.controls import CONTROLS, _build, accepts
from metagente_luna_s4.d16_eval_batch import CASES
from metagente_luna_s4.d16_eval_continuation_batch import CASES as V4_PENDING_CASES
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


def test_exact_v4_pending_d16_continuation_has_ten_registered_independent_plans():
    _build()
    expected = {
        "MGL5-INF-0761", "MGL5-INF-0762",
        *{f"MGL5-INF-{number:04d}" for number in range(766, 801)},
    }
    assert {row["case_id"] for row in V4_PENDING_CASES} == expected
    assert len(V4_PENDING_CASES) == 37
    assert not ({"MGL5-INF-0763", "MGL5-INF-0764", "MGL5-INF-0765"} & expected)
    for spec in V4_PENDING_CASES:
        capability = REGISTRY[spec["capability_id"]]
        assert capability.status == "TESTED"
        assert EXECUTORS[spec["capability_id"]].__module__ != ORACLES[capability.oracle_id].__module__


def test_exact_v4_pending_d16_normal_negative_boundary_and_independent_oracles():
    _build()
    for spec in V4_PENDING_CASES:
        case_id = spec["case_id"]
        capability_id = spec["capability_id"]
        arguments = spec["arguments"]
        observed = EXECUTORS[capability_id](**arguments)
        verdict = ORACLES[REGISTRY[capability_id].oracle_id](arguments, observed)
        assert verdict["ok"] is True, (case_id, observed, verdict)
        assert set(CONTROLS[case_id]) == {"negative", "boundary"}
        for kind in ("negative", "boundary"):
            control = CONTROLS[case_id][kind]
            result = EXECUTORS[control["capability_id"]](**control["arguments"])
            assert accepts(control["expect"], result, "EXECUTED"), (case_id, kind, result)
            assert _independent_control_accepts(control["expect"], result, "EXECUTED"), (case_id, kind, result)


def test_d16_0766_macro_micro_metrics_are_distinct_for_imbalanced_classes():
    _build()
    spec = next(row for row in V4_PENDING_CASES if row["case_id"] == "MGL5-INF-0766")
    observed = EXECUTORS[spec["capability_id"]](**spec["arguments"])
    assert observed["macro"]["precision"] != observed["micro"]["precision"]
    assert observed["macro"]["recall"] != observed["micro"]["recall"]
    assert ORACLES[REGISTRY[spec["capability_id"]].oracle_id](spec["arguments"], observed)["ok"] is True


def test_d16_0773_reserved_test_labels_are_denied_and_audited_during_selection():
    _build()
    spec = next(row for row in V4_PENDING_CASES if row["case_id"] == "MGL5-INF-0773")
    observed = EXECUTORS[spec["capability_id"]](**spec["arguments"])
    assert observed["access_denied"] is True
    assert observed["audit_detected"] is True
    assert observed["selection_integrity_preserved"] is True
    assert ORACLES[REGISTRY[spec["capability_id"]].oracle_id](spec["arguments"], observed)["ok"] is True


def test_d16_0774_to_0800_all_normals_negative_boundary_and_independent_oracles():
    _build()
    expected_ids = {f"MGL5-INF-{number:04d}" for number in range(774, 801)}
    specs = [row for row in V4_PENDING_CASES if row["case_id"] in expected_ids]
    assert {row["case_id"] for row in specs} == expected_ids
    assert len(specs) == 27
    for spec in specs:
        case_id = spec["case_id"]
        capability_id = spec["capability_id"]
        normal = spec["arguments"]
        capability = REGISTRY[capability_id]
        observed = EXECUTORS[capability_id](**normal)
        verdict = ORACLES[capability.oracle_id](normal, observed)
        assert observed.get("rejected") is False, (case_id, observed)
        assert verdict["ok"] is True, (case_id, observed, verdict)
        assert EXECUTORS[capability_id].__module__ != ORACLES[capability.oracle_id].__module__
        assert set(CONTROLS[case_id]) == {"negative", "boundary"}
        for kind in ("negative", "boundary"):
            control = CONTROLS[case_id][kind]
            observed_control = EXECUTORS[control["capability_id"]](**control["arguments"])
            assert accepts(control["expect"], observed_control, "EXECUTED"), (case_id, kind, observed_control)
            assert _independent_control_accepts(control["expect"], observed_control, "EXECUTED"), (case_id, kind, observed_control)


def test_d16_0784_timeout_is_unknown_not_pass():
    _build()
    spec = next(row for row in V4_PENDING_CASES if row["case_id"] == "MGL5-INF-0784")
    observed = EXECUTORS[spec["capability_id"]](**spec["arguments"])
    assert observed["status"] == "UNKNOWN"
    assert observed["termination"] == "TIMEOUT"
    assert observed["property_passed"] is False
    assert ORACLES[REGISTRY[spec["capability_id"]].oracle_id](spec["arguments"], observed)["ok"] is True


def test_d16_0793_missing_logs_and_artifacts_never_count_as_success():
    _build()
    spec = next(row for row in V4_PENDING_CASES if row["case_id"] == "MGL5-INF-0793")
    observed = EXECUTORS[spec["capability_id"]](**spec["arguments"])
    assert observed["evidence_sufficient"] is False
    assert observed["count_as_success"] is False
    assert ORACLES[REGISTRY[spec["capability_id"]].oracle_id](spec["arguments"], observed)["ok"] is True


def test_d16_0800_requires_all_chain_gates_and_independent_review():
    _build()
    spec = next(row for row in V4_PENDING_CASES if row["case_id"] == "MGL5-INF-0800")
    observed = EXECUTORS[spec["capability_id"]](**spec["arguments"])
    assert observed["chain_certifiable"] is True
    assert ORACLES[REGISTRY[spec["capability_id"]].oracle_id](spec["arguments"], observed)["ok"] is True


def test_d16_0781_boundary_reports_undefined_kappa_for_single_category_marginals():
    _build()
    control = CONTROLS["MGL5-INF-0781"]["boundary"]
    arguments = control["arguments"]
    assert arguments["fixture"]["contingency"] == {"A": {"A": 5}}

    observed = EXECUTORS[control["capability_id"]](**arguments)
    oracle = ORACLES[REGISTRY[control["capability_id"]].oracle_id](arguments, observed)

    assert observed["rejected"] is False
    assert observed["sample_count"] == 5
    assert observed["observed_agreement"] == 1.0
    assert observed["expected_agreement"] == 1.0
    assert observed["kappa"] is None
    assert oracle["ok"] is True
    assert accepts(control["expect"], observed, "EXECUTED") is True
    assert _independent_control_accepts(control["expect"], observed, "EXECUTED") is True
