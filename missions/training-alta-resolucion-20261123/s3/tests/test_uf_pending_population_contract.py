from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
UF_ROOT = ROOT / "UNIVERSAL_TECHNOLOGY_FACTORY"
sys.path.insert(0, str(UF_ROOT))

from tools.index_c05_candidates import main as index_candidates
from tools.materialize_c05_pending_plans import (
    build_m02_payload,
    partition_source_population,
)


def test_pending_population_is_derived_from_exact_coverage_not_hardcoded():
    backlog = [{"CASE_ID": f"MGL5-INF-{i:04d}"} for i in range(1, 1001)]
    for ready_count, pending_count in ((353, 647), (366, 634)):
        coverage = [
            {"CASE_ID": f"MGL5-INF-{i:04d}", "ready_for_execution": i <= ready_count}
            for i in range(1, 1001)
        ]
        by_id, ready, pending = partition_source_population(backlog, coverage)
        assert len(by_id) == 1000
        assert len(ready) == ready_count
        assert len(pending) == pending_count
        assert set(ready).isdisjoint(pending)
        assert set(ready) | set(pending) == set(by_id)


def test_pending_population_rejects_duplicate_or_missing_case_identity():
    import pytest

    backlog = [{"CASE_ID": f"MGL5-INF-{i:04d}"} for i in range(1, 1001)]
    coverage = [
        {"CASE_ID": f"MGL5-INF-{i:04d}", "ready_for_execution": i <= 366}
        for i in range(1, 1001)
    ]
    coverage[-1]["CASE_ID"] = coverage[0]["CASE_ID"]
    with pytest.raises(ValueError, match="unique cases"):
        partition_source_population(backlog, coverage)


def test_m02_materializes_source_bound_plan_without_authorizing_execution():
    fields = {
        "title": "UTF-8 ASCII",
        "domain": "D01 REPRESENTACIÓN, CODIFICACIÓN Y SERIALIZACIÓN",
        "operation": 'Codificar "Luna-2026" en UTF-8 y decodificarlo.',
        "fixture_instruction": "FX-MGL5-INF-0001; seed=0001; literales=8, 2026.",
        "pass_criterion": "El texto recuperado es idéntico y los bytes coinciden con el vector UTF-8.",
        "oracle_requirement": "Decoder alternativo independiente.",
        "negative_requirement": None,
        "boundary_requirement": None,
        "missing_fields": [],
    }
    payload = build_m02_payload("MGL5-INF-0001", fields, None)
    assert payload["objective"].startswith("Source-derived objective")
    assert any("vector UTF-8" in item for item in payload["acceptance_criteria"])
    assert "execution_authorized" not in payload
    assert any("Do not invent fixture literals" in item for item in payload["constraints"])


def test_candidate_indexer_splits_m01_states_and_is_append_only(tmp_path, monkeypatch):
    import hashlib
    import json

    def row(case_id, classification):
        return {
            "schema_version": "1.0",
            "mission_id": "UF-PROJ-9026",
            "case_id": case_id,
            "status": (
                "DRAFT_COMPLETE_PENDING_SPECIALIZED_EXECUTOR_AND_CONTROLS"
                if classification == "CLASSIFIED"
                else "DRAFT_COMPLETE_PENDING_M01_CLASSIFICATION_REVIEW_AND_SPECIALIZED_EXECUTOR"
            ),
            "source": {"file_sha256": "a" * 64},
            "source_fields": {
                "title": case_id, "domain": "D01 REPRESENTACIÓN",
                "operation": "Codificar un texto",
                "fixture_instruction": "seed=1",
                "pass_criterion": "Los bytes coinciden",
                "oracle_requirement": "Decoder independiente",
                "negative_requirement": None, "boundary_requirement": None,
                "missing_fields": [],
            },
            "m01": {
                "classification_status": classification,
                "family": {"selected_category": "F03"},
                "intent": {"selected_intent": "ENCODE"},
                "planning_objective": "Objetivo" if classification == "CLASSIFIED" else None,
                "planning_deliverable": "Entregable" if classification == "CLASSIFIED" else None,
                "receipt_sha256": "b" * 64,
            },
            "m02_plan": {
                "plan_sha256": "c" * 64, "receipt_sha256": "d" * 64,
                "plan_status": "DRAFT", "plan_completeness": "PARTIAL",
                "execution_authorized": False,
                "plan": {"objective": "Objetivo", "constraints": [], "deliverables": [],
                         "acceptance_criteria": [], "verification_methods": [],
                         "dependencies": [], "milestones": []},
            },
            "negative_control": {"status": "PENDING_SPECIALIZED_C05_ADAPTER", "source_requirement": None},
            "boundary_control": {"status": "PENDING_SPECIALIZED_C05_ADAPTER", "source_requirement": None},
            "c05_compilation_status": "NOT_COMPILED",
            "c05_execution_status": "NOT_RUN",
            "execution_authorized": False,
            "certification_status": "NOT_CERTIFIED",
        }

    rows = [row("MGL5-INF-0901", "CLASSIFIED"), row("MGL5-INF-0902", "AMBIGUOUS")]
    source_bytes = "".join(
        json.dumps(item, sort_keys=True, ensure_ascii=False, separators=(",", ":")) + "\n"
        for item in rows
    ).encode("utf-8")
    input_path = tmp_path / "candidates.jsonl"
    input_path.write_bytes(source_bytes)
    summary_path = tmp_path / "candidate-summary.json"
    summary_path.write_text(json.dumps({
        "mission_id": "UF-PROJ-9026", "source_c05_run_id": "run-1",
        "source_c05_head_sha": "e" * 40, "source_c05_run_conclusion": "failure",
        "source_file_sha256": "a" * 64,
        "candidate_jsonl_sha256": hashlib.sha256(source_bytes).hexdigest(),
        "candidate_count": 2,
    }), encoding="utf-8")
    classified = tmp_path / "classified.jsonl"
    ambiguous = tmp_path / "ambiguous.jsonl"
    index_summary = tmp_path / "index-summary.json"
    monkeypatch.setattr("sys.argv", [
        "index_c05_candidates.py", "--input", str(input_path),
        "--candidate-summary", str(summary_path),
        "--classified-output", str(classified),
        "--ambiguous-output", str(ambiguous),
        "--index-summary", str(index_summary),
    ])
    assert index_candidates() == 0
    assert len(classified.read_text(encoding="utf-8").splitlines()) == 1
    assert len(ambiguous.read_text(encoding="utf-8").splitlines()) == 1
    result = json.loads(index_summary.read_text(encoding="utf-8"))
    assert result["classified_count"] == 1
    assert result["ambiguous_count"] == 1
    assert result["certification_status"] == "NOT_CERTIFIED"
    assert index_candidates() == 0
