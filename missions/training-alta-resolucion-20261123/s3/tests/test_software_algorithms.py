from __future__ import annotations

from metagente_luna_s4 import controls
from metagente_luna_s4.batch3 import CASES
from metagente_luna_s4.independent_validator import _independent_control_accepts
from metagente_luna_s4.runner import execute


def test_d03_software_algorithm_normal_cases_have_independent_oracles():
    selected = {"MGL5-INF-0121", "MGL5-INF-0122", "MGL5-INF-0123"}
    for spec in CASES:
        if spec["case_id"] not in selected:
            continue
        result = execute(spec["capability_id"], spec["arguments"], spec["case_id"])
        assert result["lifecycle_status"] == "EXECUTED", result
        assert result["oracle_result"]["ok"] is True, result


def test_d03_software_algorithm_negative_and_boundary_controls():
    controls._build()
    selected = {"MGL5-INF-0121", "MGL5-INF-0122", "MGL5-INF-0123"}
    for case_id in selected:
        for kind in ("negative", "boundary"):
            item = controls.CONTROLS[case_id][kind]
            result = execute(
                item["capability_id"], item["arguments"], case_id,
                run_kind=kind.upper(),
                control_metadata={
                    "definition": f"D03 {kind} control",
                    "expected_behavior": item["expect"],
                    "source": f"controls.py:{case_id}:{kind}",
                },
            )
            assert controls.accepts(item["expect"], result["observed"], result["lifecycle_status"]), result
            assert _independent_control_accepts(
                item["expect"], result["observed"], result["lifecycle_status"],
            ), result


def test_recursion_depth_rejects_non_integer_limit_type():
    import pytest
    from metagente_luna_s3.software_exec import recursion_depth_probe

    with pytest.raises(TypeError):
        recursion_depth_probe("MGL5-INF-0121", "negative", 3, "128")


def test_knapsack_rejects_mismatched_weight_value_vectors():
    from metagente_luna_s3.software_exec import knapsack_01

    result = knapsack_01(
        "MGL5-INF-0123", "negative", [2, 3], [5], 4,
    )
    assert result["rejected"] is True
    assert result["reason"] == "invalid-knapsack-input"
