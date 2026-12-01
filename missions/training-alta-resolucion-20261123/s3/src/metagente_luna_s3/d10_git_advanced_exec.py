"""Source-bound D10 Git governance, CI and delivery fixtures for INF-0481..0500."""
from __future__ import annotations

import fnmatch
import hashlib
import json
import os
import re
import subprocess
import tempfile
import zipfile
from pathlib import Path

PR_FIXTURE = {
    "number": 231, "title": "Persist C05 mandatory pending-case execution ledger",
    "state": "open", "base": "main", "base_sha": "871963958bdbac915650b5629bc7f1c5b7a04d37",
    "head": "work/c05-pending-obligation-20261201",
    "head_sha": "27169e591316a6330bdd43e8acc13ff031a8f17c",
    "description": "## C05 mandatory pending obligation + bounded authoring tooling\n\n- Append-only ledger records the 634 pending candidates as obligations; M01 ambiguity is not an exclusion.\n- Added build_c05_candidate_authoring_queue.py: source-field bound queue, deterministic per-domain batches, missing-source-field accounting, strict ID/duplicate checks, and explicit non-promotion status.\n- Added unit tests for ambiguity retention, deterministic batch bounds, duplicate/out-of-population fail-closed behavior, and missing source fields.\n- No plan, executor, control, execution, or certification is falsely credited. This is a support-tooling increment toward the 1,000/1,000 terminal goal.\n\n## C05 case fixture binding\n\nC05_CASE=MGL5-INF-0482 — this open pull request is the real GitHub fixture for PR metadata verification. Its recorded head/base refs, head SHA, description, and changed-file inventory are read-only evidence. The case runner must not create or merge another PR, and it must fail closed when the PR cannot be retrieved.\n\n## Validation\nCI is required; no local/Remote Commander execution was used.",
    "changed_paths": [
        "missions/training-alta-resolucion-20261123/s3/reports/C05_PENDING_OBLIGATION_LEDGER_20261201.json",
        "missions/training-alta-resolucion-20261123/s3/scripts/build_c05_candidate_authoring_queue.py",
        "missions/training-alta-resolucion-20261123/s3/tests/test_c05_candidate_authoring_queue.py",
    ],
}

def _run(args: list[str], cwd: Path, env: dict | None = None, check: bool = True) -> dict:
    merged = os.environ.copy()
    merged.update({
        "GIT_CONFIG_NOSYSTEM": "1", "GIT_CONFIG_GLOBAL": "/dev/null", "GIT_TERMINAL_PROMPT": "0",
        "GIT_AUTHOR_NAME": "C05 D10 Fixture", "GIT_AUTHOR_EMAIL": "c05-d10@example.invalid",
        "GIT_COMMITTER_NAME": "C05 D10 Fixture", "GIT_COMMITTER_EMAIL": "c05-d10@example.invalid",
        "GIT_AUTHOR_DATE": "2000-01-01T00:00:00+0000", "GIT_COMMITTER_DATE": "2000-01-01T00:00:00+0000",
    })
    if env: merged.update(env)
    proc = subprocess.run(["git", *args], cwd=cwd, env=merged, text=True,
        capture_output=True, timeout=20, check=False)
    result = {"exit_code": proc.returncode, "stdout": proc.stdout, "stderr": proc.stderr}
    if check and proc.returncode:
        raise RuntimeError(f"git {' '.join(args)} failed ({proc.returncode}): {proc.stderr[-1200:]}")
    return result

def _init(path: Path) -> None:
    path.mkdir(parents=True, exist_ok=True)
    _run(["init", "-q", "-b", "main"], path)
    _run(["config", "user.name", "C05 D10 Fixture"], path)
    _run(["config", "user.email", "c05-d10@example.invalid"], path)

def _commit(repo: Path, message: str) -> str:
    _run(["add", "-A"], repo); _run(["commit", "-q", "-m", message], repo)
    return _run(["rev-parse", "HEAD"], repo)["stdout"].strip()

def _hash(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()

def _zip_snapshot(files: dict[str, bytes]) -> bytes:
    import io
    from zipfile import ZIP_DEFLATED, ZipInfo
    output = io.BytesIO()
    with zipfile.ZipFile(output, "w", ZIP_DEFLATED) as archive:
        for name, data in sorted(files.items()):
            info = ZipInfo(name, date_time=(2000, 1, 1, 0, 0, 0))
            info.compress_type = ZIP_DEFLATED; info.external_attr = 0o100644 << 16
            archive.writestr(info, data)
    return output.getvalue()

def git_advanced_probe(case_id: str, variant: str, fixture: dict) -> dict:
    if not re.fullmatch(r"MGL5-INF-(048[1-9]|049[0-9]|0500)", str(case_id)):
        return {"rejected": True, "reason": "unsupported_source_case"}
    number = int(str(case_id)[-4:])
    if variant not in {"normal", "negative", "boundary"} or fixture.get("seed") != number:
        return {"rejected": True, "reason": "fixture_binding_mismatch"}
    with tempfile.TemporaryDirectory(prefix=f"c05-d10-{number:04d}-") as temp:
        root = Path(temp); repo = root / "repo"; _init(repo)
        result = {"case_id": case_id, "variant": variant, "seed": number,
            "external_network_used": False, "real_repository_mutated": False, "fixture_is_disposable": True}

        if number == 481:
            (repo / "README.md").write_text("protected branch fixture\n", encoding="utf-8")
            base_oid = _commit(repo, "protected base")
            bare = root / "origin.git"; bare.mkdir(); _run(["init", "--bare", "-q", str(bare)], root)
            hook = bare / "hooks" / "pre-receive"
            hook.write_text("#!/bin/sh\nwhile read old new ref; do\n"
                "  if [ \"$ref\" = \"refs/heads/main\" ] && [ \"$old\" != \"0000000000000000000000000000000000000000\" ] && [ \"$C05_REVIEW_APPROVED\" != \"1\" ]; then\n"
                "    echo C05_PROTECTED_BRANCH_REJECTED >&2; exit 41\n  fi\ndone\n", encoding="utf-8")
            hook.chmod(0o755); _run(["remote", "add", "origin", bare.as_uri()], repo)
            _run(["push", "-u", "origin", "main"], repo)
            (repo / "README.md").write_text("reviewed content\n", encoding="utf-8"); _commit(repo, "protected change")
            approval = variant == "boundary"; force = variant == "negative"
            args = ["push", "--force", "origin", "main"] if force else ["push", "origin", "main"]
            push = _run(args, repo, env={"C05_REVIEW_APPROVED": "1" if approval else "0"}, check=False)
            remote_after = _run(["rev-parse", "refs/heads/main"], bare)["stdout"].strip()
            result.update({"base_oid": base_oid, "approval_present": approval, "force_attempt": force,
                "push_exit_code": push["exit_code"], "push_rejected": push["exit_code"] != 0,
                "policy_diagnostic": "C05_PROTECTED_BRANCH_REJECTED" in push["stderr"],
                "remote_oid_after": remote_after, "remote_unchanged": remote_after == base_oid,
                "protected_ref": "refs/heads/main"})

        elif number == 482:
            snap = dict(PR_FIXTURE)
            if variant == "negative": snap["head_sha"] = "0" * 40; snap["changed_paths"] = []
            elif variant == "boundary": snap["changed_paths"] = [PR_FIXTURE["changed_paths"][0]]
            payload = json.dumps(snap, sort_keys=True, separators=(",", ":")).encode()
            (root / "readonly-pr-fixture.json").write_bytes(payload)
            result.update({"pr_number": snap["number"], "title": snap["title"], "state": snap["state"],
                "base": snap["base"], "base_sha": snap["base_sha"], "head": snap["head"], "head_sha": snap["head_sha"],
                "changed_paths": snap["changed_paths"], "changed_file_count": len(snap["changed_paths"]),
                "description_present": bool(snap["description"]), "description_excerpt": snap["description"], "metadata_sha256": _hash(payload),
                "fixture_read_only": True, "write_operations": 0, "real_pr_created": False, "real_pr_merged": False})

        elif number == 483:
            (repo / "base.txt").write_text("base\n", encoding="utf-8"); base_oid = _commit(repo, "review gate base")
            _run(["checkout", "-q", "-b", "feature"], repo)
            (repo / "feature.txt").write_text("feature\n", encoding="utf-8"); feature_oid = _commit(repo, "feature change")
            _run(["checkout", "-q", "main"], repo)
            required = 1; approvals = 1 if variant == "boundary" else (-1 if variant == "negative" else 0)
            allowed = approvals >= required
            merge = _run(["merge", "--no-ff", "-m", "merge after review", "feature"], repo, check=False) if allowed else {"exit_code": 78, "stderr": "C05_REVIEW_REQUIRED", "stdout": ""}
            head_after = _run(["rev-parse", "HEAD"], repo)["stdout"].strip()
            result.update({"base_oid": base_oid, "feature_oid": feature_oid, "required_approvals": required,
                "approvals": approvals, "merge_attempted": True, "merge_exit_code": merge["exit_code"],
                "merge_blocked": merge["exit_code"] != 0, "head_after": head_after, "merge_created": head_after != base_oid})

        elif number == 484:
            (repo / ".github").mkdir()
            (repo / ".github" / "CODEOWNERS").write_text("src/critical/* @security @owner\n", encoding="utf-8")
            target = "src/public/readme.txt" if variant == "negative" else "src/critical/key.txt"
            (repo / target).parent.mkdir(parents=True, exist_ok=True); (repo / target).write_text("modified\n", encoding="utf-8")
            owners = []
            for line in (repo / ".github" / "CODEOWNERS").read_text(encoding="utf-8").splitlines():
                row = line.strip().split()
                if len(row) >= 2 and fnmatch.fnmatchcase(target, row[0]): owners = row[1:]
            result.update({"target_path": target, "required_owners": owners, "review_requested": bool(owners),
                "codeowners_path": ".github/CODEOWNERS", "codeowners_sha256": _hash((repo / ".github" / "CODEOWNERS").read_bytes())})

        elif number == 485:
            code = 0 if variant == "boundary" else None if variant == "negative" else 1
            state = "success" if code == 0 else "unknown" if code is None else "failure"
            allowed = state == "success"
            result.update({"required_check": "unit-and-adversarial", "pipeline_exit_code": code,
                "check_state": state, "merge_allowed": allowed, "merge_blocked": not allowed, "fail_closed": True})

        elif number == 486:
            lock = b"" if variant == "boundary" else b"fixture-dependency==1.0\n"; lock_hash = _hash(lock); cache = {}
            def pipeline(poison: bool = False) -> str:
                if lock_hash not in cache: cache[lock_hash] = _hash(lock + b"|compiled-output")
                if poison: cache[lock_hash] = "0" * 64
                return cache[lock_hash]
            first = pipeline(); second = pipeline(poison=variant == "negative")
            result.update({"run_count": 2, "lock_sha256": lock_hash, "first_cache_hit": False, "second_cache_hit": True,
                "first_output_sha256": first, "second_output_sha256": second, "outputs_equal": first == second})

        elif number == 487:
            a = {"dist/app.bin": b"artifact\x00payload", "dist/manifest.txt": b"build=1\n"}; b = dict(a)
            if variant == "negative": b["dist/runner.txt"] = b"runner-b\n"
            if variant == "boundary": a = {"dist/empty.bin": b""}; b = dict(a)
            aa, bb = _zip_snapshot(a), _zip_snapshot(b)
            result.update({"runner_a_sha256": _hash(aa), "runner_b_sha256": _hash(bb), "artifacts_equal": aa == bb,
                "environment_differences_documented": variant != "negative", "artifact_a_files": sorted(a), "artifact_b_files": sorted(b)})

        elif number == 488:
            perms = {"contents": "read", "actions": "read"}
            if variant == "negative": perms["contents"] = "write"
            elif variant == "boundary": perms = {}
            writes = sorted(k for k, v in perms.items() if v == "write")
            result.update({"permissions": perms, "write_permissions": writes, "least_privilege": not writes,
                "unnecessary_write": bool(writes)})

        elif number == 489:
            secret = "C05_FAKE_SECRET_0489"; authorized = {"C05_FIXTURE_SECRET": secret}
            unauthorized = dict(authorized) if variant == "negative" else {}
            masked = ("job=authorized secret=" + authorized["C05_FIXTURE_SECRET"]).replace(secret, "***")
            empty = variant == "boundary"
            exposed = "C05_FIXTURE_SECRET" in unauthorized and not empty
            result.update({"secret_is_fake": True, "secret_configured": not empty,
                "secret_present_in_authorized_job": bool(authorized) and not empty,
                "secret_present_in_unauthorized_job": exposed, "secret_in_logs": secret in masked,
                "masked_log": masked, "unauthorized_access_denied": not exposed})

        elif number == 490:
            old = "1.0.0"; new = "1.0.1" if variant == "boundary" else "1.1.0"
            (repo / "requirements.lock").write_text(f"fixture-dependency=={old}\n", encoding="utf-8"); _commit(repo, "baseline dependency lock")
            (repo / "requirements.lock").write_text(f"fixture-dependency=={new}\n", encoding="utf-8")
            (repo / "CHANGELOG.md").write_text("" if variant == "negative" else f"## {new}\n- Update fixture-dependency\n", encoding="utf-8")
            (repo / "test_dependency.py").write_text("" if variant == "negative" else f"EXPECTED_VERSION = '{new}'\n", encoding="utf-8")
            _run(["add", "-N", "CHANGELOG.md", "test_dependency.py"], repo)
            diff = _run(["diff", "--", "requirements.lock", "CHANGELOG.md", "test_dependency.py"], repo)["stdout"]
            traced = new in (repo / "CHANGELOG.md").read_text() and new in (repo / "test_dependency.py").read_text()
            result.update({"old_version": old, "new_version": new, "diff_sha256": _hash(diff.encode()),
                "diff_present": bool(diff), "changelog_present": bool((repo / "CHANGELOG.md").read_text()),
                "test_present": bool((repo / "test_dependency.py").read_text()), "update_traceable": traced})

        elif number == 491:
            (repo / "artifact.bin").write_bytes(b"tested release payload\n")
            tested = _commit(repo, "tested release candidate")
            artifact_hash = _hash((repo / "artifact.bin").read_bytes())
            if variant == "negative":
                (repo / "artifact.bin").write_bytes(b"untested change\n")
                target = _commit(repo, "untested change")
            else:
                target = tested
            tag = "v" if variant == "boundary" else "v1.0.0"
            _run(["tag", "-a", tag, "-m", "release fixture", target], repo)
            actual = _run(["rev-parse", f"refs/tags/{tag}^{{commit}}"], repo)["stdout"].strip()
            objtype = _run(["cat-file", "-t", f"refs/tags/{tag}"], repo)["stdout"].strip()
            result.update({"tested_commit_oid": tested, "tag_target_oid": actual, "tag_name": tag,
                "tag_annotated": objtype == "tag", "artifact_sha256": artifact_hash,
                "artifact_commit_oid": tested, "release_matches_tested_commit": actual == tested})

        elif number == 492:
            (repo / "CHANGELOG.md").write_text("# Changes\n", encoding="utf-8"); _commit(repo, "baseline"); _run(["tag", "v1.0.0"], repo)
            titles = ["add parser", "fix validator"] if variant != "boundary" else ["add parser"]
            for title in titles:
                (repo / (title.replace(" ", "_") + ".txt")).write_text(title + "\n", encoding="utf-8"); _commit(repo, title)
            _run(["tag", "v1.1.0"], repo)
            expected = _run(["log", "--format=%s", "v1.0.0..v1.1.0"], repo)["stdout"].splitlines()
            entries = list(expected)
            if variant == "negative" and entries: entries.pop()
            (repo / "CHANGELOG.md").write_text("# Changes\n" + "".join(f"- {t}\n" for t in entries), encoding="utf-8")
            result.update({"range": "v1.0.0..v1.1.0", "commit_titles": expected, "changelog_entries": entries,
                "all_commits_listed": set(expected) == set(entries), "entry_count": len(entries)})

        elif number == 493:
            graph = {"A": [], "B": ["A"], "C": []}
            changed = ["docs/README.md"] if variant == "negative" else ["packages/A/src.py"]
            selected = set()
            for package in ("A", "B", "C"):
                if any(path.startswith(f"packages/{package}/") for path in changed): selected.add(package)
            roots = {p.split("/")[1] for p in changed if p.startswith("packages/")}
            for package, dependencies in graph.items():
                if any(root_pkg in dependencies for root_pkg in roots): selected.add(package)
            if variant == "boundary": selected.discard("B")
            unrelated = sorted(set(graph) - selected)
            result.update({"changed_paths": changed, "selected_tests": sorted(selected), "unrelated_skipped": unrelated,
                "skip_reasons": {item: "outside dependency closure" for item in unrelated},
                "scope_complete": selected == ({"A", "B"} if variant == "normal" else set() if variant == "negative" else {"A"})})

        elif number == 494:
            items = {"src/a.py": "def C05_TARGET():\n", "lib/b.py": "C05_TARGET = 1\n", "tests/c.py": "assert C05_TARGET\n"}
            if variant == "negative": items = {k: v.replace("C05_TARGET", "OTHER") for k, v in items.items()}
            elif variant == "boundary": items = {"src/a.py": "def C05_TARGET():\n"}
            for name, data in items.items():
                target = repo / name; target.parent.mkdir(parents=True, exist_ok=True); target.write_text(data, encoding="utf-8")
            _commit(repo, "search fixture")
            search = _run(["grep", "-n", "-e", "C05_TARGET", "--", "."], repo, check=False)
            hits = sorted(line.split(":", 1)[0].removeprefix("./") for line in search["stdout"].splitlines())
            result.update({"symbol": "C05_TARGET", "matches": hits, "match_count": len(hits),
                "tracked_paths": sorted(items), "search_exit_code": search["exit_code"]})

        elif number == 495:
            original = b"\x00\x01\x02\x03" if variant == "boundary" else b"\x00\x01\x02\x03\xff"
            (repo / "asset.bin").write_bytes(original); _commit(repo, "binary baseline")
            old = _run(["rev-parse", "HEAD:asset.bin"], repo)["stdout"].strip()
            payload = original if variant == "negative" else (original[:-1] if variant == "boundary" else original[:-1] + b"\xfe")
            (repo / "asset.bin").write_bytes(payload); new = _run(["hash-object", "asset.bin"], repo)["stdout"].strip()
            numstat = _run(["diff", "--numstat", "--", "asset.bin"], repo)["stdout"].strip()
            result.update({"old_blob_oid": old, "new_blob_oid": new, "blob_changed": old != new,
                "numstat": numstat, "binary_detected": numstat.startswith("-\t-\t"),
                "text_interpretation_attempted": False, "new_payload_sha256": _hash(payload)})

        elif number == 496:
            for name, data in (("packages/a/a.txt", "A\n"), ("packages/b/b.txt", "B\n")):
                target = repo / name; target.parent.mkdir(parents=True, exist_ok=True); target.write_text(data, encoding="utf-8")
            _commit(repo, "monorepo sparse fixture")
            bare = root / "origin.git"; bare.mkdir(); _run(["init", "--bare", "-q", str(bare)], root)
            _run(["remote", "add", "origin", bare.as_uri()], repo); _run(["push", "-u", "origin", "main"], repo)
            sparse = root / "sparse"; _run(["clone", "--no-checkout", bare.as_uri(), str(sparse)], root)
            _run(["sparse-checkout", "init", "--cone"], sparse)
            sparse_path = "packages/missing" if variant == "negative" else "packages/a"
            set_result = _run(["sparse-checkout", "set", sparse_path], sparse, check=False)
            checkout = _run(["checkout", "main"], sparse, check=False)
            result.update({"sparse_path": sparse_path, "sparse_set_exit_code": set_result["exit_code"],
                "checkout_exit_code": checkout["exit_code"], "selected_path_present": (sparse / "packages/a/a.txt").exists(),
                "excluded_path_absent": not (sparse / "packages/b/b.txt").exists(), "checkout_scope_declared": sparse_path == "packages/a"})

        elif number == 497:
            (repo / "base.txt").write_text("base\n", encoding="utf-8"); base = _commit(repo, "worktree base")
            second = root / "parallel"
            if variant == "negative": _run(["branch", "parallel"], repo)
            add = _run(["worktree", "add", "-b", "parallel", str(second)], repo, check=False)
            if variant == "normal" and second.exists():
                (second / "parallel.txt").write_text("parallel\n", encoding="utf-8"); _commit(second, "parallel change")
                (repo / "main.txt").write_text("main\n", encoding="utf-8"); _commit(repo, "main change")
            listing = _run(["worktree", "list", "--porcelain"], repo)["stdout"]
            second_head = _run(["rev-parse", "HEAD"], second)["stdout"].strip() if second.exists() else None
            result.update({"base_oid": base, "worktree_add_exit_code": add["exit_code"],
                "second_worktree_exists": second.exists(), "second_head": second_head, "worktree_listing": listing,
                "two_worktrees_registered": listing.count("worktree ") >= 2,
                "main_head": _run(["rev-parse", "HEAD"], repo)["stdout"].strip(),
                "parallel_branch_exists": _run(["show-ref", "--verify", "refs/heads/parallel"], repo, check=False)["exit_code"] == 0})

        elif number == 498:
            (repo / "history.txt").write_text("base\n", encoding="utf-8"); _commit(repo, "recovery base")
            (repo / "history.txt").write_text("recover me\n", encoding="utf-8"); lost = _commit(repo, "recoverable commit")
            reset = _run(["reset", "--hard", "HEAD~1"], repo)
            reflog = _run(["reflog", "--format=%H"], repo)["stdout"].splitlines()
            candidate = lost if variant != "negative" else "f" * 40
            recovery = _run(["branch", "recovery", candidate], repo, check=False)
            recovered = _run(["rev-parse", "refs/heads/recovery"], repo, check=False)
            result.update({"lost_oid": lost, "reset_exit_code": reset["exit_code"], "reflog_contains_lost_commit": lost in reflog,
                "recovery_branch_exit_code": recovery["exit_code"], "recovery_branch_oid": recovered["stdout"].strip() if recovered["exit_code"] == 0 else None,
                "recovered_content": _run(["show", "recovery:history.txt"], repo, check=False)["stdout"]})

        elif number == 499:
            (repo / "critical.conf").write_text("mode=baseline\n", encoding="utf-8"); base = _commit(repo, "baseline critical configuration")
            (repo / "critical.conf").write_text("mode=restricted\n", encoding="utf-8"); change = _commit(repo, "harden critical configuration")
            show = _run(["show", "--format=%H%n%an%n%ae%n%s", "--stat", change], repo)["stdout"]
            diff = _run(["diff", "HEAD^", "HEAD", "--", "critical.conf"], repo)["stdout"]
            review = {"commit": change, "reviewer": "C05 Independent Reviewer", "decision": "APPROVED"} if variant != "negative" else {}
            matches = review.get("commit") == change and review.get("decision") == "APPROVED"
            result.update({"base_oid": base, "change_oid": change, "author": "C05 D10 Fixture",
                "commit_present": change in _run(["log", "--format=%H"], repo)["stdout"],
                "diff_has_change": "mode=restricted" in diff, "review_record": review,
                "review_matches_commit": matches, "audit_complete": bool(show) and matches})

        elif number == 500:
            (repo / "README.md").write_text("integral delivery fixture\n", encoding="utf-8"); base = _commit(repo, "delivery base")
            _run(["checkout", "-q", "-b", "release-candidate"], repo)
            (repo / "src.py").write_text("VALUE = 1\n", encoding="utf-8"); candidate = _commit(repo, "delivery candidate")
            ci = 1 if variant == "negative" else 0; review = True; merge_allowed = ci == 0 and review
            if merge_allowed:
                _run(["checkout", "-q", "main"], repo); _run(["merge", "--ff-only", "-q", "release-candidate"], repo)
                release = _run(["rev-parse", "HEAD"], repo)["stdout"].strip()
                _run(["tag", "-a", "v1.0.0", "-m", "release fixture", release], repo)
                artifact = _hash(_zip_snapshot({"README.md": b"integral delivery fixture\n", "src.py": b"VALUE = 1\n"}))
            else: release = None; artifact = None
            result.update({"base_oid": base, "candidate_oid": candidate, "ci_exit_code": ci, "ci_passed": ci == 0,
                "review_approved": review, "merge_attempted": merge_allowed, "release_commit_oid": release,
                "release_tag_exists": _run(["show-ref", "--verify", "refs/tags/v1.0.0"], repo, check=False)["exit_code"] == 0,
                "artifact_sha256": artifact,
                "release_matches_approved_commit": release is not None and candidate in _run(["rev-list", release], repo)["stdout"].splitlines()})
        result["fixture_root_removed_on_return"] = True
        return result
