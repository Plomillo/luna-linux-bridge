from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
UF_ROOT = ROOT / "UNIVERSAL_TECHNOLOGY_FACTORY"
sys.path.insert(0, str(UF_ROOT))

from tools.materialize_c05_pending_plans import partition_source_population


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
