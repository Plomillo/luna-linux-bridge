"""Source-bound local Git repository initialization for INF-0451."""
from __future__ import annotations

import hashlib
import os
import shutil
import subprocess
import tempfile
from pathlib import Path


def git_probe(case_id: str, variant: str, fixture: dict) -> dict:
    if case_id != "MGL5-INF-0451" or variant not in {"normal", "negative", "boundary"}:
        return {"rejected": True, "reason": "unsupported_git_fixture"}
    executable = shutil.which("git")
    if executable is None:
        return {"rejected": True, "reason": "git_executable_unavailable"}
    seed = int(fixture.get("seed", 451))
    if seed != 451:
        return {"rejected": True, "reason": "fixture_seed_mismatch"}
    if variant == "boundary":
        initial_readme = b""
    else:
        initial_readme = b"# MGL5-INF-0451\n"
    working_readme = initial_readme
    with tempfile.TemporaryDirectory(prefix="c05-git-0451-") as temporary:
        root = Path(temporary)
        repo = root / "repo"
        repo.mkdir()
        env = os.environ.copy()
        env.update({
            "HOME": str(root),
            "GIT_CONFIG_NOSYSTEM": "1",
            "GIT_CONFIG_GLOBAL": "/dev/null",
            "GIT_TERMINAL_PROMPT": "0",
            "GIT_AUTHOR_NAME": "C05 Fixture",
            "GIT_AUTHOR_EMAIL": "c05-fixture@example.invalid",
            "GIT_COMMITTER_NAME": "C05 Fixture",
            "GIT_COMMITTER_EMAIL": "c05-fixture@example.invalid",
            "GIT_AUTHOR_DATE": "2000-01-01T00:00:00+0000",
            "GIT_COMMITTER_DATE": "2000-01-01T00:00:00+0000",
        })
        results: dict[str, dict] = {}

        def run(name: str, *args: str) -> bytes:
            completed = subprocess.run(
                [executable, *args],
                cwd=repo,
                env=env,
                capture_output=True,
                check=False,
                timeout=10,
            )
            results[name] = {
                "exit_code": completed.returncode,
                "stderr": completed.stderr.decode("utf-8", errors="replace"),
            }
            if completed.returncode != 0:
                raise RuntimeError(f"{name} failed: {completed.stderr.decode('utf-8', errors='replace')}")
            return completed.stdout

        run("init", "init", "-q", "-b", "main")
        run("config_name", "config", "user.name", "C05 Fixture")
        run("config_email", "config", "user.email", "c05-fixture@example.invalid")
        run("config_hooks", "config", "core.hooksPath", "/dev/null")
        (repo / "README.md").write_bytes(initial_readme)
        run("add", "add", "--", "README.md")
        run("commit", "commit", "-q", "-m", "Initialize repository")
        head_oid = run("head", "rev-parse", "--verify", "HEAD").decode().strip()
        tree_oid = run("tree_oid", "rev-parse", "HEAD^{tree}").decode().strip()
        blob_oid = run("blob_oid", "rev-parse", "HEAD:README.md").decode().strip()
        commit_object = run("commit_object", "cat-file", "commit", "HEAD")
        tree_object = run("tree_object", "cat-file", "tree", "HEAD^{tree}")
        blob_object = run("blob_object", "cat-file", "blob", "HEAD:README.md")
        inside = run("inside", "rev-parse", "--is-inside-work-tree").decode().strip()
        object_format = run("object_format", "rev-parse", "--show-object-format").decode().strip()
        branch_name = run("branch", "branch", "--show-current").decode().strip()
        commit_count = int(run("commit_count", "rev-list", "--count", "HEAD").decode().strip())
        tree_listing = run("tree_listing", "ls-tree", "HEAD", "README.md").decode().strip()
        if variant == "negative":
            working_readme = b"# modified after commit\n"
            (repo / "README.md").write_bytes(working_readme)
        status = run("status", "status", "--porcelain", "--untracked-files=all").decode()
        current_readme = (repo / "README.md").read_bytes()
        worktree_clean = status == ""
        return {
            "rejected": False,
            "case_id": case_id,
            "variant": variant,
            "repo_initialized": True,
            "inside_work_tree": inside,
            "branch": branch_name,
            "object_format": object_format,
            "head_oid": head_oid,
            "commit_oid": head_oid,
            "tree_oid": tree_oid,
            "blob_oid": blob_oid,
            "commit_object_hex": commit_object.hex(),
            "tree_object_hex": tree_object.hex(),
            "blob_object_hex": blob_object.hex(),
            "committed_readme_hex": blob_object.hex(),
            "working_readme_hex": current_readme.hex(),
            "fixture_sha256": hashlib.sha256(initial_readme).hexdigest(),
            "tree_listing": tree_listing,
            "commit_count": commit_count,
            "status_porcelain": status,
            "worktree_clean": worktree_clean,
            "readme_present": (repo / "README.md").is_file(),
            "command_results": results,
            "git_version": run("version", "--version").decode().strip(),
            "external_network_used": False,
        }
