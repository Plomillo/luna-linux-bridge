from __future__ import annotations

from metagente_luna_s4.controls import CONTROLS, accepts
from metagente_luna_s4.d04_compiler_batch import CASES
from metagente_luna_s4.independent_validator import _independent_control_accepts
from metagente_luna_s4.runner import execute


def test_d04_compiler_frontend_cases_pass_three_identical_normal_executions():
    assert len(CASES) == 16
    for spec in CASES:
        runs = [execute(spec["capability_id"], spec["arguments"], spec["case_id"]) for _ in range(3)]
        assert all(row["execution_status"] == "EXECUTED" for row in runs), (spec["case_id"], runs)
        assert runs[0]["observed"] == runs[1]["observed"] == runs[2]["observed"]
        assert all(row["oracle_result"]["ok"] is True for row in runs), (spec["case_id"], runs)


def test_d04_compiler_frontend_negative_and_boundary_controls_are_independently_adjudicated():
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
                    "definition": f"{kind} compiler control {item['expect']}",
                    "expected_behavior": f"case-specific compiler invariant {item['expect']}",
                    "source": f"d04_compiler_batch.py:{spec['case_id']}:{kind}",
                },
            )
            assert run["execution_status"] in {"EXECUTED", "FAIL"}
            assert accepts(item["expect"], run["observed"], run["lifecycle_status"]), (
                spec["case_id"], kind, run
            )
            assert _independent_control_accepts(
                item["expect"], run["observed"], run["lifecycle_status"]
            ), (spec["case_id"], kind, run)


def test_d04_lexer_positions_and_parser_precedence_are_exact():
    from metagente_luna_s3.d04_compiler_exec import _Parser, tokenize

    lexed = tokenize("let x = 42 + 3;")
    assert [(row["lexeme"], row["start"], row["end"]) for row in lexed["tokens"]] == [
        ("let", 0, 3), ("x", 4, 5), ("=", 6, 7), ("42", 8, 10),
        ("+", 11, 12), ("3", 13, 14), (";", 14, 15),
    ]
    assert _Parser("1+2*3-4").parse() == (
        "binary", "-", ("binary", "+", ("int", 1), ("binary", "*", ("int", 2), ("int", 3))),
        ("int", 4),
    )


def test_d04_cfg_dataflow_and_optimizer_preserve_required_invariants():
    from metagente_luna_s3.d04_compiler_exec import _dominators, _liveness

    graph = {"B0": ["B1", "B2"], "B1": ["B3"], "B2": ["B3"], "B3": ["B4"], "B4": []}
    assert _dominators(graph, "B0") == {
        "B0": ["B0"], "B1": ["B0", "B1"], "B2": ["B0", "B2"],
        "B3": ["B0", "B3"], "B4": ["B0", "B3", "B4"],
    }
    blocks = {
        "B0": {"use": ["a"], "def": ["x"], "succ": ["B1", "B2"]},
        "B1": {"use": ["x"], "def": ["y"], "succ": ["B3"]},
        "B2": {"use": ["a"], "def": ["y"], "succ": ["B3"]},
        "B3": {"use": ["y"], "def": ["z"], "succ": []},
    }
    live = _liveness(blocks)
    assert live["B0"]["IN"] == ["a"]
    assert live["B0"]["OUT"] == ["a", "x"]
    assert live["B3"]["OUT"] == []
