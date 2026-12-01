#!/usr/bin/env python3
"""Create an append-only, source-bound C05 authoring queue for every pending case.

Classification is metadata only: ambiguous M01 cases remain in the queue.
This tool never turns drafts into executable plans or credits execution.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
from collections import defaultdict
from pathlib import Path

EXPECTED_IDS = {f"MGL5-INF-{i:04d}" for i in range(1, 1001)}
REQUIRED_SOURCE_FIELDS = (
    "title", "domain", "operation", "fixture_instruction", "pass_criterion",
    "oracle_requirement", "negative_requirement", "boundary_requirement",
)


def canonical(row: dict) -> str:
    return json.dumps(row, sort_keys=True, ensure_ascii=False, separators=(",", ":"), allow_nan=False)


def read_rows(path: Path) -> list[dict]:
    rows = []
    for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        if not line.strip():
            continue
        try:
            row = json.loads(line)
        except json.JSONDecodeError as exc:
            raise ValueError(f"{path}:{number}: invalid JSON: {exc}") from exc
        if not isinstance(row, dict):
            raise ValueError(f"{path}:{number}: expected object")
        rows.append(row)
    return rows


def compile_queue(rows: list[dict], source_sha256: str, batch_size: int = 10) -> tuple[list[dict], dict]:
    if batch_size < 1:
        raise ValueError("batch_size must be positive")
    ids = [row.get("case_id") for row in rows]
    if len(ids) != len(set(ids)) or any(not isinstance(case_id, str) for case_id in ids):
        raise ValueError("candidate case IDs missing or duplicated")
    if not set(ids) <= EXPECTED_IDS:
        raise ValueError("candidate ID outside source population")
    domains = defaultdict(list)
    for row in rows:
        fields = row.get("source_fields")
        if not isinstance(fields, dict):
            raise ValueError(f"{row.get('case_id')}: source_fields missing")
        missing = [key for key in REQUIRED_SOURCE_FIELDS if not isinstance(fields.get(key), str) or not fields[key].strip()]
        controls = row.get("negative_control") or {}
        boundary = row.get("boundary_control") or {}
        plan = (row.get("m02_plan") or {}).get("plan") or {}
        case = {
            "schema": "louksna.c05.authoring-queue.v1",
            "case_id": row["case_id"],
            "source_domain": fields.get("domain") or "UNCLASSIFIED",
            "source_title": fields.get("title"),
            "source_operation": fields.get("operation"),
            "fixture_instruction": fields.get("fixture_instruction"),
            "source_pass_criterion": fields.get("pass_criterion"),
            "source_oracle_requirement": fields.get("oracle_requirement"),
            "source_negative_requirement": fields.get("negative_requirement"),
            "source_boundary_requirement": fields.get("boundary_requirement"),
            "m01_classification": (row.get("m01") or {}).get("classification_status"),
            "m01_family": ((row.get("m01") or {}).get("family") or {}).get("selected_category"),
            "m01_is_not_an_exclusion_gate": True,
            "draft_objective": plan.get("objective"),
            "draft_constraints": plan.get("constraints"),
            "draft_deliverables": plan.get("deliverables"),
            "draft_acceptance_criteria": plan.get("acceptance_criteria"),
            "draft_verification_methods": plan.get("verification_methods"),
            "draft_dependencies": plan.get("dependencies"),
            "draft_milestones": plan.get("milestones"),
            "negative_control_status": controls.get("status"),
            "negative_control_requirement": controls.get("source_requirement"),
            "boundary_control_status": boundary.get("status"),
            "boundary_control_requirement": boundary.get("source_requirement"),
            "missing_source_fields": missing,
            "normal_executor": "NOT_REGISTERED",
            "negative_control": "NOT_AUTHORED",
            "boundary_control": "NOT_AUTHORED",
            "independent_oracle": "NOT_REGISTERED",
            "execution": "NOT_RUN",
            "queue_status": "AUTHORING_REQUIRED",
            "candidate_sha256": row.get("candidate_sha256"),
            "candidate_source_sha256": source_sha256,
        }
        domains[case["source_domain"]].append(case)

    queue = []
    for domain in sorted(domains):
        ordered = sorted(domains[domain], key=lambda r: r["case_id"])
        for offset, case in enumerate(ordered):
            case["batch_id"] = f"{re.sub(r'[^A-Za-z0-9]+', '-', domain).strip('-')}-B{offset // batch_size + 1:03d}"
            queue.append(case)
    queue.sort(key=lambda r: r["case_id"])
    summary = {
        "schema": "louksna.c05.authoring-queue-summary.v1",
        "source_candidate_sha256": source_sha256,
        "candidate_count": len(queue),
        "unique_case_ids": len({row["case_id"] for row in queue}),
        "domains": {domain: len(items) for domain, items in sorted(domains.items())},
        "m01_classified": sum(row["m01_classification"] == "CLASSIFIED" for row in queue),
        "m01_ambiguous": sum(row["m01_classification"] == "AMBIGUOUS" for row in queue),
        "authoring_required": len(queue),
        "normal_executor_registered": 0,
        "negative_controls_authored": 0,
        "boundary_controls_authored": 0,
        "independent_oracles_registered": 0,
        "executed": 0,
        "execution_credit": 0,
        "certification": "NOT_CERTIFIED",
        "status": "AUTHORING_QUEUE_ONLY",
        "batch_size_per_domain": batch_size,
    }
    return queue, summary


def write_new(path: Path, data: bytes) -> str:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("xb") as handle:
        handle.write(data)
    return hashlib.sha256(data).hexdigest()


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--input", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--summary", required=True, type=Path)
    parser.add_argument("--batch-size", type=int, default=10)
    args = parser.parse_args()
    raw = args.input.read_bytes()
    rows = read_rows(args.input)
    queue, summary = compile_queue(rows, hashlib.sha256(raw).hexdigest(), args.batch_size)
    payload = "".join(canonical(row) + "\\n" for row in queue).encode()
    summary_payload = (json.dumps(summary, indent=2, sort_keys=True, ensure_ascii=False) + "\\n").encode()
    queue_hash = write_new(args.output, payload)
    summary["queue_sha256"] = queue_hash
    # Append-only: summary is written only once, after the queue is persisted.
    write_new(args.summary, (json.dumps(summary, indent=2, sort_keys=True, ensure_ascii=False) + "\\n").encode())
    print(json.dumps({"cases": len(queue), "domains": len(summary["domains"]), "queue_sha256": queue_hash, "status": summary["status"]}, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
