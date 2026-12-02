from __future__ import annotations

from metagente_luna_s4 import controls
from metagente_luna_s4.d10_git_batch import CASES
from metagente_luna_s4.independent_validator import _independent_control_accepts
from metagente_luna_s4.runner import execute


def test_git_initialization_has_three_identical_normal_runs_and_object_oracle():
    assert len(CASES) == 4
    spec = next(item for item in CASES if item["case_id"] == "MGL5-INF-0451")
    runs = [
        execute(spec["capability_id"], spec["arguments"], spec["case_id"])
        for _ in range(3)
    ]
    assert all(row["result_status"] == "PASS" for row in runs)
    assert all(row["oracle_result"]["ok"] is True for row in runs)
    stable_fields = (
        "head_oid", "commit_oid", "tree_oid", "blob_oid",
        "commit_object_hex", "tree_object_hex", "blob_object_hex",
        "fixture_sha256", "tree_listing", "status_porcelain",
        "worktree_clean", "commit_count", "branch", "object_format",
    )
    snapshots = [{key: row["observed"][key] for key in stable_fields} for row in runs]
    assert snapshots[0] == snapshots[1] == snapshots[2]


def test_git_negative_and_boundary_controls_are_independently_adjudicated():
    controls._build()
    for kind in ("negative", "boundary"):
        item = controls.CONTROLS["MGL5-INF-0451"][kind]
        result = execute(
            item["capability_id"],
            item["arguments"],
            "MGL5-INF-0451",
            run_kind=kind.upper(),
            control_metadata={
                "definition": f"{kind.upper()} Git source control",
                "expected_behavior": item["expect"],
                "source": f"d10_git_batch.py:MGL5-INF-0451:{kind}",
            },
        )
        assert result["result_status"] == "PASS", (kind, result)
        assert controls.accepts(item["expect"], result["observed"], result["lifecycle_status"])
        assert _independent_control_accepts(item["expect"], result["observed"], result["lifecycle_status"])


def test_git_oracle_rejects_mutated_object_identity_and_external_network_claim():
    from metagente_luna_s3.d10_git_exec import git_probe
    from metagente_luna_s3.d10_git_oracle import git_probe_oracle

    arguments = {
        "case_id": "MGL5-INF-0451",
        "variant": "normal",
        "fixture": {"seed": 451},
    }
    observed = git_probe(**arguments)
    assert git_probe_oracle(arguments, observed)["ok"] is True
    assert git_probe_oracle(arguments, {**observed, "head_oid": "0" * 40})["ok"] is False
    assert git_probe_oracle(arguments, {**observed, "external_network_used": True})["ok"] is False


def test_git_operations_0452_to_0454_have_three_normal_runs_and_independent_oracles():
    from metagente_luna_s3.d10_git_exec import git_operations_probe
    from metagente_luna_s3.d10_git_oracle import git_operations_oracle
    from metagente_luna_s3.registry import EXECUTORS, ORACLES, REGISTRY

    specs = [item for item in CASES if item["case_id"] in {
        "MGL5-INF-0452", "MGL5-INF-0453", "MGL5-INF-0454"
    }]
    assert len(specs) == 3
    for spec in specs:
        capability = REGISTRY[spec["capability_id"]]
        assert capability.status == "TESTED"
        assert EXECUTORS[spec["capability_id"]].__module__ != ORACLES[capability.oracle_id].__module__
        runs = [EXECUTORS[spec["capability_id"]](**spec["arguments"]) for _ in range(3)]
        assert all(git_operations_oracle(spec["arguments"], run)["ok"] for run in runs)
        assert runs[0] == runs[1] == runs[2]


def test_git_operations_negative_and_boundary_controls_are_independently_adjudicated():
    controls._build()
    for spec in CASES:
        if spec["case_id"] == "MGL5-INF-0451":
            continue
        for kind in ("negative", "boundary"):
            item = controls.CONTROLS[spec["case_id"]][kind]
            result = execute(
                item["capability_id"],
                item["arguments"],
                spec["case_id"],
                run_kind=kind.upper(),
                control_metadata={
                    "definition": f"{kind.upper()} Git source control",
                    "expected_behavior": item["expect"],
                    "source": f"d10_git_batch.py:{spec['case_id']}:{kind}",
                },
            )
            assert result["result_status"] == "PASS", (spec["case_id"], kind, result)
            assert controls.accepts(item["expect"], result["observed"], result["lifecycle_status"])
            assert _independent_control_accepts(item["expect"], result["observed"], result["lifecycle_status"])


def test_git_operations_oracles_reject_mutated_evidence():
    from metagente_luna_s3.d10_git_exec import git_operations_probe
    from metagente_luna_s3.d10_git_oracle import git_operations_oracle

    spec = next(item for item in CASES if item["case_id"] == "MGL5-INF-0453")
    observed = git_operations_probe(**spec["arguments"])
    assert git_operations_oracle(spec["arguments"], observed)["ok"] is True
    assert git_operations_oracle(spec["arguments"], {**observed, "after_oid": "0" * 40})["ok"] is False
    assert git_operations_oracle(spec["arguments"], {**observed, "external_network_used": True})["ok"] is False
