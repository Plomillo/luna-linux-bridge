from __future__ import annotations

from metagente_luna_s4.controls import CONTROLS, accepts
from metagente_luna_s4.d04_backend_batch import CASES
from metagente_luna_s4.independent_validator import _independent_control_accepts
from metagente_luna_s4.runner import execute


def test_d04_backend_cases_execute_real_linker_and_runtime_fixtures():
    assert len(CASES) == 9
    for spec in CASES:
        runs = [execute(spec["capability_id"], spec["arguments"], spec["case_id"]) for _ in range(3)]
        assert all(row["execution_status"] == "EXECUTED" for row in runs), (spec["case_id"], [(row["execution_status"], row.get("stderr")) for row in runs])
        assert runs[0]["observed"] == runs[1]["observed"] == runs[2]["observed"]
        assert all(row["oracle_result"]["ok"] is True for row in runs), (spec["case_id"], runs)


def test_d04_backend_negative_and_boundary_controls_are_independently_adjudicated():
    for spec in CASES:
        controls = CONTROLS[spec["case_id"]]
        assert set(controls) == {"negative", "boundary"}
        for kind, item in controls.items():
            run = execute(
                item["capability_id"],
                item["arguments"],
                spec["case_id"],
                run_kind=kind.upper(),
                control_metadata={
                    "definition": f"{kind} backend control {item['expect']}",
                    "expected_behavior": f"backend contract {item['expect']}",
                    "source": f"d04_backend_batch.py:{spec['case_id']}:{kind}",
                },
            )
            assert run["execution_status"] in {"EXECUTED", "FAIL"}, (spec["case_id"], kind, run.get("stderr"))
            assert accepts(item["expect"], run["observed"], run["lifecycle_status"]), (
                spec["case_id"], kind, run
            )
            assert _independent_control_accepts(
                item["expect"], run["observed"], run["lifecycle_status"]
            ), (spec["case_id"], kind, run)


def test_d04_backend_linker_artifacts_are_not_simulated():
    from metagente_luna_s3.d04_backend_exec import _require_x86_64

    assert _require_x86_64() is None
