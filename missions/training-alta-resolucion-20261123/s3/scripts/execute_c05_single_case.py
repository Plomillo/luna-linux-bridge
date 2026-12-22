#!/usr/bin/env python3
"""Execute exactly one allowlisted C05 case with five isolated runs and independent validation."""
from __future__ import annotations

import hashlib
import json
import re
import sys
import time
from pathlib import Path

from execute_c05_population import execute_plan, plan_errors, read_jsonl


def exclusive_json(path: Path, value: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = json.dumps(value, ensure_ascii=False, indent=2, sort_keys=True) + "\n"
    with path.open("x", encoding="utf-8") as stream:
        stream.write(payload)
        stream.flush()


def file_inventory(root: Path) -> list[dict]:
    rows = []
    for path in sorted(root.rglob("*")):
        if path.is_symlink():
            raise RuntimeError(f"symlink in evidence tree: {path}")
        if path.is_file():
            payload = path.read_bytes()
            rows.append({
                "path": path.relative_to(root).as_posix(),
                "bytes": len(payload),
                "sha256": hashlib.sha256(payload).hexdigest(),
            })
    return rows


def main(argv: list[str]) -> int:
    if len(argv) != 8:
        print(
            "Usage: execute_c05_single_case.py PLANS.jsonl PENDING.json CASE_ID IMAGE_ID EVIDENCE_ROOT LEDGER.json REPORT.json",
            file=sys.stderr,
        )
        return 2

    plans_path, pending_path = Path(argv[1]), Path(argv[2])
    case_id, sandbox_image = argv[3], argv[4]
    evidence_root, ledger_path, report_path = map(Path, argv[5:8])

    if not re.fullmatch(r"MGL5-INF-[0-9]{4}", case_id):
        print("invalid canonical C05 case ID", file=sys.stderr)
        return 2
    if not re.fullmatch(r"sha256:[0-9a-f]{64}", sandbox_image):
        print("sandbox image must be immutable sha256:<64 lowercase hex>", file=sys.stderr)
        return 2
    if not plans_path.is_file() or not pending_path.is_file():
        print("plans or pending manifest file missing", file=sys.stderr)
        return 2

    manifest = json.loads(pending_path.read_text(encoding="utf-8"))
    schema = manifest.get("schema")
    match = re.fullmatch(r"c05\.individual\.pending\.v([1-9][0-9]*)", str(schema))
    records = manifest.get("records")
    count = manifest.get("pending_count")
    if (
        match is None or not isinstance(count, int) or isinstance(count, bool)
        or not 1 <= count <= 354 or not isinstance(records, list)
        or len(records) != count
    ):
        print("pending manifest schema/count invalid", file=sys.stderr)
        return 2
    ids = [item.get("case_id") for item in records if isinstance(item, dict)]
    if len(ids) != count or len(set(ids)) != count:
        print("pending manifest IDs are malformed or duplicated", file=sys.stderr)
        return 2
    pending = {item["case_id"]: item["previous_status"] for item in records}
    if case_id not in pending:
        print(json.dumps({"case_id": case_id, "status": "NOT_ALLOWLISTED"}))
        return 2

    plans = read_jsonl(plans_path)
    matching = [plan for plan in plans if plan.get("CASE_ID") == case_id]
    if len(matching) != 1:
        print(json.dumps({
            "case_id": case_id,
            "status": "NOT_RUN",
            "reason": "exactly one compiled source-grounded plan is required",
            "matching_plans": len(matching),
            "previous_status": pending[case_id],
        }, ensure_ascii=False))
        return 2
    plan = matching[0]
    errors = plan_errors(plan, case_id)
    if errors:
        print(json.dumps({
            "case_id": case_id,
            "status": "NOT_RUN",
            "reason": "source-grounded plan preflight rejected",
            "plan_errors": errors,
        }, ensure_ascii=False))
        return 2

    for path in (evidence_root, ledger_path, report_path):
        if path.exists() or path.is_symlink():
            print(f"refusing to overwrite existing per-case output: {path}", file=sys.stderr)
            return 2

    evidence_root.mkdir(parents=True, exist_ok=False)
    started = time.time()
    try:
        row = execute_plan(plan, case_id, evidence_root, 60, sandbox_image)
    except Exception as exc:
        row = {
            "CASE_ID": case_id,
            "execution_status": "INCONCLUSIVE",
            "contract_status": "NOT_A_PASS",
            "reason": f"EXECUTION_OR_EVIDENCE_FAILURE:{type(exc).__name__}:{exc}",
        }
    inventory = file_inventory(evidence_root)

    independent = row.get("independent_validation") or {}
    contract = row.get("contract_evaluation") or {}
    accepted = (
        row.get("execution_status") == "PASS"
        and row.get("contract_status") == "PASS"
        and contract.get("normal_repetitions_pass") is True
        and contract.get("controls_pass") is True
        and independent.get("status") == "PASS"
        and len(inventory) > 0
    )
    row["case_contract_status"] = "PASS" if accepted else "NOT_A_PASS"
    row["single_case_dispatch"] = {
        "manifest_previous_status": pending[case_id],
        "dispatch_mode": "ONE_CASE_ONLY",
        "normal_repetitions_required": 3,
        "negative_and_boundary_required": True,
        "sandbox_image_id": sandbox_image,
        "evidence_inventory_count": len(inventory),
        "evidence_inventory_sha256": hashlib.sha256(
            json.dumps(inventory, sort_keys=True, separators=(",", ":")).encode()
        ).hexdigest(),
    }
    exclusive_json(ledger_path, row)

    result = {
        "schema": "c05.individual.case.result.v1",
        "case_id": case_id,
        "run_status": "PASS" if accepted else "NOT_A_PASS",
        "execution_status": row.get("execution_status"),
        "contract_status": row.get("contract_status"),
        "independent_validation": independent,
        "contract_evaluation": contract,
        "previous_status": pending[case_id],
        "started_at": started,
        "ended_at": time.time(),
        "sandbox_image_id": sandbox_image,
        "ledger_path": ledger_path.as_posix(),
        "ledger_sha256": hashlib.sha256(ledger_path.read_bytes()).hexdigest(),
        "evidence_root": evidence_root.as_posix(),
        "evidence_inventory": inventory,
        "c05_certification": "NOT_PASSED",
        "meaning": "This result accounts for one case only; it does not certify C05 or alter historical PASS records.",
    }
    exclusive_json(report_path, result)
    print(json.dumps({
        "case_id": case_id,
        "run_status": result["run_status"],
        "execution_status": result["execution_status"],
        "contract_status": result["contract_status"],
        "independent_status": independent.get("status"),
        "evidence_files": len(inventory),
        "ledger_sha256": result["ledger_sha256"],
        "report": report_path.as_posix(),
    }, ensure_ascii=False, sort_keys=True))
    return 0 if accepted else 1


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
