from __future__ import annotations

import copy
import json

from metagente_luna_s3.d12_deep_observability_exec import d12_deep_observability_probe
from metagente_luna_s3.d12_deep_observability_oracle import d12_deep_observability_oracle
from metagente_luna_s4.controls import CONTROLS, _build, accepts
from metagente_luna_s4.d12_deep_observability_batch import CASES
from metagente_luna_s4.independent_validator import (
    _independent_control_accepts,
    d12_deep_observability_dispatch_ready,
)
from metagente_luna_s4.runner import execute


def test_d12_deep_observability_0591_to_0600_normal_runs_and_dual_controls():
    _build()
    assert len(CASES) == 10
    assert [item["case_id"] for item in CASES] == [
        f"MGL5-INF-{number:04d}" for number in range(591, 601)
    ]
    assert d12_deep_observability_dispatch_ready() is True

    for spec in CASES:
        case_id = spec["case_id"]
        runs = [
            execute(spec["capability_id"], spec["arguments"], case_id)
            for _ in range(3)
        ]
        assert all(row["result_status"] == "PASS" for row in runs), (case_id, runs)
        assert all(row["oracle_result"]["ok"] is True for row in runs), (case_id, runs)
        # Measurements are time- and allocator-dependent; validate each run independently.
        assert all(row["observed"]["artifact_verified"] is True for row in runs)
        assert all(row["observed"]["artifact_sha256"] for row in runs)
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
                    "source": f"d12_deep_observability_batch.py:{case_id}:{kind}",
                },
            )
            assert result["result_status"] == "PASS", (case_id, kind, result)
            assert accepts(control["expect"], result["observed"], result["lifecycle_status"])
            assert _independent_control_accepts(
                control["expect"], result["observed"], result["lifecycle_status"]
            )


def test_d12_deep_observability_oracle_rejects_tampering_and_unbound_inputs():
    spec = CASES[0]
    observed = d12_deep_observability_probe(**spec["arguments"])
    assert d12_deep_observability_oracle(spec["arguments"], observed)["ok"] is True
    tampered = copy.deepcopy(observed)
    tampered["artifact_sha256"] = "0" * 64
    assert d12_deep_observability_oracle(spec["arguments"], tampered)["ok"] is False
    assert d12_deep_observability_probe("MGL5-INF-0590", "normal", {"seed": 591}).get("rejected") is True
    assert d12_deep_observability_probe("MGL5-INF-0591", "unknown", {"seed": 591}).get("rejected") is True


def test_loopback_packet_loss_is_separated_from_latency():
    normal = d12_deep_observability_probe("MGL5-INF-0592", "normal", {"seed": 592})
    negative = d12_deep_observability_probe("MGL5-INF-0592", "negative", {"seed": 592})
    assert normal["artifact"]["loss_percent"] == 5.0
    assert normal["artifact"]["mean_rtt_ms"] < 10.0
    assert negative["artifact"]["loss_percent"] == 0.0


def test_canary_uses_exact_ten_percent_and_strict_one_percent_rollback():
    boundary = d12_deep_observability_probe("MGL5-INF-0597", "boundary", {"seed": 597})
    negative = d12_deep_observability_probe("MGL5-INF-0597", "negative", {"seed": 597})
    assert boundary["artifact"]["canary_percent"] == 10.0
    assert boundary["artifact"]["error_rate_percent"] == 1.0
    assert boundary["artifact"]["rollback_triggered"] is False
    assert negative["artifact"]["rollback_triggered"] is True


def test_chaos_stops_only_local_canary_and_preserves_core_service():
    observed = d12_deep_observability_probe("MGL5-INF-0598", "normal", {"seed": 598})
    assert observed["artifact"]["canary_stopped"] is True
    assert observed["artifact"]["breaker_open"] is True
    assert observed["artifact"]["core_status_after_chaos"] == "200"
