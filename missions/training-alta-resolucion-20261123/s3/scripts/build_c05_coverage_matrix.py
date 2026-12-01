#!/usr/bin/env python3
"""Emit a source-hashed, per-case C05 implementation and control coverage matrix."""
from __future__ import annotations

import hashlib
import json
import jsonschema
import re
from pathlib import Path

from metagente_luna_s3.registry import REGISTRY, capability_oracle_ready
from metagente_luna_s4.batch2 import CASES as BATCH2
from metagente_luna_s4.batch3 import CASES as BATCH3
from metagente_luna_s4.batch4 import CASES as BATCH4
from metagente_luna_s4.batch5 import CASES as BATCH5
from metagente_luna_s4.batch6 import CASES as BATCH6, OPERATIONS as BATCH6_OPERATIONS
from metagente_luna_s3.interpret import interpret
from metagente_luna_s4.controls import CONTROLS, _build as build_controls
from metagente_luna_s4.d01_batch import CASES as D01

ROOT = Path(__file__).resolve().parents[4]
SOURCE = ROOT / "PROGRAMA_DE_ENTRENAMIENTO_DE_ALTA_RESOLUCION.txt"
OUTPUT = Path(__file__).resolve().parents[1] / "reports" / "C05_COVERAGE_MATRIX.jsonl"
SUMMARY = Path(__file__).resolve().parents[1] / "reports" / "C05_COVERAGE_MATRIX_SUMMARY.json"


def build() -> tuple[list[dict], dict]:
    raw = SOURCE.read_bytes()
    text = raw.decode("utf-8")
    source_hash = hashlib.sha256(raw).hexdigest()
    source_ids = {
        match.group(1)
        for match in re.finditer(r"(?m)^\[(MGL5-INF-\d{4})\]", text)
    }
    specs = D01 + BATCH2 + BATCH3 + BATCH4 + BATCH5 + BATCH6
    by_id: dict[str, dict] = {}
    duplicates: set[str] = set()
    for spec in specs:
        case_id = spec.get("case_id")
        if not isinstance(case_id, str):
            continue
        if case_id in by_id:
            duplicates.add(case_id)
        by_id[case_id] = spec

    build_controls()
    interpreter_by_id = {}
    for candidate_id, instruction in BATCH6_OPERATIONS:
        interpretation = interpret(instruction)
        interpreter_by_id[candidate_id] = {
            "status": interpretation.status,
            "intent": interpretation.intent,
            "registered": interpretation.intent in REGISTRY,
            "independent_oracle_ready": capability_oracle_ready(interpretation.intent),
            "missing": interpretation.missing,
        }
    rows = []
    for number in range(1, 1001):
        case_id = f"MGL5-INF-{number:04d}"
        spec = by_id.get(case_id)
        controls = CONTROLS.get(case_id, {})
        interpreter = interpreter_by_id.get(case_id)
        reasons = []
        if case_id not in source_ids:
            reasons.append("SOURCE_CASE_MISSING")
        normal_oracle_ready = False
        normal_arguments_typed = False
        normal_arguments_schema_valid = False
        if spec is None:
            reasons.append("NORMAL_EXECUTION_SPEC_MISSING")
        else:
            capability = spec.get("capability_id")
            if capability not in REGISTRY:
                reasons.append("NORMAL_CAPABILITY_UNREGISTERED")
            else:
                normal_oracle_ready = capability_oracle_ready(capability)
                if not normal_oracle_ready:
                    reasons.append("NORMAL_INDEPENDENT_ORACLE_UNAVAILABLE")
            normal_arguments_typed = isinstance(spec.get("arguments"), dict)
            if not normal_arguments_typed:
                reasons.append("NORMAL_ARGUMENTS_NOT_TYPED_OBJECT")
            elif capability in REGISTRY:
                try:
                    jsonschema.validate(spec["arguments"], REGISTRY[capability].input_schema)
                except jsonschema.ValidationError:
                    reasons.append("NORMAL_ARGUMENTS_SCHEMA_INVALID")
                else:
                    normal_arguments_schema_valid = True
        # An interpreter candidate is an alternative planning route, not
        # an additional gate when a complete typed normal spec already exists.
        if interpreter is not None and spec is None:
            if interpreter["status"] != "READY":
                reasons.append("INTERPRETER_CANDIDATE_NOT_READY")
            elif not interpreter["registered"]:
                reasons.append("INTERPRETER_CAPABILITY_UNREGISTERED")
            elif not interpreter["independent_oracle_ready"]:
                reasons.append("INTERPRETER_INDEPENDENT_ORACLE_UNAVAILABLE")

        negative = controls.get("negative")
        negative_oracle_ready = False
        negative_arguments_typed = False
        negative_arguments_schema_valid = False
        negative_schema_rejection_expected = False
        negative_expectation_defined = False
        if not isinstance(negative, dict):
            reasons.append("NEGATIVE_CONTROL_MISSING")
        else:
            negative_capability = negative.get("capability_id")
            if negative_capability not in REGISTRY:
                reasons.append("NEGATIVE_CAPABILITY_UNREGISTERED")
            else:
                negative_oracle_ready = capability_oracle_ready(negative_capability)
                if not negative_oracle_ready:
                    reasons.append("NEGATIVE_INDEPENDENT_ORACLE_UNAVAILABLE")
            negative_arguments_typed = isinstance(negative.get("arguments"), dict)
            if not negative_arguments_typed:
                reasons.append("NEGATIVE_CONTROL_ARGUMENTS_NOT_TYPED_OBJECT")
            elif negative_capability in REGISTRY:
                try:
                    jsonschema.validate(negative["arguments"], REGISTRY[negative_capability].input_schema)
                except jsonschema.ValidationError:
                    # A source-authored schema-level rejection is a valid negative
                    # control only with its explicit independent expectation.
                    if negative.get("expect") == "trapezoid-zero-panels-rejected":
                        negative_schema_rejection_expected = True
                    else:
                        reasons.append("NEGATIVE_CONTROL_ARGUMENTS_SCHEMA_INVALID")
                else:
                    negative_arguments_schema_valid = True
            negative_expectation_defined = isinstance(negative.get("expect"), str) and bool(negative.get("expect"))
            if not negative_expectation_defined:
                reasons.append("NEGATIVE_CONTROL_EXPECTATION_MISSING")

        boundary = controls.get("boundary")
        boundary_oracle_ready = False
        boundary_arguments_typed = False
        boundary_arguments_schema_valid = False
        boundary_expectation_defined = False
        if not isinstance(boundary, dict):
            reasons.append("BOUNDARY_CONTROL_MISSING")
        else:
            boundary_capability = boundary.get("capability_id")
            if boundary_capability not in REGISTRY:
                reasons.append("BOUNDARY_CAPABILITY_UNREGISTERED")
            else:
                boundary_oracle_ready = capability_oracle_ready(boundary_capability)
                if not boundary_oracle_ready:
                    reasons.append("BOUNDARY_INDEPENDENT_ORACLE_UNAVAILABLE")
            boundary_arguments_typed = isinstance(boundary.get("arguments"), dict)
            if not boundary_arguments_typed:
                reasons.append("BOUNDARY_CONTROL_ARGUMENTS_NOT_TYPED_OBJECT")
            elif boundary_capability in REGISTRY:
                try:
                    jsonschema.validate(boundary["arguments"], REGISTRY[boundary_capability].input_schema)
                except jsonschema.ValidationError:
                    reasons.append("BOUNDARY_CONTROL_ARGUMENTS_SCHEMA_INVALID")
                else:
                    boundary_arguments_schema_valid = True
            boundary_expectation_defined = isinstance(boundary.get("expect"), str) and bool(boundary.get("expect"))
            if not boundary_expectation_defined:
                reasons.append("BOUNDARY_CONTROL_EXPECTATION_MISSING")
        if case_id in duplicates:
            reasons.append("DUPLICATE_NORMAL_SPEC")
        rows.append({
            "CASE_ID": case_id,
            "source_defined": case_id in source_ids,
            "normal_spec_defined": spec is not None,
            "normal_capability": spec.get("capability_id") if spec else None,
            "interpreter_candidate_defined": interpreter is not None,
            "interpreter_status": interpreter.get("status") if interpreter else None,
            "interpreter_intent": interpreter.get("intent") if interpreter else None,
            "interpreter_registered": interpreter.get("registered") if interpreter else False,
            "interpreter_independent_oracle_ready": interpreter.get("independent_oracle_ready") if interpreter else False,
            "interpreter_missing": interpreter.get("missing", []) if interpreter else [],
            "normal_arguments_typed": normal_arguments_typed,
            "normal_arguments_schema_valid": normal_arguments_schema_valid,
            "normal_independent_oracle_ready": normal_oracle_ready,
            "negative_control_defined": isinstance(negative, dict),
            "negative_arguments_typed": negative_arguments_typed,
            "negative_arguments_schema_valid": negative_arguments_schema_valid,
            "negative_schema_rejection_expected": negative_schema_rejection_expected,
            "negative_expectation_defined": negative_expectation_defined,
            "negative_independent_oracle_ready": negative_oracle_ready,
            "boundary_control_defined": isinstance(boundary, dict),
            "boundary_arguments_typed": boundary_arguments_typed,
            "boundary_arguments_schema_valid": boundary_arguments_schema_valid,
            "boundary_expectation_defined": boundary_expectation_defined,
            "boundary_independent_oracle_ready": boundary_oracle_ready,
            "ready_for_execution": not reasons,
            "blockers": reasons,
        })

    counts = {
        "source_defined": sum(row["source_defined"] for row in rows),
        "normal_spec_defined": sum(row["normal_spec_defined"] for row in rows),
        "negative_control_defined": sum(row["negative_control_defined"] for row in rows),
        "boundary_control_defined": sum(row["boundary_control_defined"] for row in rows),
        "ready_for_execution": sum(row["ready_for_execution"] for row in rows),
        "blocked": sum(not row["ready_for_execution"] for row in rows),
        "interpreter_candidates": sum(row["interpreter_candidate_defined"] for row in rows),
        "interpreter_ready": sum(row["interpreter_status"] == "READY" and row["interpreter_independent_oracle_ready"] for row in rows),
        "interpreter_blocked": sum(row["interpreter_candidate_defined"] and (row["interpreter_status"] != "READY" or not row["interpreter_independent_oracle_ready"]) for row in rows),
        "interpreter_registered": sum(row["interpreter_registered"] for row in rows),
        "normal_independent_oracle_ready": sum(row["normal_independent_oracle_ready"] for row in rows),
        "negative_independent_oracle_ready": sum(row["negative_independent_oracle_ready"] for row in rows),
        "boundary_independent_oracle_ready": sum(row["boundary_independent_oracle_ready"] for row in rows),
        "typed_negative_controls": sum(row["negative_arguments_typed"] for row in rows),
        "typed_boundary_controls": sum(row["boundary_arguments_typed"] for row in rows),
        "schema_valid_normal_arguments": sum(row["normal_arguments_schema_valid"] for row in rows),
        "schema_valid_negative_controls": sum(row["negative_arguments_schema_valid"] for row in rows),
        "schema_rejection_expected_negative_controls": sum(row["negative_schema_rejection_expected"] for row in rows),
        "schema_valid_boundary_controls": sum(row["boundary_arguments_schema_valid"] for row in rows),
        "negative_expectations_defined": sum(row["negative_expectation_defined"] for row in rows),
        "boundary_expectations_defined": sum(row["boundary_expectation_defined"] for row in rows),
        "no_normal_spec_and_no_interpreter_candidate": sum(not row["normal_spec_defined"] and not row["interpreter_candidate_defined"] for row in rows),
        "normal_spec_incomplete": sum(row["normal_spec_defined"] and not row["ready_for_execution"] for row in rows),
    }
    blocker_counts: dict[str, int] = {}
    for row in rows:
        for reason in row["blockers"]:
            blocker_counts[reason] = blocker_counts.get(reason, 0) + 1
    summary = {
        "status": "SOURCE_BOUND_COVERAGE_INVENTORY_NOT_EXECUTION",
        "source_file": SOURCE.name,
        "source_sha256": source_hash,
        "expected_cases": 1000,
        "counts": counts,
        "blocker_counts": blocker_counts,
        "certification": "NOT_PASSED",
    }
    return rows, summary


def main() -> int:
    import argparse

    parser = argparse.ArgumentParser()
    parser.add_argument("--require-complete", action="store_true")
    args = parser.parse_args()
    rows, summary = build()
    print(json.dumps(summary, ensure_ascii=False, sort_keys=True))
    if args.require_complete:
        if summary["counts"]["ready_for_execution"] != 1000:
            print("C05 plan coverage gate failed: all 1,000 cases require a source-bound normal plan, typed arguments, registered executor, distinct independent oracle, and typed negative and boundary controls with independent oracles.", file=__import__("sys").stderr)
            return 1
        return 0
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    for target in (OUTPUT, SUMMARY):
        if target.exists():
            raise SystemExit(f"refusing to overwrite existing coverage artifact: {target}")
    OUTPUT.write_text("".join(json.dumps(row, ensure_ascii=False, sort_keys=True) + "\n" for row in rows), encoding="utf-8")
    SUMMARY.write_text(json.dumps(summary, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
