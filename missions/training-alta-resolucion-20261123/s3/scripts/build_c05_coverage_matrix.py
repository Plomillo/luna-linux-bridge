#!/usr/bin/env python3
"""Emit a source-hashed, per-case C05 implementation and control coverage matrix."""
from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path

from metagente_luna_s3.interpret import interpret
from metagente_luna_s3.registry import REGISTRY
from metagente_luna_s4.apk_batch import CASES as APK_CASES
from metagente_luna_s4.batch2 import CASES as BATCH2
from metagente_luna_s4.batch3 import CASES as BATCH3
from metagente_luna_s4.batch4 import CASES as BATCH4
from metagente_luna_s4.batch5 import CASES as BATCH5
from metagente_luna_s4.batch6 import CASES as BATCH6, OPERATIONS as BATCH6_OPERATIONS
from metagente_luna_s4.controls import CONTROLS, _build as build_controls
from metagente_luna_s4.independent_validator import d11_independent_dispatch_ready, d12_runtime_dispatch_ready, d12_sli_dispatch_ready, d12_resilience_dispatch_ready, d12_recovery_dispatch_ready, d12_watchdog_dispatch_ready, d12_deep_observability_dispatch_ready, d13_science_dispatch_ready, d14_adaptive_dispatch_ready, d14_meta_dispatch_ready, d14_selector_dispatch_ready
from metagente_luna_s4.d01_batch import CASES as D01
from metagente_luna_s4.d03_batch import CASES as D03
from metagente_luna_s4.d03_engineering_batch import CASES as D03_ENGINEERING
from metagente_luna_s4.d04_backend_batch import CASES as D04_BACKEND
from metagente_luna_s4.d04_compiler_batch import CASES as D04_COMPILER
from metagente_luna_s4.d04_runtime_batch import CASES as D04_RUNTIME
from metagente_luna_s4.d05_batch import CASES as D05
from metagente_luna_s4.d06_dns_batch import CASES as D06_DNS
from metagente_luna_s4.d06_http_batch import CASES as D06_HTTP
from metagente_luna_s4.d06_tcp_batch import CASES as D06_TCP
from metagente_luna_s4.d06_tls_batch import CASES as D06_TLS
from metagente_luna_s4.d07_database_batch import CASES as D07_DATABASE
from metagente_luna_s4.d08_batch import CASES as D08_SECURITY
from metagente_luna_s4.d09_ml_batch import CASES as D09_ML
from metagente_luna_s4.d10_git_batch import CASES as D10_GIT
from metagente_luna_s4.d11_orchestration_batch import CASES as D11_ORCHESTRATION
from metagente_luna_s4.d12_observability_runtime_batch import CASES as D12_RUNTIME
from metagente_luna_s4.d12_sli_alert_batch import CASES as D12_SLI_ALERT
from metagente_luna_s4.d12_resilience_batch import CASES as D12_RESILIENCE
from metagente_luna_s4.d12_recovery_batch import CASES as D12_RECOVERY
from metagente_luna_s4.d12_watchdog_batch import CASES as D12_WATCHDOG
from metagente_luna_s4.d12_deep_observability_batch import CASES as D12_DEEP_OBSERVABILITY
from metagente_luna_s4.d13_science_batch import CASES as D13_SCIENCE
from metagente_luna_s4.d14_adaptive_batch import CASES as D14_ADAPTIVE
from metagente_luna_s4.d14_meta_batch import CASES as D14_META
from metagente_luna_s4.d14_selector_batch import CASES as D14_SELECTOR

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
    specs = APK_CASES + D01 + BATCH2 + BATCH3 + BATCH4 + BATCH5 + BATCH6 + D03 + D03_ENGINEERING + D04_COMPILER + D04_BACKEND + D04_RUNTIME + D05 + D06_DNS + D10_GIT + D06_HTTP + D06_TCP + D06_TLS + D07_DATABASE + D08_SECURITY + D09_ML + D11_ORCHESTRATION + D12_RUNTIME + D12_SLI_ALERT + D12_RESILIENCE + D12_RECOVERY + D12_WATCHDOG + D12_DEEP_OBSERVABILITY + D13_SCIENCE + D14_SELECTOR + D14_META + D14_ADAPTIVE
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
    d11_dispatch_ready = d11_independent_dispatch_ready()
    d12_dispatch_ready = d12_runtime_dispatch_ready()
    d12_sli_ready = d12_sli_dispatch_ready()
    d12_resilience_ready = d12_resilience_dispatch_ready()
    d12_recovery_ready = d12_recovery_dispatch_ready()
    d12_watchdog_ready = d12_watchdog_dispatch_ready()
    d12_deep_ready = d12_deep_observability_dispatch_ready()
    d13_science_ready = d13_science_dispatch_ready()
    d14_selector_ready = d14_selector_dispatch_ready()
    d14_meta_ready = d14_meta_dispatch_ready()
    d14_adaptive_ready = d14_adaptive_dispatch_ready()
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
        has_d11_controls = any(control.get("expect", "").startswith("d11-orch-") for control in controls.values())
        has_d12_controls = any(control.get("expect", "").startswith("d12-observability-") for control in controls.values())
        has_d12_sli_controls = any(control.get("expect", "").startswith("d12-sli-") for control in controls.values())
        has_d12_resilience_controls = any(control.get("expect", "").startswith("d12-resilience-") for control in controls.values())
        has_d12_recovery_controls = any(control.get("expect", "").startswith("d12-recovery-") for control in controls.values())
        has_d12_watchdog_controls = any(control.get("expect", "").startswith("d12-watchdog-") for control in controls.values())
        has_d12_deep_controls = any(control.get("expect", "").startswith("d12-deep-observability-") for control in controls.values())
        has_d13_science_controls = any(control.get("expect", "").startswith("d13-science-") for control in controls.values())
        has_d14_selector_controls = any(control.get("expect", "").startswith("d14-selector-") for control in controls.values())
        has_d14_meta_controls = any(control.get("expect", "").startswith("d14-meta-") for control in controls.values())
        has_d14_adaptive_controls = any(control.get("expect", "").startswith("d14-adaptive-") for control in controls.values())
        if ((has_d14_adaptive_controls and not d14_adaptive_ready)
                or (has_d14_meta_controls and not d14_meta_ready)
                or (has_d14_selector_controls and not d14_selector_ready)
                or (has_d13_science_controls and not d13_science_ready)
                or (has_d11_controls and not d11_dispatch_ready)
                or (has_d12_controls and not d12_dispatch_ready)
                or (has_d12_sli_controls and not d12_sli_ready)
                or (has_d12_resilience_controls and not d12_resilience_ready)
                or (has_d12_recovery_controls and not d12_recovery_ready)
                or (has_d12_watchdog_controls and not d12_watchdog_ready)
                or (has_d12_deep_controls and not d12_deep_ready)):
            reasons.append("INDEPENDENT_CONTROL_ADJUDICATION_MISSING")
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
            "independent_control_adjudication_complete": ((not has_d11_controls or d11_dispatch_ready) and (not has_d12_controls or d12_dispatch_ready) and (not has_d12_sli_controls or d12_sli_ready) and (not has_d12_resilience_controls or d12_resilience_ready) and (not has_d12_recovery_controls or d12_recovery_ready) and (not has_d12_watchdog_controls or d12_watchdog_ready) and (not has_d12_deep_controls or d12_deep_ready) and (not has_d13_science_controls or d13_science_ready) and (not has_d14_selector_controls or d14_selector_ready) and (not has_d14_meta_controls or d14_meta_ready)),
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
        "independent_control_adjudication_missing": sum(not row["independent_control_adjudication_complete"] for row in rows),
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
    for target in (OUTPUT, SUMMARY):
        if target.exists():
            raise SystemExit(f"refusing to overwrite existing coverage artifact: {target}")
    OUTPUT.write_text("".join(json.dumps(row, ensure_ascii=False, sort_keys=True) + "\n" for row in rows), encoding="utf-8")
    SUMMARY.write_text(json.dumps(summary, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
