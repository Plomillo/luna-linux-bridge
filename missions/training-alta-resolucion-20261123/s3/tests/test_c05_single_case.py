from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path

SCRIPTS = Path(__file__).parents[1] / "scripts"
sys.path.insert(0, str(SCRIPTS))
SPEC = importlib.util.spec_from_file_location(
    "execute_c05_single_case", SCRIPTS / "execute_c05_single_case.py"
)
assert SPEC is not None and SPEC.loader is not None
single_case = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(single_case)


IMAGE_ID = "sha256:" + "a" * 64


def _manifest(case_ids: list[str]) -> dict:
    return {
        "schema": "c05.individual.pending.v2",
        "pending_count": len(case_ids),
        "records": [
            {"case_id": case_id, "previous_status": "NOT_RUN"}
            for case_id in case_ids
        ],
    }


def test_single_case_dispatch_rejects_id_outside_exact_pending_manifest(tmp_path, capsys):
    pending = tmp_path / "pending.json"
    plans = tmp_path / "plans.jsonl"
    case_ids = [f"MGL5-INF-{number:04d}" for number in range(1, 355)]
    pending.write_text(json.dumps(_manifest(case_ids)), encoding="utf-8")
    plans.write_text("", encoding="utf-8")
    evidence = tmp_path / "evidence"
    ledger = tmp_path / "ledger.json"
    report = tmp_path / "report.json"

    result = single_case.main([
        "execute_c05_single_case.py", str(plans), str(pending),
        "MGL5-INF-0999", IMAGE_ID, str(evidence), str(ledger), str(report),
    ])

    assert result == 2
    assert '"status": "NOT_ALLOWLISTED"' in capsys.readouterr().out
    assert not evidence.exists()
    assert not ledger.exists()
    assert not report.exists()


def test_single_case_dispatch_leaves_case_not_run_when_no_source_grounded_plan_exists(
    tmp_path, capsys
):
    pending = tmp_path / "pending.json"
    plans = tmp_path / "plans.jsonl"
    case_ids = [f"MGL5-INF-{number:04d}" for number in range(1, 355)]
    pending.write_text(json.dumps(_manifest(case_ids)), encoding="utf-8")
    plans.write_text("", encoding="utf-8")
    evidence = tmp_path / "evidence"
    ledger = tmp_path / "ledger.json"
    report = tmp_path / "report.json"

    result = single_case.main([
        "execute_c05_single_case.py", str(plans), str(pending),
        "MGL5-INF-0001", IMAGE_ID, str(evidence), str(ledger), str(report),
    ])

    assert result == 2
    assert '"status": "NOT_RUN"' in capsys.readouterr().out
    assert not evidence.exists()
    assert not ledger.exists()
    assert not report.exists()
