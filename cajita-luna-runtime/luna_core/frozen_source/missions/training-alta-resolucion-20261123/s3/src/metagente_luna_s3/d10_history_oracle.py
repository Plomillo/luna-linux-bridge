"""Independent Git history oracle. Does not import the executor."""
from __future__ import annotations

import os
import shutil
import subprocess
import tempfile
from pathlib import Path

_CASES = {
    "MGL5-INF-0455",
    "MGL5-INF-0456",
    "MGL5-INF-0457",
    "MGL5-INF-0458",
    "MGL5-INF-0460",
    "MGL5-INF-0461",
    "MGL5-INF-0462",
}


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


def _seed_ok(case_id: str, fixture: dict) -> bool:
    seed = fixture.get("seed")
    suffix = case_id.rsplit("-", 1)[-1]
    return suffix.isdecimal() and isinstance(seed, int) and not isinstance(seed, bool) and seed == int(suffix)


class _Repo:
    def __init__(self) -> None:
        self.git = shutil.which("git")
        self.temporary = tempfile.TemporaryDirectory(prefix="c05-git-history-")
        self.root = Path(self.temporary.name)
        self.repo = self.root / "repo"
        self.repo.mkdir()
        self.tick = 0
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
        })

    def close(self) -> None:
        self.temporary.cleanup()

    def _stamp(self) -> None:
        self.tick += 1
        stamp = f"2000-01-01T00:00:{self.tick:02d}+0000"
        self.env["GIT_AUTHOR_DATE"] = stamp
        self.env["GIT_COMMITTER_DATE"] = stamp

    def run(self, *args: str, allow_failure: bool = False, stamped: bool = False) -> subprocess.CompletedProcess[bytes]:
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
            timeout=10,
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

    def head(self) -> str:
        return self.run("rev-parse", "--verify", "HEAD").stdout.decode().strip()

    def parents(self) -> list[str]:
        tokens = self.run("rev-list", "--parents", "-n", "1", "HEAD").stdout.decode().split()
        return tokens[1:]

    def count(self) -> int:
        return int(self.run("rev-list", "--count", "HEAD").stdout.decode().strip())

    def content(self) -> str:
        return (self.repo / "note.txt").read_text(encoding="utf-8")

    def commit(self, text: str, message: str) -> str:
        (self.repo / "note.txt").write_text(text, encoding="utf-8")
        self.run("add", "--", "note.txt")
        self.run("commit", "-q", "-m", message, stamped=True)
        return self.head()

    def commit_index(self, message: str) -> str:
        self.run("commit", "-q", "-m", message, stamped=True)
        return self.head()

    def conflicted(self) -> bool:
        names = self.run("diff", "--name-only", "--diff-filter=U").stdout.decode().split()
        return "note.txt" in names

    def merge_open(self) -> bool:
        return (self.repo / ".git" / "MERGE_HEAD").exists()

    def staged_names(self) -> list[str]:
        return self.run("diff", "--cached", "--name-only").stdout.decode().split()


def _conflict_pair(repo: _Repo) -> str:
    repo.init()
    repo.commit("base\n", "base")
    repo.run("switch", "-c", "feature")
    repo.commit("feature-line\n", "feature")
    repo.run("switch", "main")
    pre = repo.commit("main-line\n", "main-side")
    repo.run("merge", "--no-commit", "feature", allow_failure=True)
    return pre


def _replay(case_id: str, variant: str, fixture: dict) -> dict:
    if case_id not in _CASES or variant not in {"normal", "negative", "boundary"} or not isinstance(fixture, dict) or not _seed_ok(case_id, fixture):
        row = _base(case_id, variant, True, "invalid_fixture")
        row["filesystem_used"] = False
        row["git_used"] = False
        return row
    if shutil.which("git") is None:
        return _base(case_id, variant, True, "git_executable_unavailable")
    repo = _Repo()
    try:
        if case_id == "MGL5-INF-0455":
            repo.init()
            base = repo.commit("base\n", "base")
            repo.run("switch", "-c", "feature")
            ahead = fixture.get("ahead", 1)
            if not isinstance(ahead, int) or isinstance(ahead, bool) or ahead not in {0, 1}:
                return _base(case_id, variant, True, "invalid_fixture")
            feature = repo.commit("base\nfeature\n", "feature") if ahead else base
            repo.run("switch", "main")
            if fixture.get("diverge") is True:
                repo.commit("base\nmain\n", "main-side")
            pre = repo.head()
            merged = repo.run("merge", "--ff-only", "feature", allow_failure=True)
            fast_forward = merged.returncode == 0
            head = repo.head()
            parents = repo.parents()
            row = _base(case_id, variant, not fast_forward, None if fast_forward else "not_fast_forward")
            row.update({
                "ff": fast_forward,
                "merge_commit": len(parents) > 1,
                "already_up_to_date": fast_forward and head == pre,
                "head": head,
                "feature": feature,
                "commit_count": repo.count(),
            })
            return row
        if case_id == "MGL5-INF-0456":
            _conflict_pair(repo)
            conflict = repo.conflicted()
            resolve = fixture.get("resolve", None)
            if not conflict:
                return _base(case_id, variant, True, "conflict_missing")
            if not isinstance(resolve, str):
                row = _base(case_id, variant, True, "unresolved")
                row.update({"conflict": True, "committed": False, "content": None})
                return row
            text = resolve if resolve == "" or resolve.endswith("\n") else resolve + "\n"
            (repo.repo / "note.txt").write_text(text, encoding="utf-8")
            repo.run("add", "--", "note.txt")
            repo.commit_index("resolve-0456")
            row = _base(case_id, variant, False, None)
            row.update({"conflict": True, "committed": True, "content": repo.content(), "merge_commit": len(repo.parents()) > 1})
            return row
        if case_id == "MGL5-INF-0457":
            if fixture.get("start_merge") is True:
                pre = _conflict_pair(repo)
                if fixture.get("abort") is True:
                    repo.run("merge", "--abort")
                    row = _base(case_id, variant, False, None)
                    row.update({"aborted": True, "restored": repo.head() == pre, "merge_in_progress": repo.merge_open(), "head": repo.head(), "pre": pre})
                    return row
                row = _base(case_id, variant, True, "abort_omitted")
                row.update({"aborted": False, "merge_in_progress": repo.merge_open(), "head": repo.head(), "pre": pre})
                return row
            repo.init()
            pre = repo.commit("base\n", "base")
            aborted = repo.run("merge", "--abort", allow_failure=True)
            row = _base(case_id, variant, True, "no_merge")
            row.update({"aborted": aborted.returncode == 0, "merge_in_progress": False, "head": repo.head(), "pre": pre})
            return row
        if case_id == "MGL5-INF-0458":
            repo.init()
            repo.commit("base\n", "base")
            repo.run("branch", "feature")
            (repo.repo / "other.txt").write_text("main\n", encoding="utf-8")
            repo.run("add", "--", "other.txt")
            upstream = repo.commit_index("main-tip")
            repo.run("switch", "feature")
            unique = fixture.get("unique", True)
            if unique is True:
                repo.commit("base\nfeat\n", "feat")
            if fixture.get("missing_upstream") is True:
                failed = repo.run("rebase", "missing", allow_failure=True)
                row = _base(case_id, variant, True, "missing_upstream")
                row.update({"replayed": 0, "rebasing": False, "exit_code": failed.returncode})
                return row
            before = repo.head()
            repo.run("rebase", "main")
            replayed = 0 if not unique else 1
            row = _base(case_id, variant, False, None)
            row.update({
                "replayed": replayed,
                "upstream": upstream,
                "parent": repo.parents()[0] if repo.parents() else None,
                "head_moved": repo.head() != before,
                "rebasing": False,
            })
            return row
        if case_id == "MGL5-INF-0460":
            repo.init()
            repo.commit("base\n", "base")
            repo.run("branch", "feature")
            repo.run("switch", "feature")
            blank = fixture.get("blank") is True
            source_text = "base\n\n" if blank else "base\npicked\n"
            source = repo.commit(source_text, "pick-me")
            repo.run("switch", "main")
            if fixture.get("conflict") is True:
                repo.commit("base\nmain\n", "main-side")
            picked = repo.run("cherry-pick", "-x", source, allow_failure=True)
            if picked.returncode != 0:
                row = _base(case_id, variant, True, "conflict")
                row.update({"picked": False, "traced": False, "source": source, "blank_line": blank})
                return row
            message = repo.run("log", "-1", "--format=%B").stdout.decode()
            row = _base(case_id, variant, False, None)
            row.update({
                "picked": True,
                "traced": source in message,
                "source": source,
                "content": repo.content(),
                "blank_line": blank,
                "parent_count": len(repo.parents()),
            })
            return row
        if case_id == "MGL5-INF-0461":
            repo.init()
            initial = "" if fixture.get("empty_start") is True else "base\n"
            repo.commit(initial, "base")
            added = repo.commit(initial + "added\n", "add-line")
            if fixture.get("dirty") is True:
                (repo.repo / "note.txt").write_text(initial + "added\ndirty\n", encoding="utf-8")
                failed = repo.run("revert", "--no-edit", added, allow_failure=True)
                row = _base(case_id, variant, True, "dirty")
                row.update({"reverted": False, "exit_code": failed.returncode, "history_kept": True})
                return row
            repo.run("revert", "--no-edit", added, stamped=True)
            row = _base(case_id, variant, False, None)
            row.update({
                "reverted": True,
                "content": repo.content(),
                "history_kept": repo.parents() == [added],
                "commit_count": repo.count(),
            })
            return row
        repo.init()
        first = repo.commit("base\n", "base")
        second = repo.commit("base\nstaged\n", "second")
        mode = fixture.get("mode", "soft")
        steps = fixture.get("steps", 1)
        if mode != "soft" or not isinstance(steps, int) or isinstance(steps, bool) or steps not in {0, 1}:
            row = _base(case_id, variant, True, "hard_forbidden")
            row.update({"head": repo.head(), "head_moved": False, "staged": False})
            return row
        target = "HEAD" if steps == 0 else "HEAD~1"
        repo.run("reset", "--soft", target)
        head = repo.head()
        row = _base(case_id, variant, False, None)
        row.update({
            "head": head,
            "first": first,
            "second": second,
            "head_moved": head != second,
            "staged": "note.txt" in repo.staged_names(),
            "steps": steps,
        })
        return row
    except RuntimeError as exc:
        row = _base(case_id, variant, True, "git_failed")
        row["detail"] = str(exc)[:180]
        return row
    finally:
        repo.close()


def history_probe_oracle(arguments: dict, observed: dict) -> dict:
    method = "independent local git replay of fast-forward, conflict, abort, rebase, cherry-pick, revert, and soft reset"
    if not isinstance(arguments, dict) or not isinstance(observed, dict):
        return {"ok": False, "method": method}
    case_id = arguments.get("case_id")
    variant = arguments.get("variant")
    fixture = arguments.get("fixture")
    if not isinstance(case_id, str) or not isinstance(variant, str) or not isinstance(fixture, dict):
        return {"ok": False, "method": method}
    expected = _replay(case_id, variant, fixture)
    return {"ok": expected == observed, "method": method}
