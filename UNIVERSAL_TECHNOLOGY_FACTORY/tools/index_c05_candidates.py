"""Build compact, source-bound indexes from persisted UF C05 candidate drafts.

This is an evidence/indexing step only. It does not create executable C05 plans.
"""
from __future__ import annotations

import argparse
import hashlib
import json
from collections import Counter
from pathlib import Path


def canonical(value: object) -> str:
    return json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(",", ":"), allow_nan=False)


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def read_jsonl(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def project(row: dict) -> dict:
    fields = row.get("source_fields") or {}
    m01 = row.get("m01") or {}
    family = m01.get("family") or {}
    intent = m01.get("intent") or {}
    m02 = row.get("m02_plan") or {}
    plan = m02.get("plan") or {}
    negative = row.get("negative_control") or {}
    boundary = row.get("boundary_control") or {}
    return {
        "schema_version": "1.0",
        "mission_id": row.get("mission_id"),
        "case_id": row.get("case_id"),
        "candidate_status": row.get("status"),
        "source": row.get("source"),
        "source_fields": {
            key: fields.get(key)
            for key in (
                "title", "domain", "operation", "fixture_instruction",
                "pass_criterion", "oracle_requirement", "negative_requirement",
                "boundary_requirement", "missing_fields",
            )
        },
        "m01": {
            "classification_status": m01.get("classification_status"),
            "family": family,
            "intent": intent,
            "planning_objective": m01.get("planning_objective"),
            "planning_deliverable": m01.get("planning_deliverable"),
            "known_token_count": m01.get("known_token_count"),
            "out_of_vocabulary_ratio": m01.get("out_of_vocabulary_ratio"),
            "encoder_artifact_sha256": m01.get("encoder_artifact_sha256"),
            "receipt_sha256": m01.get("receipt_sha256"),
        },
        "m02": {
            "plan_sha256": m02.get("plan_sha256"),
            "receipt_sha256": m02.get("receipt_sha256"),
            "plan_status": m02.get("plan_status"),
            "plan_completeness": m02.get("plan_completeness"),
            "execution_authorized": m02.get("execution_authorized"),
            "objective": plan.get("objective"),
            "constraints": plan.get("constraints"),
            "deliverables": plan.get("deliverables"),
            "acceptance_criteria": plan.get("acceptance_criteria"),
            "verification_methods": plan.get("verification_methods"),
            "dependencies": plan.get("dependencies"),
            "milestones": plan.get("milestones"),
        },
        "controls": {
            "negative_status": negative.get("status"),
            "negative_source_requirement": negative.get("source_requirement"),
            "boundary_status": boundary.get("status"),
            "boundary_source_requirement": boundary.get("source_requirement"),
        },
        "c05_compilation_status": row.get("c05_compilation_status"),
        "c05_execution_status": row.get("c05_execution_status"),
        "execution_authorized": row.get("execution_authorized"),
        "certification_status": row.get("certification_status"),
    }


def write_or_verify(path: Path, records: list[dict]) -> str:
    expected = "".join(canonical(record) + "\n" for record in records).encode("utf-8")
    if path.exists():
        actual = path.read_bytes()
        if actual != expected:
            raise FileExistsError(f"APPEND_ONLY_INDEX_MISMATCH:{path}")
        return sha(actual)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("xb") as handle:
        handle.write(expected)
    return sha(expected)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--input", required=True)
    parser.add_argument("--candidate-summary", required=True)
    parser.add_argument("--classified-output", required=True)
    parser.add_argument("--ambiguous-output", required=True)
    parser.add_argument("--index-summary", required=True)
    args = parser.parse_args()

    input_path = Path(args.input)
    candidate_summary = json.loads(Path(args.candidate_summary).read_text(encoding="utf-8"))
    rows = read_jsonl(input_path)
    if len(rows) != candidate_summary.get("candidate_count"):
        raise ValueError("CANDIDATE_COUNT_MISMATCH")
    if sha(input_path.read_bytes()) != candidate_summary.get("candidate_jsonl_sha256"):
        raise ValueError("CANDIDATE_JSONL_SHA256_MISMATCH")

    ids = [row.get("case_id") for row in rows]
    if None in ids or len(set(ids)) != len(ids):
        raise ValueError("CANDIDATE_CASE_IDS_NOT_UNIQUE")
    if any(row.get("execution_authorized") is not False or row.get("certification_status") != "NOT_CERTIFIED" for row in rows):
        raise ValueError("CANDIDATE_PROMOTION_GUARD_FAILED")
    if any(row.get("c05_compilation_status") != "NOT_COMPILED" or row.get("c05_execution_status") != "NOT_RUN" for row in rows):
        raise ValueError("CANDIDATE_EXECUTION_STATE_GUARD_FAILED")

    projected = [project(row) for row in rows]
    classified = [row for row in projected if row["m01"]["classification_status"] == "CLASSIFIED"]
    ambiguous = [row for row in projected if row["m01"]["classification_status"] == "AMBIGUOUS"]
    if len(classified) + len(ambiguous) != len(projected):
        raise ValueError("UNSUPPORTED_M01_CLASSIFICATION_STATE")

    classified_path = Path(args.classified_output)
    ambiguous_path = Path(args.ambiguous_output)
    summary_path = Path(args.index_summary)
    if summary_path.exists() and not (classified_path.exists() and ambiguous_path.exists()):
        raise FileExistsError("APPEND_ONLY_INDEX_PARTIAL_OUTPUT")
    classified_sha = write_or_verify(classified_path, classified)
    ambiguous_sha = write_or_verify(ambiguous_path, ambiguous)

    domains = Counter(row["source_fields"].get("domain") or "UNPARSED" for row in projected)
    families = Counter(row["m01"]["family"].get("selected_category") or "UNCLASSIFIED" for row in projected)
    summary = {
        "schema_version": "1.0",
        "mission_id": candidate_summary["mission_id"],
        "source_c05_run_id": candidate_summary["source_c05_run_id"],
        "source_c05_head_sha": candidate_summary["source_c05_head_sha"],
        "source_c05_run_conclusion": candidate_summary["source_c05_run_conclusion"],
        "source_file_sha256": candidate_summary["source_file_sha256"],
        "candidate_jsonl_sha256": candidate_summary["candidate_jsonl_sha256"],
        "candidate_count": len(projected),
        "classified_count": len(classified),
        "ambiguous_count": len(ambiguous),
        "by_source_domain": dict(domains),
        "by_m01_family": dict(families),
        "classified_index_sha256": classified_sha,
        "ambiguous_index_sha256": ambiguous_sha,
        "certification_status": "NOT_CERTIFIED",
        "terminal_state": "INDEXED_DRAFTS_PENDING_SPECIALIZED_EXECUTORS_AND_CONTROLS",
    }
    summary_bytes = (json.dumps(summary, indent=2, sort_keys=True, ensure_ascii=False) + "\n").encode("utf-8")
    if summary_path.exists():
        if summary_path.read_bytes() != summary_bytes:
            raise FileExistsError("APPEND_ONLY_INDEX_SUMMARY_MISMATCH")
    else:
        with summary_path.open("xb") as handle:
            handle.write(summary_bytes)

    print(json.dumps({
        "candidate_count": len(projected),
        "classified_count": len(classified),
        "ambiguous_count": len(ambiguous),
        "classified_index_sha256": classified_sha,
        "ambiguous_index_sha256": ambiguous_sha,
        "certification_status": "NOT_CERTIFIED",
    }, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
