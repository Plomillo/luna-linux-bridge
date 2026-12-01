from __future__ import annotations

import copy
import json

from metagente_luna_s3.d12_observability_runtime_exec import observability_runtime_probe
from metagente_luna_s3.d12_observability_runtime_oracle import (
    observability_runtime_oracle,
)
from metagente_luna_s4.batch4 import CASES as BATCH4
from metagente_luna_s4.controls import CONTROLS, _build, accepts
from metagente_luna_s4.d12_observability_runtime_batch import CASES as D12_RUNTIME
from metagente_luna_s4.independent_validator import (
    _independent_control_accepts,
    d12_runtime_dispatch_ready,
)
from metagente_luna_s4.runner import execute


def _specs() -> list[dict]:
    counter = [item for item in BATCH4 if item["case_id"] == "MGL5-INF-0555"]
    assert len(counter) == 1
    return [*D12_RUNTIME, *counter]


def test_d12_runtime_0551_to_0560_three_normal_runs_and_dual_controls():
    _build()
    specs = sorted(_specs(), key=lambda item: item["case_id"])
    assert len(specs) == 10
    assert [item["case_id"] for item in specs] == [
        f"MGL5-INF-{number:04d}" for number in range(551, 561)
    ]
    assert d12_runtime_dispatch_ready() is True

    for spec in specs:
        case_id = spec["case_id"]
        runs = [
            execute(spec["capability_id"], spec["arguments"], case_id)
            for _ in range(3)
        ]
        assert all(row["result_status"] == "PASS" for row in runs), (case_id, runs)
        assert all(row["oracle_result"]["ok"] is True for row in runs), (case_id, runs)
        snapshots = [
            json.dumps(row["observed"], sort_keys=True, separators=(",", ":"))
            for row in runs
        ]
        assert snapshots[0] == snapshots[1] == snapshots[2], (case_id, snapshots)
        assert all(row["observed"]["fixture_root_removed_on_return"] is True for row in runs)
        assert all(row["observed"]["worktree_mutated"] is False for row in runs)

        for kind in ("negative", "boundary"):
            item = CONTROLS[case_id][kind]
            result = execute(
                item["capability_id"],
                item["arguments"],
                case_id,
                run_kind=kind.upper(),
                control_metadata={
                    "definition": f"{kind.upper()} source control for {case_id}",
                    "expected_behavior": item["expect"],
                    "source": f"d12_observability_runtime_batch.py:{case_id}:{kind}",
                },
            )
            assert result["result_status"] == "PASS", (case_id, kind, result)
            assert accepts(item["expect"], result["observed"], result["lifecycle_status"]), (case_id, kind)
            assert _independent_control_accepts(
                item["expect"], result["observed"], result["lifecycle_status"]
            ), (case_id, kind)


def test_d12_runtime_oracle_rejects_tampered_artifact_digest():
    spec = next(item for item in _specs() if item["case_id"] == "MGL5-INF-0551")
    observed = observability_runtime_probe(**spec["arguments"])
    assert observability_runtime_oracle(spec["arguments"], observed)["ok"] is True
    tampered = copy.deepcopy(observed)
    tampered["artifact_sha256"] = "0" * 64
    assert observability_runtime_oracle(spec["arguments"], tampered)["ok"] is False


def test_d12_runtime_executor_rejects_unbound_case_ids_variants_and_fixtures():
    assert observability_runtime_probe("MGL5-INF-0550", "normal", {"seed": 551}).get("rejected") is True
    assert observability_runtime_probe("MGL5-INF-0551", "unknown", {"seed": 551}).get("rejected") is True
    assert observability_runtime_probe("MGL5-INF-0551", "normal", {"seed": 552}).get("rejected") is True
