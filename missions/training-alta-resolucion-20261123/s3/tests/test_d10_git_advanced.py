from __future__ import annotations

from metagente_luna_s4.d10_git_batch import CASES
from metagente_luna_s4 import controls
from metagente_luna_s4.independent_validator import _independent_control_accepts
from metagente_luna_s4.runner import execute


STABLE_FIELDS = {
    "MGL5-INF-0481": ("base_oid", "approval_present", "push_exit_code", "remote_oid_after", "remote_unchanged"),
    "MGL5-INF-0482": ("pr_number", "base", "base_sha", "head", "head_sha", "changed_paths", "metadata_sha256"),
    "MGL5-INF-0483": ("base_oid", "feature_oid", "approvals", "merge_exit_code", "head_after", "merge_created"),
    "MGL5-INF-0484": ("target_path", "required_owners", "review_requested", "codeowners_sha256"),
    "MGL5-INF-0485": ("pipeline_exit_code", "check_state", "merge_allowed", "merge_blocked"),
    "MGL5-INF-0486": ("lock_sha256", "first_output_sha256", "second_output_sha256", "outputs_equal"),
    "MGL5-INF-0487": ("runner_a_sha256", "runner_b_sha256", "artifacts_equal"),
    "MGL5-INF-0488": ("permissions", "write_permissions", "least_privilege"),
    "MGL5-INF-0489": ("secret_present_in_authorized_job", "secret_present_in_unauthorized_job", "secret_in_logs"),
    "MGL5-INF-0490": ("old_version", "new_version", "diff_sha256", "update_traceable"),
    "MGL5-INF-0491": ("tested_commit_oid", "tag_target_oid", "tag_name", "artifact_sha256"),
    "MGL5-INF-0492": ("commit_titles", "changelog_entries", "all_commits_listed"),
    "MGL5-INF-0493": ("changed_paths", "selected_tests", "unrelated_skipped", "scope_complete"),
    "MGL5-INF-0494": ("matches", "match_count", "tracked_paths"),
    "MGL5-INF-0495": ("old_blob_oid", "new_blob_oid", "numstat", "binary_detected"),
    "MGL5-INF-0496": ("sparse_path", "selected_path_present", "excluded_path_absent", "checkout_scope_declared"),
    "MGL5-INF-0497": ("base_oid", "worktree_add_exit_code", "second_head", "main_head", "parallel_branch_exists"),
    "MGL5-INF-0498": ("lost_oid", "reflog_contains_lost_commit", "recovery_branch_exit_code", "recovery_branch_oid", "recovered_content"),
    "MGL5-INF-0499": ("base_oid", "change_oid", "commit_present", "diff_has_change", "review_matches_commit", "audit_complete"),
    "MGL5-INF-0500": ("base_oid", "candidate_oid", "ci_exit_code", "merge_attempted", "release_commit_oid", "release_tag_exists", "artifact_sha256"),
}


def test_d10_git_governance_0481_to_0500_three_normal_runs_and_dual_controls():
    controls._build()
    specs = [item for item in CASES if 481 <= int(item["case_id"][-4:]) <= 500]
    assert len(specs) == 20
    assert [item["case_id"] for item in specs] == [f"MGL5-INF-{number:04d}" for number in range(481, 501)]

    for spec in specs:
        case_id = spec["case_id"]
        runs = [
            execute(spec["capability_id"], spec["arguments"], case_id)
            for _ in range(3)
        ]
        assert all(row["result_status"] == "PASS" for row in runs), (case_id, runs)
        assert all(row["oracle_result"]["ok"] is True for row in runs), (case_id, runs)
        fields = STABLE_FIELDS[case_id]
        snapshots = [{key: row["observed"].get(key) for key in fields} for row in runs]
        assert snapshots[0] == snapshots[1] == snapshots[2], (case_id, snapshots)

        for kind in ("negative", "boundary"):
            item = controls.CONTROLS[case_id][kind]
            result = execute(
                item["capability_id"], item["arguments"], case_id,
                run_kind=kind.upper(),
                control_metadata={
                    "definition": f"{kind.upper()} source control for {case_id}",
                    "expected_behavior": item["expect"],
                    "source": f"d10_git_advanced_batch.py:{case_id}:{kind}",
                },
            )
            assert result["result_status"] == "PASS", (case_id, kind, result)
            assert controls.accepts(item["expect"], result["observed"], result["lifecycle_status"]), (case_id, kind)
            assert _independent_control_accepts(item["expect"], result["observed"], result["lifecycle_status"]), (case_id, kind)


def test_d10_git_advanced_rejects_unbound_case_seed_and_unknown_ids():
    from metagente_luna_s3.d10_git_advanced_exec import git_advanced_probe

    assert git_advanced_probe("MGL5-INF-0481", "normal", {"seed": 480})["rejected"] is True
    assert git_advanced_probe("MGL5-INF-0501", "normal", {"seed": 501})["rejected"] is True
    assert git_advanced_probe("MGL5-INF-0481", "normal", {"seed": 481})["fixture_is_disposable"] is True
