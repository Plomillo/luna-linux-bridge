"""Source-bound local Git repository initialization for INF-0451."""
from __future__ import annotations

import hashlib
import json
import os
import shutil
import subprocess
import tempfile
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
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
    supported = {f"MGL5-INF-{number:04d}" for number in range(452, 481)}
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

        def run_at(name: str, cwd: Path, *args: str, check: bool = True) -> bytes:
            completed = subprocess.run([executable, *args], cwd=cwd, env=env,
                                       capture_output=True, check=False, timeout=20)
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
                run("commit", "-c", "user.useConfigOnly=true", "commit", "-m", "missing identity", check=False)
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
            merge_base = run("merge_base", "merge-base", "main", "feature").decode().strip()
            base_ancestor = subprocess.run([executable, "merge-base", "--is-ancestor", base_oid, feature_oid],
                                           cwd=repo, env=env, capture_output=True, check=False, timeout=10).returncode == 0
            run("merge_ff_only", "merge", "--ff-only", "feature", check=variant != "negative")
            after_merge = head()
            parent_line = run("head_parents", "rev-list", "--parents", "-n", "1", "HEAD").decode().strip().split()
            result.update({
                "base_oid": base_oid, "feature_oid": feature_oid, "before_merge_oid": before_merge,
                "head_oid": after_merge, "head_parents": parent_line[1:],
                "merge_exit_code": commands["merge_ff_only"]["exit_code"], "merge_base_oid": merge_base,
                "base_is_ancestor_of_feature": base_ancestor,
                "commit_count": int(run("count", "rev-list", "--count", "HEAD").decode().strip()),
                "worktree_clean": status() == "", "status_porcelain": status(),
                "rejected": variant == "negative" and commands["merge_ff_only"]["exit_code"] != 0,
            })


        elif case_id == "MGL5-INF-0456":
            configure()
            write("conflict.txt", b"base\n")
            commit("base", "merge conflict base")
            run("switch_side", "checkout", "-b", "side")
            if variant == "boundary":
                write("side.txt", b"side\n")
            else:
                write("conflict.txt", b"side\n")
            commit("side", "side change")
            side_oid = head()
            run("switch_main", "checkout", "main")
            if variant == "boundary":
                write("main.txt", b"main\n")
            else:
                write("conflict.txt", b"main\n")
            commit("main", "main change")
            before_merge = head()
            run("merge_side", "merge", "--no-ff", "--no-edit", "side", check=variant == "boundary")
            conflict_paths = run("conflict_paths", "diff", "--name-only", "--diff-filter=U").decode().splitlines()
            merge_head_path = repo / ".git" / "MERGE_HEAD"
            if variant == "normal":
                write("conflict.txt", b"resolved\n")
                run("stage_resolution", "add", "--", "conflict.txt")
                run("resolution_commit", "commit", "-q", "-m", "Resolve source conflict")
            elif variant == "negative":
                run("unresolved_commit", "commit", "-q", "-m", "Attempt unresolved merge", check=False)
            result.update({
                "side_oid": side_oid, "before_merge_oid": before_merge, "head_oid": head(),
                "merge_exit_code": commands["merge_side"]["exit_code"], "conflict_paths": conflict_paths,
                "merge_head_present": merge_head_path.is_file(), "resolved_content_hex": (repo / "conflict.txt").read_bytes().hex(),
                "unresolved_commit_exit_code": commands.get("unresolved_commit", {}).get("exit_code"),
                "head_parents": run("head_parents", "rev-list", "--parents", "-n", "1", "HEAD").decode().strip().split()[1:],
                "worktree_clean": status() == "", "status_porcelain": status(),
            })

        elif case_id == "MGL5-INF-0457":
            configure()
            write("conflict.txt", b"base\n")
            commit("base", "abort merge base")
            run("switch_side", "checkout", "-b", "side")
            write("conflict.txt", b"side\n")
            commit("side", "side edit")
            run("switch_main", "checkout", "main")
            write("conflict.txt", b"main\n")
            commit("main", "main edit")
            before_merge = head()
            if variant == "negative":
                run("abort_without_merge", "merge", "--abort", check=False)
                result.update({
                    "abort_exit_code": commands["abort_without_merge"]["exit_code"],
                    "head_before_abort": before_merge, "head_after_abort": head(),
                    "merge_in_progress": (repo / ".git" / "MERGE_HEAD").exists(),
                    "file_hex": (repo / "conflict.txt").read_bytes().hex(),
                    "worktree_clean": status() == "", "status_porcelain": status(),
                    "rejected": commands["abort_without_merge"]["exit_code"] != 0,
                })
            else:
                run("create_conflict", "merge", "--no-ff", "--no-edit", "side", check=False)
                conflict_paths = run("conflict_paths", "diff", "--name-only", "--diff-filter=U").decode().splitlines()
                run("abort_merge", "merge", "--abort")
                result.update({
                    "abort_exit_code": commands["abort_merge"]["exit_code"],
                    "head_before_abort": before_merge, "head_after_abort": head(),
                    "merge_in_progress": (repo / ".git" / "MERGE_HEAD").exists(),
                    "conflict_paths": conflict_paths, "file_hex": (repo / "conflict.txt").read_bytes().hex(),
                    "worktree_clean": status() == "", "status_porcelain": status(),
                    "rejected": False,
                })

        elif case_id == "MGL5-INF-0458":
            configure()
            write("base.txt", b"base\n")
            commit("base", "rebase base")
            run("switch_feature", "checkout", "-b", "feature")
            write("feature-a.txt", b"a\n")
            commit("feature_a", "feature commit A")
            if variant != "boundary":
                write("feature-b.txt", b"b\n")
                commit("feature_b", "feature commit B")
            feature_old_oid = head()
            run("switch_main", "checkout", "main")
            write("main.txt", b"main\n")
            commit("main", "new main base")
            main_oid = head()
            run("switch_feature", "checkout", "feature")
            if variant == "negative":
                run("rebase_invalid", "rebase", "missing-upstream", check=False)
            else:
                run("rebase", "rebase", "main")
            feature_new_oid = head()
            graph = run("graph", "rev-list", "--parents", "-n", "3", "HEAD").decode().splitlines()
            base_ancestor = subprocess.run([executable, "merge-base", "--is-ancestor", main_oid, feature_new_oid],
                                           cwd=repo, env=env, capture_output=True, check=False, timeout=10).returncode == 0
            result.update({
                "feature_old_oid": feature_old_oid, "feature_new_oid": feature_new_oid, "main_oid": main_oid,
                "rebase_exit_code": commands["rebase_invalid" if variant == "negative" else "rebase"]["exit_code"],
                "graph": [line.split() for line in graph], "main_is_ancestor": base_ancestor,
                "branch": run("current_branch", "symbolic-ref", "--short", "HEAD").decode().strip(),
                "worktree_clean": status() == "", "status_porcelain": status(),
            })

        elif case_id == "MGL5-INF-0459":
            configure()
            write("conflict.txt", b"base\n")
            commit("base", "rebase conflict base")
            run("switch_feature", "checkout", "-b", "feature")
            write("conflict.txt" if variant != "negative" else "feature.txt", b"feature\n")
            commit("feature", "feature edit")
            feature_before = head()
            run("switch_main", "checkout", "main")
            write("conflict.txt" if variant != "negative" else "main.txt", b"main\n")
            commit("main", "main edit")
            run("switch_feature", "checkout", "feature")
            run("rebase_main", "rebase", "main", check=False)
            rebase_exit = commands["rebase_main"]["exit_code"]
            conflict_paths = run("conflict_paths", "diff", "--name-only", "--diff-filter=U").decode().splitlines()
            if variant != "negative":
                run("abort_rebase", "rebase", "--abort")
            result.update({
                "feature_before_oid": feature_before, "head_after": head(),
                "rebase_exit_code": rebase_exit, "conflict_paths": conflict_paths,
                "rebase_in_progress": (repo / ".git" / "rebase-merge").exists() or (repo / ".git" / "rebase-apply").exists(),
                "file_hex": (repo / "conflict.txt").read_bytes().hex() if (repo / "conflict.txt").exists() else None,
                "branch": run("current_branch", "symbolic-ref", "--short", "HEAD").decode().strip(),
                "worktree_clean": status() == "", "status_porcelain": status(),
            })

        elif case_id == "MGL5-INF-0460":
            configure()
            write("README.md", b"base\n")
            commit("base", "cherry-pick base")
            base_oid = head()
            run("switch_source", "checkout", "-b", "source")
            write("picked.txt", b"x" if variant == "boundary" else b"picked\n")
            commit("source", "isolated source commit")
            source_oid = head()
            run("switch_main", "checkout", "main")
            if variant != "negative":
                env["GIT_COMMITTER_DATE"] = "2000-01-02T00:00:00+0000"
            run("cherry_pick", "cherry-pick", source_oid if variant != "negative" else "deadbeefdeadbeefdeadbeefdeadbeefdeadbeef", check=variant != "negative")
            result.update({
                "base_oid": base_oid, "source_oid": source_oid, "head_oid": head(),
                "cherry_pick_exit_code": commands["cherry_pick"]["exit_code"],
                "picked_content_hex": (repo / "picked.txt").read_bytes().hex() if (repo / "picked.txt").exists() else None,
                "head_parents": run("head_parents", "rev-list", "--parents", "-n", "1", "HEAD").decode().strip().split()[1:],
                "worktree_clean": status() == "", "status_porcelain": status(),
            })

        elif case_id == "MGL5-INF-0461":
            configure()
            write("history.txt", b"base\n")
            commit("base", "revert base")
            root_oid = head()
            write("history.txt", b"base\nadded\n" if variant != "boundary" else b"base\nx\n")
            commit("change", "add source line")
            change_oid = head()
            target = "invalid-revert-target" if variant == "negative" else "HEAD"
            run("revert", "revert", "--no-edit", target, check=variant != "negative")
            result.update({
                "root_oid": root_oid, "change_oid": change_oid, "head_oid": head(),
                "revert_exit_code": commands["revert"]["exit_code"],
                "content_hex": (repo / "history.txt").read_bytes().hex(),
                "commit_count": int(run("count", "rev-list", "--count", "HEAD").decode().strip()),
                "change_is_ancestor": subprocess.run([executable, "merge-base", "--is-ancestor", change_oid, "HEAD"],
                                                     cwd=repo, env=env, capture_output=True, check=False, timeout=10).returncode == 0,
                "worktree_clean": status() == "", "status_porcelain": status(),
            })

        elif case_id == "MGL5-INF-0462":
            configure()
            write("base.txt", b"base\n")
            commit("base", "soft reset base")
            base_oid = head()
            if variant == "negative":
                commit("empty", "empty commit for no-op reset", allow_empty=True)
                previous_oid = head()
                run("soft_reset", "reset", "--soft", "HEAD")
            else:
                write("staged.txt", b"x" if variant == "boundary" else b"staged content\n")
                commit("change", "commit to uncommit")
                previous_oid = head()
                run("soft_reset", "reset", "--soft", "HEAD^")
            staged = run("staged_names", "diff", "--cached", "--name-only").decode().splitlines()
            result.update({
                "base_oid": base_oid, "previous_oid": previous_oid, "head_oid": head(),
                "staged_names": staged, "staged_diff": run("staged_diff", "diff", "--cached", "--stat").decode(),
                "file_hex": (repo / "staged.txt").read_bytes().hex() if (repo / "staged.txt").exists() else None,
                "soft_reset_exit_code": commands["soft_reset"]["exit_code"],
                "worktree_clean": status() == "", "status_porcelain": status(),
            })

        elif case_id == "MGL5-INF-0463":
            configure()
            committed = b"committed\n"
            write("protected.txt", committed)
            commit("base", "protected reset base")
            base_oid = head()
            dirty = b"discard only after checkpoint\n"
            if variant != "boundary":
                write("protected.txt", dirty)
            checkpoint = {
                "case_id": case_id, "head_oid": base_oid,
                "tracked_before_sha256": hashlib.sha256(dirty if variant != "boundary" else committed).hexdigest(),
                "tracked_committed_sha256": hashlib.sha256(committed).hexdigest(),
                "confirmed": variant != "negative",
            }
            checkpoint_bytes = (json.dumps(checkpoint, sort_keys=True, separators=(",", ":")) + "\n").encode()
            checkpoint_path = root / "checkpoint.json"
            checkpoint_path.write_bytes(checkpoint_bytes)
            checkpoint_sha256 = hashlib.sha256(checkpoint_bytes).hexdigest()
            confirmed = variant != "negative"
            reset_attempted = False
            if confirmed and checkpoint_path.is_file():
                reset_attempted = True
                run("guarded_reset_hard", "reset", "--hard", base_oid)
            result.update({
                "base_oid": base_oid, "head_oid": head(), "confirmed": confirmed,
                "checkpoint_exists": checkpoint_path.is_file(), "checkpoint_sha256": checkpoint_sha256,
                "checkpoint_record": checkpoint, "reset_attempted": reset_attempted,
                "reset_exit_code": commands.get("guarded_reset_hard", {}).get("exit_code"),
                "file_hex": (repo / "protected.txt").read_bytes().hex(),
                "worktree_clean": status() == "", "status_porcelain": status(),
                "discarded_content_sha256": hashlib.sha256(dirty).hexdigest(),
            })

        elif case_id == "MGL5-INF-0464":
            configure()
            write("stash.txt", b"base\n")
            commit("base", "stash base")
            if variant == "negative":
                run("stash_push", "stash", "push", "-m", "C05 empty stash", check=False)
            else:
                changed = b"x" if variant == "boundary" else b"stashed change\n"
                write("stash.txt", changed)
                run("stash_push", "stash", "push", "-m", "C05 source stash")
            stash_ref = subprocess.run([executable, "rev-parse", "--verify", "refs/stash"],
                                       cwd=repo, env=env, capture_output=True, check=False, timeout=10)
            stash_oid_before = stash_ref.stdout.decode().strip() if stash_ref.returncode == 0 else None
            if variant != "negative":
                run("switch_other", "checkout", "-b", "other")
                run("stash_pop", "stash", "pop")
            stash_after = subprocess.run([executable, "rev-parse", "--verify", "refs/stash"],
                                         cwd=repo, env=env, capture_output=True, check=False, timeout=10)
            result.update({
                "stash_oid_before": stash_oid_before,
                "stash_exists": stash_oid_before is not None,
                "stash_pop_exit_code": commands.get("stash_pop", {}).get("exit_code"),
                "stash_oid_after": stash_after.stdout.decode().strip() if stash_after.returncode == 0 else None,
                "file_hex": (repo / "stash.txt").read_bytes().hex(),
                "worktree_clean": status() == "", "status_porcelain": status(),
                "stash_push_exit_code": commands["stash_push"]["exit_code"],
            })

        elif case_id == "MGL5-INF-0465":
            configure()
            versions = (["GOOD 0\n", "GOOD 1\n", "BAD 2\n", "BAD 3\n"] if variant != "boundary" else ["GOOD 0\n", "BAD 1\n"])
            commits = []
            for index, content in enumerate(versions):
                write("probe.txt", content.encode())
                commit(f"bisect_{index}", f"bisect state {index}")
                commits.append(head())
            if variant == "negative":
                run("bisect_start", "bisect", "start")
                run("bisect_invalid_bad", "bisect", "bad", "deadbeefdeadbeefdeadbeefdeadbeefdeadbeef", check=False)
                run("bisect_reset", "bisect", "reset", check=False)
                bisect_run_exit = None
                bisect_head = None
                bisect_log = ""
            else:
                run("bisect_start", "bisect", "start", commits[-1], commits[0 if variant == "boundary" else 1])
                run("bisect_run", "bisect", "run", "sh", "-c", "grep -q GOOD probe.txt")
                bisect_run_exit = commands["bisect_run"]["exit_code"]
                bisect_head = head()
                bisect_log = run("bisect_log", "bisect", "log").decode()
                run("bisect_reset", "bisect", "reset")
            first_bad = commits[-2] if variant == "normal" else (commits[-1] if variant == "boundary" else None)
            result.update({
                "commits": commits, "first_bad_expected": first_bad, "bisect_head": bisect_head,
                "bisect_run_exit_code": bisect_run_exit, "bisect_log": bisect_log,
                "bisect_start_exit_code": commands["bisect_start"]["exit_code"],
                "bisect_invalid_bad_exit_code": commands.get("bisect_invalid_bad", {}).get("exit_code"),
                "bisect_reset_exit_code": commands.get("bisect_reset", {}).get("exit_code"),
                "head_after_reset": head(), "worktree_clean": status() == "", "status_porcelain": status(),
            })

        elif case_id == "MGL5-INF-0466":
            configure()
            write("release.txt", b"release\n")
            commit("release", "release candidate")
            target_oid = head()
            tag_name = "v" if variant == "boundary" else "v1.0"
            if variant == "negative":
                run("tag_create", "tag", tag_name, target_oid)
            else:
                run("tag_create", "tag", "-a", tag_name, "-m", "C05 annotated release", target_oid)
            tag_type = run("tag_type", "cat-file", "-t", f"refs/tags/{tag_name}").decode().strip()
            peeled_oid = run("tag_target", "rev-parse", f"refs/tags/{tag_name}^{{}}").decode().strip()
            tag_object = run("tag_object", "cat-file", "-p", f"refs/tags/{tag_name}").decode() if tag_type == "tag" else ""
            result.update({
                "tag_name": tag_name, "tag_type": tag_type, "target_oid": target_oid,
                "peeled_oid": peeled_oid, "tag_object": tag_object,
                "annotated": tag_type == "tag", "worktree_clean": status() == "",
                "status_porcelain": status(),
            })


        elif case_id == "MGL5-INF-0467":
            from cryptography.hazmat.primitives.asymmetric.ed25519 import (
                Ed25519PrivateKey,
            )
            from cryptography.hazmat.primitives.serialization import (
                Encoding,
                NoEncryption,
                PrivateFormat,
                PublicFormat,
            )

            name, email = ("A", "x@x.invalid") if variant == "boundary" else ("C05 Signer", "c05-signer@example.invalid")
            configure(name, email)
            key_seed = hashlib.sha256(f"C05-TEST-ONLY-SSH-SIGNER-{case_id}".encode()).digest()
            signing_key = Ed25519PrivateKey.from_private_bytes(key_seed)
            private_key = root / "signing_key"
            private_key.write_bytes(signing_key.private_bytes(Encoding.PEM, PrivateFormat.OpenSSH, NoEncryption()))
            os.chmod(private_key, 0o600)
            public_key = signing_key.public_key().public_bytes(Encoding.OpenSSH, PublicFormat.OpenSSH).decode() + " C05 fixture"
            public_key_path = root / "signing_key.pub"
            public_key_path.write_text(public_key + "\n", encoding="utf-8")
            allowed = root / "allowed_signers"
            allowed.write_text(f'{email} namespaces="git" {public_key}\n', encoding="utf-8")
            run("sign_format", "config", "gpg.format", "ssh")
            run("signing_key", "config", "user.signingkey", str(private_key))
            run("allowed_signers", "config", "gpg.ssh.allowedSignersFile", str(allowed))
            write("signed.txt", b"signed fixture\n")
            run("stage_signed", "add", "--", "signed.txt")
            run("signed_commit", "commit", "-q", "-S", "-m", "C05 signed commit")
            if variant == "negative":
                wrong_seed = hashlib.sha256(f"C05-TEST-ONLY-SSH-WRONG-KEY-{case_id}".encode()).digest()
                wrong_key = Ed25519PrivateKey.from_private_bytes(wrong_seed)
                wrong_public_key = wrong_key.public_key().public_bytes(Encoding.OpenSSH, PublicFormat.OpenSSH).decode() + " C05 wrong fixture"
                allowed.write_text(f'{email} namespaces="git" {wrong_public_key}\n', encoding="utf-8")
            run("verify_signed_commit", "verify-commit", "HEAD", check=variant != "negative")
            result.update({
                "signer_email": email, "signature_valid": commands["verify_signed_commit"]["exit_code"] == 0,
                "verify_exit_code": commands["verify_signed_commit"]["exit_code"],
                "head_oid": head(), "commit_signature_present": "gpgsig" in run("signed_object", "cat-file", "-p", "HEAD").decode(errors="replace"),
                "public_key_sha256": hashlib.sha256(public_key_path.read_bytes()).hexdigest(),
                "allowed_signers_sha256": hashlib.sha256(allowed.read_bytes()).hexdigest(),
                "worktree_clean": status() == "", "status_porcelain": status(),
            })

        elif case_id == "MGL5-INF-0468":
            configure()
            hook = repo / ".git" / "hooks" / "pre-commit"
            hook.write_text(
                "#!/usr/bin/env python3\nimport json, subprocess, sys\n"
                "paths = subprocess.check_output(['git','diff','--cached','--name-only','-z']).decode().split('\\0')\n"
                "for name in filter(None, paths):\n"
                "    if name == 'payload.json':\n"
                "        try:\n"
                "            with open(name, encoding='utf-8') as stream: json.load(stream)\n"
                "        except Exception:\n"
                "            print('C05_HOOK_REJECTED_MALFORMED_JSON', file=sys.stderr); sys.exit(42)\n",
                encoding="utf-8",
            )
            os.chmod(hook, 0o755)
            payload = b'{"ok":true}\n' if variant == "negative" else (b"" if variant == "boundary" else b'{"ok":\n')
            write("payload.json", payload)
            run("stage_payload", "add", "--", "payload.json")
            run("hook_commit", "commit", "-q", "-m", "pre-commit fixture", check=variant == "negative")
            head_result = run("head_optional", "rev-parse", "--verify", "HEAD", check=False)
            result.update({
                "payload_sha256": hashlib.sha256(payload).hexdigest(),
                "hook_exit_code": commands["hook_commit"]["exit_code"],
                "hook_diagnostic": "C05_HOOK_REJECTED_MALFORMED_JSON" in commands["hook_commit"]["stderr"],
                "commit_created": commands["head_optional"]["exit_code"] == 0,
                "head_oid": head_result.decode().strip() if head_result else None,
                "worktree_clean": status() == "", "status_porcelain": status(),
            })

        elif case_id == "MGL5-INF-0469":
            configure()
            write("tracked.log", b"tracked baseline\n")
            commit("tracked", "track log before ignore")
            pattern = "*.tmp\n" if variant == "boundary" else ("# deliberately no log ignore\n" if variant == "negative" else "*.log\n")
            write(".gitignore", pattern.encode())
            ignored_name = "ignored.tmp" if variant == "boundary" else "ignored.log"
            run("stage_ignore", "add", ".gitignore")
            commit("ignore", "add ignore rule")
            write(ignored_name, b"ignored candidate\n")
            write("tracked.log", b"tracked changed after ignore\n")
            run("check_ignored", "check-ignore", "-q", ignored_name, check=False)
            run("check_tracked", "ls-files", "--error-unmatch", "tracked.log", check=False)
            run("check_tracked_ignore", "check-ignore", "-q", "tracked.log", check=False)
            status_text = status()
            result.update({
                "ignored_name": ignored_name, "ignored": commands["check_ignored"]["exit_code"] == 0,
                "tracked_indexed": commands["check_tracked"]["exit_code"] == 0,
                "tracked_is_ignored": commands["check_tracked_ignore"]["exit_code"] == 0,
                "tracked_modified_visible": "tracked.log" in status_text,
                "untracked_visible": ignored_name in status_text,
                "gitignore_sha256": hashlib.sha256((repo / ".gitignore").read_bytes()).hexdigest(),
                "worktree_clean": status_text == "", "status_porcelain": status_text,
            })

        elif case_id == "MGL5-INF-0470":
            configure()
            hook = repo / ".git" / "hooks" / "pre-commit"
            hook.write_text(
                "#!/usr/bin/env python3\nimport subprocess, sys\n"
                "names = subprocess.check_output(['git','diff','--cached','--name-only','-z']).decode().split('\\0')\n"
                "for name in filter(None, names):\n"
                "    data = subprocess.check_output(['git','show',':' + name])\n"
                "    if len(data) > 1024:\n"
                "        print('C05_FILE_LIMIT_EXCEEDED:' + name, file=sys.stderr); sys.exit(43)\n",
                encoding="utf-8",
            )
            os.chmod(hook, 0o755)
            if variant == "normal":
                write("within-limit.bin", b"x" * 1024)
                run("stage_within", "add", "--", "within-limit.bin")
                run("commit_within", "commit", "-q", "-m", "within file policy limit")
                write("oversize.bin", b"x" * 1025)
                run("stage_oversize", "add", "--", "oversize.bin")
                run("commit_oversize", "commit", "-q", "-m", "oversize fixture", check=False)
                result.update({
                    "within_size": 1024, "within_commit_exit_code": commands["commit_within"]["exit_code"],
                    "oversize_size": 1025, "oversize_commit_exit_code": commands["commit_oversize"]["exit_code"],
                    "oversize_rejected": commands["commit_oversize"]["exit_code"] != 0,
                    "limit_diagnostic": "C05_FILE_LIMIT_EXCEEDED" in commands["commit_oversize"]["stderr"],
                })
            else:
                payload_size = 1025 if variant == "negative" else 1024
                write("payload.bin", b"x" * payload_size)
                run("stage_large", "add", "--", "payload.bin")
                run("commit_large", "commit", "-q", "-m", "large file fixture", check=False)
                result.update({
                    "payload_size": payload_size, "commit_exit_code": commands["commit_large"]["exit_code"],
                    "rejected": commands["commit_large"]["exit_code"] != 0,
                    "limit_diagnostic": "C05_FILE_LIMIT_EXCEEDED" in commands["commit_large"]["stderr"],
                })
            result.update({
                "limit_bytes": 1024,
                "head_oid": run("head_optional", "rev-parse", "--verify", "HEAD", check=False).decode().strip() or None,
                "worktree_clean": status() == "", "status_porcelain": status(),
            })

        elif case_id == "MGL5-INF-0471":
            if shutil.which("git-lfs") is None:
                raise RuntimeError("git-lfs unavailable")
            configure()
            run("lfs_version", "lfs", "version")
            run("lfs_install", "lfs", "install", "--local")
            run("lfs_track", "lfs", "track", "*.bin")
            payload = b"x" if variant == "boundary" else (b"ordinary file\n" if variant == "negative" else b"C05-LFS-PAYLOAD\n" * 1024)
            if variant == "negative":
                run("lfs_untrack", "lfs", "untrack", "*.bin")

            # Git LFS uses a standards-compatible loopback Batch API. This keeps
            # the complete upload/download proof inside the disposable fixture
            # while exercising real git-lfs clean, push, fetch and checkout.
            lfs_objects: dict[str, bytes] = {}

            class LfsHandler(BaseHTTPRequestHandler):
                def log_message(self, format: str, *args: object) -> None:
                    return

                def _json(self, status: int, value: dict) -> None:
                    body = json.dumps(value, sort_keys=True).encode("utf-8")
                    self.send_response(status)
                    self.send_header("Content-Type", "application/vnd.git-lfs+json")
                    self.send_header("Content-Length", str(len(body)))
                    self.end_headers()
                    self.wfile.write(body)

                def do_POST(self) -> None:
                    length = int(self.headers.get("Content-Length", "0"))
                    body = json.loads(self.rfile.read(length) or b"{}")
                    if self.path.endswith("/objects/batch"):
                        operation = body.get("operation")
                        objects = []
                        for item in body.get("objects", []):
                            oid = item.get("oid", "")
                            size = item.get("size", -1)
                            if operation == "upload":
                                objects.append({
                                    "oid": oid,
                                    "size": size,
                                    "authenticated": True,
                                    "actions": {
                                        "upload": {"href": f"http://127.0.0.1:{self.server.server_port}/objects/{oid}"},
                                        "verify": {"href": f"http://127.0.0.1:{self.server.server_port}/objects/{oid}/verify"},
                                    },
                                })
                            elif operation == "download" and oid in lfs_objects:
                                objects.append({
                                    "oid": oid,
                                    "size": size,
                                    "authenticated": True,
                                    "actions": {"download": {"href": f"http://127.0.0.1:{self.server.server_port}/objects/{oid}"}},
                                })
                            else:
                                objects.append({"oid": oid, "size": size, "error": {"code": 404, "message": "fixture object not found"}})
                        self._json(200, {"transfer": "basic", "objects": objects})
                        return
                    if self.path.endswith("/verify"):
                        self._json(200, {})
                        return
                    self._json(404, {"message": "unsupported LFS endpoint"})

                def do_PUT(self) -> None:
                    oid = self.path.rsplit("/", 1)[-1]
                    length = int(self.headers.get("Content-Length", "0"))
                    payload_bytes = self.rfile.read(length)
                    if hashlib.sha256(payload_bytes).hexdigest() != oid:
                        self._json(422, {"message": "SHA-256 object identity mismatch"})
                        return
                    lfs_objects[oid] = payload_bytes
                    self.send_response(200)
                    self.send_header("Content-Length", "0")
                    self.end_headers()

                def do_GET(self) -> None:
                    oid = self.path.rsplit("/", 1)[-1]
                    payload_bytes = lfs_objects.get(oid)
                    if payload_bytes is None:
                        self._json(404, {"message": "fixture object not found"})
                        return
                    self.send_response(200)
                    self.send_header("Content-Type", "application/octet-stream")
                    self.send_header("Content-Length", str(len(payload_bytes)))
                    self.end_headers()
                    self.wfile.write(payload_bytes)

            server = ThreadingHTTPServer(("127.0.0.1", 0), LfsHandler)
            server.daemon_threads = True
            server_thread = threading.Thread(target=server.serve_forever, daemon=True)
            server_thread.start()
            try:
                endpoint = f"http://127.0.0.1:{server.server_port}/info/lfs"
                run("lfs_endpoint", "config", "lfs.url", endpoint)
                write(".lfsconfig", f"[lfs]\n    url = {endpoint}\n".encode())
                write("asset.bin", payload)
                commit("asset", "add LFS fixture")
                pointer = run("pointer", "show", "HEAD:asset.bin").decode()
                pointer_hash = next((line.split(":", 1)[1] for line in pointer.splitlines() if line.startswith("oid sha256:")), None)
                bare = root / "remote.git"
                run_at("remote_init", root, "init", "--bare", str(bare))
                run_at("remote_head_main", bare, "symbolic-ref", "HEAD", "refs/heads/main")
                run("remote_origin", "remote", "add", "origin", bare.as_uri())
                run("push_git", "push", "-u", "origin", "main")
                run("push_lfs", "lfs", "push", "origin", "main", check=variant != "negative")
                remote_matches = lfs_objects.get(pointer_hash) if pointer_hash else None
                clone = root / "clone"
                env["GIT_LFS_SKIP_SMUDGE"] = "1"
                run_at("clone_remote", root, "clone", bare.as_uri(), str(clone))
                if variant != "negative":
                    run_at("clone_lfs_install", clone, "lfs", "install", "--local")
                    run_at("clone_lfs_endpoint", clone, "config", "lfs.url", endpoint)
                if variant == "negative":
                    clone_pull_exit = 0
                else:
                    run_at("clone_lfs_pull", clone, "lfs", "pull", "origin", "main")
                    clone_pull_exit = commands["clone_lfs_pull"]["exit_code"]
                recovered = clone / "asset.bin"
                result.update({
                    "lfs_version": commands["lfs_version"]["stdout"].strip(),
                    "pointer_present": "version https://git-lfs.github.com/spec/v1" in pointer,
                    "pointer_sha256": pointer_hash,
                    "payload_sha256": hashlib.sha256(payload).hexdigest(),
                    "pointer_matches_payload": pointer_hash == hashlib.sha256(payload).hexdigest(),
                    "lfs_push_exit_code": commands["push_lfs"]["exit_code"],
                    "remote_object_present": remote_matches is not None,
                    "remote_object_sha256": hashlib.sha256(remote_matches).hexdigest() if remote_matches is not None else None,
                    "clone_pull_exit_code": clone_pull_exit,
                    "recovered_sha256": hashlib.sha256(recovered.read_bytes()).hexdigest() if recovered.exists() else None,
                    "worktree_clean": run_at("local_status", repo, "status", "--porcelain").decode() == "",
                    "status_porcelain": run_at("local_status_snapshot", repo, "status", "--porcelain").decode(),
                })
            finally:
                server.shutdown()
                server.server_close()
                server_thread.join(timeout=2)
        elif case_id == "MGL5-INF-0472":
            configure()
            child = root / "child"; child.mkdir()
            run_at("child_init", child, "init", "-q", "-b", "main")
            run_at("child_name", child, "config", "user.name", "C05 Child")
            run_at("child_email", child, "config", "user.email", "child@example.invalid")
            if variant != "negative":
                (child / "child.txt").write_bytes(b"x" if variant == "boundary" else b"child fixture\n")
                run_at("child_add", child, "add", ".")
                run_at("child_commit", child, "commit", "-q", "-m", "child pin")
            run("submodule_add", "-c", "protocol.file.allow=always", "submodule", "add", child.as_uri(), "deps/child", check=variant != "negative")
            if variant == "negative":
                run("gitlink", "ls-tree", "HEAD", "deps/child", check=False)
            else:
                run("gitlink", "ls-files", "--stage", "deps/child")
            gitmodules = (repo / ".gitmodules").read_text(encoding="utf-8") if (repo / ".gitmodules").exists() else ""
            result.update({
                "submodule_add_exit_code": commands["submodule_add"]["exit_code"],
                "gitmodules_url_present": child.as_uri() in gitmodules,
                "gitlink_present": "160000" in commands["gitlink"]["stdout"],
                "gitlink_record": commands["gitlink"]["stdout"].strip(),
                "child_head": run_at("child_head", child, "rev-parse", "HEAD", check=False).decode().strip() or None,
                "worktree_clean": status() == "", "status_porcelain": status(),
            })

        elif case_id == "MGL5-INF-0473":
            configure()
            write("README.md", b"parent baseline\n")
            commit("parent_baseline", "parent baseline before submodule")
            child = root / "child"; child.mkdir()
            run_at("child_init", child, "init", "-q", "-b", "main")
            run_at("child_name", child, "config", "user.name", "C05 Child")
            run_at("child_email", child, "config", "user.email", "child@example.invalid")
            (child / "version.txt").write_bytes(b"v1\n")
            run_at("child_add_v1", child, "add", ".")
            run_at("child_commit_v1", child, "commit", "-q", "-m", "child v1")
            old_oid = run_at("child_old_oid", child, "rev-parse", "HEAD").decode().strip()
            run("submodule_add", "-c", "protocol.file.allow=always", "submodule", "add", "-b", "main", child.as_uri(), "deps/child")
            commit("submodule_initial", "record initial child gitlink")
            base_link = run("parent_gitlink_v1", "ls-tree", "HEAD", "deps/child").decode().strip()
            new_oid = None
            if variant == "negative":
                run("update_remote_missing", "-c", "protocol.file.allow=always", "submodule", "update", "--remote", "missing", check=False)
            else:
                (child / "version.txt").write_bytes(b"v2\n" if variant == "boundary" else b"v2 updated\n")
                run_at("child_add_v2", child, "add", ".")
                run_at("child_commit_v2", child, "commit", "-q", "-m", "child v2")
                new_oid = run_at("child_new_oid", child, "rev-parse", "HEAD").decode().strip()
                run("submodule_update", "-c", "protocol.file.allow=always", "submodule", "update", "--remote", "deps/child")
                run("stage_gitlink", "add", "deps/child")
                commit("update_gitlink", "update submodule gitlink")
            current = run_at("submodule_head", repo / "deps" / "child", "rev-parse", "HEAD", check=False).decode().strip() or None
            link = run("gitlink_current", "ls-tree", "HEAD", "deps/child", check=False).decode().strip()
            result.update({
                "old_oid": old_oid, "new_oid": new_oid, "base_gitlink": base_link,
                "current_gitlink": link, "submodule_head": current,
                "update_exit_code": commands.get("submodule_update", commands.get("update_remote_missing", {})).get("exit_code"),
                "submodule_updated": current == (new_oid if new_oid else old_oid),
                "worktree_clean": status() == "", "status_porcelain": status(),
            })

        elif case_id == "MGL5-INF-0474":
            configure()
            write("src/legacy.txt", b"alpha line\nbeta line\ngamma line\n")
            commit("legacy", "add legacy file"); old_oid = head()
            run("rename", "mv", "src/legacy.txt", "src/current.txt")
            if variant == "negative":
                write("src/current.txt", b"unrelated content\n" * 8)
            elif variant == "normal":
                write("src/current.txt", b"alpha line\nbeta line\ngamma updated\n")
            commit("renamed", "rename file")
            follows = run("follow_history", "log", "--follow", "--format=%H", "--", "src/current.txt").decode().splitlines()
            result.update({
                "old_commit_oid": old_oid, "follow_commits": follows,
                "source_commit_found": old_oid in follows,
                "similarity_summary": run("similarity", "diff", "--summary", "HEAD^", "HEAD").decode(),
                "worktree_clean": status() == "", "status_porcelain": status(),
            })

        elif case_id == "MGL5-INF-0475":
            configure()
            payload = b"first\n" if variant == "boundary" else b"first\nsecond\nthird\n"
            write("blame.txt", payload); commit("initial", "initial blame lines"); first_oid = head()
            if variant == "negative":
                run("blame", "blame", "-L", "99,99", "--", "blame.txt", check=False)
            else:
                if variant == "normal":
                    write("blame.txt", b"first\nsecond changed\nthird\n"); commit("edit", "edit second line")
                run("blame", "blame", "--line-porcelain", "--", "blame.txt")
            commits = sorted({line.split()[0] for line in commands["blame"]["stdout"].splitlines() if len(line.split()) >= 3 and len(line.split()[0]) in {40,64}})
            types = {oid: run(f"verify_{oid[:8]}", "cat-file", "-t", oid, check=False).decode().strip() for oid in commits}
            result.update({
                "blame_exit_code": commands["blame"]["exit_code"], "blame_commits": commits,
                "commit_types": types, "first_oid": first_oid, "worktree_clean": status() == "",
                "status_porcelain": status(),
            })

        elif case_id == "MGL5-INF-0476":
            configure()
            write("corrupt.txt", b"x" if variant == "boundary" else b"object to corrupt\n")
            commit("corruptible", "create object for fsck")
            target = run("target_blob", "rev-parse", "HEAD:corrupt.txt").decode().strip()
            object_path = repo / ".git" / "objects" / target[:2] / target[2:]
            original = object_path.read_bytes()
            if variant != "negative":
                os.chmod(object_path, 0o600)
                object_path.write_bytes(b"C05-CORRUPTED-OBJECT\n" + original[:16])
            run("fsck", "fsck", "--full", "--strict", check=False)
            diagnostic = commands["fsck"]["stderr"] + commands["fsck"]["stdout"]
            result.update({
                "target_oid": target, "corrupted": variant != "negative",
                "corrupt_file_sha256": hashlib.sha256(object_path.read_bytes()).hexdigest(),
                "fsck_exit_code": commands["fsck"]["exit_code"],
                "fsck_detected_corruption": commands["fsck"]["exit_code"] != 0 and target[:12] in diagnostic,
                "fsck_diagnostic": diagnostic, "worktree_clean": status() == "",
                "status_porcelain": status(),
            })

        elif case_id == "MGL5-INF-0477":
            configure()
            count = 2 if variant == "boundary" else 3
            commits = []
            for index in range(count):
                write(f"history-{index}.txt", f"revision-{index}\n".encode())
                commit(f"origin_{index}", f"shallow history {index}")
                commits.append(head())
            shallow = root / "shallow"
            run_at("shallow_clone", root, "clone", "--depth=1", repo.as_uri(), str(shallow))
            shallow_state = run_at("is_shallow", shallow, "rev-parse", "--is-shallow-repository").decode().strip()
            shallow_count = int(run_at("shallow_count", shallow, "rev-list", "--all", "--count").decode().strip())
            run_at("old_before", shallow, "cat-file", "-e", f"{commits[0]}^{{commit}}", check=False)
            if variant == "normal":
                run_at("deepen", shallow, "fetch", "--deepen=2", "origin", "main")
            elif variant == "boundary":
                run_at("deepen", shallow, "fetch", "--deepen=1", "origin", "main")
            run_at("old_after", shallow, "cat-file", "-e", f"{commits[0]}^{{commit}}", check=False)
            result.update({
                "is_shallow_initially": shallow_state == "true", "shallow_commit_count": shallow_count,
                "old_commit_visible_before": commands["old_before"]["exit_code"] == 0,
                "old_commit_visible_after": commands["old_after"]["exit_code"] == 0,
                "deepen_exit_code": commands.get("deepen", {}).get("exit_code"),
                "old_commit_oid": commits[0], "latest_commit_oid": commits[-1],
                "worktree_clean": status() == "", "status_porcelain": status(),
            })


        elif case_id == "MGL5-INF-0478":
            configure()
            write("README.md", b"mirror fixture\n"); commit("main", "mirror main commit")
            if variant != "boundary":
                run("side_branch", "checkout", "-b", "side")
                write("side.txt", b"side object\n"); commit("side", "mirror side branch")
                run("back_main", "checkout", "main")
                run("tag_side", "tag", "v-side", "side")
            source_refs = run("source_refs", "for-each-ref", "--format=%(refname) %(objectname)").decode().splitlines()
            mirror = root / "mirror.git"
            if variant == "negative":
                run_at("clone_mirror", root, "clone", "--bare", "--single-branch", "--branch", "main", repo.as_uri(), str(mirror))
            else:
                run_at("clone_mirror", root, "clone", "--mirror", repo.as_uri(), str(mirror))
            mirror_refs = run_at("mirror_refs", mirror, "for-each-ref", "--format=%(refname) %(objectname)").decode().splitlines()
            mirror_mode_result = run_at("mirror_config", mirror, "config", "--bool", "--get", "remote.origin.mirror", check=False).decode().strip()
            mirror_mode = mirror_mode_result or "false"
            source_objects = run("source_objects", "rev-list", "--all", "--objects").decode().splitlines()
            mirror_objects = run_at("mirror_objects", mirror, "rev-list", "--all", "--objects").decode().splitlines()
            result.update({
                "source_refs": sorted(source_refs), "mirror_refs": sorted(mirror_refs),
                "refs_equal": sorted(source_refs) == sorted(mirror_refs),
                "mirror_mode": mirror_mode, "source_object_count": len(source_objects),
                "mirror_object_count": len(mirror_objects),
                "object_ids_equal": {item.split()[0] for item in source_objects} == {item.split()[0] for item in mirror_objects},
                "mirror_bare": run_at("mirror_bare", mirror, "rev-parse", "--is-bare-repository").decode().strip() == "true",
                "worktree_clean": status() == "", "status_porcelain": status(),
            })

        elif case_id == "MGL5-INF-0479":
            configure()
            write("README.md", b"remote base\n"); commit("base", "remote baseline")
            bare = root / "origin.git"
            run_at("origin_init", root, "init", "--bare", str(bare))
            run_at("origin_head_main", bare, "symbolic-ref", "HEAD", "refs/heads/main")
            run("origin_add", "remote", "add", "origin", bare.as_uri())
            run("origin_push_base", "push", "-u", "origin", "main")
            local = root / "local"
            run_at("clone_local", root, "clone", bare.as_uri(), str(local))
            writer = root / "writer"
            run_at("clone_writer", root, "clone", bare.as_uri(), str(writer))
            run_at("writer_name", writer, "config", "user.name", "C05 Writer")
            run_at("writer_email", writer, "config", "user.email", "writer@example.invalid")
            payload = b"x" if variant == "boundary" else b"remote update\n"
            (writer / "README.md").write_bytes(payload)
            run_at("writer_add", writer, "add", "README.md")
            run_at("writer_commit", writer, "commit", "-q", "-m", "remote update")
            remote_oid = run_at("writer_head", writer, "rev-parse", "HEAD").decode().strip()
            run_at("writer_push", writer, "push", "origin", "main")
            local_before = run_at("local_head_before", local, "rev-parse", "HEAD").decode().strip()
            run_at("fetch", local, "fetch", "origin")
            local_after_fetch = run_at("local_head_after_fetch", local, "rev-parse", "HEAD").decode().strip()
            tracking_after_fetch = run_at("tracking_after_fetch", local, "rev-parse", "refs/remotes/origin/main").decode().strip()
            pull_exit = None
            if variant != "negative":
                run_at("pull", local, "pull", "--ff-only", "origin", "main")
                pull_exit = commands["pull"]["exit_code"]
            local_after_pull = run_at("local_head_after_pull", local, "rev-parse", "HEAD").decode().strip()
            result.update({
                "local_head_before": local_before, "local_head_after_fetch": local_after_fetch,
                "tracking_after_fetch": tracking_after_fetch, "local_head_after_pull": local_after_pull,
                "remote_oid": remote_oid, "pull_exit_code": pull_exit,
                "fetch_exit_code": commands["fetch"]["exit_code"],
                "fetch_integrated": local_after_fetch == remote_oid,
                "pull_integrated": local_after_pull == remote_oid,
                "worktree_clean": run_at("local_status", local, "status", "--porcelain").decode() == "",
                "status_porcelain": status(),
            })

        elif case_id == "MGL5-INF-0480":
            configure()
            write("README.md", b"base\n"); commit("base", "push base")
            bare = root / "origin.git"
            run_at("origin_init", root, "init", "--bare", str(bare))
            run_at("origin_head_main", bare, "symbolic-ref", "HEAD", "refs/heads/main")
            hook = bare / "hooks" / "pre-receive"
            hook.write_text(
                "#!/bin/sh\n"
                "while read old new ref; do\n"
                "  if [ \"$old\" != \"0000000000000000000000000000000000000000\" ] && ! git merge-base --is-ancestor \"$old\" \"$new\"; then\n"
                "    echo C05_NON_FAST_FORWARD_REJECTED >&2; exit 1\n"
                "  fi\n"
                "done\n",
                encoding="utf-8",
            )
            os.chmod(hook, 0o755)
            run("origin_add", "remote", "add", "origin", bare.as_uri())
            run("origin_push_base", "push", "-u", "origin", "main")
            remote_before = run_at("remote_before", bare, "rev-parse", "refs/heads/main").decode().strip()
            left = root / "left"; right = root / "right"
            run_at("clone_left", root, "clone", bare.as_uri(), str(left))
            run_at("clone_right", root, "clone", bare.as_uri(), str(right))
            for name, email in ((left, "left@example.invalid"), (right, "right@example.invalid")):
                run_at(f"name_{name.name}", name, "config", "user.name", name.name)
                run_at(f"email_{name.name}", name, "config", "user.email", email)
            if variant == "boundary":
                (left / "README.md").write_bytes(b"fast forward\n")
                run_at("left_add", left, "add", "README.md")
                run_at("left_commit", left, "commit", "-q", "-m", "fast-forward")
                run_at("push_attempt", left, "push", "origin", "main")
            else:
                (left / "left.txt").write_bytes(b"left history\n")
                run_at("left_add", left, "add", "left.txt")
                run_at("left_commit", left, "commit", "-q", "-m", "left advance")
                run_at("left_push", left, "push", "origin", "main")
                remote_before = run_at("remote_before_divergent_attempt", bare, "rev-parse", "refs/heads/main").decode().strip()
                (right / "right.txt").write_bytes(b"right history\n")
                run_at("right_add", right, "add", "right.txt")
                run_at("right_commit", right, "commit", "-q", "-m", "right divergent")
                push_args = ["push", "origin", "main"]
                if variant == "negative":
                    push_args.insert(1, "--force")
                run_at("push_attempt", right, *push_args, check=False)
            remote_after = run_at("remote_after", bare, "rev-parse", "refs/heads/main").decode().strip()
            result.update({
                "variant": variant, "push_exit_code": commands["push_attempt"]["exit_code"],
                "push_rejected": commands["push_attempt"]["exit_code"] != 0,
                "policy_diagnostic": "C05_NON_FAST_FORWARD_REJECTED" in commands["push_attempt"]["stderr"],
                "remote_before": remote_before, "remote_after": remote_after,
                "remote_unchanged": remote_before == remote_after,
                "worktree_clean": run("final_status", "status", "--porcelain").decode() == "",
            })

        result["command_results"] = commands
        return result


_git_probe_0451 = git_probe

def git_probe(case_id: str, variant: str, fixture: dict) -> dict:
    number = int(case_id[-4:]) if isinstance(case_id, str) and case_id.startswith("MGL5-INF-") else 0
    if 481 <= number <= 500:
        from metagente_luna_s3.d10_git_advanced_exec import git_advanced_probe
        return git_advanced_probe(case_id, variant, fixture)
    if case_id == "MGL5-INF-0451":
        return _git_probe_0451(case_id, variant, fixture)
    return _git_extended_probe(case_id, variant, fixture)
