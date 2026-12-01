from __future__ import annotations

import copy
import json

from metagente_luna_s3.d12_resilience_exec import d12_resilience_probe
from metagente_luna_s3.d12_resilience_oracle import d12_resilience_oracle
from metagente_luna_s4.controls import CONTROLS, _build, accepts
from metagente_luna_s4.d12_resilience_batch import CASES
from metagente_luna_s4.independent_validator import (
    _independent_control_accepts,
    d12_resilience_dispatch_ready,
)
from metagente_luna_s4.runner import execute


def test_d12_resilience_0573_to_0577_normal_runs_and_dual_controls():
    _build()
    assert len(CASES) == 5
    assert [item["case_id"] for item in CASES] == [
        f"MGL5-INF-{number:04d}" for number in range(573, 578)
    ]
    assert d12_resilience_dispatch_ready() is True

    for spec in CASES:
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
                    "source": f"d12_resilience_batch.py:{case_id}:{kind}",
                },
            )
            assert result["result_status"] == "PASS", (case_id, kind, result)
            assert accepts(control["expect"], result["observed"], result["lifecycle_status"])
            assert _independent_control_accepts(
                control["expect"], result["observed"], result["lifecycle_status"]
            )


def test_d12_resilience_oracle_rejects_artifact_tampering_and_unbound_inputs():
    spec = CASES[0]
    observed = d12_resilience_probe(**spec["arguments"])
    assert d12_resilience_oracle(spec["arguments"], observed)["ok"] is True
    tampered = copy.deepcopy(observed)
    tampered["artifact_sha256"] = "f" * 64
    assert d12_resilience_oracle(spec["arguments"], tampered)["ok"] is False
    assert d12_resilience_probe("MGL5-INF-0572", "normal", {"seed": 573}).get("rejected") is True
    assert d12_resilience_probe("MGL5-INF-0573", "unknown", {"seed": 573}).get("rejected") is True


def test_circuit_breaker_threshold_and_half_open_probe_count_are_strict():
    normal = d12_resilience_probe("MGL5-INF-0573", "normal", {"seed": 573})
    negative = d12_resilience_probe("MGL5-INF-0573", "negative", {"seed": 573})
    boundary = d12_resilience_probe("MGL5-INF-0573", "boundary", {"seed": 573})
    assert normal["artifact"]["state"] == "OPEN"
    assert negative["artifact"]["state"] == "CLOSED"
    assert boundary["artifact"]["consecutive_failures"] == 5
