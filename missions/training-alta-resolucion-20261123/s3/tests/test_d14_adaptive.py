from __future__ import annotations

import copy

from metagente_luna_s3.d14_adaptive_exec import d14_adaptive_probe
from metagente_luna_s3.d14_adaptive_oracle import d14_adaptive_oracle
from metagente_luna_s4.controls import CONTROLS, _build, accepts
from metagente_luna_s4.d14_adaptive_batch import CASES
from metagente_luna_s4.independent_validator import (
    _independent_control_accepts,
    d14_adaptive_dispatch_ready,
)
from metagente_luna_s4.runner import execute


def test_d14_adaptive_0671_to_0680_normal_runs_and_dual_controls():
    _build()
    assert len(CASES) == 10
    assert [item["case_id"] for item in CASES] == [
        f"MGL5-INF-{number:04d}" for number in range(671, 681)
    ]
    assert d14_adaptive_dispatch_ready() is True

    for spec in CASES:
        case_id = spec["case_id"]
        runs = [execute(spec["capability_id"], spec["arguments"], case_id) for _ in range(3)]
        assert all(row["result_status"] == "PASS" for row in runs), (case_id, runs)
        assert all(row["oracle_result"]["ok"] is True for row in runs)
        assert runs[0]["observed"]["artifact"] == runs[1]["observed"]["artifact"] == runs[2]["observed"]["artifact"]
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
                    "source": f"d14_adaptive_batch.py:{case_id}:{kind}",
                },
            )
            assert result["result_status"] == "PASS", (case_id, kind, result)
            assert accepts(control["expect"], result["observed"], result["lifecycle_status"])
            assert _independent_control_accepts(
                control["expect"], result["observed"], result["lifecycle_status"]
            )


def test_d14_adaptive_oracle_rejects_tampering_and_unbound_identifiers():
    spec = CASES[0]
    observed = d14_adaptive_probe(
        spec["arguments"]["case_id"],
        "normal",
        spec["arguments"]["fixture"],
        expected_case_id=spec["arguments"]["case_id"],
    )
    assert d14_adaptive_oracle(spec["arguments"], observed)["ok"] is True
    tampered = copy.deepcopy(observed)
    tampered["artifact_sha256"] = "0" * 64
    assert d14_adaptive_oracle(spec["arguments"], tampered)["ok"] is False
    wrong = d14_adaptive_probe(
        "MGL5-INF-0670", "normal", {"seed": 671}, expected_case_id="MGL5-INF-0671"
    )
    assert wrong.get("rejected") is True


def test_d14_adaptive_specific_contracts_are_explicit():
    learning = d14_adaptive_probe(
        "MGL5-INF-0671", "normal", {"seed": 671}, expected_case_id="MGL5-INF-0671"
    )["artifact"]
    bandit = d14_adaptive_probe(
        "MGL5-INF-0674", "normal", {"seed": 674}, expected_case_id="MGL5-INF-0674"
    )["artifact"]
    policy = d14_adaptive_probe(
        "MGL5-INF-0676", "normal", {"seed": 676}, expected_case_id="MGL5-INF-0676"
    )["artifact"]
    corrupt = d14_adaptive_probe(
        "MGL5-INF-0680", "negative", {"seed": 680}, expected_case_id="MGL5-INF-0680"
    )["artifact"]
    assert learning["selection_source"] == "VALIDATION"
    assert learning["test_used_for_selection"] is False
    assert bandit["regime_change_detected"] is True
    assert bandit["adaptation_delay"] <= 2
    bandit_negative = d14_adaptive_probe("MGL5-INF-0674", "negative", {"seed": 674}, expected_case_id="MGL5-INF-0674")["artifact"]
    regime_negative = d14_adaptive_probe("MGL5-INF-0675", "negative", {"seed": 675}, expected_case_id="MGL5-INF-0675")["artifact"]
    assert bandit_negative["selected_arms"] == ["A"] * 16
    assert bandit_negative["adaptation_failure_detected"] is True
    assert regime_negative["within_preregistered_delay"] is False
    assert policy["policy_mean_return"] > policy["best_fixed_mean_return"]
    assert corrupt["deployment_gate_closed"] is True
    assert corrupt["candidate_enabled"] is False
