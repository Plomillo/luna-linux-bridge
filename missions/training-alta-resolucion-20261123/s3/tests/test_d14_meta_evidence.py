from __future__ import annotations

from metagente_luna_s3.registry import EXECUTORS, ORACLES, REGISTRY
from metagente_luna_s4.runner import execute
from metagente_luna_s4.controls import CONTROLS, _build, accepts
from metagente_luna_s4.d14_meta_evidence_batch import CASES
from metagente_luna_s4.independent_validator import _independent_control_accepts


def test_d14_meta_evidence_normal_plans_are_registered_and_independently_oracled():
    _build()
    assert len(CASES) == 10
    assert {spec["case_id"] for spec in CASES} == {
        f"MGL5-INF-{number:04d}" for number in range(681, 691)
    }

    for spec in CASES:
        capability_id = spec["capability_id"]
        capability = REGISTRY[capability_id]
        assert capability.status == "TESTED"
        executor = EXECUTORS[capability_id]
        oracle = ORACLES[capability.oracle_id]
        assert executor.__module__ != oracle.__module__

        observed = executor(**spec["arguments"])
        verdict = oracle(spec["arguments"], observed)
        assert observed.get("rejected") is False, (spec["case_id"], observed)
        assert verdict["ok"] is True, (spec["case_id"], observed, verdict)


def test_d14_meta_evidence_negative_and_boundary_controls_are_independently_adjudicated():
    _build()
    for spec in CASES:
        case_id = spec["case_id"]
        capability_id = spec["capability_id"]
        oracle = ORACLES[REGISTRY[capability_id].oracle_id]
        controls = CONTROLS[case_id]
        assert set(controls) == {"negative", "boundary"}

        for kind in ("negative", "boundary"):
            control = controls[kind]
            control_result = execute(
                control["capability_id"],
                control["arguments"],
                case_id,
                run_kind=kind.upper(),
                control_metadata={
                    "definition": f"{kind} D14 evidence control",
                    "expected_behavior": control["expect"],
                    "source": f"test_d14_meta_evidence:{case_id}:{kind}",
                },
            )
            observed = control_result["observed"]
            status = control_result["lifecycle_status"]
            assert status in {"EXECUTED", "FAIL"}, (
                case_id, kind, control_result
            )

            assert accepts(control["expect"], observed, status), (
                case_id, kind, observed, control["expect"]
            )
            assert _independent_control_accepts(
                control["expect"], observed, status
            ), (case_id, kind, observed, control["expect"])

            if kind == "boundary":
                assert control_result["oracle_result"]["ok"] is True, (
                    case_id, kind, observed, control_result["oracle_result"]
                )


def test_d14_meta_evidence_controls_do_not_short_circuit_existing_control_families():
    _build()
    assert set(CONTROLS["MGL5-INF-0001"]) == {"negative", "boundary"}
    assert set(CONTROLS["MGL5-INF-0651"]) == {"negative", "boundary"}
    for number in range(681, 691):
        case_id = f"MGL5-INF-{number:04d}"
        assert set(CONTROLS[case_id]) == {"negative", "boundary"}
