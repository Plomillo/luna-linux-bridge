from __future__ import annotations

import copy
import json

from metagente_luna_s3.d12_sli_alert_exec import d12_sli_alert_probe
from metagente_luna_s3.d12_sli_alert_oracle import d12_sli_alert_oracle
from metagente_luna_s4.controls import CONTROLS, _build, accepts
from metagente_luna_s4.d12_sli_alert_batch import CASES
from metagente_luna_s4.independent_validator import (
    _independent_control_accepts,
    d12_sli_dispatch_ready,
)
from metagente_luna_s4.runner import execute


def test_d12_sli_alert_0562_to_0568_normal_runs_and_dual_controls():
    _build()
    assert len(CASES) == 7
    assert [item["case_id"] for item in CASES] == [
        f"MGL5-INF-{number:04d}" for number in range(562, 569)
    ]
    assert d12_sli_dispatch_ready() is True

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
                    "source": f"d12_sli_alert_batch.py:{case_id}:{kind}",
                },
            )
            assert result["result_status"] == "PASS", (case_id, kind, result)
            assert accepts(control["expect"], result["observed"], result["lifecycle_status"])
            assert _independent_control_accepts(
                control["expect"], result["observed"], result["lifecycle_status"]
            )


def test_d12_sli_oracle_rejects_artifact_tampering_and_unbound_fixtures():
    spec = CASES[0]
    observed = d12_sli_alert_probe(**spec["arguments"])
    assert d12_sli_alert_oracle(spec["arguments"], observed)["ok"] is True
    tampered = copy.deepcopy(observed)
    tampered["artifact_sha256"] = "0" * 64
    assert d12_sli_alert_oracle(spec["arguments"], tampered)["ok"] is False
    assert d12_sli_alert_probe("MGL5-INF-0561", "normal", {"seed": 561}).get("rejected") is True
    assert d12_sli_alert_probe("MGL5-INF-0562", "unknown", {"seed": 562}).get("rejected") is True
    assert d12_sli_alert_probe("MGL5-INF-0562", "normal", {"seed": 563}).get("rejected") is True


def test_slo_error_budget_and_release_gate_use_strict_exceedance():
    normal = d12_sli_alert_probe("MGL5-INF-0564", "normal", {"seed": 564})
    negative = d12_sli_alert_probe("MGL5-INF-0564", "negative", {"seed": 564})
    boundary = d12_sli_alert_probe("MGL5-INF-0564", "boundary", {"seed": 564})
    assert normal["artifact"]["release_allowed"] is False
    assert negative["artifact"]["release_allowed"] is True
    assert boundary["artifact"]["budget_exceeded"] is False
