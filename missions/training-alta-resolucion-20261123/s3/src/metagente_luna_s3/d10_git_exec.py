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


# Source-bound D10 cases 0452-0455. Every operation uses a disposable local
# repository; no remote, user repository, or network is touched.
def _git_extended_probe(case_id: str, variant: str, fixture: dict) -> dict:
    supported = {f"MGL5-INF-{number:04d}" for number in range(452, 456)}
    if case_id not in supported or variant not in {"normal", "negative", "boundary"}:
        return {"rejected": True, "reason": "unsupported_git_case_or_variant"}
    if not isinstance(fixture, dict) or fixture.get("seed") != int(case_id[-4:]):
        return {"rejected": True, "reason": "fixture_seed_mismatch"}
    executable = shutil.which("git")
    if executable is None:
        return {"rejected": True, "reason": "git_executable_unavailable"}

    with tempfile.TemporaryDirectory(prefix=f"c05-{case_id[-4:]}-") as temporary:
        root = Path(temporary)
        repo = root / "repo"
        repo.mkdir()
        env = os.environ.copy()
        for key in ("GIT_AUTHOR_NAME", "GIT_AUTHOR_EMAIL", "GIT_COMMITTER_NAME", "GIT_COMMITTER_EMAIL",
                    "GIT_AUTHOR_DATE", "GIT_COMMITTER_DATE", "GIT_CONFIG_COUNT"):
            env.pop(key, None)
        env.update({
            "HOME": str(root),
            "GIT_CONFIG_NOSYSTEM": "1",
            "GIT_CONFIG_GLOBAL": "/dev/null",
            "GIT_TERMINAL_PROMPT": "0",
            "GIT_AUTHOR_DATE": "2000-01-01T00:00:00+0000",
            "GIT_COMMITTER_DATE": "2000-01-01T00:00:00+0000",
        })
        commands: dict[str, dict] = {}

        def run(name: str, *args: str, check: bool = True) -> bytes:
            completed = subprocess.run([executable, *args], cwd=repo, env=env,
                                       capture_output=True, check=False, timeout=10)
            commands[name] = {
                "exit_code": completed.returncode,
                "stdout": completed.stdout.decode("utf-8", errors="replace"),
                "stderr": completed.stderr.decode("utf-8", errors="replace"),
            }
            if check and completed.returncode != 0:
                raise RuntimeError(f"{name} failed: {commands[name]['stderr']}")
            return completed.stdout

        def configure(name: str = "C05 Fixture", email: str = "c05-fixture@example.invalid") -> None:
            run("config_name", "config", "user.name", name)
            run("config_email", "config", "user.email", email)

        def init() -> None:
            run("init", "init", "-q", "-b", "main")
            run("object_format", "rev-parse", "--show-object-format")

        def write(path: str, data: bytes) -> None:
            target = repo / path
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(data)

        def commit(label: str, message: str, allow_empty: bool = False) -> None:
            run(f"add_{label}", "add", "--all")
            args = ["commit", "-q", "-m", message]
            if allow_empty:
                args.insert(1, "--allow-empty")
            run(f"commit_{label}", *args)

        def head() -> str:
            return run("head", "rev-parse", "--verify", "HEAD").decode().strip()

        def status() -> str:
            return run("status", "status", "--porcelain", "--untracked-files=all").decode()

        init()
        result: dict = {
            "case_id": case_id, "variant": variant, "seed": fixture["seed"],
            "repo_initialized": True, "external_network_used": False,
            "git_version": run("version", "--version").decode().strip(),
        }

        if case_id == "MGL5-INF-0452":
            if variant == "negative":
                write("README.md", b"identity-negative\n")
                run("stage", "add", "--", "README.md")
                failed = run("commit", "-c", "user.useConfigOnly=true", "commit", "-m", "missing identity", check=False)
                result.update({
                    "rejected": commands["commit"]["exit_code"] != 0,
                    "commit_exit_code": commands["commit"]["exit_code"],
                    "head_oid": None,
                    "commit_count": 0,
                    "identity": None,
                    "worktree_clean": status() == "",
                    "status_porcelain": status(),
                })
            else:
                identity = ("A", "a@b.invalid") if variant == "boundary" else ("C05 Identity", "identity@example.invalid")
                configure(*identity)
                write("README.md", b"identity-positive\n")
                commit("identity", f"Identity {case_id[-4:]}")
                raw = run("identity", "show", "-s", "--format=%an%x1f%ae%x1f%cn%x1f%ce%x1f%aI%x1f%cI%x1f%s", "HEAD")
                fields = raw.decode().rstrip("\n").split("\x1f")
                result.update({
                    "rejected": False, "head_oid": head(), "commit_count": int(run("count", "rev-list", "--count", "HEAD").decode().strip()),
                    "identity": {"author_name": fields[0], "author_email": fields[1], "committer_name": fields[2],
                                 "committer_email": fields[3], "author_date": fields[4], "committer_date": fields[5],
                                 "subject": fields[6]},
                    "worktree_clean": status() == "", "status_porcelain": status(),
                })

        elif case_id == "MGL5-INF-0453":
            configure()
            initial = b"a" if variant == "boundary" else b"baseline\n"
            changed = initial if variant == "negative" else (b"b" if variant == "boundary" else b"changed\n")
            write("tracked.txt", initial)
            commit("before", "before content change")
            before_oid = head()
            before_hex = run("before_object", "cat-file", "commit", "HEAD").hex()
            write("tracked.txt", changed)
            run("stage_change", "add", "--", "tracked.txt")
            if variant == "negative":
                run("commit_noop", "commit", "-q", "-m", "no content change", check=False)
            else:
                run("commit_change", "commit", "-q", "-m", "content changed")
            after_oid = head()
            after_hex = run("after_object", "cat-file", "commit", "HEAD").hex()
            blob_hex = run("current_blob", "show", "HEAD:tracked.txt").hex()
            result.update({
                "before_oid": before_oid, "before_object_hex": before_hex,
                "after_oid": after_oid, "after_object_hex": after_hex,
                "current_blob_hex": blob_hex, "fixture_sha256": hashlib.sha256(changed).hexdigest(),
                "commit_rejected": variant == "negative" and commands["commit_noop"]["exit_code"] != 0,
                "commit_count": int(run("count", "rev-list", "--count", "HEAD").decode().strip()),
                "worktree_clean": status() == "", "status_porcelain": status(),
            })

        elif case_id == "MGL5-INF-0454":
            configure()
            write("README.md", b"branch fixture\n")
            commit("base", "branch base")
            requested = "bad name" if variant == "negative" else ("x" if variant == "boundary" else "feature")
            run("create_branch", "checkout", "-b", requested, check=variant != "negative")
            current = run("current_branch", "symbolic-ref", "--short", "HEAD").decode().strip()
            exists = subprocess.run([executable, "show-ref", "--verify", "--quiet", f"refs/heads/{requested}"],
                                    cwd=repo, env=env, capture_output=True, check=False, timeout=10).returncode == 0
            result.update({
                "requested_branch": requested, "branch_create_exit_code": commands["create_branch"]["exit_code"],
                "branch": current, "branch_exists": exists, "head_oid": head(),
                "worktree_clean": status() == "", "status_porcelain": status(),
                "rejected": variant == "negative" and commands["create_branch"]["exit_code"] != 0,
            })

        elif case_id == "MGL5-INF-0455":
            configure()
            write("README.md", b"merge base\n")
            commit("base", "merge base")
            base_oid = head()
            run("switch_feature", "checkout", "-b", "feature")
            if variant == "boundary":
                commit("feature", "empty feature commit", allow_empty=True)
            else:
                write("feature.txt", b"feature\n")
                commit("feature", "feature commit")
            feature_oid = head()
            run("switch_main", "checkout", "main")
            if variant == "negative":
                write("main.txt", b"main diverges\n")
                commit("main", "diverging main commit")
            before_merge = head()
            run("merge_ff_only", "merge", "--ff-only", "feature", check=variant != "negative")
            after_merge = head()
            parent_line = run("head_parents", "rev-list", "--parents", "-n", "1", "HEAD").decode().strip().split()
            merge_base = run("merge_base", "merge-base", "main", "feature").decode().strip()
            ancestor_main = subprocess.run([executable, "merge-base", "--is-ancestor", "main", "feature"],
                                           cwd=repo, env=env, capture_output=True, check=False, timeout=10).returncode == 0
            result.update({
                "base_oid": base_oid, "feature_oid": feature_oid, "before_merge_oid": before_merge,
                "head_oid": after_merge, "head_parents": parent_line[1:],
                "merge_exit_code": commands["merge_ff_only"]["exit_code"], "merge_base_oid": merge_base,
                "base_is_ancestor_of_feature": ancestor_main,
                "commit_count": int(run("count", "rev-list", "--count", "HEAD").decode().strip()),
                "worktree_clean": status() == "", "status_porcelain": status(),
                "rejected": variant == "negative" and commands["merge_ff_only"]["exit_code"] != 0,
            })

        result["command_results"] = commands
        return result


_git_probe_0451 = git_probe

def git_probe(case_id: str, variant: str, fixture: dict) -> dict:
    if case_id == "MGL5-INF-0451":
        return _git_probe_0451(case_id, variant, fixture)
    return _git_extended_probe(case_id, variant, fixture)
