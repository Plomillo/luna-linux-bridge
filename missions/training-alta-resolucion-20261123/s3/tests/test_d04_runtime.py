from __future__ import annotations

from metagente_luna_s4.controls import CONTROLS, accepts
from metagente_luna_s4.d04_runtime_batch import CASES
from metagente_luna_s4.independent_validator import _independent_control_accepts
from metagente_luna_s4.runner import execute


def test_d04_runtime_cases_execute_and_preserve_deterministic_evidence():
    assert len(CASES) == 16
    for spec in CASES:
        runs = [execute(spec["capability_id"], spec["arguments"], spec["case_id"]) for _ in range(3)]
        assert all(row["execution_status"] == "EXECUTED" for row in runs), (
            spec["case_id"], [(row["execution_status"], row.get("stderr")) for row in runs]
        )
        assert runs[0]["observed"] == runs[1]["observed"] == runs[2]["observed"]
        assert all(row["oracle_result"]["ok"] is True for row in runs), (spec["case_id"], runs)


def test_d04_runtime_negative_and_boundary_controls_are_independently_adjudicated():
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
                    "definition": f"{kind} runtime control {item['expect']}",
                    "expected_behavior": f"runtime invariant {item['expect']}",
                    "source": f"d04_runtime_batch.py:{spec['case_id']}:{kind}",
                },
            )
            assert run["execution_status"] in {"EXECUTED", "FAIL"}, (
                spec["case_id"], kind, run.get("stderr")
            )
            assert accepts(item["expect"], run["observed"], run["lifecycle_status"]), (
                spec["case_id"], kind, run
            )
            assert _independent_control_accepts(
                item["expect"], run["observed"], run["lifecycle_status"]
            ), (spec["case_id"], kind, run)
