"""Independent Git object and worktree oracle for INF-0451."""
from __future__ import annotations

import hashlib
import json


def _git_oid(kind: str, data: bytes) -> str:
    header = f"{kind} {len(data)}\0".encode("ascii")
    return hashlib.sha1(header + data).hexdigest()


def _tree_entries(raw: bytes) -> list[tuple[str, str, str]]:
    entries = []
    offset = 0
    while offset < len(raw):
        space = raw.find(b" ", offset)
        nul = raw.find(b"\0", space + 1)
        if space < 0 or nul < 0 or nul + 21 > len(raw):
            raise ValueError("malformed Git tree object")
        mode = raw[offset:space].decode("ascii")
        name = raw[space + 1:nul].decode("utf-8")
        oid = raw[nul + 1:nul + 21].hex()
        entries.append((mode, name, oid))
        offset = nul + 21
    return entries


def git_probe_oracle(arguments: dict, observed: dict) -> dict:
    case_id = arguments.get("case_id")
    variant = arguments.get("variant")
    if case_id != "MGL5-INF-0451" or observed.get("case_id") != case_id or observed.get("variant") != variant:
        return {"ok": False, "method": "source case and variant binding"}
    if observed.get("external_network_used") is not False or observed.get("repo_initialized") is not True:
        return {"ok": False, "method": "local fixture isolation"}
    try:
        commit_data = bytes.fromhex(observed["commit_object_hex"])
        tree_data = bytes.fromhex(observed["tree_object_hex"])
        blob_data = bytes.fromhex(observed["blob_object_hex"])
        committed_readme = bytes.fromhex(observed["committed_readme_hex"])
        working_readme = bytes.fromhex(observed["working_readme_hex"])
        entries = _tree_entries(tree_data)
    except (ValueError, KeyError, TypeError):
        return {"ok": False, "method": "independent Git object decoding"}
    commit_oid = _git_oid("commit", commit_data)
    tree_oid = _git_oid("tree", tree_data)
    blob_oid = _git_oid("blob", blob_data)
    commit_lines = commit_data.decode("utf-8", errors="strict").splitlines()
    tree_lines = [line for line in commit_lines if line.startswith("tree ")]
    expected_content = b"" if variant == "boundary" else b"# MGL5-INF-0451\n"
    expected_working = b"# modified after commit\n" if variant == "negative" else expected_content
    status = observed.get("status_porcelain", "")
    clean = observed.get("worktree_clean") is True
    command_results = observed.get("command_results", {})
    commands_ok = bool(command_results) and all(item.get("exit_code") == 0 for item in command_results.values())
    ok = (
        observed.get("inside_work_tree") == "true"
        and observed.get("branch") == "main"
        and observed.get("object_format") == "sha1"
        and observed.get("head_oid") == observed.get("commit_oid") == commit_oid
        and len(tree_lines) == 1
        and tree_lines[0] == f"tree {tree_oid}"
        and observed.get("tree_oid") == tree_oid
        and observed.get("blob_oid") == blob_oid
        and entries == [("100644", "README.md", blob_oid)]
        and committed_readme == blob_data == expected_content
        and working_readme == expected_working
        and observed.get("fixture_sha256") == hashlib.sha256(expected_content).hexdigest()
        and observed.get("tree_listing", "").endswith("\tREADME.md")
        and observed.get("commit_count") == 1
        and observed.get("readme_present") is True
        and commands_ok
        and (
            (variant == "negative" and not clean and bool(status.strip()))
            or (variant in {"normal", "boundary"} and clean and status == "")
        )
    )
    return {
        "ok": bool(ok),
        "method": "independent Git SHA-1 object rehash, commit/tree/blob graph validation, and worktree-status check",
        "commit_oid_recomputed": commit_oid,
        "tree_oid_recomputed": tree_oid,
        "blob_oid_recomputed": blob_oid,
    }


def _git_extended_oracle(arguments: dict, observed: dict) -> dict:
    case_id = arguments.get("case_id")
    variant = arguments.get("variant")
    if (case_id not in {f"MGL5-INF-{number:04d}" for number in range(452, 481)}
            or not isinstance(arguments.get("fixture"), dict)
            or arguments["fixture"].get("seed") != int(case_id[-4:])
            or observed.get("case_id") != case_id or observed.get("variant") != variant
            or observed.get("seed") != int(case_id[-4:])
            or observed.get("external_network_used") is not False
            or observed.get("repo_initialized") is not True):
        return {"ok": False, "method": "source identity and isolated fixture binding"}
    commands = observed.get("command_results")
    if not isinstance(commands, dict) or not commands:
        return {"ok": False, "method": "command evidence missing"}

    def successful(*names: str) -> bool:
        return all(name in commands and commands[name].get("exit_code") == 0 for name in names)

    if case_id == "MGL5-INF-0452":
        if variant == "negative":
            ok = (observed.get("rejected") is True and observed.get("commit_exit_code", 0) != 0
                  and observed.get("head_oid") is None and observed.get("commit_count") == 0
                  and observed.get("worktree_clean") is False)
        else:
            identity = observed.get("identity") or {}
            expected = (("A", "a@b.invalid") if variant == "boundary"
                        else ("C05 Identity", "identity@example.invalid"))
            ok = (successful("init", "config_name", "config_email", "add_identity", "commit_identity", "identity")
                  and observed.get("rejected") is False and observed.get("head_oid")
                  and observed.get("commit_count") == 1 and observed.get("worktree_clean") is True
                  and (identity.get("author_name"), identity.get("author_email")) == expected
                  and (identity.get("committer_name"), identity.get("committer_email")) == expected
                  and identity.get("author_date", "").startswith("2000-01-01T00:00:00")
                  and identity.get("committer_date", "").startswith("2000-01-01T00:00:00")
                  and identity.get("subject") == "Identity 0452")
        return {"ok": bool(ok), "method": "Git commit identity, author/committer metadata, timestamps and command evidence"}

    if case_id == "MGL5-INF-0453":
        try:
            before_data = bytes.fromhex(observed["before_object_hex"])
            after_data = bytes.fromhex(observed["after_object_hex"])
            blob_data = bytes.fromhex(observed["current_blob_hex"])
        except (ValueError, KeyError, TypeError):
            return {"ok": False, "method": "Git commit/blob object decoding"}
        before_oid = _git_oid("commit", before_data)
        after_oid = _git_oid("commit", after_data)
        valid = (observed.get("before_oid") == before_oid and observed.get("after_oid") == after_oid
                 and observed.get("fixture_sha256") == hashlib.sha256(blob_data).hexdigest()
                 and observed.get("worktree_clean") is True and successful("init", "config_name", "config_email", "commit_before"))
        if variant == "negative":
            ok = valid and before_oid == after_oid and observed.get("commit_rejected") is True and observed.get("commit_count") == 1
        else:
            ok = valid and before_oid != after_oid and observed.get("commit_count") == 2 and successful("commit_change")
        return {"ok": bool(ok), "method": "Independent Git commit-object rehash and content-change comparison",
                "before_oid_recomputed": before_oid, "after_oid_recomputed": after_oid}

    if case_id == "MGL5-INF-0454":
        if variant == "negative":
            ok = (observed.get("rejected") is True and observed.get("branch_create_exit_code", 0) != 0
                  and observed.get("branch") == "main" and observed.get("branch_exists") is False
                  and observed.get("worktree_clean") is True)
        else:
            expected = "x" if variant == "boundary" else "feature"
            ok = (successful("init", "config_name", "config_email", "commit_base", "create_branch", "current_branch")
                  and observed.get("branch") == expected and observed.get("requested_branch") == expected
                  and observed.get("branch_exists") is True and observed.get("head_oid")
                  and observed.get("head_oid") == commands.get("head", {}).get("stdout", "").strip()
                  and observed.get("worktree_clean") is True)
        return {"ok": bool(ok), "method": "Git symbolic HEAD and refs/heads verification"}

    if case_id == "MGL5-INF-0455":
        if variant == "negative":
            ok = (observed.get("rejected") is True and observed.get("merge_exit_code", 0) != 0
                  and observed.get("head_oid") == observed.get("before_merge_oid")
                  and observed.get("head_oid") != observed.get("feature_oid")
                  and observed.get("merge_base_oid") == observed.get("base_oid")
                  and observed.get("worktree_clean") is True)
        else:
            ok = (successful("init", "config_name", "config_email", "commit_base", "switch_feature",
                             "commit_feature", "switch_main", "merge_ff_only", "head_parents", "merge_base")
                  and observed.get("merge_exit_code") == 0
                  and observed.get("head_oid") == observed.get("feature_oid")
                  and observed.get("head_parents") == [observed.get("base_oid")]
                  and observed.get("merge_base_oid") == observed.get("base_oid")
                  and observed.get("base_is_ancestor_of_feature") is True
                  and observed.get("worktree_clean") is True
                  and observed.get("commit_count") == 2)
        return {"ok": bool(ok), "method": "Git ancestry and parent-chain validation for --ff-only merge"}


    if case_id == "MGL5-INF-0456":
        if variant == "normal":
            ok = (observed.get("merge_exit_code", 0) != 0
                  and observed.get("conflict_paths") == ["conflict.txt"]
                  and observed.get("resolved_content_hex") == b"resolved\n".hex()
                  and observed.get("head_parents") and len(observed["head_parents"]) == 2
                  and observed.get("merge_head_present") is False and observed.get("worktree_clean") is True)
        elif variant == "negative":
            ok = (observed.get("merge_exit_code", 0) != 0
                  and observed.get("conflict_paths") == ["conflict.txt"]
                  and observed.get("unresolved_commit_exit_code", 0) != 0
                  and observed.get("merge_head_present") is True and observed.get("worktree_clean") is False)
        else:
            ok = (observed.get("merge_exit_code") == 0 and observed.get("conflict_paths") == []
                  and observed.get("merge_head_present") is False and observed.get("worktree_clean") is True
                  and observed.get("head_parents") and len(observed["head_parents"]) == 2)
        return {"ok": bool(ok), "method": "Git unmerged index entries, MERGE_HEAD and resolved two-parent commit inspection"}

    if case_id == "MGL5-INF-0457":
        if variant == "negative":
            ok = (observed.get("rejected") is True and observed.get("abort_exit_code", 0) != 0
                  and observed.get("head_before_abort") == observed.get("head_after_abort")
                  and observed.get("merge_in_progress") is False and observed.get("worktree_clean") is True)
        else:
            ok = (observed.get("abort_exit_code") == 0
                  and observed.get("head_before_abort") == observed.get("head_after_abort")
                  and observed.get("merge_in_progress") is False
                  and observed.get("conflict_paths") == ["conflict.txt"]
                  and observed.get("file_hex") == b"main\n".hex()
                  and observed.get("worktree_clean") is True)
        return {"ok": bool(ok), "method": "Git merge --abort checkpoint equality and worktree restoration"}

    if case_id == "MGL5-INF-0458":
        if variant == "negative":
            ok = (observed.get("rebase_exit_code", 0) != 0
                  and observed.get("feature_new_oid") == observed.get("feature_old_oid")
                  and observed.get("branch") == "feature" and observed.get("worktree_clean") is True
                  and observed.get("main_is_ancestor") is False)
        else:
            graph = observed.get("graph", [])
            main_parent_row = graph[0] if variant == "boundary" and graph else graph[1] if len(graph) > 1 else []
            chain_link_valid = (
                variant == "boundary"
                or len(graph) > 1 and len(graph[0]) > 1 and len(graph[1]) > 1
                and graph[0][1] == graph[1][0]
            )
            ok = (observed.get("rebase_exit_code") == 0 and observed.get("branch") == "feature"
                  and observed.get("main_is_ancestor") is True and len(graph) == 3
                  and len(graph[0]) >= 2 and graph[0][0] == observed.get("feature_new_oid")
                  and len(main_parent_row) >= 2 and main_parent_row[1] == observed.get("main_oid")
                  and chain_link_valid
                  and observed.get("feature_new_oid") != observed.get("feature_old_oid")
                  and observed.get("worktree_clean") is True)
        return {"ok": bool(ok), "method": "Git rewritten parent chain anchored on the exact new main commit"}

    if case_id == "MGL5-INF-0459":
        if variant == "negative":
            ok = (observed.get("rebase_exit_code") == 0 and observed.get("conflict_paths") == []
                  and observed.get("head_after") != observed.get("feature_before_oid")
                  and observed.get("rebase_in_progress") is False and observed.get("worktree_clean") is True)
        else:
            ok = (observed.get("rebase_exit_code", 0) != 0
                  and observed.get("conflict_paths") == ["conflict.txt"]
                  and observed.get("head_after") == observed.get("feature_before_oid")
                  and observed.get("rebase_in_progress") is False
                  and observed.get("file_hex") == b"feature\n".hex()
                  and observed.get("worktree_clean") is True)
        return {"ok": bool(ok), "method": "Git rebase conflict detection and abort-to-original-HEAD verification"}

    if case_id == "MGL5-INF-0460":
        if variant == "negative":
            ok = (observed.get("cherry_pick_exit_code", 0) != 0
                  and observed.get("head_oid") == observed.get("base_oid")
                  and observed.get("picked_content_hex") is None and observed.get("worktree_clean") is True)
        else:
            expected_blob = b"x" if variant == "boundary" else b"picked\n"
            ok = (observed.get("cherry_pick_exit_code") == 0 and observed.get("head_oid") != observed.get("source_oid")
                  and observed.get("head_parents") == [observed.get("base_oid")]
                  and observed.get("picked_content_hex") == expected_blob.hex()
                  and observed.get("worktree_clean") is True)
        return {"ok": bool(ok), "method": "Git cherry-pick target parent, source object and exact content verification"}

    if case_id == "MGL5-INF-0461":
        if variant == "negative":
            ok = (observed.get("revert_exit_code", 0) != 0 and observed.get("head_oid") == observed.get("change_oid")
                  and observed.get("commit_count") == 2 and observed.get("content_hex") == b"base\nadded\n".hex()
                  and observed.get("worktree_clean") is True)
        else:
            expected = b"base\n"
            ok = (observed.get("revert_exit_code") == 0 and observed.get("head_oid") != observed.get("change_oid")
                  and observed.get("commit_count") == 3 and observed.get("content_hex") == expected.hex()
                  and observed.get("change_is_ancestor") is True and observed.get("worktree_clean") is True)
        return {"ok": bool(ok), "method": "Git revert inverse commit with original change retained in ancestry"}

    if case_id == "MGL5-INF-0462":
        if variant == "negative":
            ok = (observed.get("soft_reset_exit_code") == 0 and observed.get("head_oid") == observed.get("previous_oid")
                  and observed.get("staged_names") == [] and observed.get("worktree_clean") is True)
        else:
            expected = b"x" if variant == "boundary" else b"staged content\n"
            ok = (observed.get("soft_reset_exit_code") == 0 and observed.get("head_oid") == observed.get("base_oid")
                  and observed.get("staged_names") == ["staged.txt"] and observed.get("file_hex") == expected.hex()
                  and observed.get("worktree_clean") is False and "staged.txt" in observed.get("status_porcelain", ""))
        return {"ok": bool(ok), "method": "Git reset --soft HEAD and index/worktree separation"}

    if case_id == "MGL5-INF-0463":
        committed = b"committed\n".hex()
        if variant == "negative":
            ok = (observed.get("confirmed") is False and observed.get("checkpoint_exists") is True
                  and observed.get("reset_attempted") is False and observed.get("reset_exit_code") is None
                  and observed.get("file_hex") == b"discard only after checkpoint\n".hex()
                  and observed.get("worktree_clean") is False)
        else:
            ok = (observed.get("confirmed") is True and observed.get("checkpoint_exists") is True
                  and observed.get("reset_attempted") is True and observed.get("reset_exit_code") == 0
                  and observed.get("file_hex") == committed and observed.get("worktree_clean") is True
                  and observed.get("checkpoint_record", {}).get("head_oid") == observed.get("base_oid")
                  and observed.get("checkpoint_record", {}).get("tracked_committed_sha256") == hashlib.sha256(bytes.fromhex(committed)).hexdigest()
                  and observed.get("checkpoint_sha256") == hashlib.sha256(
                      (json.dumps(observed.get("checkpoint_record"), sort_keys=True, separators=(",", ":")) + "\n").encode()
                  ).hexdigest())
        return {"ok": bool(ok), "method": "Guarded reset hard with pre-discard checkpoint and explicit confirmation"}

    if case_id == "MGL5-INF-0464":
        if variant == "negative":
            ok = (observed.get("stash_exists") is False and observed.get("stash_oid_before") is None
                  and observed.get("stash_oid_after") is None and observed.get("stash_push_exit_code") == 0
                  and observed.get("worktree_clean") is True)
        else:
            expected = b"x" if variant == "boundary" else b"stashed change\n"
            ok = (observed.get("stash_exists") is True and observed.get("stash_oid_before")
                  and observed.get("stash_pop_exit_code") == 0 and observed.get("file_hex") == expected.hex()
                  and observed.get("worktree_clean") is False and "stash.txt" in observed.get("status_porcelain", ""))
        return {"ok": bool(ok), "method": "Git stash object capture, branch switch and restored worktree content"}

    if case_id == "MGL5-INF-0465":
        if variant == "negative":
            ok = (observed.get("bisect_start_exit_code") == 0
                  and observed.get("bisect_invalid_bad_exit_code", 0) != 0
                  and observed.get("bisect_run_exit_code") is None and observed.get("bisect_head") is None
                  and observed.get("bisect_reset_exit_code") == 0
                  and observed.get("head_after_reset") == observed.get("commits", [None])[-1]
                  and observed.get("worktree_clean") is True)
        else:
            expected_bad = observed.get("first_bad_expected")
            ok = (observed.get("bisect_start_exit_code") == 0 and observed.get("bisect_run_exit_code") == 0
                  and observed.get("bisect_head") == expected_bad
                  and expected_bad in observed.get("bisect_log", "")
                  and observed.get("bisect_reset_exit_code") == 0
                  and observed.get("head_after_reset") == observed.get("commits", [None])[-1]
                  and observed.get("worktree_clean") is True)
        return {"ok": bool(ok), "method": "Git bisect run with deterministic GOOD/BAD test and reset verification"}

    if case_id == "MGL5-INF-0466":
        if variant == "negative":
            ok = (observed.get("annotated") is False and observed.get("tag_type") == "commit"
                  and observed.get("peeled_oid") == observed.get("target_oid")
                  and observed.get("worktree_clean") is True)
        else:
            expected_name = "v" if variant == "boundary" else "v1.0"
            ok = (observed.get("annotated") is True and observed.get("tag_type") == "tag"
                  and observed.get("tag_name") == expected_name and observed.get("peeled_oid") == observed.get("target_oid")
                  and "type commit" in observed.get("tag_object", "")
                  and f"tag {expected_name}\n" in observed.get("tag_object", "")
                  and "C05 annotated release" in observed.get("tag_object", "")
                  and observed.get("worktree_clean") is True)
        return {"ok": bool(ok), "method": "Annotated tag object, tag metadata and peeled commit verification"}


    if case_id == "MGL5-INF-0467":
        if variant == "negative":
            ok = (observed.get("commit_signature_present") is True and observed.get("signature_valid") is False
                  and observed.get("verify_exit_code", 0) != 0 and observed.get("head_oid"))
        else:
            ok = (observed.get("commit_signature_present") is True and observed.get("signature_valid") is True
                  and observed.get("verify_exit_code") == 0 and observed.get("head_oid")
                  and observed.get("public_key_sha256") and observed.get("allowed_signers_sha256"))
        return {"ok": bool(ok), "method": "SSH signature verification against isolated allowed-signers principal and commit object"}

    if case_id == "MGL5-INF-0468":
        if variant == "negative":
            ok = (observed.get("hook_exit_code") == 0 and observed.get("commit_created") is True
                  and observed.get("hook_diagnostic") is False and observed.get("head_oid"))
        else:
            ok = (observed.get("hook_exit_code") != 0 and observed.get("commit_created") is False
                  and observed.get("hook_diagnostic") is True and observed.get("payload_sha256"))
        return {"ok": bool(ok), "method": "Git pre-commit hook exit status, diagnostic and HEAD non-creation"}

    if case_id == "MGL5-INF-0469":
        if variant == "negative":
            ok = (observed.get("ignored") is False and observed.get("untracked_visible") is True)
        else:
            ok = (observed.get("ignored") is True and observed.get("untracked_visible") is False)
        ok = (ok and observed.get("tracked_indexed") is True and observed.get("tracked_is_ignored") is False
              and observed.get("tracked_modified_visible") is True and observed.get("gitignore_sha256"))
        return {"ok": bool(ok), "method": "Git ignore matching contrasted with tracked-index and worktree status"}

    if case_id == "MGL5-INF-0470":
        if variant == "normal":
            ok = (observed.get("within_size") == 1024 and observed.get("within_commit_exit_code") == 0
                  and observed.get("oversize_size") == 1025 and observed.get("oversize_commit_exit_code", 0) != 0
                  and observed.get("oversize_rejected") is True and observed.get("limit_diagnostic") is True)
        elif variant == "negative":
            ok = (observed.get("payload_size") == 1025 and observed.get("commit_exit_code", 0) != 0
                  and observed.get("rejected") is True and observed.get("limit_diagnostic") is True)
        else:
            ok = (observed.get("payload_size") == 1024 and observed.get("commit_exit_code") == 0
                  and observed.get("rejected") is False)
        return {"ok": bool(ok), "method": "Independent staged-blob byte count and pre-commit threshold enforcement"}

    if case_id == "MGL5-INF-0471":
        if variant == "negative":
            ok = (observed.get("pointer_present") is False and observed.get("pointer_sha256") is None
                  and observed.get("pointer_matches_payload") is False)
        else:
            ok = (observed.get("pointer_present") is True and observed.get("pointer_matches_payload") is True
                  and observed.get("pointer_sha256") == observed.get("payload_sha256")
                  and observed.get("lfs_push_exit_code") == 0 and observed.get("remote_object_present") is True
                  and observed.get("remote_object_sha256") == observed.get("payload_sha256")
                  and observed.get("clone_pull_exit_code") == 0
                  and observed.get("recovered_sha256") == observed.get("payload_sha256"))
        return {"ok": bool(ok), "method": "Git LFS pointer SHA-256, local bare-remote object and cloned recovery content"}

    if case_id == "MGL5-INF-0472":
        if variant == "negative":
            ok = (observed.get("submodule_add_exit_code", 0) != 0 and observed.get("gitlink_present") is False
                  and observed.get("gitmodules_url_present") is False)
        else:
            ok = (observed.get("submodule_add_exit_code") == 0 and observed.get("gitmodules_url_present") is True
                  and observed.get("gitlink_present") is True and observed.get("child_head")
                  and "160000" in observed.get("gitlink_record", ""))
        return {"ok": bool(ok), "method": "Git tree mode 160000 gitlink and .gitmodules URL binding"}

    if case_id == "MGL5-INF-0473":
        if variant == "negative":
            ok = (observed.get("update_exit_code", 0) != 0 and observed.get("submodule_updated") is True
                  and observed.get("submodule_head") == observed.get("old_oid"))
        else:
            ok = (observed.get("update_exit_code") == 0 and observed.get("new_oid") != observed.get("old_oid")
                  and observed.get("submodule_updated") is True and observed.get("submodule_head") == observed.get("new_oid")
                  and observed.get("new_oid") in observed.get("current_gitlink", ""))
        return {"ok": bool(ok), "method": "Git submodule HEAD and parent gitlink object identity after remote-tracking update"}

    if case_id == "MGL5-INF-0474":
        if variant == "negative":
            ok = observed.get("source_commit_found") is False
        else:
            ok = (observed.get("source_commit_found") is True and observed.get("old_commit_oid") in observed.get("follow_commits", [])
                  and len(observed.get("follow_commits", [])) >= 2)
        return {"ok": bool(ok), "method": "Git log --follow ancestry continuity checked against original source commit"}

    if case_id == "MGL5-INF-0475":
        if variant == "negative":
            ok = observed.get("blame_exit_code", 0) != 0 and observed.get("blame_commits") == []
        else:
            commits = observed.get("blame_commits", [])
            ok = (observed.get("blame_exit_code") == 0 and bool(commits)
                  and all(kind == "commit" for kind in (observed.get("commit_types") or {}).values())
                  and all(oid in (observed.get("commit_types") or {}) for oid in commits))
        return {"ok": bool(ok), "method": "Git blame per-line commit IDs independently resolved as commit objects"}

    if case_id == "MGL5-INF-0476":
        if variant == "negative":
            ok = (observed.get("corrupted") is False and observed.get("fsck_exit_code") == 0
                  and observed.get("fsck_detected_corruption") is False)
        else:
            ok = (observed.get("corrupted") is True and observed.get("fsck_exit_code", 0) != 0
                  and observed.get("fsck_detected_corruption") is True and observed.get("corrupt_file_sha256"))
        return {"ok": bool(ok), "method": "Git fsck strict integrity scan against deliberately altered loose object bytes"}

    if case_id == "MGL5-INF-0477":
        if variant == "negative":
            ok = (observed.get("is_shallow_initially") is True and observed.get("old_commit_visible_before") is False
                  and observed.get("old_commit_visible_after") is False and observed.get("deepen_exit_code") is None)
        else:
            ok = (observed.get("is_shallow_initially") is True and observed.get("shallow_commit_count") == 1
                  and observed.get("old_commit_visible_before") is False and observed.get("deepen_exit_code") == 0
                  and observed.get("old_commit_visible_after") is True)
        return {"ok": bool(ok), "method": "Git shallow-boundary detection and history availability after measured deepen operation"}


    if case_id == "MGL5-INF-0478":
        if variant == "negative":
            ok = (observed.get("refs_equal") is False and observed.get("mirror_mode") == "false"
                  and observed.get("mirror_bare") is True and observed.get("source_object_count", 0) > observed.get("mirror_object_count", 0))
        else:
            ok = (observed.get("refs_equal") is True and observed.get("mirror_mode") == "true"
                  and observed.get("mirror_bare") is True and observed.get("object_ids_equal") is True
                  and observed.get("source_object_count") == observed.get("mirror_object_count"))
        return {"ok": bool(ok), "method": "Independent Git refs, object-ID inventory and mirror configuration comparison"}

    if case_id == "MGL5-INF-0479":
        if variant == "negative":
            ok = (observed.get("fetch_exit_code") == 0 and observed.get("local_head_before") == observed.get("local_head_after_fetch")
                  and observed.get("tracking_after_fetch") == observed.get("remote_oid")
                  and observed.get("fetch_integrated") is False and observed.get("pull_integrated") is False)
        else:
            ok = (observed.get("fetch_exit_code") == 0 and observed.get("fetch_integrated") is False
                  and observed.get("tracking_after_fetch") == observed.get("remote_oid")
                  and observed.get("pull_exit_code") == 0 and observed.get("pull_integrated") is True
                  and observed.get("local_head_after_pull") == observed.get("remote_oid"))
        return {"ok": bool(ok), "method": "Independent local HEAD and origin/main object identity before fetch, after fetch and after pull"}

    if case_id == "MGL5-INF-0480":
        if variant == "boundary":
            ok = (observed.get("push_exit_code") == 0 and observed.get("remote_unchanged") is False
                  and observed.get("remote_after") != observed.get("remote_before"))
        elif variant == "normal":
            # Standard Git rejects a divergent non-force push before invoking
            # the server-side pre-receive hook.
            ok = (observed.get("push_rejected") is True and observed.get("policy_diagnostic") is False
                  and observed.get("remote_unchanged") is True
                  and observed.get("remote_after") == observed.get("remote_before"))
        else:
            # A force push bypasses the client fast-forward guard; the bare
            # remote must reject it and preserve the exact pre-attempt ref.
            ok = (observed.get("push_rejected") is True and observed.get("policy_diagnostic") is True
                  and observed.get("remote_unchanged") is True
                  and observed.get("remote_after") == observed.get("remote_before"))
        return {"ok": bool(ok), "method": "Native non-fast-forward guard, remote pre-receive ancestry gate and pre-attempt ref immutability"}
    return {"ok": False, "method": "unsupported source case"}


_git_probe_0451_oracle = git_probe_oracle

def git_probe_oracle(arguments: dict, observed: dict) -> dict:
    case_id = arguments.get("case_id")
    number = int(case_id[-4:]) if isinstance(case_id, str) and case_id.startswith("MGL5-INF-") else 0
    if 481 <= number <= 500:
        from metagente_luna_s3.d10_git_advanced_oracle import git_advanced_oracle
        return git_advanced_oracle(arguments, observed)
    if case_id == "MGL5-INF-0451":
        return _git_probe_0451_oracle(arguments, observed)
    return _git_extended_oracle(arguments, observed)
