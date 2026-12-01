from __future__ import annotations

import json

from metagente_luna_s3.d13_science_exec import d13_science_probe
from metagente_luna_s3.d13_science_oracle import d13_science_oracle
from metagente_luna_s4.controls import CONTROLS, _build, accepts
from metagente_luna_s4.d13_science_batch import CASES
from metagente_luna_s4.independent_validator import (
    _independent_control_accepts,
    d13_science_dispatch_ready,
)
from metagente_luna_s4.runner import execute


def test_d13_science_0641_to_0650_normal_runs_and_dual_controls():
    _build()
    assert len(CASES) == 10
    assert [item["case_id"] for item in CASES] == [
        f"MGL5-INF-{number:04d}" for number in range(641, 651)
    ]
    assert d13_science_dispatch_ready() is True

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
                    "source": f"d13_science_batch.py:{case_id}:{kind}",
                },
            )
            assert result["lifecycle_status"] in {"EXECUTED", "FAIL"}, (case_id, kind, result)
            assert accepts(control["expect"], result["observed"], result["lifecycle_status"]), (case_id, kind, result)
            assert _independent_control_accepts(
                control["expect"], result["observed"], result["lifecycle_status"]
            ), (case_id, kind, result)


def test_d13_science_primary_oracle_rejects_tampered_artifacts_and_unbound_cases():
    spec = CASES[0]
    observed = d13_science_probe(**spec["arguments"])
    assert d13_science_oracle(spec["arguments"], observed)["ok"] is True
    tampered = dict(observed)
    tampered["artifact_sha256"] = "0" * 64
    assert d13_science_oracle(spec["arguments"], tampered)["ok"] is False
    assert d13_science_probe("MGL5-INF-0640", "normal", {"seed": 641}).get("rejected") is True
    assert d13_science_probe("MGL5-INF-0641", "normal", {"seed": 642}).get("rejected") is True


def test_gradient_checker_detects_injected_derivative_error():
    bad = d13_science_probe("MGL5-INF-0645", "negative", {"seed": 645})
    good = d13_science_probe("MGL5-INF-0645", "boundary", {"seed": 645})
    assert bad["artifact"]["within_tolerance"] is False
    assert good["artifact"]["within_tolerance"] is True


def test_closed_system_mass_and_symplectic_energy_controls_are_measured():
    mass_bad = d13_science_probe("MGL5-INF-0647", "negative", {"seed": 647})
    mass_good = d13_science_probe("MGL5-INF-0647", "boundary", {"seed": 647})
    energy_bad = d13_science_probe("MGL5-INF-0648", "negative", {"seed": 648})
    energy_good = d13_science_probe("MGL5-INF-0648", "boundary", {"seed": 648})
    assert mass_bad["artifact"]["max_mass_drift"] > 1e-10
    assert mass_good["artifact"]["max_mass_drift"] <= 1e-10
    assert energy_bad["artifact"]["bounded_drift"] is False
    assert energy_good["artifact"]["bounded_drift"] is True


def test_scientific_audit_rejects_a_tampered_transform_chain():
    bad = d13_science_probe("MGL5-INF-0650", "negative", {"seed": 650})
    good = d13_science_probe("MGL5-INF-0650", "boundary", {"seed": 650})
    assert bad["artifact"]["tampering_detected"] is True
    assert bad["artifact"]["reproducible_chain"] is False
    assert good["artifact"]["reproducible_chain"] is True
