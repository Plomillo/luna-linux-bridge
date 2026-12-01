"""Independent Git object and worktree oracle for INF-0451."""
from __future__ import annotations

import hashlib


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
    if (case_id not in {f"MGL5-INF-{number:04d}" for number in range(452, 456)}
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

    return {"ok": False, "method": "unsupported source case"}


_git_probe_0451_oracle = git_probe_oracle

def git_probe_oracle(arguments: dict, observed: dict) -> dict:
    if arguments.get("case_id") == "MGL5-INF-0451":
        return _git_probe_0451_oracle(arguments, observed)
    return _git_extended_oracle(arguments, observed)
