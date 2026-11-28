"""Independent Git object and worktree oracle for INF-0451."""
from __future__ import annotations

import hashlib


def _git_oid(kind: str, data: bytes) -> str:
    header = f"{kind} {len(data)}\\0".encode("ascii")
    return hashlib.sha1(header + data).hexdigest()


def _tree_entries(raw: bytes) -> list[tuple[str, str, str]]:
    entries = []
    offset = 0
    while offset < len(raw):
        space = raw.find(b" ", offset)
        nul = raw.find(b"\\0", space + 1)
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
    expected_content = b"" if variant == "boundary" else b"# MGL5-INF-0451\\n"
    expected_working = b"# modified after commit\\n" if variant == "negative" else expected_content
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
        and observed.get("tree_listing", "").endswith(f"\\tREADME.md")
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
