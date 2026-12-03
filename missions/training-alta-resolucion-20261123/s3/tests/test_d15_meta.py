from __future__ import annotations

from metagente_luna_s3.registry import EXECUTORS, ORACLES, REGISTRY
from metagente_luna_s4.controls import CONTROLS, _build, accepts
from metagente_luna_s4.d15_meta_batch import CASES
from metagente_luna_s4.independent_validator import _independent_control_accepts


def test_fifty_source_bound_d15_plans_are_registered_with_distinct_oracles():
    _build()
    assert len(CASES) == 50
    assert len({row["case_id"] for row in CASES}) == 50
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


def test_control_adjudicators_return_strict_booleans_for_truthy_evidence():
    from metagente_luna_s4.controls import accepts
    from metagente_luna_s4.independent_validator import _independent_control_accepts

    sat_arguments = {
        "case_id": "MGL5-INF-0720", "variant": "boundary",
        "fixture": {"clauses": [[{"var": "x", "positive": True}], [{"var": "x", "positive": False}]]},
    }
    sat_observed = EXECUTORS["d15_meta_0720"](**sat_arguments)
    digest_arguments = {
        "case_id": "MGL5-INF-0732", "variant": "boundary",
        "fixture": {"constraints": [{"field": "age", "op": "min", "value": 18}]},
    }
    digest_observed = EXECUTORS["d15_meta_0732"](**digest_arguments)
    for expect, observed in (
        ("d15-0720-minimal-contradiction-unsat", sat_observed),
        ("d15-0732-order-permutation-equivalent", digest_observed),
    ):
        assert type(accepts(expect, observed, "EXECUTED")) is bool
        assert accepts(expect, observed, "EXECUTED") is True
        assert type(_independent_control_accepts(expect, observed, "EXECUTED")) is bool
        assert _independent_control_accepts(expect, observed, "EXECUTED") is True


def test_d15_0720_boundary_is_distinct_from_normal_and_remains_minimally_unsat():
    import json

    _build()
    spec = next(row for row in CASES if row["case_id"] == "MGL5-INF-0720")
    control = CONTROLS["MGL5-INF-0720"]["boundary"]
    normal_fixture = spec["arguments"]["fixture"]
    boundary_arguments = control["arguments"]
    boundary_fixture = boundary_arguments["fixture"]

    assert json.dumps(boundary_fixture, sort_keys=True) != json.dumps(normal_fixture, sort_keys=True)
    observed = EXECUTORS[control["capability_id"]](**boundary_arguments)
    oracle = ORACLES[REGISTRY[control["capability_id"]].oracle_id](boundary_arguments, observed)
    assert observed["status"] == "UNSAT"
    assert observed["assignment"] is None
    assert oracle["ok"] is True
    assert accepts(control["expect"], observed, "EXECUTED") is True
    assert _independent_control_accepts(control["expect"], observed, "EXECUTED") is True


def test_d15_0732_boundary_is_exact_permutation_of_normal_constraints():
    _build()
    spec = next(row for row in CASES if row["case_id"] == "MGL5-INF-0732")
    control = CONTROLS["MGL5-INF-0732"]["boundary"]
    normal_arguments = spec["arguments"]
    boundary_arguments = control["arguments"]
    normal_constraints = normal_arguments["fixture"]["constraints"]
    boundary_constraints = boundary_arguments["fixture"]["constraints"]

    assert boundary_constraints == list(reversed(normal_constraints))
    normal_observed = EXECUTORS[spec["capability_id"]](**normal_arguments)
    boundary_observed = EXECUTORS[control["capability_id"]](**boundary_arguments)
    normal_oracle = ORACLES[REGISTRY[spec["capability_id"]].oracle_id](normal_arguments, normal_observed)
    boundary_oracle = ORACLES[REGISTRY[control["capability_id"]].oracle_id](boundary_arguments, boundary_observed)

    assert normal_oracle["ok"] is True
    assert boundary_oracle["ok"] is True
    assert boundary_observed["semantic_digest"] == normal_observed["semantic_digest"]
    assert boundary_observed["canonical_constraints"] == normal_observed["canonical_constraints"]
    assert accepts(control["expect"], boundary_observed, "EXECUTED") is True
    assert _independent_control_accepts(control["expect"], boundary_observed, "EXECUTED") is True
