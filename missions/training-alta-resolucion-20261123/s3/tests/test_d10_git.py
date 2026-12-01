from __future__ import annotations

from metagente_luna_s4 import controls
from metagente_luna_s4.d10_git_batch import CASES
from metagente_luna_s4.independent_validator import _independent_control_accepts
from metagente_luna_s4.runner import execute


def test_git_initialization_has_three_identical_normal_runs_and_object_oracle():
    assert CASES[0]["case_id"] == "MGL5-INF-0451"
    spec = CASES[0]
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


def test_d10_git_cases_0452_to_0455_have_three_reproducible_runs_and_controls():
    controls._build()
    for spec in CASES:
        number = int(spec["case_id"][-4:])
        if number not in {452, 453, 454, 455}:
            continue
        runs = [
            execute(spec["capability_id"], spec["arguments"], spec["case_id"])
            for _ in range(3)
        ]
        assert all(row["result_status"] == "PASS" for row in runs), (spec["case_id"], runs)
        assert all(row["oracle_result"]["ok"] is True for row in runs)
        stable_fields = {
            "MGL5-INF-0452": ("head_oid", "commit_count", "identity", "worktree_clean"),
            "MGL5-INF-0453": ("before_oid", "after_oid", "current_blob_hex", "commit_count"),
            "MGL5-INF-0454": ("requested_branch", "branch", "branch_exists", "head_oid"),
            "MGL5-INF-0455": ("base_oid", "feature_oid", "head_oid", "head_parents", "merge_base_oid"),
        }[spec["case_id"]]
        snapshots = [{key: row["observed"][key] for key in stable_fields} for row in runs]
        assert snapshots[0] == snapshots[1] == snapshots[2]
        for kind in ("negative", "boundary"):
            item = controls.CONTROLS[spec["case_id"]][kind]
            result = execute(
                item["capability_id"], item["arguments"], spec["case_id"],
                run_kind=kind.upper(),
                control_metadata={
                    "definition": f"{kind.upper()} source control for {spec['case_id']}",
                    "expected_behavior": item["expect"],
                    "source": f"d10_git_batch.py:{spec['case_id']}:{kind}",
                },
            )
            assert result["result_status"] == "PASS", (spec["case_id"], kind, result)
            assert controls.accepts(item["expect"], result["observed"], result["lifecycle_status"])
            assert _independent_control_accepts(item["expect"], result["observed"], result["lifecycle_status"])


def test_d10_git_extended_oracle_rejects_forged_head_and_source_binding():
    from metagente_luna_s3.d10_git_exec import git_probe
    from metagente_luna_s3.d10_git_oracle import git_probe_oracle

    arguments = {"case_id": "MGL5-INF-0454", "variant": "normal", "fixture": {"seed": 454}}
    observed = git_probe(**arguments)
    assert git_probe_oracle(arguments, observed)["ok"] is True
    assert git_probe_oracle(arguments, {**observed, "head_oid": "0" * 40})["ok"] is False
    assert git_probe_oracle({**arguments, "fixture": {"seed": 453}}, observed)["ok"] is False


def test_d10_git_lifecycle_0456_to_0466_three_runs_and_dual_controls():
    controls._build()
    for spec in CASES:
        case_id = spec["case_id"]
        number = int(case_id[-4:])
        if not 456 <= number <= 466:
            continue
        runs = [execute(spec["capability_id"], spec["arguments"], case_id) for _ in range(3)]
        assert all(row["result_status"] == "PASS" for row in runs), (case_id, runs)
        assert all(row["oracle_result"]["ok"] is True for row in runs), (case_id, runs)
        assert runs[0]["observed"] == runs[1]["observed"] == runs[2]["observed"], case_id
        for kind in ("negative", "boundary"):
            item = controls.CONTROLS[case_id][kind]
            result = execute(item["capability_id"], item["arguments"], case_id, run_kind=kind.upper(),
                control_metadata={"definition": f"{kind.upper()} source control for {case_id}",
                                  "expected_behavior": item["expect"],
                                  "source": f"d10_git_batch.py:{case_id}:{kind}"})
            assert result["result_status"] == "PASS", (case_id, kind, result)
            assert controls.accepts(item["expect"], result["observed"], result["lifecycle_status"])
            assert _independent_control_accepts(item["expect"], result["observed"], result["lifecycle_status"])


def test_d10_git_cases_0467_to_0477_three_runs_and_dual_controls():
    controls._build()
    stable_fields = {
        "MGL5-INF-0467": ("signer_email", "signature_valid", "verify_exit_code", "head_oid", "commit_signature_present", "public_key_sha256"),
        "MGL5-INF-0468": ("payload_sha256", "hook_exit_code", "hook_diagnostic", "commit_created", "head_oid"),
        "MGL5-INF-0469": ("ignored_name", "ignored", "tracked_indexed", "tracked_is_ignored", "tracked_modified_visible", "untracked_visible"),
        "MGL5-INF-0470": ("limit_bytes", "within_size", "within_commit_exit_code", "oversize_size", "oversize_commit_exit_code", "payload_size", "commit_exit_code"),
        "MGL5-INF-0471": ("lfs_version", "pointer_present", "pointer_sha256", "payload_sha256", "lfs_push_exit_code", "remote_object_sha256", "clone_pull_exit_code", "recovered_sha256"),
        "MGL5-INF-0472": ("submodule_add_exit_code", "gitmodules_url_present", "gitlink_present", "gitlink_record", "child_head"),
        "MGL5-INF-0473": ("old_oid", "new_oid", "base_gitlink", "current_gitlink", "submodule_head", "update_exit_code"),
        "MGL5-INF-0474": ("old_commit_oid", "follow_commits", "source_commit_found", "similarity_summary"),
        "MGL5-INF-0475": ("blame_exit_code", "blame_commits", "commit_types", "first_oid"),
        "MGL5-INF-0476": ("target_oid", "corrupted", "corrupt_file_sha256", "fsck_exit_code", "fsck_detected_corruption"),
        "MGL5-INF-0477": ("is_shallow_initially", "shallow_commit_count", "old_commit_visible_before", "old_commit_visible_after", "deepen_exit_code", "old_commit_oid", "latest_commit_oid"),
    }
    for spec in CASES:
        case_id = spec["case_id"]
        number = int(case_id[-4:])
        if not 467 <= number <= 477:
            continue
        runs = [execute(spec["capability_id"], spec["arguments"], case_id) for _ in range(3)]
        assert all(row["result_status"] == "PASS" for row in runs), (case_id, runs)
        assert all(row["oracle_result"]["ok"] is True for row in runs), (case_id, runs)
        fields = stable_fields[case_id]
        snapshots = [{key: row["observed"].get(key) for key in fields} for row in runs]
        assert snapshots[0] == snapshots[1] == snapshots[2], (case_id, snapshots)
        for kind in ("negative", "boundary"):
            item = controls.CONTROLS[case_id][kind]
            result = execute(item["capability_id"], item["arguments"], case_id, run_kind=kind.upper(),
                control_metadata={"definition": f"{kind.upper()} source control for {case_id}",
                                  "expected_behavior": item["expect"],
                                  "source": f"d10_git_batch.py:{case_id}:{kind}"})
            assert result["result_status"] == "PASS", (case_id, kind, result)
            assert controls.accepts(item["expect"], result["observed"], result["lifecycle_status"])
            assert _independent_control_accepts(item["expect"], result["observed"], result["lifecycle_status"])


def test_d10_git_remote_cases_0478_to_0480_three_runs_and_dual_controls():
    controls._build()
    stable = {
        "MGL5-INF-0478": ("source_refs", "mirror_refs", "refs_equal", "mirror_mode", "source_object_count", "mirror_object_count", "object_ids_equal"),
        "MGL5-INF-0479": ("local_head_before", "local_head_after_fetch", "tracking_after_fetch", "local_head_after_pull", "remote_oid", "fetch_integrated", "pull_integrated"),
        "MGL5-INF-0480": ("push_exit_code", "push_rejected", "policy_diagnostic", "remote_before", "remote_after", "remote_unchanged"),
    }
    for spec in CASES:
        case_id = spec["case_id"]
        if not 478 <= int(case_id[-4:]) <= 480:
            continue
        runs = [execute(spec["capability_id"], spec["arguments"], case_id) for _ in range(3)]
        assert all(item["result_status"] == "PASS" and item["oracle_result"]["ok"] is True for item in runs), (case_id, runs)
        snapshots = [{key: item["observed"].get(key) for key in stable[case_id]} for item in runs]
        assert snapshots[0] == snapshots[1] == snapshots[2], (case_id, snapshots)
        for kind in ("negative", "boundary"):
            control = controls.CONTROLS[case_id][kind]
            result = execute(control["capability_id"], control["arguments"], case_id, run_kind=kind.upper(),
                control_metadata={"definition": f"{kind.upper()} source control for {case_id}",
                                  "expected_behavior": control["expect"], "source": f"d10_git_batch.py:{case_id}:{kind}"})
            assert result["result_status"] == "PASS", (case_id, kind, result)
            assert controls.accepts(control["expect"], result["observed"], result["lifecycle_status"])
            assert _independent_control_accepts(control["expect"], result["observed"], result["lifecycle_status"])
