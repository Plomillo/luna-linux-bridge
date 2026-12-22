"""Source-bound local Git recovery probes. No network and no sleeps.

The restricted runner keeps /tmp noexec and supplies a dedicated 4 MiB executable tmpfs at /run/c05-hooks.
"""
from __future__ import annotations

import os
import shutil
import subprocess
import tempfile
from pathlib import Path

_CASES = {
    "MGL5-INF-0459",
    "MGL5-INF-0463",
    "MGL5-INF-0464",
    "MGL5-INF-0465",
    "MGL5-INF-0466",
    "MGL5-INF-0468",
    "MGL5-INF-0469",
}

_HOOK = """#!/bin/sh
data=$(git show :note.txt 2>/dev/null || true)
case "$data" in
  *BADFORM*)
    echo "rule: reject-malformed-token"
    exit 1
    ;;
esac
exit 0
"""

_BISECT = (
    "import pathlib,sys; text=pathlib.Path('note.txt').read_text(encoding='utf-8'); "
    "raise SystemExit(1 if 'bad' in text else 0)"
)


def _base(case_id: str, variant: str, rejected: bool, reason: str | None) -> dict:
    return {
        "case_id": case_id,
        "variant": variant,
        "rejected": rejected,
        "reason": reason,
        "network_used": False,
        "sleep_used": False,
        "filesystem_used": True,
        "git_used": True,
    }


def _invalid(case_id: str, variant: str) -> dict:
    row = _base(case_id, variant, True, "invalid_fixture")
    row["filesystem_used"] = False
    row["git_used"] = False
    return row


def _seed_ok(case_id: str, fixture: dict) -> bool:
    seed = fixture.get("seed")
    suffix = case_id.rsplit("-", 1)[-1]
    return suffix.isdecimal() and isinstance(seed, int) and not isinstance(seed, bool) and seed == int(suffix)


def _bools(fixture: dict, names: tuple[str, ...]) -> bool:
    return all(isinstance(fixture.get(name), bool) for name in names)


def _fixture_ok(case_id: str, fixture: dict) -> bool:
    required = {
        "MGL5-INF-0459": ("rebase", "abort"),
        "MGL5-INF-0463": ("confirm", "checkpoint"),
        "MGL5-INF-0464": ("save", "dirty"),
        "MGL5-INF-0465": ("inverted",),
        "MGL5-INF-0466": ("annotated", "minimal_message"),
        "MGL5-INF-0468": ("hook", "malformed"),
        "MGL5-INF-0469": ("negate",),
    }
    if not _bools(fixture, required[case_id]):
        return False
    if case_id == "MGL5-INF-0465":
        span = fixture.get("span")
        culprit = fixture.get("culprit")
        if isinstance(span, bool) or not isinstance(span, int) or span not in {2, 5}:
            return False
        if isinstance(culprit, bool) or not isinstance(culprit, int) or culprit not in {1, 2}:
            return False
        return culprit < span
    if case_id == "MGL5-INF-0469":
        return isinstance(fixture.get("pattern"), str)
    return True


class _Repo:
    def __init__(self) -> None:
        self.git = shutil.which("git")
        self.temporary = tempfile.TemporaryDirectory(prefix="c05-git-recover-")
        self.root = Path(self.temporary.name)
        self.repo = self.root / "repo"
        self.repo.mkdir()
        self.tick = 0
        self.hook_tmp: tempfile.TemporaryDirectory[str] | None = None
        self.env = os.environ.copy()
        self.env.update({
            "HOME": str(self.root),
            "GIT_CONFIG_NOSYSTEM": "1",
            "GIT_CONFIG_GLOBAL": "/dev/null",
            "GIT_TERMINAL_PROMPT": "0",
            "GIT_AUTHOR_NAME": "C05 Fixture",
            "GIT_AUTHOR_EMAIL": "c05-fixture@example.invalid",
            "GIT_COMMITTER_NAME": "C05 Fixture",
            "GIT_COMMITTER_EMAIL": "c05-fixture@example.invalid",
            "GIT_EDITOR": "true",
            "GIT_SEQUENCE_EDITOR": "true",
            "GIT_PAGER": "cat",
        })

    def close(self) -> None:
        if self.hook_tmp is not None:
            self.hook_tmp.cleanup()
            self.hook_tmp = None
        self.temporary.cleanup()

    def _stamp(self) -> None:
        self.tick += 1
        stamp = f"2000-01-01T00:00:{self.tick:02d}+0000"
        self.env["GIT_AUTHOR_DATE"] = stamp
        self.env["GIT_COMMITTER_DATE"] = stamp

    def run(
        self,
        *args: str,
        allow_failure: bool = False,
        stamped: bool = False,
        timeout: int = 10,
    ) -> subprocess.CompletedProcess[bytes]:
        if self.git is None:
            raise RuntimeError("git_executable_unavailable")
        if stamped:
            self._stamp()
        completed = subprocess.run(
            [self.git, *args],
            cwd=self.repo,
            env=self.env,
            capture_output=True,
            check=False,
            timeout=timeout,
        )
        if completed.returncode != 0 and not allow_failure:
            detail = completed.stderr.decode("utf-8", errors="replace")
            raise RuntimeError(detail)
        return completed

    def init(self) -> None:
        self.run("init", "-q", "-b", "main")
        self.run("config", "user.name", "C05 Fixture")
        self.run("config", "user.email", "c05-fixture@example.invalid")
        self.run("config", "core.hooksPath", "/dev/null")
        self.run("config", "commit.gpgsign", "false")
        self.run("config", "tag.gpgSign", "false")

    def head(self) -> str:
        return self.run("rev-parse", "--verify", "HEAD").stdout.decode().strip()

    def content(self, name: str = "note.txt") -> str:
        return (self.repo / name).read_text(encoding="utf-8")

    def commit(self, text: str, message: str, name: str = "note.txt") -> str:
        (self.repo / name).write_text(text, encoding="utf-8")
        self.run("add", "--", name)
        self.run("commit", "-q", "-m", message, stamped=True)
        return self.head()

    def rebase_open(self) -> bool:
        git_dir = self.repo / ".git"
        return (git_dir / "rebase-merge").exists() or (git_dir / "rebase-apply").exists()

    def branch(self) -> str:
        return self.run("branch", "--show-current").stdout.decode().strip()


def _hook_dir(repo: _Repo) -> str | None:
    shm = Path(os.environ.get("C05_HOOK_TMP", "/dev/shm"))
    if not shm.is_dir() or not os.access(shm, os.W_OK | os.X_OK):
        return None
    try:
        repo.hook_tmp = tempfile.TemporaryDirectory(prefix="c05-hook-", dir=shm)
    except OSError:
        return None
    path = Path(repo.hook_tmp.name) / "pre-commit"
    path.write_text(_HOOK, encoding="utf-8")
    path.chmod(0o755)
    try:
        probe = subprocess.run([str(path)], capture_output=True, check=False, timeout=5)
    except (OSError, subprocess.TimeoutExpired):
        return None
    if probe.returncode != 0:
        return None
    return repo.hook_tmp.name


def _rebase_pair(repo: _Repo) -> str:
    repo.init()
    repo.commit("base\n", "base")
    repo.run("switch", "-c", "feature")
    pre = repo.commit("feature\n", "feature")
    repo.run("switch", "main")
    repo.commit("main\n", "main-side")
    repo.run("switch", "feature")
    return pre


def _replay(case_id: str, variant: str, fixture: dict) -> dict:
    if case_id not in _CASES or variant not in {"normal", "negative", "boundary"} or not isinstance(fixture, dict) or not _seed_ok(case_id, fixture):
        return _invalid(case_id, variant)
    if not _fixture_ok(case_id, fixture):
        return _invalid(case_id, variant)
    if shutil.which("git") is None:
        return _base(case_id, variant, True, "git_executable_unavailable")
    repo = _Repo()
    try:
        if case_id == "MGL5-INF-0459":
            if fixture["rebase"] is not True:
                repo.init()
                repo.commit("base\n", "base")
                aborted = repo.run("rebase", "--abort", allow_failure=True)
                row = _base(case_id, variant, True, "no_rebase")
                row.update({
                    "conflict": False,
                    "aborted": False,
                    "restored": False,
                    "rebase_in_progress": repo.rebase_open(),
                    "abort_failed": aborted.returncode != 0,
                })
                return row
            pre = _rebase_pair(repo)
            attempted = repo.run("rebase", "main", allow_failure=True)
            conflict = attempted.returncode != 0 and repo.rebase_open()
            if not conflict:
                row = _base(case_id, variant, True, "conflict_missing")
                row.update({"conflict": False, "aborted": False, "restored": False, "rebase_in_progress": repo.rebase_open()})
                return row
            if fixture["abort"] is not True:
                row = _base(case_id, variant, True, "abort_omitted")
                row.update({"conflict": True, "aborted": False, "restored": False, "rebase_in_progress": True})
                return row
            repo.run("rebase", "--abort")
            restored = repo.head() == pre and repo.content() == "feature\n" and not repo.rebase_open()
            row = _base(case_id, variant, not restored, None if restored else "restore_failed")
            row.update({"conflict": True, "aborted": True, "restored": restored, "rebase_in_progress": repo.rebase_open()})
            return row
        if case_id == "MGL5-INF-0463":
            repo.init()
            base = repo.commit("base\n", "base")
            tip = repo.commit("base\nadded\n", "added")
            (repo.repo / "note.txt").write_text("base\nadded\ndirty\n", encoding="utf-8")
            if fixture["confirm"] is not True:
                row = _base(case_id, variant, True, "confirmation_required")
                row.update({
                    "reset_ran": False,
                    "preserved": repo.content() == "base\nadded\ndirty\n" and repo.head() == tip,
                    "checkpoint_created": False,
                    "head_moved": False,
                })
                return row
            if fixture["checkpoint"] is not True:
                row = _base(case_id, variant, True, "checkpoint_required")
                row.update({
                    "reset_ran": False,
                    "preserved": repo.content() == "base\nadded\ndirty\n" and repo.head() == tip,
                    "checkpoint_created": False,
                    "head_moved": False,
                })
                return row
            repo.run("branch", "checkpoint-0463", tip)
            repo.run("stash", "push", "-m", "checkpoint-0463", "--", "note.txt")
            listed = repo.run("stash", "list").stdout.decode()
            repo.run("reset", "--hard", base)
            patch = repo.run("stash", "show", "-p", "--format=", "stash@{0}").stdout.decode()
            checkpoint = repo.run("rev-parse", "--verify", "checkpoint-0463").stdout.decode().strip()
            recoverable = (
                "checkpoint-0463" in listed
                and checkpoint == tip
                and "dirty" in patch
                and repo.head() == base
                and repo.content() == "base\n"
            )
            row = _base(case_id, variant, not recoverable, None if recoverable else "checkpoint_failed")
            row.update({
                "reset_ran": True,
                "preserved": False,
                "checkpoint_created": checkpoint == tip,
                "stash_recorded": "checkpoint-0463" in listed,
                "dirty_recoverable": "dirty" in patch,
                "head_moved": repo.head() != tip,
            })
            return row
        if case_id == "MGL5-INF-0464":
            repo.init()
            repo.commit("base\n", "base")
            repo.run("switch", "-c", "other")
            repo.commit("other\n", "other")
            repo.run("switch", "main")
            if fixture["dirty"] is True:
                (repo.repo / "note.txt").write_text("base\nstash-line\n", encoding="utf-8")
            if fixture["save"] is not True:
                row = _base(case_id, variant, True, "stash_required")
                row.update({
                    "recorded": False,
                    "restored": False,
                    "switched": False,
                    "content": repo.content(),
                    "branch": repo.branch(),
                })
                return row
            repo.run("stash", "push", "-m", "stash-0464", allow_failure=True)
            recorded = "stash-0464" in repo.run("stash", "list").stdout.decode()
            if fixture["dirty"] is not True:
                row = _base(case_id, variant, True, "nothing_to_stash" if not recorded else "unexpected_stash")
                row.update({
                    "recorded": recorded,
                    "restored": False,
                    "switched": False,
                    "empty_worktree": not recorded,
                    "content": repo.content(),
                })
                return row
            if not recorded:
                row = _base(case_id, variant, True, "stash_missing")
                row.update({"recorded": False, "restored": False, "switched": False, "content": repo.content()})
                return row
            repo.run("switch", "other")
            away = repo.content() == "other\n" and repo.branch() == "other"
            repo.run("switch", "main")
            repo.run("stash", "pop")
            restored = repo.content() == "base\nstash-line\n" and repo.branch() == "main"
            accepted = recorded and away and restored
            row = _base(case_id, variant, not accepted, None if accepted else "restore_failed")
            row.update({"recorded": True, "restored": restored, "switched": away, "content": repo.content()})
            return row
        if case_id == "MGL5-INF-0465":
            repo.init()
            span = fixture["span"]
            culprit = fixture["culprit"]
            oids: list[str] = []
            for index in range(span):
                text = f"{index}\nbad\n" if index >= culprit else f"{index}\n"
                oids.append(repo.commit(text, f"c{index}"))
            if shutil.which("python3") is None:
                row = _base(case_id, variant, True, "python_unavailable")
                row.update({"culprit_found": False, "run_used": False, "span": span})
                return row
            if fixture["inverted"] is True:
                missed = repo.run("bisect", "start", oids[0], oids[-1], allow_failure=True)
                row = _base(case_id, variant, True, "order_inverted")
                row.update({
                    "culprit_found": False,
                    "run_used": False,
                    "span": span,
                    "order_rejected": missed.returncode != 0,
                })
                return row
            repo.run("bisect", "start", oids[-1], oids[culprit - 1])
            repo.run("bisect", "run", "python3", "-c", _BISECT, allow_failure=True, timeout=20)
            found = repo.head() == oids[culprit]
            row = _base(case_id, variant, not found, None if found else "bisect_missed")
            row.update({"culprit_found": found, "run_used": True, "span": span, "range_one": span == 2})
            return row
        if case_id == "MGL5-INF-0466":
            repo.init()
            oid = repo.commit("base\n", "base")
            if fixture["annotated"] is True:
                message = "." if fixture["minimal_message"] is True else "metadata-0466"
                repo.run("tag", "-a", "v0466", "-m", message, "HEAD", stamped=True)
            else:
                repo.run("tag", "v0466", "HEAD")
            kind = repo.run("cat-file", "-t", "v0466").stdout.decode().strip()
            payload = repo.run("cat-file", "-p", "v0466").stdout.decode()
            pointed = repo.run("rev-parse", "--verify", "v0466^{commit}").stdout.decode().strip() == oid
            annotated = kind == "tag"
            has_tagger = "\ntagger " in f"\n{payload}"
            body = payload.split("\n\n", 1)[1].strip() if "\n\n" in payload else ""
            has_message = body == "metadata-0466"
            minimal_message = annotated and body == "."
            if not annotated:
                row = _base(case_id, variant, True, "not_annotated")
            else:
                row = _base(case_id, variant, not pointed or not has_tagger, None if pointed and has_tagger else "metadata_missing")
            row.update({
                "annotated": annotated,
                "points_at_commit": pointed,
                "has_tagger": has_tagger,
                "has_message": has_message,
                "minimal_message": minimal_message,
            })
            return row
        if case_id == "MGL5-INF-0468":
            repo.init()
            pre = repo.commit("base\n", "base")
            text = "BADFORM\n" if fixture["malformed"] is True else "ok\n"
            (repo.repo / "note.txt").write_text(text, encoding="utf-8")
            repo.run("add", "--", "note.txt")
            enabled = False
            if fixture["hook"] is True:
                hook_dir = _hook_dir(repo)
                if hook_dir is None:
                    row = _base(case_id, variant, True, "hook_not_executable")
                    row.update({"blocked": False, "committed": False, "rule": None, "head_moved": False, "hook_enabled": False})
                    return row
                repo.run("config", "core.hooksPath", hook_dir)
                enabled = True
            completed = repo.run("commit", "-m", "hook-0468", stamped=True, allow_failure=True)
            output = completed.stdout.decode("utf-8", errors="replace") + completed.stderr.decode("utf-8", errors="replace")
            blocked = completed.returncode != 0
            rule = "reject-malformed-token" if "reject-malformed-token" in output else None
            moved = repo.head() != pre
            if enabled and fixture["malformed"] is True:
                accepted = blocked and rule == "reject-malformed-token" and not moved
                row = _base(case_id, variant, not accepted, None if accepted else "hook_missed")
            elif not enabled:
                accepted = (not blocked) and moved and repo.content() == "BADFORM\n"
                row = _base(case_id, variant, True, "hook_disabled" if accepted else "unexpected_commit")
            else:
                accepted = (not blocked) and moved and repo.content() == "ok\n" and rule is None
                row = _base(case_id, variant, not accepted, None if accepted else "valid_file_blocked")
            row.update({
                "blocked": blocked,
                "committed": not blocked and moved,
                "rule": rule,
                "head_moved": moved,
                "hook_enabled": enabled,
                "content": repo.content(),
            })
            return row
        repo.init()
        repo.commit("tracked\n", "track", name="tracked.txt")
        pattern = fixture["pattern"]
        lines = [pattern] if pattern else []
        if fixture["negate"] is True:
            lines.append("!keep.txt")
        body = ("\n".join(lines) + "\n") if lines else ""
        (repo.repo / ".gitignore").write_text(body, encoding="utf-8")
        repo.run("add", "--", ".gitignore")
        repo.run("commit", "-q", "-m", "ignore", stamped=True)
        (repo.repo / "other.txt").write_text("other\n", encoding="utf-8")
        (repo.repo / "keep.txt").write_text("keep\n", encoding="utf-8")
        other = repo.run("check-ignore", "-q", "--", "other.txt", allow_failure=True)
        keep = repo.run("check-ignore", "-q", "--", "keep.txt", allow_failure=True)
        status = repo.run("status", "--porcelain", "--untracked-files=all").stdout.decode()
        tracked = repo.run("ls-files", "--", "tracked.txt").stdout.decode().strip() == "tracked.txt"
        untracked_ignored = other.returncode == 0 and "other.txt" not in status
        exception_visible = "keep.txt" in status and keep.returncode != 0
        if pattern == "":
            hidden = untracked_ignored
            row = _base(case_id, variant, True, "not_ignored" if not hidden else "unexpected_ignore")
        else:
            accepted = untracked_ignored and tracked and "tracked.txt" not in status
            if fixture["negate"] is True:
                accepted = accepted and exception_visible
            else:
                accepted = accepted and not exception_visible and keep.returncode == 0
            row = _base(case_id, variant, not accepted, None if accepted else "ignore_failed")
        row.update({
            "untracked_ignored": untracked_ignored,
            "tracked_visible": tracked,
            "tracked_hidden": "tracked.txt" in status,
            "exception_visible": exception_visible,
        })
        return row
    except RuntimeError as exc:
        row = _base(case_id, variant, True, "git_failed")
        row["detail"] = str(exc)[:180]
        return row
    finally:
        repo.close()


def recover_probe_oracle(arguments: dict, observed: dict) -> dict:
    method = "independent local git replay of rebase abort, protected reset, stash, bisect, annotated tag, pre-commit hook, and gitignore"
    if not isinstance(arguments, dict) or not isinstance(observed, dict):
        return {"ok": False, "method": method}
    case_id = arguments.get("case_id")
    variant = arguments.get("variant")
    fixture = arguments.get("fixture")
    if not isinstance(case_id, str) or not isinstance(variant, str) or not isinstance(fixture, dict):
        return {"ok": False, "method": method}
    expected = _replay(case_id, variant, fixture)
    return {"ok": expected == observed, "method": method}
