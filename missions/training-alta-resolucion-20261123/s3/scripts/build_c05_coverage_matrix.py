#!/usr/bin/env python3
"""Emit a source-hashed, per-case C05 implementation and control coverage matrix."""
from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path

from metagente_luna_s3.registry import REGISTRY
from metagente_luna_s4.batch2 import CASES as BATCH2
from metagente_luna_s4.batch3 import CASES as BATCH3
from metagente_luna_s4.batch4 import CASES as BATCH4
from metagente_luna_s4.batch5 import CASES as BATCH5
from metagente_luna_s4.batch6 import CASES as BATCH6, OPERATIONS as BATCH6_OPERATIONS
from metagente_luna_s3.interpret import interpret
from metagente_luna_s4.controls import CONTROLS, _build as build_controls
from metagente_luna_s4.d01_batch import CASES as D01
from metagente_luna_s4.d14_adaptive_batch import CASES as D14
from metagente_luna_s4.d03_batch import CASES as D03
from metagente_luna_s4.d03_engineering_batch import CASES as D03_ENGINEERING
from metagente_luna_s4.d04_backend_batch import CASES as D04_BACKEND
from metagente_luna_s4.d04_compiler_batch import CASES as D04_COMPILER
from metagente_luna_s4.d04_runtime_batch import CASES as D04_RUNTIME
from metagente_luna_s4.d05_batch import CASES as D05
from metagente_luna_s4.d06_dns_batch import CASES as D06_DNS
from metagente_luna_s4.d06_http_batch import CASES as D06_HTTP
from metagente_luna_s4.d06_ip_batch import CASES as D06_IP
from metagente_luna_s4.d06_queue_batch import CASES as D06_QUEUE
from metagente_luna_s4.d06_tcp_batch import CASES as D06_TCP
from metagente_luna_s4.d06_tls_batch import CASES as D06_TLS
from metagente_luna_s4.d10_git_batch import CASES as D10_GIT
from metagente_luna_s4.d10_git_sign_batch import CASES as D10_GIT_SIGN
from metagente_luna_s4.d10_history_batch import CASES as D10_HISTORY
from metagente_luna_s4.d10_object_batch import CASES as D10_OBJECT
from metagente_luna_s4.d10_recover_batch import CASES as D10_RECOVER
from metagente_luna_s4.d11_orchestration_batch import CASES as D11
from metagente_luna_s4.d07_database_batch import CASES as D07_DATABASE
from metagente_luna_s4.d07_document_batch import CASES as D07_DOCUMENT
from metagente_luna_s4.d07_durability_batch import CASES as D07_DURABILITY
from metagente_luna_s4.d08_batch import CASES as D08_SECURITY
from metagente_luna_s4.d08_confine_batch import CASES as D08_CONFINE
from metagente_luna_s4.d08_guard_batch import CASES as D08_GUARD
from metagente_luna_s4.d08_policy_batch import CASES as D08_POLICY
from metagente_luna_s4.d09_ml_batch import CASES as D09_ML
from metagente_luna_s4.d15_meta_batch import CASES as D15
from metagente_luna_s4.d16_eval_batch import CASES as D16
from metagente_luna_s4.d16_eval_continuation_batch import CASES as D16_CONTINUATION

ROOT = Path(__file__).resolve().parents[4]
SOURCE = ROOT / "PROGRAMA_DE_ENTRENAMIENTO_DE_ALTA_RESOLUCION.txt"
OUTPUT = Path(__file__).resolve().parents[1] / "reports" / "C05_COVERAGE_MATRIX.jsonl"
SUMMARY = Path(__file__).resolve().parents[1] / "reports" / "C05_COVERAGE_MATRIX_SUMMARY.json"
V4_INDEX = Path(__file__).resolve().parents[1] / "reports" / "C05_V4_PENDING_ID_INDEX_20261201_V2.json"
V4_RECONCILIATION = Path(__file__).resolve().parents[1] / "reports" / "C05_V4_PENDING_RECONCILIATION_20261201.json"


def build() -> tuple[list[dict], dict]:
    raw = SOURCE.read_bytes()
    text = raw.decode("utf-8")
    source_hash = hashlib.sha256(raw).hexdigest()
    source_ids = {
        match.group(1)
        for match in re.finditer(r"(?m)^\[(MGL5-INF-\d{4})\]", text)
    }
    specs = D01 + BATCH2 + BATCH3 + BATCH4 + BATCH5 + BATCH6 + D03 + D03_ENGINEERING + D04_COMPILER + D04_BACKEND + D04_RUNTIME + D05 + D06_DNS + D10_GIT + D10_HISTORY + D10_RECOVER + D10_OBJECT + D10_GIT_SIGN + D11 + D06_HTTP + D06_IP + D06_QUEUE + D06_TCP + D06_TLS + D07_DATABASE + D07_DOCUMENT + D07_DURABILITY + D08_SECURITY + D08_CONFINE + D08_POLICY + D08_GUARD + D09_ML + D15 + D16 + D16_CONTINUATION + D14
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
        if spec is None:
            reasons.append("NORMAL_EXECUTION_SPEC_MISSING")
        else:
            capability = spec.get("capability_id")
            if capability not in REGISTRY:
                reasons.append("NORMAL_CAPABILITY_UNREGISTERED")
            if not isinstance(spec.get("arguments"), dict):
                reasons.append("NORMAL_ARGUMENTS_NOT_TYPED_OBJECT")
        # An interpreter candidate is an alternative planning route, not
        # an additional gate when a complete typed normal spec already exists.
        if interpreter is not None and spec is None:
            if interpreter["status"] != "READY":
                reasons.append("INTERPRETER_CANDIDATE_NOT_READY")
            elif not interpreter["registered"]:
                reasons.append("INTERPRETER_CAPABILITY_UNREGISTERED")
            else:
                # A READY interpretation is not an executable normal plan.
                # The population compiler only consumes materialized typed
                # specs with both authored controls; keep this candidate blocked
                # until that plan is materialized in a canonical batch.
                reasons.append("INTERPRETER_PLAN_NOT_MATERIALIZED")
        if "negative" not in controls:
            reasons.append("NEGATIVE_CONTROL_MISSING")
        elif controls["negative"].get("capability_id") not in REGISTRY:
            reasons.append("NEGATIVE_CAPABILITY_UNREGISTERED")
        if "boundary" not in controls:
            reasons.append("BOUNDARY_CONTROL_MISSING")
        elif controls["boundary"].get("capability_id") not in REGISTRY:
            reasons.append("BOUNDARY_CAPABILITY_UNREGISTERED")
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
            "interpreter_missing": interpreter.get("missing", []) if interpreter else [],
            "negative_control_defined": "negative" in controls,
            "boundary_control_defined": "boundary" in controls,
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
        "interpreter_ready": sum(row["interpreter_status"] == "READY" for row in rows),
        "interpreter_blocked": sum(row["interpreter_candidate_defined"] and row["interpreter_status"] != "READY" for row in rows),
        "interpreter_registered": sum(row["interpreter_registered"] for row in rows),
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
        "duplicate_case_ids": sorted(duplicates),
        "certification": "NOT_PASSED",
    }

    # Exact V4 candidate reconciliation is ID-based. Totals from another
    # branch or source cut are never added to this immutable population.
    v4 = json.loads(V4_INDEX.read_text(encoding="utf-8"))
    candidate_rows = v4.get("records")
    if v4.get("population_count") != 634 or not isinstance(candidate_rows, list) or len(candidate_rows) != 634:
        raise ValueError("V4 pending index is not the exact 634-record source population")
    v4_ids = [item.get("case_id") for item in candidate_rows if isinstance(item, dict)]
    if len(v4_ids) != 634 or len(set(v4_ids)) != 634 or any(not isinstance(item, str) for item in v4_ids):
        raise ValueError("V4 pending index has missing, invalid, or duplicate case IDs")
    hash_fields = (
        "candidate_sha256",
        "m03_dependency_preflight_receipt_sha256",
        "m02_plan_receipt_sha256",
        "source_excerpt_sha256",
    )
    for field in hash_fields:
        values = [item.get(field) for item in candidate_rows if isinstance(item, dict)]
        if len(values) != 634 or any(
            not isinstance(value, str) or re.fullmatch(r"[0-9a-f]{64}", value) is None
            for value in values
        ):
            raise ValueError(f"V4 per-candidate {field} digests are incomplete or invalid")
        # M03 preflight is a shared, immutable dependency receipt; its same
        # digest is intentionally referenced by all 634 candidates.
        if field != "m03_dependency_preflight_receipt_sha256" and len(set(values)) != 634:
            raise ValueError(f"V4 per-candidate {field} digests are duplicated")
    by_case = {row["CASE_ID"]: row for row in rows}
    missing_from_source = sorted(set(v4_ids) - source_ids)
    if missing_from_source:
        raise ValueError(f"V4 candidate IDs absent from canonical training source: {missing_from_source[:10]}")
    ready_v4_ids = sorted(case_id for case_id in v4_ids if by_case[case_id]["ready_for_execution"])
    pending_v4_ids = sorted(set(v4_ids) - set(ready_v4_ids))
    summary["v4_pending_source"] = {
        "branch": v4["source"]["branch"],
        "commit": v4["source"]["commit"],
        "candidate_blob_sha": v4["source"]["blob_sha"],
        "candidate_content_sha256": v4["source"]["content_sha256"],
        "candidate_count": 634,
        "candidate_unique_ids": 634,
        "candidate_hashes": 634,
        "m03_receipt_hashes": 634,
        "m02_plan_receipt_hashes": 634,
        "source_excerpt_hashes": 634,
    }
    summary["v4_pending_plan_coverage"] = {
        "ready_for_execution": len(ready_v4_ids),
        "still_missing_or_blocked": len(pending_v4_ids),
        "ready_plan_ids": ready_v4_ids,
        "missing_or_blocked_ids": pending_v4_ids,
        "state_semantics": "PLAN_COVERAGE_ONLY_NOT_EXECUTION_OR_CERTIFICATION",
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
            print("C05 plan coverage gate failed: all 1,000 cases require a normal plan, registered capability, negative control, and boundary control.", file=__import__("sys").stderr)
            return 1
        return 0
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    for target in (OUTPUT, SUMMARY, V4_RECONCILIATION):
        if target.exists():
            raise SystemExit(f"refusing to overwrite existing coverage artifact: {target}")
    OUTPUT.write_text("".join(json.dumps(row, ensure_ascii=False, sort_keys=True) + "\n" for row in rows), encoding="utf-8")
    SUMMARY.write_text(json.dumps(summary, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    V4_RECONCILIATION.write_text(json.dumps({"source": summary["v4_pending_source"], "population_count": 634, "plan_coverage": summary["v4_pending_plan_coverage"], "certification": "NOT_PASSED"}, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
