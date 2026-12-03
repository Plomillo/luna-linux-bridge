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


def git_operations_oracle(arguments: dict, observed: dict) -> dict:
    """Independently adjudicate source-bound Git identity, hash, and branch cases."""
    case_id = arguments.get("case_id")
    variant = arguments.get("variant")
    fixture = arguments.get("fixture")
    if (
        case_id not in {"MGL5-INF-0452", "MGL5-INF-0453", "MGL5-INF-0454"}
        or observed.get("case_id") != case_id
        or observed.get("variant") != variant
        or observed.get("fixture") != fixture
        or observed.get("repo_initialized") is not True
        or observed.get("external_network_used") is not False
        or not isinstance(observed.get("command_results"), dict)
    ):
        return {"ok": False, "method": "case, fixture, and local-repository binding"}
    try:
        seed = int(case_id[-4:])
        if fixture.get("seed") != seed:
            return {"ok": False, "method": "deterministic fixture seed"}
        if case_id == "MGL5-INF-0452":
            if variant == "negative":
                command = observed["command_results"]["commit"]
                ok = (
                    command.get("exit_code", 0) != 0
                    and bool(command.get("stderr"))
                    and observed.get("commit_created") is False
                    and observed.get("head_oid") is None
                    and observed.get("commit_count") == 0
                )
            else:
                commit_data = bytes.fromhex(observed["commit_object_hex"])
                oid = _git_oid("commit", commit_data)
                headers, _, body = commit_data.decode("utf-8", errors="strict").partition("\n\n")
                author = next((line for line in headers.splitlines() if line.startswith("author ")), "")
                committer = next((line for line in headers.splitlines() if line.startswith("committer ")), "")
                expected = f"{fixture['author_name']} <{fixture['author_email']}>"
                ok = (
                    observed.get("commit_created") is True
                    and observed.get("commit_exit_code") == 0
                    and observed.get("head_oid") == observed.get("commit_oid") == oid
                    and observed.get("commit_count") == 1
                    and author.startswith(f"author {expected} ")
                    and committer.startswith(f"committer {expected} ")
                    and body.rstrip("\n") == fixture["message"]
                )
            return {"ok": bool(ok), "method": "Git commit-object SHA-1 recomputation and identity/message parsing"}

        if case_id == "MGL5-INF-0453":
            before_commit = bytes.fromhex(observed["before_commit_object_hex"])
            after_commit = bytes.fromhex(observed["after_commit_object_hex"])
            before_blob = bytes.fromhex(observed["before_blob_hex"])
            after_blob = bytes.fromhex(observed["after_blob_hex"])
            before_oid = _git_oid("commit", before_commit)
            after_oid = _git_oid("commit", after_commit)
            before_blob_oid = _git_oid("blob", before_blob)
            after_blob_oid = _git_oid("blob", after_blob)
            expected_before = bytes.fromhex(fixture["before_content_hex"])
            expected_after = bytes.fromhex(fixture["after_content_hex"])
            if variant == "negative":
                ok = (
                    before_oid == after_oid == observed.get("before_oid") == observed.get("after_oid")
                    and before_blob_oid == after_blob_oid == observed.get("before_blob_oid") == observed.get("after_blob_oid")
                    and before_blob == after_blob == expected_before
                    and bytes.fromhex(observed.get("working_readme_hex", "")) == expected_after
                    and observed.get("worktree_clean") is False
                    and bool(observed.get("status_porcelain", "").strip())
                    and observed.get("commit_created") is False
                )
            else:
                ok = (
                    before_oid == observed.get("before_oid")
                    and after_oid == observed.get("after_oid")
                    and before_oid != after_oid
                    and before_blob_oid == observed.get("before_blob_oid")
                    and after_blob_oid == observed.get("after_blob_oid")
                    and before_blob == expected_before
                    and after_blob == expected_after
                    and observed.get("working_readme_hex") == expected_after.hex()
                    and observed.get("worktree_clean") is True
                    and observed.get("status_porcelain") == ""
                    and observed.get("commit_created") is True
                    and observed.get("commit_count") == 2
                )
            return {"ok": bool(ok), "method": "independent Git commit/blob object rehash and worktree comparison"}

        switch = observed["command_results"]["switch"]
        initial = observed.get("initial_head_oid")
        if variant == "negative":
            ok = (
                switch.get("exit_code", 0) != 0
                and observed.get("current_branch") == "main"
                and observed.get("feature_exists") is False
                and observed.get("branch_oid") is None
                and observed.get("head_oid") == initial
            )
        else:
            ok = (
                switch.get("exit_code") == 0
                and observed.get("current_branch") == fixture["branch_name"]
                and observed.get("feature_exists") is True
                and observed.get("branch_oid") == initial
                and observed.get("head_oid") == initial
                and observed.get("commit_count") == 1
            )
        return {"ok": bool(ok), "method": "Git symbolic HEAD and branch-ref consistency"}
    except (KeyError, TypeError, ValueError, UnicodeError):
        return {"ok": False, "method": "malformed Git operation evidence"}
