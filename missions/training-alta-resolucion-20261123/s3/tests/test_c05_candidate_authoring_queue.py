from __future__ import annotations

import importlib.util
from pathlib import Path

SCRIPT = Path(__file__).parents[1] / "scripts" / "build_c05_candidate_authoring_queue.py"
SPEC = importlib.util.spec_from_file_location("c05_authoring_queue", SCRIPT)
assert SPEC and SPEC.loader
queue_module = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(queue_module)


def row(case_id: str, classification: str = "AMBIGUOUS") -> dict:
    return {
        "case_id": case_id,
        "candidate_sha256": "a" * 64,
        "source_fields": {
            "title": "case title", "domain": "D05", "operation": "operation",
            "fixture_instruction": "fixture", "pass_criterion": "pass",
            "oracle_requirement": "oracle", "negative_requirement": None,
            "boundary_requirement": None,
        },
        "m01": {"classification_status": classification, "family": {"selected_category": "F03"}},
        "m02_plan": {"plan": {"objective": "draft only"}},
        "negative_control": {"status": "PENDING_SPECIALIZED_C05_ADAPTER"},
        "boundary_control": {"status": "PENDING_SPECIALIZED_C05_ADAPTER"},
    }


def test_ambiguous_cases_are_retained_and_never_promoted():
    cases, summary = queue_module.compile_queue([row("MGL5-INF-0634")], "b" * 64)
    assert cases[0]["m01_is_not_an_exclusion_gate"] is True
    assert cases[0]["queue_status"] == "AUTHORING_REQUIRED"
    assert summary["m01_ambiguous"] == 1
    assert summary["execution_credit"] == 0
    assert summary["certification"] == "NOT_CERTIFIED"


def test_domain_batches_are_stable_and_bounded():
    source = [row(f"MGL5-INF-{n:04d}", "CLASSIFIED") for n in range(210, 225)]
    cases, summary = queue_module.compile_queue(source, "c" * 64, batch_size=4)
    assert [c["case_id"] for c in cases] == sorted(c["case_id"] for c in cases)
    assert len({c["batch_id"] for c in cases}) == 4
    assert max(sum(c["batch_id"] == b for c in cases) for b in {c["batch_id"] for c in cases}) <= 4
    assert summary["candidate_count"] == 15


def test_invalid_ids_and_duplicate_ids_fail_closed():
    import pytest
    with pytest.raises(ValueError, match="outside source population"):
        queue_module.compile_queue([row("MGL5-INF-1001")], "d" * 64)
    with pytest.raises(ValueError, match="missing or duplicated"):
        queue_module.compile_queue([row("MGL5-INF-0210"), row("MGL5-INF-0210")], "e" * 64)


def test_missing_source_fields_remain_explicit():
    source = row("MGL5-INF-0210")
    source["source_fields"]["oracle_requirement"] = ""
    cases, _ = queue_module.compile_queue([source], "f" * 64)
    assert cases[0]["missing_source_fields"] == ["oracle_requirement", "negative_requirement", "boundary_requirement"]
