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


def git_operations_probe(case_id: str, variant: str, fixture: dict) -> dict:
    """Execute source-bound commit identity, commit hash, and branch operations."""
    supported = {"MGL5-INF-0452", "MGL5-INF-0453", "MGL5-INF-0454"}
    if case_id not in supported or variant not in {"normal", "negative", "boundary"}:
        return {"rejected": True, "reason": "unsupported_git_operation"}
    expected_seed = int(case_id[-4:])
    if not isinstance(fixture, dict) or fixture.get("seed") != expected_seed:
        return {"rejected": True, "reason": "fixture_seed_mismatch"}
    executable = shutil.which("git")
    if executable is None:
        return {"rejected": True, "reason": "git_executable_unavailable"}

    with tempfile.TemporaryDirectory(prefix=f"c05-{case_id.lower()}-") as temporary:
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

        def run(name: str, *args: str, allow_failure: bool = False, env_override: dict | None = None) -> bytes:
            completed = subprocess.run(
                [executable, *args],
                cwd=repo,
                env=env_override or env,
                capture_output=True,
                check=False,
                timeout=10,
            )
            results[name] = {
                "exit_code": completed.returncode,
                "stdout": completed.stdout.decode("utf-8", errors="replace"),
                "stderr": completed.stderr.decode("utf-8", errors="replace"),
            }
            if completed.returncode != 0 and not allow_failure:
                raise RuntimeError(f"{name} failed: {completed.stderr.decode('utf-8', errors='replace')}")
            return completed.stdout

        def init_repository() -> None:
            run("init", "init", "-q", "-b", "main")
            run("config_name", "config", "user.name", "C05 Fixture")
            run("config_email", "config", "user.email", "c05-fixture@example.invalid")
            run("config_hooks", "config", "core.hooksPath", "/dev/null")

        def baseline(content: bytes) -> str:
            (repo / "README.md").write_bytes(content)
            run("baseline_add", "add", "--", "README.md")
            run("baseline_commit", "commit", "-q", "-m", "C05 deterministic baseline")
            return run("baseline_head", "rev-parse", "--verify", "HEAD").decode().strip()

        observed: dict = {
            "case_id": case_id,
            "variant": variant,
            "fixture": dict(fixture),
            "repo_initialized": True,
            "external_network_used": False,
        }

        if case_id == "MGL5-INF-0452":
            author_name = fixture.get("author_name")
            author_email = fixture.get("author_email")
            message = fixture.get("message")
            if not all(isinstance(value, str) for value in (author_name, author_email, message)) or not message:
                return {"rejected": True, "reason": "identity_fixture_incomplete"}
            run("init", "init", "-q", "-b", "main")
            if variant == "negative":
                run("config_use_config_only", "config", "user.useConfigOnly", "true")
            else:
                run("config_name", "config", "user.name", author_name)
                run("config_email", "config", "user.email", author_email)
            run("config_hooks", "config", "core.hooksPath", "/dev/null")
            (repo / "identity.txt").write_text("identity fixture\n", encoding="utf-8")
            run("add", "add", "--", "identity.txt")
            commit_env = dict(env)
            if variant == "negative":
                for key in ("GIT_AUTHOR_NAME", "GIT_AUTHOR_EMAIL", "GIT_COMMITTER_NAME", "GIT_COMMITTER_EMAIL"):
                    commit_env.pop(key, None)
            else:
                commit_env.update({
                    "GIT_AUTHOR_NAME": author_name,
                    "GIT_AUTHOR_EMAIL": author_email,
                    "GIT_COMMITTER_NAME": author_name,
                    "GIT_COMMITTER_EMAIL": author_email,
                })
            run("commit", "commit", "-q", "-m", message, allow_failure=variant == "negative", env_override=commit_env)
            commit_exit = results["commit"]["exit_code"]
            commit_created = commit_exit == 0
            commit_data = run("commit_object", "cat-file", "commit", "HEAD") if commit_created else b""
            head_oid = run("head", "rev-parse", "--verify", "HEAD").decode().strip() if commit_created else None
            commit_count = int(run("commit_count", "rev-list", "--count", "HEAD").decode().strip()) if commit_created else 0
            commit_text = commit_data.decode("utf-8", errors="strict") if commit_data else ""
            headers, _, body = commit_text.partition("\n\n")
            author_line = next((line for line in headers.splitlines() if line.startswith("author ")), "")
            committer_line = next((line for line in headers.splitlines() if line.startswith("committer ")), "")
            observed.update({
                "commit_created": commit_created,
                "commit_exit_code": commit_exit,
                "commit_stderr": results["commit"]["stderr"],
                "head_oid": head_oid,
                "commit_oid": head_oid,
                "commit_count": commit_count,
                "commit_object_hex": commit_data.hex(),
                "author_line": author_line,
                "committer_line": committer_line,
                "message_observed": body.rstrip("\n"),
            })

        elif case_id == "MGL5-INF-0453":
            try:
                before_content = bytes.fromhex(fixture["before_content_hex"])
                after_content = bytes.fromhex(fixture["after_content_hex"])
            except (KeyError, TypeError, ValueError):
                return {"rejected": True, "reason": "content_fixture_invalid"}
            init_repository()
            before_oid = baseline(before_content)
            before_commit = run("before_commit_object", "cat-file", "commit", "HEAD")
            before_blob_oid = run("before_blob_oid", "rev-parse", "HEAD:README.md").decode().strip()
            before_blob = run("before_blob", "cat-file", "blob", "HEAD:README.md")
            (repo / "README.md").write_bytes(after_content)
            run("change_add", "add", "--", "README.md")
            if variant != "negative":
                run("change_commit", "commit", "-q", "-m", "MGL5-INF-0453 content change")
            after_oid = run("after_head", "rev-parse", "--verify", "HEAD").decode().strip()
            after_commit = run("after_commit_object", "cat-file", "commit", "HEAD")
            after_blob_oid = run("after_blob_oid", "rev-parse", "HEAD:README.md").decode().strip()
            after_blob = run("after_blob", "cat-file", "blob", "HEAD:README.md")
            status = run("status", "status", "--porcelain", "--untracked-files=all").decode()
            working = (repo / "README.md").read_bytes()
            observed.update({
                "before_oid": before_oid,
                "after_oid": after_oid,
                "before_commit_object_hex": before_commit.hex(),
                "after_commit_object_hex": after_commit.hex(),
                "before_blob_oid": before_blob_oid,
                "after_blob_oid": after_blob_oid,
                "before_blob_hex": before_blob.hex(),
                "after_blob_hex": after_blob.hex(),
                "working_readme_hex": working.hex(),
                "worktree_clean": status == "",
                "status_porcelain": status,
                "commit_created": after_oid != before_oid,
                "commit_count": int(run("commit_count", "rev-list", "--count", "HEAD").decode().strip()),
            })

        else:
            branch_name = fixture.get("branch_name")
            if not isinstance(branch_name, str) or not branch_name:
                return {"rejected": True, "reason": "branch_fixture_incomplete"}
            init_repository()
            initial_oid = baseline(b"# MGL5-INF-0454\n")
            if variant == "normal":
                run("switch", "switch", "-c", branch_name)
            elif variant == "negative":
                run("switch", "switch", branch_name, allow_failure=True)
            else:
                run("branch_create", "branch", branch_name)
                run("switch", "switch", branch_name)
            current_branch = run("current_branch", "branch", "--show-current").decode().strip()
            feature_listing = run("feature_listing", "branch", "--list", branch_name).decode().strip()
            feature_exists = bool(feature_listing)
            branch_oid = run("branch_oid", "rev-parse", branch_name).decode().strip() if feature_exists else None
            observed.update({
                "initial_head_oid": initial_oid,
                "head_oid": run("head", "rev-parse", "--verify", "HEAD").decode().strip(),
                "current_branch": current_branch,
                "branch_name": branch_name,
                "feature_exists": feature_exists,
                "branch_oid": branch_oid,
                "switch_exit_code": results["switch"]["exit_code"],
                "commit_count": int(run("commit_count", "rev-list", "--count", "HEAD").decode().strip()),
            })

        observed["command_results"] = results
        observed["git_version"] = run("git_version", "--version").decode().strip()
        return observed
