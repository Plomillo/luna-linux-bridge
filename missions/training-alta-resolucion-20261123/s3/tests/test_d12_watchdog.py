from __future__ import annotations

import copy

from metagente_luna_s3.d12_watchdog_exec import d12_watchdog_probe
from metagente_luna_s3.d12_watchdog_oracle import d12_watchdog_oracle
from metagente_luna_s4.controls import CONTROLS, _build, accepts
from metagente_luna_s4.d12_watchdog_batch import CASES
from metagente_luna_s4.independent_validator import (
    _independent_control_accepts,
    d12_watchdog_dispatch_ready,
)
from metagente_luna_s4.runner import execute


def test_d12_watchdog_0581_to_0590_normal_runs_and_dual_controls():
    _build()
    assert len(CASES) == 10
    assert [item["case_id"] for item in CASES] == [
        f"MGL5-INF-{number:04d}" for number in range(581, 591)
    ]
    assert d12_watchdog_dispatch_ready() is True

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
                    "source": f"d12_watchdog_batch.py:{case_id}:{kind}",
                },
            )
            assert result["result_status"] == "PASS", (case_id, kind, result)
            assert accepts(control["expect"], result["observed"], result["lifecycle_status"])
            assert _independent_control_accepts(
                control["expect"], result["observed"], result["lifecycle_status"]
            )


def test_d12_watchdog_oracle_rejects_tampering_and_unbound_fixtures():
    spec = CASES[0]
    observed = d12_watchdog_probe(**spec["arguments"])
    assert d12_watchdog_oracle(spec["arguments"], observed)["ok"] is True
    tampered = copy.deepcopy(observed)
    tampered["artifact_sha256"] = "a" * 64
    assert d12_watchdog_oracle(spec["arguments"], tampered)["ok"] is False
    assert d12_watchdog_probe("MGL5-INF-0580", "normal", {"seed": 581}).get("rejected") is True
    assert d12_watchdog_probe("MGL5-INF-0581", "unknown", {"seed": 581}).get("rejected") is True


def test_deadlock_probe_is_bounded_and_releases_threads():
    observed = d12_watchdog_probe("MGL5-INF-0583", "normal", {"seed": 583})
    assert observed["artifact"]["cycle_detected"] is True
    assert observed["artifact"]["threads_released_after_probe"] is True


def test_watchdog_terminates_infinite_worker_without_touching_host_services():
    observed = d12_watchdog_probe("MGL5-INF-0588", "normal", {"seed": 588})
    assert observed["artifact"]["timed_out"] is True
    assert observed["artifact"]["terminated"] is True
    assert observed["host_services_mutated"] is False
