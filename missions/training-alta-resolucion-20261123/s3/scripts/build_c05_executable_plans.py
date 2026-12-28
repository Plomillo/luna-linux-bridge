#!/usr/bin/env python3
"""Compile only pre-authored, source-bound INF plans with both controls."""
from __future__ import annotations

import hashlib
import json
import re
import shutil
import subprocess
import tempfile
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
from metagente_luna_s4.d14_meta_evidence_batch import CASES as D14_META
from metagente_luna_s4.d12_observability_batch import CASES as D12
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
from metagente_luna_s4.d06_network_lab_batch import CASES as D06_NETWORK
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
from metagente_luna_s4.d13_science_batch import CASES as D13_SCIENCE_CASES
from metagente_luna_s4.d10_source_ops_batch import CASES as D10_SOURCE_CASES
from metagente_luna_s4.d17_evolution_batch import CASES as D17_CASES
from metagente_luna_s4.d18_transfer_batch import CASES as D18_CASES
from metagente_luna_s4.d19_governance_batch import CASES as D19_CASES
from metagente_luna_s4.d20_integrated_batch import CASES as D20_CASES


ROOT = Path(__file__).resolve().parents[4]
SOURCE_PATH = ROOT / "PROGRAMA_DE_ENTRENAMIENTO_DE_ALTA_RESOLUCION.txt"
CONTROL_PATH = Path(__file__).resolve().parents[1] / "src" / "metagente_luna_s4" / "controls.py"
CASE_SPECS = D01 + BATCH2 + BATCH3 + BATCH4 + BATCH5 + BATCH6 + D03 + D03_ENGINEERING + D04_COMPILER + D04_BACKEND + D04_RUNTIME + D05 + D06_DNS + D10_GIT + D10_HISTORY + D10_RECOVER + D10_OBJECT + D10_GIT_SIGN + D11 + D06_HTTP + D06_IP + D06_QUEUE + D06_TCP + D06_TLS + D06_NETWORK + D07_DATABASE + D07_DOCUMENT + D07_DURABILITY + D08_SECURITY + D08_CONFINE + D08_POLICY + D08_GUARD + D09_ML + D15 + D16 + D16_CONTINUATION + D14 + D14_META + D12 + D13_SCIENCE_CASES + D10_SOURCE_CASES + D17_CASES + D18_CASES + D19_CASES + D20_CASES

def _source_record(case_id: str, source: bytes, text: str, lines: list[bytes]) -> tuple[dict, str]:
    match = re.search(rf"(?m)^\[{re.escape(case_id)}\].*?(?=^\[MGL5-INF-|\Z)", text, re.S)
    if match is None:
        raise ValueError(f"source case missing: {case_id}")
    excerpt = match.group(0)
    start = text[:match.start()].count("\n") + 1
    end = excerpt.count("\n") + start - (1 if excerpt.endswith("\n") else 0)
    exact = b"".join(lines[start - 1:end])
    if exact.decode("utf-8") != excerpt:
        raise ValueError(f"source line range mismatch: {case_id}")
    fields = {}
    for name, pattern in (
        ("operation", r"(?m)^FUENTE/OPERACIÓN:\s*(.*)$"),
        ("acceptance_criterion", r"(?m)^PASS:\s*(.*)$"),
        ("oracle_requirement", r"(?m)^ORÁCULO:\s*(.*)$"),
    ):
        field_match = re.search(pattern, excerpt)
        if field_match is None or not field_match.group(1).strip():
            raise ValueError(f"source field missing: {case_id}:{name}")
        fields[name] = field_match.group(1).strip()
    blob = hashlib.sha1(f"blob {len(source)}\0".encode("ascii") + source).hexdigest()
    metadata = {
        "source_file": SOURCE_PATH.name,
        "line_start": start,
        "line_end": end,
        "file_sha256": hashlib.sha256(source).hexdigest(),
        "excerpt_sha256": hashlib.sha256(exact).hexdigest(),
        "source_blob": blob,
        **fields,
    }
    return metadata, excerpt



def _find_control_catalog_line(control_lines: list[str], case_id: str, kind: str, capability_id: str | None = None) -> int | None:
    """Find a declared control independent of harmless Python whitespace."""
    pattern = re.compile(
        rf'_add\(\s*"{re.escape(case_id)}"\s*,\s*"{re.escape(kind)}"\s*,'
    )
    literal = next(
        (number for number, line in enumerate(control_lines, start=1) if pattern.search(line)),
        None,
    )
    if literal is not None:
        return literal
    if capability_id == "d08_security_probe":
        dynamic_pattern = re.compile(
            r'_add\(\s*case_id\s*,\s*kind\s*,\s*"d08_security_probe"\s*,'
        )
        return next(
            (number for number, line in enumerate(control_lines, start=1) if dynamic_pattern.search(line)),
            None,
        )
    if capability_id == "d09_ml_probe":
        dynamic_pattern = re.compile(
            r'_add\(\s*case_id\s*,\s*kind\s*,\s*"d09_ml_probe"\s*,'
        )
        return next(
            (number for number, line in enumerate(control_lines, start=1) if dynamic_pattern.search(line)),
            None,
        )
    if capability_id and capability_id.startswith(("d06_network_lab", "d10_source_ops", "d12_", "d13_scientific", "d14_", "d17_evolution", "d18_transfer", "d19_governance", "d20_integrated")):
        dynamic_pattern = re.compile(
            rf"_add\(\s*spec\[['\"]case_id['\"]\]\s*,\s*['\"]{re.escape(kind)}['\"]\s*,"
        )
        return next(
            (number for number, line in enumerate(control_lines, start=1) if dynamic_pattern.search(line)),
            None,
        )
    return None

def _generate_test_ssh_signing_keys() -> tuple[str, str]:
    ssh_keygen = shutil.which("ssh-keygen")
    if ssh_keygen is None:
        raise RuntimeError("ssh-keygen is required to compile the MGL5-INF-0467 test fixture")
    with tempfile.TemporaryDirectory(prefix="c05-plan-ssh-keys-") as temporary:
        root = Path(temporary)
        keys = []
        for name in ("authorized", "unauthorized"):
            target = root / name
            result = subprocess.run(
                [ssh_keygen, "-q", "-t", "ed25519", "-N", "", "-C",
                 f"C05 nonproduction {name} fixture", "-f", str(target)],
                stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                stderr=subprocess.PIPE, timeout=20, check=False,
            )
            if result.returncode:
                raise RuntimeError("ssh-keygen failed to create the ephemeral C05 fixture key")
            keys.append(target.read_text(encoding="utf-8"))
        return keys[0], keys[1]


def compile_plans() -> tuple[list[dict], dict]:
    source = SOURCE_PATH.read_bytes()
    text = source.decode("utf-8")
    lines = source.splitlines(keepends=True)
    control_lines = CONTROL_PATH.read_text(encoding="utf-8").splitlines()
    build_controls()
    normal_by_id = {}
    for spec in CASE_SPECS:
        case_id = spec.get("case_id")
        if not isinstance(case_id, str):
            continue
        if case_id in normal_by_id:
            raise ValueError(f"duplicate normal plan: {case_id}")
        normal_by_id[case_id] = spec

    # The executable compiler must obey the independently derived coverage
    # matrix. Authored fallback specs are not sufficient to promote a case:
    # a case is executable only when the source-bound normal spec, capability,
    # arguments, negative control and boundary control all pass the matrix.
    import importlib.util
    coverage_path = Path(__file__).with_name("build_c05_coverage_matrix.py")
    coverage_spec = importlib.util.spec_from_file_location("c05_coverage_gate", coverage_path)
    if coverage_spec is None or coverage_spec.loader is None:
        raise RuntimeError("C05_COVERAGE_MATRIX_GATE_UNAVAILABLE")
    coverage_module = importlib.util.module_from_spec(coverage_spec)
    coverage_spec.loader.exec_module(coverage_module)
    coverage_rows, coverage_summary = coverage_module.build()
    ready_ids = {row["CASE_ID"] for row in coverage_rows if row["ready_for_execution"]}
    blocked_reasons = {row["CASE_ID"]: list(row["blockers"]) for row in coverage_rows if not row["ready_for_execution"]}

    plans = []
    skipped = []
    for case_id, normal in normal_by_id.items():
        if case_id not in ready_ids:
            skipped.append({"case_id": case_id, "reason": "COVERAGE_MATRIX_BLOCKED", "blockers": blocked_reasons.get(case_id, [])})
            continue
        controls = CONTROLS.get(case_id, {})
        if set(controls) != {"negative", "boundary"}:
            skipped.append({"case_id": case_id, "reason": "BOTH_CONTROLS_NOT_AUTHORED"})
            continue
        all_specs = [normal, controls["negative"], controls["boundary"]]
        if any(spec.get("capability_id") not in REGISTRY for spec in all_specs):
            skipped.append({"case_id": case_id, "reason": "CAPABILITY_NOT_REGISTERED"})
            continue
        if not isinstance(normal.get("arguments"), dict):
            skipped.append({"case_id": case_id, "reason": "NORMAL_ARGUMENTS_MISSING"})
            continue
        metadata, excerpt = _source_record(case_id, source, text, lines)
        plan = {
            "CASE_ID": case_id,
            "source_metadata": metadata,
            "source_excerpt": excerpt,
            "normal": {
                "capability_id": normal["capability_id"],
                "arguments": normal["arguments"],
                "fixture_provenance": normal.get("fixture_provenance", "PROGRAM_LITERAL"),
            },
        }
        if isinstance(normal.get("resolution_metadata"), dict):
            plan["resolution_metadata"] = normal["resolution_metadata"]
        for kind in ("negative", "boundary"):
            control = controls[kind]
            if not isinstance(control.get("arguments"), dict) or not isinstance(control.get("expect"), str):
                raise ValueError(f"incomplete {kind} control: {case_id}")
            catalog_line = _find_control_catalog_line(control_lines, case_id, kind, control["capability_id"])
            if catalog_line is None:
                raise ValueError(f"control source line missing: {case_id}:{kind}")
            expect = control["expect"]
            plan[kind] = {
                "capability_id": control["capability_id"],
                "arguments": control["arguments"],
                "control_metadata": {
                    "definition": f"{kind.upper()} control authored in controls.py",
                    "expected_behavior": f"controls.accepts({expect!r}, observed, lifecycle_status) must be true",
                    "source": f"{CONTROL_PATH.relative_to(ROOT)}:{catalog_line}; {SOURCE_PATH.name}:{metadata['line_start']}-{metadata['line_end']}",
                    "expect": expect,
                    "catalog_line": catalog_line,
                },
            }
        if case_id == "MGL5-INF-0467":
            authorized_key, unauthorized_key = _generate_test_ssh_signing_keys()
            # Clone source specs before injecting ephemeral key material. Repeated
            # compiler calls must not mutate the canonical authored CASE_SPECS.
            for kind in ("normal", "negative", "boundary"):
                plan[kind]["arguments"] = json.loads(
                    json.dumps(plan[kind]["arguments"], ensure_ascii=False)
                )
            plan["normal"]["arguments"]["fixture"].update({
                "authorized_signing_key_pem": authorized_key,
                "signing_key_pem": authorized_key,
            })
            plan["negative"]["arguments"]["fixture"].update({
                "authorized_signing_key_pem": authorized_key,
                "signing_key_pem": unauthorized_key,
            })
            plan["boundary"]["arguments"]["fixture"].update({
                "authorized_signing_key_pem": authorized_key,
                "signing_key_pem": authorized_key,
            })
        plans.append(plan)

    plans.sort(key=lambda item: item["CASE_ID"])
    ids = [item["CASE_ID"] for item in plans]
    if len(ids) != len(set(ids)):
        raise ValueError("compiled plan IDs are not unique")
    interpreter_candidates = []
    for case_id, instruction in BATCH6_OPERATIONS:
        interpretation = interpret(instruction)
        interpreter_candidates.append({
            "case_id": case_id,
            "status": interpretation.status,
            "intent": interpretation.intent,
            "registered": interpretation.intent in REGISTRY,
            "missing": interpretation.missing,
        })
    interpreter_ids = {item["case_id"] for item in interpreter_candidates}
    report = {
        "status": "SOURCE_BOUND_PARTIAL_PLAN_SET_NOT_CERTIFICATION",
        "coverage_matrix_sha256": hashlib.sha256(json.dumps(coverage_summary, sort_keys=True, ensure_ascii=False).encode()).hexdigest(),
        "coverage_ready_case_count": len(ready_ids),
        "source_sha256": hashlib.sha256(source).hexdigest(),
        "source_git_blob": hashlib.sha1(f"blob {len(source)}\0".encode("ascii") + source).hexdigest(),
        "authored_normal_specs": len(normal_by_id),
        "interpreter_candidates": len(interpreter_candidates),
        "interpreter_ready": sum(item["status"] == "READY" for item in interpreter_candidates),
        "interpreter_blocked": sum(item["status"] != "READY" for item in interpreter_candidates),
        "interpreter_registered": sum(item["registered"] for item in interpreter_candidates),
        "unique_source_plan_candidates": len(set(normal_by_id) | interpreter_ids),
        "interpreter_candidate_status": interpreter_candidates,
        "compiled_executable_plans": len(plans),
        "skipped_specs": sum(item.get("reason") != "COVERAGE_MATRIX_BLOCKED" for item in skipped),
        "coverage_blocked_case_count": len(blocked_reasons),
        "compiled_case_ids": ids,
        "skipped": skipped,
        "not_in_plan_set": 1000 - len(plans),
        "certification": "NOT_PASSED",
    }
    return plans, report


def main() -> int:
    import argparse

    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--report", type=Path, required=True)
    args = parser.parse_args()
    plans, report = compile_plans()
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.report.parent.mkdir(parents=True, exist_ok=True)
    if args.output.exists() or args.report.exists():
        raise SystemExit("refusing to overwrite existing plan output")
    args.output.write_text(
        "".join(json.dumps(plan, ensure_ascii=False, sort_keys=True) + "\n" for plan in plans),
        encoding="utf-8",
    )
    args.report.write_text(json.dumps(report, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps({
        "compiled_executable_plans": report["compiled_executable_plans"],
        "skipped_specs": report["skipped_specs"],
        "not_in_plan_set": report["not_in_plan_set"],
        "status": report["status"],
    }, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
