from __future__ import annotations

from metagente_luna_s3.d09_ml_exec import d09_ml_probe
from metagente_luna_s3.d09_ml_oracle import d09_ml_oracle
from metagente_luna_s4 import controls
from metagente_luna_s4.d09_ml_batch import CASES, FIXTURES
from metagente_luna_s4.independent_validator import _independent_control_accepts
from metagente_luna_s4.runner import execute


def test_d09_normal_cases_have_independent_recomputable_oracles():
    assert len(CASES) == 48
    assert len(FIXTURES) == 50
    assert len({spec["case_id"] for spec in CASES}) == 48
    for spec in CASES:
        arguments = spec["arguments"]
        first = d09_ml_probe(**arguments)
        second = d09_ml_probe(**arguments)
        assert first == second, spec["case_id"]
        assert d09_ml_oracle(arguments, first)["ok"] is True, spec["case_id"]


def test_d09_negative_and_boundary_controls_pass_both_adjudicators():
    controls._build()
    for spec in CASES:
        case_id = spec["case_id"]
        for kind in ("negative", "boundary"):
            item = controls.CONTROLS[case_id][kind]
            result = execute(
                item["capability_id"],
                item["arguments"],
                case_id,
                run_kind=kind.upper(),
                control_metadata={
                    "definition": f"D09 ML {kind} control",
                    "expected_behavior": item["expect"],
                    "source": f"d09_ml_batch.py:{case_id}:{kind}",
                },
            )
            assert d09_ml_oracle(item["arguments"], result["observed"])["ok"] is True, (case_id, kind, result)
            assert controls.accepts(
                item["expect"], result["observed"], result["lifecycle_status"]
            ), (case_id, kind, result)
            assert _independent_control_accepts(
                item["expect"], result["observed"], result["lifecycle_status"]
            ), (case_id, kind, result)


def test_d09_existing_normal_specs_0411_and_0435_are_not_duplicated():
    for case_id in ("MGL5-INF-0411", "MGL5-INF-0435"):
        arguments = {"case_id": case_id, "variant": "normal", "fixture": FIXTURES[case_id]["normal"]}
        observed = d09_ml_probe(**arguments)
        assert d09_ml_oracle(arguments, observed)["ok"] is True, case_id


def test_d09_controls_for_existing_normal_specs_0411_and_0435():
    controls._build()
    for case_id in ("MGL5-INF-0411", "MGL5-INF-0435"):
        for kind in ("negative", "boundary"):
            item = controls.CONTROLS[case_id][kind]
            result = execute(
                item["capability_id"], item["arguments"], case_id,
                run_kind=kind.upper(),
                control_metadata={
                    "definition": f"D09 existing-plan {kind} control",
                    "expected_behavior": item["expect"],
                    "source": f"d09_ml_batch.py:{case_id}:{kind}",
                },
            )
            assert controls.accepts(item["expect"], result["observed"], result["lifecycle_status"]), (case_id, kind, result)
            assert _independent_control_accepts(item["expect"], result["observed"], result["lifecycle_status"]), (case_id, kind, result)
