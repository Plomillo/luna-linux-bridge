#!/usr/bin/env python3
"""Live M03-orchestrated M22 lexer -> M23 expression compiler -> M24 transform chain."""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path

UF_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(UF_ROOT))
from runtime.engine_execution import EngineExecutionError, execute_engine


MISSION = "UF-PROJ-9050"
AUTH = {
    "approved": True,
    "mission_id": MISSION,
    "engine_ids": ["M03", "M22", "M23", "M24"],
    "authorization_id": "UF-M22-M23-CI-ACCEPTANCE-9050",
}
TOKEN_SPECS = [
    {"name": "NUMBER", "pattern": r"\d+"},
    {"name": "PLUS", "pattern": r"\+"},
    {"name": "STAR", "pattern": r"\*"},
    {"name": "SLASH", "pattern": r"/"},
]


def graph(source: str, *, source_path: str = "/result/source_text") -> list[dict]:
    return [
        {
            "id": "lex-source",
            "depends_on": [],
            "engine_id": "M22",
            "provides": {"lexical-source": "1"},
            "payload": {"source": source, "token_specs": TOKEN_SPECS},
        },
        {
            "id": "compile-expression",
            "depends_on": ["lex-source"],
            "engine_id": "M23",
            "requires": {"lexical-source": "1"},
            "payload": {"expression": None, "variables": {}},
            "input_bindings": [{
                "from_component": "lex-source",
                "source_path": source_path,
                "target_path": "/expression",
            }],
        },
        {
            "id": "transform-result",
            "depends_on": ["compile-expression"],
            "engine_id": "M24",
            "provides": {"transformed-artifact": "1"},
            "payload": {
                "records": [{"value": 14}],
                "field_mappings": {"value": "calculated_value"},
            },
        },
    ]


def run_graph(components: list[dict], authorization: dict = AUTH) -> dict:
    return execute_engine(
        "M03", MISSION,
        {"operation": "EXECUTE_COMPONENT_GRAPH", "components": components},
        authorization,
    )["result"]


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--evidence-out", type=Path, required=True)
    args = parser.parse_args()
    cases: list[dict] = []

    first = run_graph(graph("2+3*4"))
    if first.get("result") != "PASS" or first.get("execution_performed") is not True:
        raise AssertionError("positive M22-M23-M24 chain did not execute: " + json.dumps(first, sort_keys=True))
    assert [item["engine_id"] for item in first["execution_order"]] == ["M22", "M23", "M24"]
    lexical = first["component_receipts"]["lex-source"]["result"]
    compiled = first["component_receipts"]["compile-expression"]["result"]
    transformed = first["component_receipts"]["transform-result"]["result"]
    assert lexical["source_text"] == "2+3*4" and lexical["token_count"] == 5
    assert compiled["result_value"] == 14
    assert transformed["mapped_records"] == [{"calculated_value": 14}]
    cases.append({
        "case": "M03_EXECUTED_M22_LEXER_TO_M23_COMPILER_TO_M24_TRANSFORM",
        "status": "PASS",
        "execution_order": [item["engine_id"] for item in first["execution_order"]],
        "expression_sha256": compiled["expression_sha256"],
        "result_value": compiled["result_value"],
    })

    repeated = run_graph(graph("2+3*4"))
    repeated_compiled = repeated["component_receipts"]["compile-expression"]["result"]
    assert repeated_compiled["bytecode"] == compiled["bytecode"]
    assert repeated_compiled["expression_sha256"] == compiled["expression_sha256"]
    cases.append({
        "case": "M22_M23_M24_REPEAT_EXECUTION_DETERMINISTIC",
        "status": "PASS",
        "bytecode_instruction_count": len(compiled["bytecode"]),
    })

    exact_boundary_source = "+" + "+".join(["1"] * 256)
    boundary = run_graph(graph(exact_boundary_source))
    boundary_lex = boundary["component_receipts"]["lex-source"]["result"]
    boundary_compile = boundary["component_receipts"]["compile-expression"]["result"]
    assert boundary["result"] == "PASS"
    assert boundary_lex["token_count"] == 512
    assert len(boundary_compile["bytecode"]) == 512
    assert boundary_compile["result_value"] == 256
    cases.append({
        "case": "M23_EXACT_512_INSTRUCTION_BOUNDARY_ACCEPTED",
        "status": "PASS",
        "source_characters": len(exact_boundary_source),
        "tokens": boundary_lex["token_count"],
        "bytecode_instructions": len(boundary_compile["bytecode"]),
    })

    rejected = run_graph(graph("1/0"))
    assert rejected["result"] == "FAIL"
    assert rejected["failed_component"] == "compile-expression"
    assert rejected["downstream_execution_aborted"] is True
    assert rejected["component_receipts"]["compile-expression"]["result"]["error_type"] == "ENGINE_EXECUTION_REJECTED"
    assert "transform-result" not in rejected["component_receipts"]
    cases.append({
        "case": "M23_ARITHMETIC_REJECTION_RECORDED_AND_M24_ABORTED",
        "status": "PASS",
        "failure_kind": rejected["component_receipts"]["compile-expression"]["result"]["error_type"],
        "downstream_execution_aborted": rejected["downstream_execution_aborted"],
    })

    wrong_pointer = run_graph(graph("2+3*4", source_path="/result/tokens"))
    assert wrong_pointer["resolution_status"] == "BLOCKED"
    assert wrong_pointer["execution_performed"] is False
    cases.append({
        "case": "M03_WRONG_LEXICAL_SOURCE_POINTER_BLOCKED",
        "status": "PASS",
        "unresolved_capabilities": wrong_pointer.get("unresolved_capabilities", []),
    })

    try:
        run_graph(graph("2+3*4"), {
            **AUTH,
            "engine_ids": ["M03", "M22", "M24"],
            "authorization_id": "UF-M22-M23-OMITTED-ENGINE-9050",
        })
        raise AssertionError("M03 executed an unauthorized M23 component")
    except EngineExecutionError:
        cases.append({"case": "M03_UNAUTHORIZED_M23_DENIED", "status": "PASS"})

    report = {
        "schema_version": "1.0",
        "validator": "UF-M03-M22-M23-M24-CROSS-ENGINE-ACCEPTANCE-V1",
        "result": "PASS" if all(case["status"] == "PASS" for case in cases) else "FAIL",
        "mission_id": MISSION,
        "engines": ["M03", "M22", "M23", "M24"],
        "cases": cases,
        "case_count": len(cases),
        "coverage_dimensions": ["positive", "negative", "boundary", "integration", "regression"],
        "execution_environment": {
            "python": sys.version.split()[0],
            "mode": "bounded-in-process-no-subprocess",
            "expression_fixture": "synthetic-arithmetic",
        },
        "limitations": [
            "The chain covers a bounded regex lexer and safe arithmetic expression evaluator, not a general-purpose compiler toolchain.",
            "The arithmetic expression fixture is synthetic and does not validate external source programs.",
            "M03 in-process execution is not an OS security sandbox.",
            "This workflow evidence is not independent external attestation or product certification.",
        ],
        "certification_status": "NOT_CERTIFIED",
        "independent_validation": "NOT_PERFORMED",
    }
    canonical = json.dumps(report, sort_keys=True, ensure_ascii=False, separators=(",", ":"), allow_nan=False)
    report["evidence_sha256"] = hashlib.sha256(canonical.encode("utf-8")).hexdigest()
    args.evidence_out.parent.mkdir(parents=True, exist_ok=True)
    args.evidence_out.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(json.dumps({
        "result": report["result"],
        "case_count": len(cases),
        "evidence_sha256": report["evidence_sha256"],
    }, sort_keys=True))
    return 0 if report["result"] == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
