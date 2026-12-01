from __future__ import annotations

import json

import pytest

from metagente_luna_s3.d11_orchestration_exec import orchestration_probe
from metagente_luna_s4 import controls
from metagente_luna_s4.d11_orchestration_batch import CASES
from metagente_luna_s4.independent_validator import _independent_control_accepts
from metagente_luna_s4.runner import execute


def test_d11_orchestration_0501_to_0550_three_normal_runs_and_dual_controls():
    controls._build()
    specs = [item for item in CASES if 501 <= int(item["case_id"][-4:]) <= 550]
    assert len(specs) == 50
    assert [item["case_id"] for item in specs] == [
        f"MGL5-INF-{number:04d}" for number in range(501, 551)
    ]

    for spec in specs:
        case_id = spec["case_id"]
        runs = [execute(spec["capability_id"], spec["arguments"], case_id) for _ in range(3)]
        assert all(row["result_status"] == "PASS" for row in runs), (case_id, runs)
        assert all(row["oracle_result"]["ok"] is True for row in runs), (case_id, runs)
        snapshots = [json.dumps(row["observed"], sort_keys=True, separators=(",", ":")) for row in runs]
        assert snapshots[0] == snapshots[1] == snapshots[2], (case_id, snapshots)

        for kind in ("negative", "boundary"):
            item = controls.CONTROLS[case_id][kind]
            result = execute(
                item["capability_id"], item["arguments"], case_id,
                run_kind=kind.upper(),
                control_metadata={
                    "definition": f"{kind.upper()} source control for {case_id}",
                    "expected_behavior": item["expect"],
                    "source": f"d11_orchestration_batch.py:{case_id}:{kind}",
                },
            )
            assert result["result_status"] == "PASS", (case_id, kind, result)
            assert controls.accepts(item["expect"], result["observed"], result["lifecycle_status"]), (case_id, kind)
            assert _independent_control_accepts(
                item["expect"], result["observed"], result["lifecycle_status"]
            ), (case_id, kind)


@pytest.mark.parametrize(
    ("case_id", "variant", "fixture"),
    [
        ("MGL5-INF-0501", "normal", {"seed": 500}),
        ("MGL5-INF-0551", "normal", {"seed": 551}),
        ("MGL5-INF-0501", "unknown", {"seed": 501}),
    ],
)
def test_d11_executor_rejects_unbound_source_ids_and_variants(case_id, variant, fixture):
    assert orchestration_probe(case_id, variant, fixture).get("rejected") is True
