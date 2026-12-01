"""Independent adjudicator for source-bound D10 Git governance cases INF-0481..0500."""
from __future__ import annotations

PR_PATHS = [
    "missions/training-alta-resolucion-20261123/s3/reports/C05_PENDING_OBLIGATION_LEDGER_20261201.json",
    "missions/training-alta-resolucion-20261123/s3/scripts/build_c05_candidate_authoring_queue.py",
    "missions/training-alta-resolucion-20261123/s3/tests/test_c05_candidate_authoring_queue.py",
]
PR_HEAD = "27169e591316a6330bdd43e8acc13ff031a8f17c"
PR_BASE = "871963958bdbac915650b5629bc7f1c5b7a04d37"

def git_advanced_oracle(arguments: dict, observed: dict) -> dict:
    case_id = arguments.get("case_id")
    variant = arguments.get("variant")
    fixture = arguments.get("fixture") or {}
    if not isinstance(observed, dict) or observed.get("case_id") != case_id or observed.get("variant") != variant:
        return {"ok": False, "method": "case-and-variant binding"}
    try:
        number = int(case_id[-4:])
    except (TypeError, ValueError, AttributeError):
        return {"ok": False, "method": "source case identifier"}
    if not 481 <= number <= 500 or fixture.get("seed") != number or observed.get("seed") != number:
        return {"ok": False, "method": "source ID and deterministic seed"}
    if observed.get("external_network_used") is not False or observed.get("real_repository_mutated") is not False:
        return {"ok": False, "method": "disposable fixture isolation"}
    if observed.get("fixture_is_disposable") is not True:
        return {"ok": False, "method": "fixture lifecycle"}

    if number == 481:
        if variant == "boundary":
            ok = (observed.get("approval_present") is True and observed.get("push_exit_code") == 0
                  and observed.get("remote_unchanged") is False and observed.get("remote_oid_after") != observed.get("base_oid"))
        else:
            ok = (observed.get("approval_present") is False and observed.get("push_rejected") is True
                  and observed.get("push_exit_code") != 0 and observed.get("policy_diagnostic") is True
                  and observed.get("remote_unchanged") is True and observed.get("remote_oid_after") == observed.get("base_oid")
                  and observed.get("force_attempt") is (variant == "negative"))
        return {"ok": bool(ok), "method": "bare Git pre-receive protected-ref policy and remote ref immutability"}

    if number == 482:
        if variant == "negative":
            ok = (observed.get("head_sha") == "0" * 40 and observed.get("changed_paths") == []
                  and observed.get("fixture_read_only") is True and observed.get("write_operations") == 0)
        else:
            paths = PR_PATHS[:1] if variant == "boundary" else PR_PATHS
            ok = (observed.get("pr_number") == 231 and observed.get("title") == "Persist C05 mandatory pending-case execution ledger"
                  and observed.get("state") == "open" and observed.get("base") == "main"
                  and observed.get("base_sha") == PR_BASE and observed.get("head") == "work/c05-pending-obligation-20261201"
                  and observed.get("head_sha") == PR_HEAD and observed.get("changed_paths") == paths
                  and observed.get("changed_file_count") == len(paths) and observed.get("description_present") is True
                  and "C05_CASE=MGL5-INF-0482" in observed.get("description_excerpt", "")
                  and "changed-file inventory are read-only evidence" in observed.get("description_excerpt", "")
                  and observed.get("fixture_read_only") is True and observed.get("write_operations") == 0)
        return {"ok": bool(ok), "method": "pinned read-only GitHub PR #231 metadata, base/head and changed-file set"}

    if number == 483:
        if variant == "boundary":
            ok = (observed.get("approvals") == 1 and observed.get("merge_exit_code") == 0
                  and observed.get("merge_blocked") is False and observed.get("merge_created") is True)
        else:
            ok = (observed.get("approvals") < 1 and observed.get("merge_exit_code") != 0
                  and observed.get("merge_blocked") is True and observed.get("merge_created") is False
                  and observed.get("head_after") == observed.get("base_oid"))
        return {"ok": bool(ok), "method": "local merge authorization threshold and HEAD identity"}

    if number == 484:
        expected = [] if variant == "negative" else ["@security", "@owner"]
        ok = (observed.get("required_owners") == expected and observed.get("review_requested") is bool(expected)
              and observed.get("codeowners_path") == ".github/CODEOWNERS")
        return {"ok": bool(ok), "method": "CODEOWNERS pattern-to-path owner resolution"}

    if number == 485:
        expected_state = "failure" if variant == "normal" else "unknown" if variant == "negative" else "success"
        ok = (observed.get("check_state") == expected_state and observed.get("fail_closed") is True
              and observed.get("merge_blocked") is (variant != "boundary")
              and observed.get("merge_allowed") is (variant == "boundary")
              and observed.get("pipeline_exit_code") == (1 if variant == "normal" else None if variant == "negative" else 0))
        return {"ok": bool(ok), "method": "required CI check status and fail-closed merge gate"}

    if number == 486:
        ok = (observed.get("run_count") == 2 and observed.get("first_cache_hit") is False
              and observed.get("second_cache_hit") is True
              and observed.get("outputs_equal") is (variant != "negative")
              and (variant == "negative" or observed.get("first_output_sha256") == observed.get("second_output_sha256")))
        return {"ok": bool(ok), "method": "locked dependency cache key and independent output digest equality"}

    if number == 487:
        ok = (observed.get("artifacts_equal") is (variant != "negative")
              and (observed.get("runner_a_sha256") == observed.get("runner_b_sha256")) is (variant != "negative")
              and observed.get("environment_differences_documented") is (variant != "negative"))
        return {"ok": bool(ok), "method": "deterministic archive byte and SHA-256 comparison across runner fixtures"}

    if number == 488:
        writes = observed.get("write_permissions")
        ok = (writes == (["contents"] if variant == "negative" else [])
              and observed.get("least_privilege") is (variant != "negative")
              and observed.get("unnecessary_write") is (variant == "negative"))
        return {"ok": bool(ok), "method": "workflow permission scope and write-privilege inspection"}

    if number == 489:
        ok = (observed.get("secret_is_fake") is True and observed.get("secret_in_logs") is False
              and observed.get("unauthorized_access_denied") is (variant != "negative")
              and observed.get("secret_present_in_unauthorized_job") is (variant == "negative")
              and observed.get("secret_present_in_authorized_job") is (variant != "boundary"))
        return {"ok": bool(ok), "method": "synthetic secret masking and authorized/unauthorized process environment separation"}

    if number == 490:
        expected = variant != "negative"
        ok = (observed.get("old_version") == "1.0.0" and observed.get("diff_present") is True
              and observed.get("changelog_present") is expected and observed.get("test_present") is expected
              and observed.get("update_traceable") is expected)
        return {"ok": bool(ok), "method": "dependency version diff, changelog and regression-test trace consistency"}

    if number == 491:
        expected = variant != "negative"
        ok = (observed.get("tag_annotated") is True and observed.get("release_matches_tested_commit") is expected
              and observed.get("tag_target_oid") == (observed.get("tested_commit_oid") if expected else observed.get("tag_target_oid"))
              and observed.get("artifact_commit_oid") == observed.get("tested_commit_oid")
              and bool(observed.get("artifact_sha256")) and bool(observed.get("tag_name")))
        return {"ok": bool(ok), "method": "annotated release tag target versus tested commit object and artifact digest"}

    if number == 492:
        titles = observed.get("commit_titles") or []
        entries = observed.get("changelog_entries") or []
        ok = (observed.get("range") == "v1.0.0..v1.1.0" and bool(titles)
              and (set(titles) == set(entries)) is (variant != "negative")
              and observed.get("all_commits_listed") is (variant != "negative")
              and (len(titles) == 1 if variant == "boundary" else len(titles) == 2))
        return {"ok": bool(ok), "method": "Git tag-range commit subject enumeration versus changelog entries"}

    if number == 493:
        expected = {"A", "B"} if variant == "normal" else set() if variant == "negative" else {"A"}
        selected = set(observed.get("selected_tests") or [])
        skipped = set(observed.get("unrelated_skipped") or [])
        ok = (selected == expected and skipped == {"A", "B", "C"} - expected
              and observed.get("scope_complete") is True
              and all(reason == "outside dependency closure" for reason in (observed.get("skip_reasons") or {}).values()))
        return {"ok": bool(ok), "method": "monorepo dependency-closure selection and explicit skipped-package rationale"}

    if number == 494:
        expected = {"src/a.py", "lib/b.py", "tests/c.py"} if variant == "normal" else set() if variant == "negative" else {"src/a.py"}
        ok = (set(observed.get("matches") or []) == expected and observed.get("match_count") == len(expected)
              and observed.get("symbol") == "C05_TARGET")
        return {"ok": bool(ok), "method": "tracked repository symbol search completeness over source, library and tests"}

    if number == 495:
        changed = variant != "negative"
        ok = (observed.get("blob_changed") is changed and observed.get("binary_detected") is changed
              and observed.get("text_interpretation_attempted") is False
              and (changed is False or observed.get("old_blob_oid") != observed.get("new_blob_oid")))
        return {"ok": bool(ok), "method": "Git binary numstat marker and blob object identity comparison"}

    if number == 496:
        expected = variant != "negative"
        ok = (observed.get("sparse_path") == ("packages/a" if expected else "packages/missing")
              and observed.get("selected_path_present") is expected and observed.get("excluded_path_absent") is True
              and observed.get("checkout_scope_declared") is expected and observed.get("checkout_exit_code") == 0)
        return {"ok": bool(ok), "method": "sparse-checkout path inclusion/exclusion and declared local scope"}

    if number == 497:
        if variant == "negative":
            ok = (observed.get("worktree_add_exit_code") != 0 and observed.get("second_worktree_exists") is False
                  and observed.get("parallel_branch_exists") is True and observed.get("two_worktrees_registered") is False)
        else:
            ok = (observed.get("worktree_add_exit_code") == 0 and observed.get("second_worktree_exists") is True
                  and observed.get("parallel_branch_exists") is True and observed.get("two_worktrees_registered") is True
                  and observed.get("second_head") is not None)
        return {"ok": bool(ok), "method": "Git linked-worktree registration, branch and HEAD separation"}

    if number == 498:
        if variant == "negative":
            ok = (observed.get("reflog_contains_lost_commit") is True and observed.get("recovery_branch_exit_code") != 0
                  and observed.get("recovery_branch_oid") is None)
        else:
            ok = (observed.get("reflog_contains_lost_commit") is True and observed.get("reset_exit_code") == 0
                  and observed.get("recovery_branch_exit_code") == 0
                  and observed.get("recovery_branch_oid") == observed.get("lost_oid")
                  and observed.get("recovered_content") == "recover me\n")
        return {"ok": bool(ok), "method": "reflog object lookup and recovered branch/content identity"}

    if number == 499:
        expected = variant != "negative"
        ok = (observed.get("commit_present") is True and observed.get("diff_has_change") is True
              and observed.get("review_matches_commit") is expected and observed.get("audit_complete") is expected
              and observed.get("change_oid") is not None and observed.get("base_oid") is not None)
        return {"ok": bool(ok), "method": "historical Git commit metadata, critical-file diff and matching review record"}

    if number == 500:
        expected = variant != "negative"
        ok = (observed.get("ci_passed") is expected and observed.get("review_approved") is True
              and observed.get("merge_attempted") is expected and observed.get("release_tag_exists") is expected
              and observed.get("release_matches_approved_commit") is expected
              and (observed.get("release_commit_oid") == observed.get("candidate_oid")) is expected
              and (bool(observed.get("artifact_sha256")) is expected))
        return {"ok": bool(ok), "method": "end-to-end local branch, commit, CI, review, merge, tag and release digest chain"}

    return {"ok": False, "method": "unsupported source case"}
