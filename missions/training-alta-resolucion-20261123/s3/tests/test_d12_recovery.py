from __future__ import annotations

import copy

from metagente_luna_s3.d12_recovery_exec import d12_recovery_probe
from metagente_luna_s3.d12_recovery_oracle import d12_recovery_oracle
from metagente_luna_s4.controls import CONTROLS, _build, accepts
from metagente_luna_s4.d12_recovery_batch import CASES
from metagente_luna_s4.independent_validator import (
    _independent_control_accepts,
    d12_recovery_dispatch_ready,
)
from metagente_luna_s4.runner import execute


def test_d12_recovery_0578_to_0580_normal_runs_and_dual_controls():
    _build()
    assert len(CASES) == 3
    assert [item["case_id"] for item in CASES] == [
        f"MGL5-INF-{number:04d}" for number in range(578, 581)
    ]
    assert d12_recovery_dispatch_ready() is True

    for spec in CASES:
        case_id = spec["case_id"]
        runs = [
            execute(spec["capability_id"], spec["arguments"], case_id)
            for _ in range(3)
        ]
        assert all(row["result_status"] == "PASS" for row in runs), (case_id, runs)
        assert all(row["oracle_result"]["ok"] is True for row in runs), (case_id, runs)
        assert all(row["observed"]["fixture_root_removed_on_return"] is True for row in runs)
        assert all(row["observed"]["worktree_mutated"] is False for row in runs)

        for kind in ("negative", "boundary"):
            control = CONTROLS[case_id][kind]
            result = execute(
                control["capability_id"],
                control["arguments"],
                case_id,
                run_kind=kind.upper(),
                control_metadata={
                    "definition": f"{kind.upper()} source control for {case_id}",
                    "expected_behavior": control["expect"],
                    "source": f"d12_recovery_batch.py:{case_id}:{kind}",
                },
            )
            assert result["result_status"] == "PASS", (case_id, kind, result)
            assert accepts(control["expect"], result["observed"], result["lifecycle_status"])
            assert _independent_control_accepts(
                control["expect"], result["observed"], result["lifecycle_status"]
            )


def test_d12_recovery_oracle_rejects_artifact_tampering_and_unbound_inputs():
    spec = CASES[-1]
    observed = d12_recovery_probe(**spec["arguments"])
    assert d12_recovery_oracle(spec["arguments"], observed)["ok"] is True
    tampered = copy.deepcopy(observed)
    tampered["artifact_sha256"] = "0" * 64
    assert d12_recovery_oracle(spec["arguments"], tampered)["ok"] is False
    assert d12_recovery_probe("MGL5-INF-0577", "normal", {"seed": 578}).get("rejected") is True
    assert d12_recovery_probe("MGL5-INF-0578", "unknown", {"seed": 578}).get("rejected") is True


def test_sqlite_rpo_is_recomputed_from_replica_checkpoint():
    observed = d12_recovery_probe("MGL5-INF-0580", "normal", {"seed": 580})
    artifact = observed["artifact"]
    assert artifact["confirmed_writes"] == 10
    assert artifact["last_replicated_sequence"] == 8
    assert artifact["recovered_sequences"] == list(range(1, 9))
    assert artifact["lost_writes"] == 2
    assert artifact["rpo_met"] is True
