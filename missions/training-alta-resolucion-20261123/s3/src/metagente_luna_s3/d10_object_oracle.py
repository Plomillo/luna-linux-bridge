"""Source-bound local Git object probes. No network and no sleeps."""
from __future__ import annotations

import os
import shutil
import subprocess
import tempfile
from pathlib import Path

_CASES = {
    "MGL5-INF-0472",
    "MGL5-INF-0473",
    "MGL5-INF-0474",
    "MGL5-INF-0475",
    "MGL5-INF-0476",
    "MGL5-INF-0477",
    "MGL5-INF-0478",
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
        "MGL5-INF-0472": ("present", "empty"),
        "MGL5-INF-0473": ("advance", "update"),
        "MGL5-INF-0474": ("follow", "empty"),
        "MGL5-INF-0475": ("missing",),
        "MGL5-INF-0476": ("corrupt", "delete"),
        "MGL5-INF-0477": ("deepen",),
        "MGL5-INF-0478": ("mirror", "empty"),
    }
    if not _bools(fixture, required[case_id]):
        return False
    if case_id == "MGL5-INF-0475":
        lines = fixture.get("lines")
        return not isinstance(lines, bool) and isinstance(lines, int) and lines in {1, 2}
    if case_id == "MGL5-INF-0476":
        return not (fixture["corrupt"] is True and fixture["delete"] is True)
    if case_id == "MGL5-INF-0477":
        depth = fixture.get("depth")
        return not isinstance(depth, bool) and isinstance(depth, int) and depth in {0, 1}
    return True


class _Repo:
    def __init__(self) -> None:
        self.git = shutil.which("git")
        self.temporary = tempfile.TemporaryDirectory(prefix="c05-git-object-")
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
            "GIT_EDITOR": "true",
            "GIT_SEQUENCE_EDITOR": "true",
            "GIT_PAGER": "cat",
        })

    def close(self) -> None:
        self.temporary.cleanup()

    def _stamp(self) -> None:
        self.tick += 1
        stamp = f"2000-01-01T00:00:{self.tick:02d}+0000"
        self.env["GIT_AUTHOR_DATE"] = stamp
        self.env["GIT_COMMITTER_DATE"] = stamp

    def run(
        self,
        *args: str,
        cwd: Path | None = None,
        allow_failure: bool = False,
        stamped: bool = False,
        timeout: int = 20,
    ) -> subprocess.CompletedProcess[bytes]:
        if self.git is None:
            raise RuntimeError("git_executable_unavailable")
        if stamped:
            self._stamp()
        completed = subprocess.run(
            [self.git, *args],
            cwd=cwd or self.repo,
            env=self.env,
            capture_output=True,
            check=False,
            timeout=timeout,
        )
        if completed.returncode != 0 and not allow_failure:
            detail = completed.stderr.decode("utf-8", errors="replace") or completed.stdout.decode("utf-8", errors="replace")
            raise RuntimeError(detail)
        return completed

    def boot(self, path: Path) -> None:
        path.mkdir(exist_ok=True)
        self.run("init", "-q", "-b", "main", cwd=path)
        self.run("config", "user.name", "C05 Fixture", cwd=path)
        self.run("config", "user.email", "c05-fixture@example.invalid", cwd=path)
        self.run("config", "core.hooksPath", "/dev/null", cwd=path)
        self.run("config", "commit.gpgsign", "false", cwd=path)
        self.run("config", "tag.gpgSign", "false", cwd=path)

    def head(self, path: Path | None = None) -> str:
        return self.run("rev-parse", "--verify", "HEAD", cwd=path).stdout.decode().strip()

    def commit_file(self, path: Path, name: str, text: str, message: str) -> str:
        (path / name).write_text(text, encoding="utf-8")
        self.run("add", "--", name, cwd=path)
        self.run("commit", "-q", "-m", message, cwd=path, stamped=True)
        return self.head(path)


def _gitlink(repo: _Repo) -> str:
    listing = repo.run("ls-files", "-s", "--", "child", allow_failure=True).stdout.decode().strip()
    if not listing.startswith("160000 "):
        return ""
    return listing.split()[1]


def _modules_recorded(repo: _Repo) -> bool:
    path = repo.repo / ".gitmodules"
    if not path.exists():
        return False
    text = path.read_text(encoding="utf-8")
    return "path = child" in text and "url =" in text


def _add_submodule(repo: _Repo, child: Path) -> subprocess.CompletedProcess[bytes]:
    return repo.run(
        "-c", "protocol.file.allow=always",
        "submodule", "add", "--", str(child), "child",
        allow_failure=True,
        stamped=True,
    )


def _replay(case_id: str, variant: str, fixture: dict) -> dict:
    if case_id not in _CASES or variant not in {"normal", "negative", "boundary"} or not isinstance(fixture, dict) or not _seed_ok(case_id, fixture):
        return _invalid(case_id, variant)
    if not _fixture_ok(case_id, fixture):
        return _invalid(case_id, variant)
    if shutil.which("git") is None:
        return _base(case_id, variant, True, "git_executable_unavailable")
    repo = _Repo()
    try:
        if case_id == "MGL5-INF-0472":
            repo.boot(repo.repo)
            if fixture["present"] is not True:
                added = _add_submodule(repo, repo.root / "missing-child")
                row = _base(case_id, variant, True, "child_missing")
                row.update({
                    "gitlink": _gitlink(repo) != "",
                    "url_recorded": _modules_recorded(repo),
                    "matches_child": False,
                    "add_failed": added.returncode != 0,
                })
                return row
            child = repo.root / "child"
            repo.boot(child)
            text = "" if fixture["empty"] is True else "child\n"
            child_oid = repo.commit_file(child, "c.txt", text, "child")
            added = _add_submodule(repo, child)
            recorded = _gitlink(repo)
            linked = recorded == child_oid and added.returncode == 0 and _modules_recorded(repo)
            row = _base(case_id, variant, not linked, None if linked else "gitlink_missing")
            row.update({
                "gitlink": recorded != "",
                "url_recorded": _modules_recorded(repo),
                "matches_child": recorded == child_oid,
                "empty_child": text == "",
            })
            return row
        if case_id == "MGL5-INF-0473":
            repo.boot(repo.repo)
            child = repo.root / "child"
            repo.boot(child)
            first = repo.commit_file(child, "c.txt", "child\n", "child")
            added = _add_submodule(repo, child)
            if added.returncode != 0 or _gitlink(repo) != first:
                raise RuntimeError("submodule seed failed")
            if fixture["advance"] is True:
                repo.commit_file(child, "c.txt", "child\nnext\n", "next")
            live = repo.head(child)
            before = _gitlink(repo)
            different = before != live
            if fixture["update"] is not True:
                row = _base(case_id, variant, True, "update_omitted")
                row.update({"different_before": different, "updated": False, "gitlink_matches": before == live})
                return row
            if not different:
                row = _base(case_id, variant, True, "already_current")
                row.update({"different_before": False, "updated": False, "gitlink_matches": True})
                return row
            work = repo.repo / "child"
            repo.run("-c", "protocol.file.allow=always", "fetch", "origin", cwd=work)
            repo.run("checkout", "--detach", "FETCH_HEAD", cwd=work)
            repo.run("add", "--", "child")
            repo.run("commit", "-q", "-m", "update-gitlink", stamped=True)
            after = _gitlink(repo)
            updated = after == repo.head(child) and after != before
            row = _base(case_id, variant, not updated, None if updated else "gitlink_unchanged")
            row.update({"different_before": True, "updated": updated, "gitlink_matches": after == repo.head(child)})
            return row
        if case_id == "MGL5-INF-0474":
            repo.boot(repo.repo)
            text = "" if fixture["empty"] is True else "alpha\nbeta\n"
            repo.commit_file(repo.repo, "note.txt", text, "base")
            repo.run("mv", "--", "note.txt", "renamed.txt")
            repo.run("commit", "-q", "-m", "rename", stamped=True)
            if fixture["follow"] is True:
                log = repo.run("log", "--follow", "--format=%H", "--", "renamed.txt")
            else:
                log = repo.run("log", "--format=%H", "--", "renamed.txt")
            count = len([line for line in log.stdout.decode().splitlines() if line.strip()])
            diff = repo.run("diff", "-M", "--name-status", "HEAD~1", "HEAD").stdout.decode()
            similarity = 0
            rename = False
            for line in diff.splitlines():
                if line.startswith("R"):
                    rename = True
                    digits = "".join(ch for ch in line.split("\t", 1)[0][1:] if ch.isdigit())
                    similarity = int(digits) if digits else 0
            if fixture["follow"] is not True:
                row = _base(case_id, variant, True, "follow_omitted")
                row.update({
                    "rename_detected": rename,
                    "similarity": similarity,
                    "commit_count": count,
                    "absolute_identity": False,
                    "empty_file": text == "",
                })
                return row
            accepted = rename and count == 2 and similarity == 100
            row = _base(case_id, variant, not accepted, None if accepted else "rename_missed")
            row.update({
                "rename_detected": rename,
                "similarity": similarity,
                "commit_count": count,
                "absolute_identity": False,
                "empty_file": text == "",
            })
            return row
        if case_id == "MGL5-INF-0475":
            repo.boot(repo.repo)
            if fixture["missing"] is True:
                blamed = repo.run("blame", "--porcelain", "--", "note.txt", allow_failure=True)
                row = _base(case_id, variant, True, "missing_file")
                row.update({"all_verified": False, "line_count": 0, "blame_failed": blamed.returncode != 0})
                return row
            repo.commit_file(repo.repo, "note.txt", "one\n", "first")
            if fixture["lines"] == 2:
                repo.commit_file(repo.repo, "note.txt", "one\ntwo\n", "second")
            blamed = repo.run("blame", "--porcelain", "--", "note.txt")
            oids: list[str] = []
            for line in blamed.stdout.decode().splitlines():
                parts = line.split()
                if len(parts) >= 3 and len(parts[0]) == 40 and parts[1].isdigit() and all(ch in "0123456789abcdef" for ch in parts[0]):
                    oids.append(parts[0])
            verified = [
                repo.run("cat-file", "-t", oid, allow_failure=True).stdout.decode().strip() == "commit"
                for oid in oids
            ]
            all_verified = len(oids) == fixture["lines"] and all(verified)
            row = _base(case_id, variant, not all_verified, None if all_verified else "blame_unverified")
            row.update({"all_verified": all_verified, "line_count": len(oids), "blame_failed": False})
            return row
        if case_id == "MGL5-INF-0476":
            repo.boot(repo.repo)
            repo.commit_file(repo.repo, "note.txt", "blob\n", "base")
            oid = repo.run("rev-parse", "HEAD:note.txt").stdout.decode().strip()
            obj = repo.repo / ".git" / "objects" / oid[:2] / oid[2:]
            if fixture["delete"] is True:
                obj.unlink()
            elif fixture["corrupt"] is True:
                # Git loose objects are stored read-only (0444). This is a
                # disposable fixture repo, so make only this object writable
                # before applying the deliberate corruption under the sandbox UID.
                obj.chmod(0o600)
                obj.write_bytes(b"not-a-zlib-object")
            fsck = repo.run("fsck", allow_failure=True)
            readable = repo.run("cat-file", "-t", oid, allow_failure=True).returncode == 0
            detected = fsck.returncode != 0 and not readable
            if fixture["corrupt"] is not True and fixture["delete"] is not True:
                row = _base(case_id, variant, True, "not_corrupted")
                row.update({"fsck_failed": fsck.returncode != 0, "readable": readable, "missing": False, "detected": False})
                return row
            row = _base(case_id, variant, not detected, None if detected else "fsck_clean")
            row.update({
                "fsck_failed": fsck.returncode != 0,
                "readable": readable,
                "missing": fixture["delete"] is True and not obj.exists(),
                "detected": detected,
            })
            return row
        if case_id == "MGL5-INF-0477":
            origin = repo.root / "origin"
            repo.boot(origin)
            for text, message in (("one\n", "c0"), ("two\n", "c1"), ("three\n", "c2")):
                repo.commit_file(origin, "note.txt", text, message)
            old = repo.run("rev-list", "--max-parents=0", "HEAD", cwd=origin).stdout.decode().strip()
            dest = repo.root / "clone"
            args = ["clone", "--no-local"]
            if fixture["depth"] == 1:
                args.extend(["--depth", "1"])
            args.extend([str(origin), str(dest)])
            repo.run(*args, cwd=repo.root)
            shallow = repo.run("rev-parse", "--is-shallow-repository", cwd=dest).stdout.decode().strip() == "true"
            before = repo.run("cat-file", "-t", old, cwd=dest, allow_failure=True).returncode == 0
            count_before = int(repo.run("rev-list", "--count", "HEAD", cwd=dest).stdout.decode().strip())
            if fixture["depth"] != 1:
                row = _base(case_id, variant, True, "not_shallow")
                row.update({
                    "shallow": shallow,
                    "limited": count_before == 1,
                    "old_visible_before": before,
                    "deepened": False,
                    "old_visible_after": before,
                })
                return row
            if fixture["deepen"] is not True:
                row = _base(case_id, variant, True, "not_deepened")
                row.update({
                    "shallow": shallow,
                    "limited": count_before == 1,
                    "old_visible_before": before,
                    "deepened": False,
                    "old_visible_after": before,
                })
                return row
            repo.run("fetch", "--unshallow", cwd=dest)
            after = repo.run("cat-file", "-t", old, cwd=dest, allow_failure=True).returncode == 0
            count_after = int(repo.run("rev-list", "--count", "HEAD", cwd=dest).stdout.decode().strip())
            accepted = shallow and count_before == 1 and not before and after and count_after == 3
            row = _base(case_id, variant, not accepted, None if accepted else "deepen_failed")
            row.update({
                "shallow": shallow,
                "limited": count_before == 1,
                "old_visible_before": before,
                "deepened": True,
                "old_visible_after": after,
                "count_after": count_after,
            })
            return row
        origin = repo.root / "origin"
        repo.boot(origin)
        if fixture["empty"] is True:
            repo.run("commit", "--allow-empty", "-q", "-m", "empty", cwd=origin, stamped=True)
        else:
            repo.commit_file(origin, "note.txt", "mirror\n", "base")
        dest = repo.root / "dest"
        if fixture["mirror"] is True:
            repo.run("clone", "--mirror", str(origin), str(dest), cwd=repo.root)
        else:
            repo.run("clone", "--no-local", str(origin), str(dest), cwd=repo.root)
        bare = repo.run("rev-parse", "--is-bare-repository", cwd=dest).stdout.decode().strip() == "true"
        flag = repo.run("config", "--get", "remote.origin.mirror", cwd=dest, allow_failure=True)
        mirror_flag = flag.returncode == 0 and flag.stdout.decode().strip() == "true"
        same = repo.run("rev-parse", "refs/heads/main", cwd=origin).stdout.decode().strip() == repo.run("rev-parse", "refs/heads/main", cwd=dest).stdout.decode().strip()
        if fixture["mirror"] is not True:
            row = _base(case_id, variant, True, "not_mirror")
        else:
            accepted = bare and mirror_flag and same
            row = _base(case_id, variant, not accepted, None if accepted else "mirror_mismatch")
        row.update({
            "bare": bare,
            "mirror_flag": mirror_flag,
            "same_main": same,
            "empty_commit": fixture["empty"] is True,
        })
        return row
    except RuntimeError as exc:
        row = _base(case_id, variant, True, "git_failed")
        row["detail"] = str(exc)[:180]
        return row
    finally:
        repo.close()


def object_probe_oracle(arguments: dict, observed: dict) -> dict:
    method = "independent local git replay of submodule, rename follow, blame, fsck, shallow clone, and mirror"
    if not isinstance(arguments, dict) or not isinstance(observed, dict):
        return {"ok": False, "method": method}
    case_id = arguments.get("case_id")
    variant = arguments.get("variant")
    fixture = arguments.get("fixture")
    if not isinstance(case_id, str) or not isinstance(variant, str) or not isinstance(fixture, dict):
        return {"ok": False, "method": method}
    expected = _replay(case_id, variant, fixture)
    return {"ok": expected == observed, "method": method}
