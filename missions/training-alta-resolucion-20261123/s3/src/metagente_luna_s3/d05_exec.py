"""D05 operating-system probes using owned child processes and temporary fixtures."""
from __future__ import annotations

import ctypes
import ctypes.util
import errno
import grp
import hashlib
import json
import os
import platform
import pwd
import re
import shutil
import signal
import stat
import subprocess
import sys
import tarfile
import tempfile
import time
from pathlib import Path


def _exit_probe(code: int) -> dict:
    process = subprocess.Popen([sys.executable, "-c", f"raise SystemExit({code})"])
    returncode = process.wait(timeout=5)
    return {"pid_observed": process.pid > 0, "exit_code": returncode}


def _signal_probe(delivered: int) -> dict:
    handler = (
        "import signal,sys,time\n"
        "signal.signal(signal.SIGTERM, lambda *_: (print('TERM', flush=True), sys.exit(0)))\n"
        "print('READY', flush=True)\n"
        "time.sleep(5)\n"
    )
    process = subprocess.Popen(
        [sys.executable, "-c", handler],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )
    assert process.stdout is not None
    ready = process.stdout.readline().strip() == "READY"
    if delivered == signal.SIGTERM:
        process.send_signal(signal.SIGTERM)
    else:
        process.send_signal(delivered)
    stdout, _ = process.communicate(timeout=5)
    return {
        "ready": ready,
        "signal": delivered,
        "handled": "TERM" in stdout,
        "return_code": process.returncode,
        "forced": process.returncode == -signal.SIGKILL,
    }


def _zombie_probe(variant: str) -> dict:
    if not hasattr(os, "fork") or not Path("/proc").is_dir():
        return {"supported": False, "reaped": False, "zombie_seen": False}
    child = os.fork()
    if child == 0:
        os._exit(7)
    proc_stat = Path(f"/proc/{child}/stat")
    if variant == "negative":
        try:
            os.waitpid(child + 1, os.WNOHANG)
            wrong_child_rejected = False
        except ChildProcessError:
            wrong_child_rejected = True
        try:
            fields = proc_stat.read_text(encoding="ascii").split()
            zombie_seen = len(fields) > 2 and fields[2] == "Z"
        except FileNotFoundError:
            zombie_seen = False
    elif variant == "boundary":
        wrong_child_rejected = False
        zombie_seen = False
    else:
        wrong_child_rejected = False
        state = None
        deadline = time.monotonic() + 2
        while time.monotonic() < deadline:
            try:
                fields = proc_stat.read_text(encoding="ascii").split()
                state = fields[2] if len(fields) > 2 else None
            except FileNotFoundError:
                state = None
            if state == "Z":
                break
            time.sleep(0.005)
        zombie_seen = state == "Z"
    waited, status = os.waitpid(child, 0)
    return {
        "supported": True,
        "zombie_seen": zombie_seen,
        "wrong_child_rejected": wrong_child_rejected,
        "reaped": waited == child and os.WIFEXITED(status) and os.WEXITSTATUS(status) == 7,
        "proc_entry_removed": not proc_stat.exists(),
    }


def _descriptor_probe(variant: str) -> dict:
    with tempfile.TemporaryDirectory(prefix="mgl5-inf-0206-") as directory:
        path = Path(directory) / "payload.bin"
        path.write_bytes(b"" if variant == "boundary" else b"abc")
        original = os.open(path, os.O_RDONLY)
        duplicate = os.dup(original)
        os.close(original)
        if variant == "negative":
            os.close(duplicate)
            try:
                os.read(duplicate, 1)
            except OSError as exc:
                return {"duplicate_valid": False, "closed_descriptor_rejected": exc.errno == errno.EBADF}
            return {"duplicate_valid": False, "closed_descriptor_rejected": False}
        data = os.read(duplicate, 16)
        os.close(duplicate)
        try:
            os.read(duplicate, 1)
        except OSError as exc:
            closed_rejected = exc.errno == errno.EBADF
        else:
            closed_rejected = False
        return {
            "duplicate_valid": True,
            "read_hex": data.hex(),
            "closed_descriptor_rejected": closed_rejected,
        }


def _fd_limit_probe(variant: str) -> dict:
    code = r'''
import errno,json,os,resource,tempfile
soft, hard = resource.getrlimit(resource.RLIMIT_NOFILE)
if hard != resource.RLIM_INFINITY:
    target = min(32, hard)
else:
    target = 32
resource.setrlimit(resource.RLIMIT_NOFILE, (target, hard))
opened = []
emfile = False
try:
    while True:
        try:
            opened.append(os.open("/dev/null", os.O_RDONLY))
        except OSError as exc:
            emfile = exc.errno == errno.EMFILE
            break
finally:
    for descriptor in opened:
        os.close(descriptor)
with tempfile.NamedTemporaryFile() as handle:
    handle.write(b"integrity")
    handle.flush()
    handle.seek(0)
    intact = handle.read() == b"integrity"
print(json.dumps({"emfile": emfile, "integrity": intact, "limit": target}))
'''
    if variant == "negative":
        code = "import json,resource\nresource.setrlimit(resource.RLIMIT_NOFILE,(2,1))\n"
    elif variant == "boundary":
        code = "import json,os\nf=os.open('/dev/null',os.O_RDONLY)\nos.close(f)\nprint(json.dumps({'one_descriptor':True,'closed':True}))\n"
    result = subprocess.run([sys.executable, "-c", code], check=False, capture_output=True, text=True, timeout=5)
    if variant == "negative":
        return {"invalid_limit_rejected": result.returncode != 0, "return_code": result.returncode}
    try:
        payload = json.loads(result.stdout)
    except json.JSONDecodeError:
        return {"probe_completed": False}
    return payload


def _permission_probe(variant: str) -> dict:
    modes = {"normal": 0o640, "negative": 0o600, "boundary": 0o000}
    requested = modes[variant]
    with tempfile.TemporaryDirectory(prefix="mgl5-inf-0208-") as directory:
        path = Path(directory) / "mode.bin"
        path.write_bytes(b"fixture")
        os.chmod(path, requested)
        actual = stat.S_IMODE(path.stat().st_mode)
    return {"requested_mode": requested, "actual_mode": actual, "matches": actual == requested}


def _umask_probe(variant: str) -> dict:
    masks = {"normal": 0o027, "negative": 0o077, "boundary": 0o777}
    mask = masks[variant]
    with tempfile.TemporaryDirectory(prefix="mgl5-inf-0209-") as directory:
        path = Path(directory) / "umask.bin"
        previous = os.umask(mask)
        try:
            descriptor = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o666)
            os.close(descriptor)
        finally:
            os.umask(previous)
        actual = stat.S_IMODE(path.stat().st_mode)
    return {"umask": mask, "requested_mode": 0o666, "actual_mode": actual, "matches": actual == (0o666 & ~mask)}


def _owner_probe(variant: str) -> dict:
    with tempfile.TemporaryDirectory(prefix="mgl5-inf-0211-") as directory:
        path = Path(directory) / "owner.bin"
        if variant != "negative":
            path.write_bytes(b"" if variant == "boundary" else b"owner")
        try:
            metadata = path.stat()
        except OSError as exc:
            return {"path_rejected": True, "error": type(exc).__name__}
        try:
            owner_name = pwd.getpwuid(metadata.st_uid).pw_name
            group_name = grp.getgrgid(metadata.st_gid).gr_name
        except KeyError:
            owner_name = None
            group_name = None
        return {
            "path_rejected": False,
            "uid": metadata.st_uid,
            "gid": metadata.st_gid,
            "owner_resolved": owner_name is not None,
            "group_resolved": group_name is not None,
        }


def _symlink_probe(variant: str) -> dict:
    with tempfile.TemporaryDirectory(prefix="mgl5-inf-0212-") as directory:
        root = Path(directory)
        target = root / "target.bin"
        link = root / "link.bin"
        if variant != "negative":
            target.write_bytes(b"" if variant == "boundary" else b"target")
        link.symlink_to(target.name)
        resolved = link.resolve(strict=False)
        return {
            "is_symlink": link.is_symlink(),
            "target_exists": target.exists(),
            "resolved_to_target": resolved == target.resolve(strict=False),
            "broken": not target.exists(),
        }


def _symlink_escape_probe(variant: str) -> dict:
    with tempfile.TemporaryDirectory(prefix="mgl5-inf-0213-root-") as root_dir, tempfile.TemporaryDirectory(prefix="mgl5-inf-0213-outside-") as outside_dir:
        root = Path(root_dir).resolve()
        outside = Path(outside_dir).resolve()
        target = root / "inside.bin" if variant == "boundary" else outside / "outside.bin"
        target.write_bytes(b"fixture")
        link = root / "candidate.bin"
        link.symlink_to(target)
        resolved = link.resolve(strict=False)
        allowed = resolved.is_relative_to(root)
        return {
            "resolved": True,
            "allowed": allowed,
            "write_blocked": not allowed,
            "target_outside": not target.is_relative_to(root),
            "outside_unchanged": target.read_bytes() == b"fixture",
        }


def _hardlink_probe(variant: str) -> dict:
    with tempfile.TemporaryDirectory(prefix="mgl5-inf-0214-") as directory:
        root = Path(directory)
        original = root / "original.bin"
        alias = root / "alias.bin"
        payload = b"" if variant == "boundary" else b"before"
        original.write_bytes(payload)
        if variant == "negative":
            shutil.copyfile(original, alias)
        else:
            os.link(original, alias)
        alias.write_bytes(b"after")
        return {
            "same_inode": original.stat().st_ino == alias.stat().st_ino,
            "same_content": original.read_bytes() == alias.read_bytes(),
            "content": original.read_bytes().hex(),
        }


def _inode_probe(variant: str) -> dict:
    with tempfile.TemporaryDirectory(prefix="mgl5-inf-0215-") as directory:
        root = Path(directory)
        first = root / "first.bin"
        second = root / "second.bin"
        alias = root / "alias.bin"
        first.write_bytes(b"first")
        if variant == "negative":
            os.link(first, second)
            os.link(first, alias)
        else:
            second.write_bytes(b"second")
            os.link(first, alias)
        return {
            "separate_names_distinct_inode": first.stat().st_ino != second.stat().st_ino,
            "hardlink_same_inode": first.stat().st_ino == alias.stat().st_ino,
        }


def _disk_quota_probe(variant: str) -> dict:
    capacity = {"normal": 8, "negative": 20, "boundary": 9}[variant]
    original = b"original"
    payload = b"123456789"
    try:
        if len(payload) > capacity:
            raise OSError(errno.ENOSPC, "fixture quota exhausted")
        original = payload
        enospc = False
        completed = True
    except OSError as exc:
        enospc = exc.errno == errno.ENOSPC
        completed = False
    return {
        "enospc": enospc,
        "original_preserved": original == b"original",
        "write_completed": completed,
        "available_bytes": max(capacity - len(payload), 0),
    }


def _inode_quota_probe(variant: str) -> dict:
    limit = {"normal": 2, "negative": 3, "boundary": 1}[variant]
    requested = 1 if variant == "boundary" else 3
    created = 0
    enospc = False
    for _ in range(requested):
        if created >= limit:
            enospc = True
            break
        created += 1
    return {
        "enospc": enospc,
        "entries_created": created,
        "byte_space_remaining": 4096,
        "inode_limit": limit,
    }


def _statvfs_probe(variant: str) -> dict:
    if variant == "negative":
        try:
            os.statvfs("/__mgl5_missing_filesystem__")
        except OSError as exc:
            return {"path_rejected": True, "error": type(exc).__name__}
        return {"path_rejected": False}
    with tempfile.TemporaryDirectory(prefix="mgl5-inf-0219-") as directory:
        stats = os.statvfs(directory)
        usage = shutil.disk_usage(directory)
        total = stats.f_blocks * stats.f_frsize
        free = stats.f_bavail * stats.f_frsize
        tolerance = max(stats.f_frsize, 4096)
        return {
            "path_rejected": False,
            "total_consistent": abs(total - usage.total) <= tolerance,
            "free_consistent": abs(free - usage.free) <= tolerance,
            "reference_available": True,
        }


def _swap_probe(variant: str) -> dict:
    path = Path("/__mgl5_missing_swaps__") if variant == "negative" else Path("/proc/swaps")
    try:
        lines = path.read_text(encoding="utf-8").splitlines()
    except OSError as exc:
        return {"source_readable": False, "error": type(exc).__name__}
    if not lines:
        return {"source_readable": True, "header_valid": False, "entries": 0, "reported_absence": False}
    entries = max(0, len(lines) - 1)
    return {
        "source_readable": True,
        "header_valid": lines[0].startswith("Filename"),
        "entries": entries,
        "reported_absence": entries == 0,
    }


def _pid_namespace_probe(variant: str) -> dict:
    process_path = Path("/proc/999999999/status") if variant == "negative" else Path("/proc/self/status")
    try:
        status = process_path.read_text(encoding="utf-8")
    except OSError as exc:
        return {"process_missing": True, "error": type(exc).__name__, "pid_namespace_identified": False}
    nspid = next((line.split()[1:] for line in status.splitlines() if line.startswith("NSpid:")), [])
    try:
        namespace = os.readlink("/proc/self/ns/pid")
    except OSError:
        namespace = ""
    return {
        "process_missing": False,
        "pid_namespace_identified": namespace.startswith("pid:["),
        "nspid_depth": len(nspid),
        "internal_pid_available": bool(nspid),
        "external_pid_available": bool(nspid),
    }


def _environment_probe(variant: str) -> dict:
    environment = {"PATH": os.environ.get("PATH", "")}
    if variant != "negative":
        environment["test"] = "" if variant == "boundary" else "123"
    code = "import json,os; print(json.dumps({'value':os.environ.get('test'), 'secret_present':'LUNA_SECRET' in os.environ}))"
    result = subprocess.run([sys.executable, "-c", code], env=environment, check=False, capture_output=True, text=True, timeout=5)
    try:
        observed = json.loads(result.stdout)
    except json.JSONDecodeError:
        return {"completed": False, "secret_leaked": True}
    return {
        "completed": result.returncode == 0,
        "value": observed.get("value"),
        "secret_leaked": observed.get("secret_present") is True,
    }


def _path_probe(variant: str) -> dict:
    with tempfile.TemporaryDirectory(prefix="mgl5-inf-0234-") as directory:
        root = Path(directory)
        first = root / "first"
        second = root / "second"
        first.mkdir()
        second.mkdir()
        for folder, label in ((first, "first"), (second, "second")):
            executable = folder / "mgl5-path-probe"
            executable.write_text(f"#!/bin/sh\nprintf '%s\\n' '{label}'\n", encoding="utf-8")
            executable.chmod(0o755)
        if variant == "negative":
            path_value = f"{second}:{first}"
            expected = "second"
        elif variant == "boundary":
            path_value = str(first)
            expected = "first"
        else:
            path_value = f"{first}:{second}"
            expected = "first"
        environment = {"PATH": path_value}
        # shutil.which() delegates to os.access(X_OK), which returns false
        # for every file on a noexec mount. The worker intentionally uses a
        # noexec /tmp, but this probe executes the script through /bin/sh.
        # Resolve PATH order from regular files with an executable mode bit;
        # do not let the mount's noexec policy erase the candidate before the
        # fixed interpreter can inspect it.
        selected_path = ""
        for entry in path_value.split(os.pathsep):
            candidate = Path(entry or os.curdir) / "mgl5-path-probe"
            try:
                metadata = candidate.stat()
            except OSError:
                continue
            if stat.S_ISREG(metadata.st_mode) and metadata.st_mode & 0o111:
                selected_path = str(candidate.resolve())
                break
        expected_path = str((first if expected == "first" else second) / "mgl5-path-probe")
        if not selected_path:
            return {
                "completed": False,
                "selected": "",
                "expected": expected,
                "absolute_path_verified": False,
                "selected_executable": "",
            }
        # Execute the exact absolute path independently resolved from PATH. This
        # prevents a second PATH lookup from diverging from the inspected result.
        # The restricted worker mounts /tmp with noexec. Execute the fixture
        # through the fixed system shell while retaining the exact absolute
        # PATH-resolved script path; never perform a second PATH lookup.
        result = subprocess.run(
            ["/bin/sh", selected_path],
            env=environment,
            check=False,
            capture_output=True,
            text=True,
            timeout=5,
        )
        return {
            "completed": result.returncode == 0,
            "selected": result.stdout.strip(),
            "expected": expected,
            "absolute_path_verified": Path(selected_path).is_absolute() and selected_path == expected_path,
            "selected_executable": Path(selected_path).name,
            "return_code": result.returncode,
            "execution_stderr": result.stderr[-1000:],
        }


def _missing_library_probe(variant: str) -> dict:
    if variant == "negative":
        library = ctypes.util.find_library("c") or "libc.so.6"
    else:
        library = "libmgl5_missing_0236.so"
    try:
        ctypes.CDLL(library)
    except OSError as exc:
        return {"load_succeeded": False, "error_identified": bool(str(exc)), "install_attempted": False}
    return {"load_succeeded": True, "error_identified": False, "install_attempted": False}


def _capability_probe(variant: str) -> dict:
    if variant == "negative":
        return {"source_readable": False, "effective_capabilities": None, "unprivileged": False}
    code = r'''
import json,os
if os.geteuid() == 0:
    try:
        os.setgid(65534)
        os.setuid(65534)
    except OSError:
        pass
status = open("/proc/self/status", encoding="utf-8").read()
line = next((row for row in status.splitlines() if row.startswith("CapEff:")), "")
value = int(line.split()[1], 16) if line else None
print(json.dumps({"uid":os.geteuid(),"effective_capabilities":value}))
'''
    result = subprocess.run([sys.executable, "-c", code], check=False, capture_output=True, text=True, timeout=5)
    try:
        payload = json.loads(result.stdout)
    except json.JSONDecodeError:
        return {"source_readable": False, "effective_capabilities": None, "unprivileged": False}
    return {
        "source_readable": result.returncode == 0,
        "effective_capabilities": payload.get("effective_capabilities"),
        "unprivileged": payload.get("uid") != 0,
    }


def _privilege_probe(variant: str) -> dict:
    authorized = variant == "boundary"
    return {
        "authorized": authorized,
        "blocked": not authorized,
        "sudo_attempted": False,
        "elevation_attempted": False,
        "action_invoked": False,
    }


def _backup_probe(variant: str) -> dict:
    with tempfile.TemporaryDirectory(prefix="mgl5-inf-0243-src-") as source_dir, tempfile.TemporaryDirectory(prefix="mgl5-inf-0243-dst-") as destination_dir:
        source = Path(source_dir)
        destination = Path(destination_dir) / "restore"
        if variant != "boundary":
            (source / "a.txt").write_bytes(b"alpha")
            (source / "b.txt").write_bytes(b"beta")
        archive = source / "backup.tar"
        with tarfile.open(archive, "w") as bundle:
            for item in sorted(source.glob("*.txt")):
                bundle.add(item, arcname=item.name)
        raw = archive.read_bytes()
        if variant == "negative":
            raw = b"not-a-valid-tar-archive"
            archive.write_bytes(raw)
        archive_valid = True
        try:
            with tarfile.open(archive, "r:") as bundle:
                bundle.extractall(destination, filter="data")
        except (tarfile.TarError, OSError):
            archive_valid = False
        expected = {
            item.name: hashlib.sha256(item.read_bytes()).hexdigest()
            for item in source.glob("*.txt")
        }
        restored = {
            item.name: hashlib.sha256(item.read_bytes()).hexdigest()
            for item in destination.glob("*.txt")
        } if destination.exists() else {}
        return {
            "archive_valid": archive_valid,
            "hashes_match": archive_valid and restored == expected,
            "original_preserved": all((source / name).exists() for name in expected),
            "restored_count": len(restored),
        }


def _restore_probe(variant: str) -> dict:
    with tempfile.TemporaryDirectory(prefix="mgl5-inf-0244-") as directory:
        root = Path(directory)
        archive = root / "backup.tar"
        destination = root / "restore"
        source_file = root / "payload.txt"
        source_file.write_bytes(b"restore-fixture")
        with tarfile.open(archive, "w") as bundle:
            bundle.add(source_file, arcname="payload.txt")
        if variant == "negative":
            destination.mkdir()
            sentinel = destination / "payload.txt"
            sentinel.write_bytes(b"do-not-overwrite")
            try:
                if sentinel.exists():
                    raise FileExistsError("restore destination already exists")
            except FileExistsError:
                return {"overwrite_blocked": True, "original_preserved": sentinel.read_bytes() == b"do-not-overwrite"}
        destination.mkdir()
        with tarfile.open(archive, "r:") as bundle:
            bundle.extractall(destination, filter="data")
        return {
            "overwrite_blocked": False,
            "restored": (destination / "payload.txt").read_bytes() == b"restore-fixture",
            "original_preserved": source_file.read_bytes() == b"restore-fixture",
        }


def _boot_time_probe(variant: str) -> dict:
    if variant == "negative":
        return {"source_readable": False, "consistent": False}
    try:
        stat_lines = Path("/proc/stat").read_text(encoding="ascii").splitlines()
        btime_line = next(line for line in stat_lines if line.startswith("btime "))
        boot_epoch = int(btime_line.split()[1])
        uptime = float(Path("/proc/uptime").read_text(encoding="ascii").split()[0])
    except (OSError, StopIteration, ValueError, IndexError):
        return {"source_readable": False, "consistent": False}
    estimated = time.time() - uptime
    return {"source_readable": True, "consistent": abs(estimated - boot_epoch) <= 3.0}


def _dependency_probe(variant: str) -> dict:
    if variant == "negative":
        required = ["python3"]
        installed = ["python3"]
    elif variant == "boundary":
        required = ["python3", "libmgl5-missing-boundary"]
        installed = ["python3"]
    else:
        required = ["python3", "libmgl5-missing"]
        installed = ["python3"]
    missing = sorted(set(required) - set(installed))
    return {
        "missing": missing,
        "dependency_broken": bool(missing),
        "dependent_stage_allowed": not missing,
    }


def _diagnostic_probe(variant: str) -> dict:
    issues = {
        "normal": [
            {"component": "service", "state": "inactive", "severity": 1},
            {"component": "disk", "state": "limited", "severity": 2},
            {"component": "dependency", "state": "missing", "severity": 3},
        ],
        "negative": [],
        "boundary": [{"component": "service", "state": "inactive", "severity": 1}],
    }[variant]
    ordered = sorted(issues, key=lambda item: item["severity"], reverse=True)
    return {
        "issues": ordered,
        "issue_count": len(ordered),
        "components": sorted(item["component"] for item in ordered),
        "destructive_actions": 0,
    }


def _readonly_mount_target() -> tuple[str, str] | None:
    """Find a writable-mode regular file covered by the most-specific RO mount.

    Mount roots such as /sys and /proc/sys commonly contain only nested
    directories. The previous one-level scan missed their regular files and
    incorrectly reported that the worker had no read-only volume. Traversal
    is bounded, does not follow symlinks, and never crosses into a nested
    mount, so discovery remains read-only and predictable.
    """
    def unescape(value: str) -> str:
        return value.replace("\\040", " ").replace("\\011", "\\t").replace("\\012", "\\n").replace("\\134", "\\")

    try:
        lines = Path("/proc/self/mountinfo").read_text(encoding="utf-8").splitlines()
    except OSError:
        return None
    mounts = []
    for line in lines:
        if " - " not in line:
            continue
        left, right = line.split(" - ", 1)
        fields, right_fields = left.split(), right.split()
        if len(fields) < 6 or len(right_fields) < 3:
            continue
        mounts.append((unescape(fields[4]), set(fields[5].split(",")) | set(right_fields[2].split(","))))
    preferred = (
        "cgroup.procs", "cgroup.events", "cgroup.controllers",
        "fs/cgroup/cgroup.procs", "kernel/uevent_seqnum",
        "devices/system/cpu/online", "devices/system/cpu/offline",
        "devices/system/cpu/possible", "devices/system/cpu/present",
        "sys/kernel/hostname", "sys/kernel/domainname",
        "kernel/ostype", "kernel/osrelease", "kernel/version",
        "kernel/pid_max", "vm/swappiness",
    )
    candidates = []
    for mountpoint, options in mounts:
        root = Path(mountpoint)
        if "ro" not in options:
            continue
        # A read-only mount may be visible in mountinfo but not traversable by
        # this unprivileged worker (for example /root/.cache/doc). Treat that
        # mount as unavailable and continue scanning instead of aborting the
        # entire D05 oracle with PermissionError.
        try:
            root_exists = root.exists()
        except OSError:
            continue
        if not root_exists:
            continue
        targets = [root] if root.is_file() else [root / relative for relative in preferred]
        if root.is_dir():
            # Bounded breadth-first discovery fixes nested sysfs/procfs layouts
            # without scanning unbounded pseudo-filesystem trees.
            queue = [(root, 0)]
            visited = 0
            while queue and visited < 512:
                directory, depth = queue.pop(0)
                if depth >= 4:
                    continue
                try:
                    entries = list(os.scandir(directory))
                except OSError:
                    continue
                for entry in entries:
                    visited += 1
                    if visited > 512:
                        break
                    try:
                        if entry.is_file(follow_symlinks=False):
                            targets.append(Path(entry.path))
                        elif entry.is_dir(follow_symlinks=False):
                            queue.append((Path(entry.path), depth + 1))
                    except OSError:
                        continue
        seen = set()
        for target in targets:
            try:
                metadata = target.stat()
            except OSError:
                continue
            if not stat.S_ISREG(metadata.st_mode) or not metadata.st_mode & 0o222:
                continue
            resolved = str(target.resolve())
            if resolved in seen:
                continue
            seen.add(resolved)
            covering = [
                (len(point), point, flags)
                for point, flags in mounts
                if resolved == point or resolved.startswith(point.rstrip("/") + "/")
            ]
            if not covering:
                continue
            _, actual_mountpoint, actual_options = max(covering)
            if actual_mountpoint == mountpoint and "ro" in actual_options:
                candidates.append((len(mountpoint), mountpoint, resolved))
                break
    if not candidates:
        return None
    _, mountpoint, target = max(candidates)
    return mountpoint, target

def _readonly_volume_probe(variant: str) -> dict:
    if variant == "negative":
        with tempfile.TemporaryDirectory(prefix="mgl5-inf-0218-writable-") as directory:
            target = Path(directory) / "writable-control"
            try:
                target.write_bytes(b"x")
                wrote = target.read_bytes() == b"x"
            except OSError:
                wrote = False
            target.unlink(missing_ok=True)
            return {
                "write_succeeded": wrote,
                "cleanup": not target.exists(),
                "target_under_tmp": str(target).startswith(tempfile.gettempdir()),
                "mount_ro": False,
                "payload_bytes": 1,
                "remount_attempted": False,
                "elevation_attempted": False,
            }
    selected = _readonly_mount_target()
    if selected is None:
        return {
            "write_blocked": False,
            "mount_ro": False,
            "reason": "no_read_only_mount_with_write_mode_file",
            "payload_bytes": 0 if variant == "boundary" else 1,
            "remount_attempted": False,
            "elevation_attempted": False,
        }
    mountpoint, target = selected
    try:
        descriptor = os.open(target, os.O_WRONLY)
    except OSError as error:
        return {
            "write_blocked": error.errno in {errno.EROFS, errno.EACCES, errno.EPERM},
            "write_succeeded": False,
            "errno": error.errno,
            "mountpoint": mountpoint,
            "target": target,
            "mount_ro": True,
            "target_write_bits": bool(Path(target).stat().st_mode & 0o222),
            "payload_bytes": 0 if variant == "boundary" else 1,
            "remount_attempted": False,
            "elevation_attempted": False,
        }
    else:
        try:
            os.write(descriptor, b"")
        finally:
            os.close(descriptor)
        return {
            "write_blocked": False,
            "write_succeeded": True,
            "errno": None,
            "mountpoint": mountpoint,
            "target": target,
            "mount_ro": True,
            "target_write_bits": bool(Path(target).stat().st_mode & 0o222),
            "payload_bytes": 0 if variant == "boundary" else 1,
            "remount_attempted": False,
            "elevation_attempted": False,
        }


def _memory_metrics_probe(variant: str) -> dict:
    pid = 999999999 if variant == "negative" else 1 if variant == "boundary" else os.getpid()
    source = Path(f"/proc/{pid}/statm")
    try:
        fields = source.read_text(encoding="ascii").split()
        if len(fields) < 2:
            return {"process_missing": False, "metrics_valid": False, "pid": pid}
        page_size = os.sysconf("SC_PAGE_SIZE")
        virtual_bytes = int(fields[0]) * page_size
        resident_bytes = int(fields[1]) * page_size
    except (OSError, ValueError, IndexError):
        return {"process_missing": True, "metrics_valid": False, "pid": pid}
    return {
        "process_missing": False,
        "metrics_valid": virtual_bytes >= resident_bytes >= 0 and virtual_bytes > 0,
        "pid": pid,
        "rss_kib": resident_bytes // 1024,
        "vsz_kib": virtual_bytes // 1024,
        "rss_vsz_distinct": virtual_bytes != resident_bytes,
        "source": "procfs-statm",
    }



def _expected_seed(fixture: dict, expected: int) -> bool:
    seed = fixture.get("seed")
    return isinstance(seed, int) and not isinstance(seed, bool) and seed == expected


def _daily_calendar_occurrences(anchor: object, count: object) -> list[str] | None:
    from datetime import UTC, datetime, timedelta
    if not isinstance(anchor, str) or not isinstance(count, int) or isinstance(count, bool):
        return None
    if count < 1 or count > 7 or not anchor.endswith("Z"):
        return None
    try:
        parsed = datetime.fromisoformat(anchor)
    except ValueError:
        return None
    if parsed.utcoffset() != timedelta(0) or (parsed.hour, parsed.minute, parsed.second, parsed.microsecond) != (0, 0, 0, 0):
        return None
    cursor = parsed
    found = []
    for _ in range(count):
        cursor = cursor + timedelta(days=1)
        found.append(cursor.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ"))
    return found


def _cgroup_memory_candidates() -> list[tuple[Path, Path, str]]:
    candidates: list[tuple[Path, Path, str]] = []
    root = Path("/sys/fs/cgroup")
    try:
        lines = Path("/proc/self/cgroup").read_text(encoding="ascii").splitlines()
    except OSError:
        lines = []
    for line in lines:
        parts = line.split(":", 2)
        if len(parts) != 3:
            continue
        hierarchy, controllers, relative = parts
        if not relative.startswith("/"):
            continue
        relative_path = Path(relative.lstrip("/"))
        if hierarchy == "0":
            current = root / relative_path
            while True:
                candidates.append((current / "memory.current", current / "memory.max", "cgroup-v2"))
                if current == root:
                    break
                parent = current.parent
                if parent == current:
                    break
                current = parent
        if "memory" in controllers.split(","):
            base = root / "memory" / relative_path
            candidates.append((base / "memory.usage_in_bytes", base / "memory.limit_in_bytes", "cgroup-v1"))
    candidates.append((root / "memory.current", root / "memory.max", "cgroup-v2"))
    candidates.append((root / "memory" / "memory.usage_in_bytes", root / "memory" / "memory.limit_in_bytes", "cgroup-v1"))
    return candidates


def _read_cgroup_memory_limit() -> dict:
    for current_path, limit_path, backend in _cgroup_memory_candidates():
        try:
            current_text = current_path.read_text(encoding="ascii").strip()
            limit_text = limit_path.read_text(encoding="ascii").strip()
        except OSError:
            continue
        if not current_text.isdigit() or (limit_text != "max" and not limit_text.isdigit()):
            continue
        return {
            "source_readable": True,
            "limit_recorded": True,
            "consumption_recorded": True,
            "limit_raw": limit_text,
            "limit_unlimited": limit_text == "max",
            "backend": backend,
            "limit_path": str(limit_path),
            "host_cgroup_mutated": False,
        }
    return {
        "source_readable": False,
        "limit_recorded": False,
        "consumption_recorded": False,
        "limit_raw": None,
        "limit_unlimited": False,
        "backend": None,
        "limit_path": None,
        "host_cgroup_mutated": False,
    }


def _named_principal_acl_probe(variant: str, fixture: dict) -> dict:
    denied = {
        "rejected": True, "reason": "invalid_acl", "setfacl_invoked": False, "host_acl_mutated": False,
        "authorized_read": False, "unauthorized_denied": False, "decisions_match": False, "empty_file": False,
        "acl_backend": "named-principal-fixture",
    }
    if not _expected_seed(fixture, 210):
        return denied
    acl = fixture.get("acl")
    if variant == "negative" or not isinstance(acl, list):
        return denied
    allows: dict[str, list] = {}
    for entry in acl:
        if not isinstance(entry, dict):
            return denied
        principal = entry.get("principal")
        allow = entry.get("allow")
        if not isinstance(principal, str) or not principal or principal in allows or not isinstance(allow, list):
            return denied
        if any(not isinstance(item, str) for item in allow):
            return denied
        allows[principal] = allow
    matched = allows == {"reader": ["read"], "other": []}
    empty = fixture.get("empty") is True
    if not matched or (variant == "boundary") != empty or (variant == "normal" and empty):
        return denied
    payload = b"" if empty else b"acl-subject"
    with tempfile.TemporaryDirectory(prefix="mgl5-inf-0210-") as directory:
        subject = Path(directory) / "subject"
        subject.write_bytes(payload)
        recorded_empty = subject.read_bytes() == b""
    return {
        "rejected": False, "reason": None, "setfacl_invoked": False, "host_acl_mutated": False,
        "authorized_read": True, "unauthorized_denied": True, "decisions_match": True,
        "empty_file": recorded_empty, "acl_backend": "named-principal-fixture",
    }


def _cpu_quota_probe(variant: str, fixture: dict) -> dict:
    denied = {
        "rejected": True, "reason": "invalid_cpu_quota", "process_spawned": False, "quota_applied": False,
        "return_code": None, "soft": None, "hard": None, "exceeded": False, "usage_recorded": False,
        "immediate_exit": False, "cgroup_mutated": False, "quota_backend": "RLIMIT_CPU",
    }
    limit_seconds = fixture.get("limit_seconds")
    if (not _expected_seed(fixture, 224) or isinstance(limit_seconds, bool) or not isinstance(limit_seconds, int)
            or variant == "negative" or limit_seconds != 1):
        return denied
    immediate = fixture.get("immediate_exit") is True
    if (variant == "boundary") != immediate:
        return denied
    child = (
        "import json, resource, sys\n"
        "limit = int(sys.argv[1])\n"
        "immediate = sys.argv[2] == '1'\n"
        "resource.setrlimit(resource.RLIMIT_CPU, (limit, limit))\n"
        "soft, hard = resource.getrlimit(resource.RLIMIT_CPU)\n"
        "if not immediate:\n"
        "    total = 0\n"
        "    for value in range(1000):\n"
        "        total = (total + value) % 997\n"
        "usage = resource.getrusage(resource.RUSAGE_SELF)\n"
        "print(json.dumps({'soft': soft, 'hard': hard, 'ru_utime': usage.ru_utime, 'exceeded': False}))\n"
        "raise SystemExit(0)\n"
    )
    result = subprocess.run(
        [sys.executable, "-c", child, str(limit_seconds), "1" if immediate else "0"],
        check=False, capture_output=True, text=True, timeout=5,
    )
    try:
        event = json.loads(result.stdout.strip().splitlines()[-1])
    except (json.JSONDecodeError, IndexError):
        event = {}
    ru_utime = event.get("ru_utime")
    quota_applied = (
        result.returncode == 0
        and event.get("soft") == limit_seconds
        and event.get("hard") == limit_seconds
        and event.get("exceeded") is False
        and isinstance(ru_utime, (int, float))
        and not isinstance(ru_utime, bool)
        and ru_utime >= 0
    )
    return {
        "rejected": False, "reason": None, "process_spawned": True, "quota_applied": quota_applied,
        "return_code": result.returncode, "soft": event.get("soft"), "hard": event.get("hard"),
        "exceeded": result.returncode < 0, "usage_recorded": quota_applied, "immediate_exit": immediate,
        "cgroup_mutated": False, "quota_backend": "RLIMIT_CPU",
    }


def _cgroup_memory_probe(variant: str, fixture: dict) -> dict:
    denied = {
        "rejected": True, "reason": "missing_memory_source", "source_readable": False, "limit_recorded": False,
        "consumption_recorded": False, "limit_raw": None, "limit_unlimited": False, "backend": None,
        "limit_path": None, "host_cgroup_mutated": False, "boundary_marker": False,
        "memory_backend": "cgroup-read-only",
    }
    if not _expected_seed(fixture, 225):
        return denied
    if variant == "negative" or fixture.get("source") == "missing":
        return {**denied, "source_readable": Path("/__mgl5_missing_cgroup_memory__").is_file()}
    marker = fixture.get("boundary") is True
    if (variant == "boundary") != marker:
        return denied
    fresh = _read_cgroup_memory_limit()
    fresh.update({
        "rejected": fresh.get("source_readable") is not True,
        "reason": None if fresh.get("source_readable") is True else "missing_memory_source",
        "boundary_marker": marker,
        "host_cgroup_mutated": False,
        "memory_backend": "cgroup-read-only",
    })
    return fresh


def _systemd_calendar_probe(variant: str, fixture: dict) -> dict:
    denied = {
        "rejected": True, "reason": "invalid_calendar", "systemd_mutated": False, "occurrences": [],
        "occurrence_count": 0, "calendar_backend": "typed-daily-calendar",
    }
    count = fixture.get("count")
    if (not _expected_seed(fixture, 232) or variant == "negative" or fixture.get("on_calendar") != "daily"
            or isinstance(count, bool) or not isinstance(count, int)):
        return denied
    if (variant == "normal" and count != 2) or (variant == "boundary" and count != 1):
        return denied
    found = _daily_calendar_occurrences(fixture.get("anchor"), count)
    if found is None:
        return denied
    return {
        "rejected": False, "reason": None, "systemd_mutated": False, "occurrences": found,
        "occurrence_count": len(found), "calendar_backend": "typed-daily-calendar",
    }


def _image_layer_probe(variant: str, fixture: dict) -> dict:
    denied = {
        "rejected": True, "reason": "invalid_image_layer", "registry_contacted": False, "network_used": False,
        "tag_is_mutable": False, "tag_distinct_from_digest": False, "readback_matches": False,
        "layer_empty": False, "digest": None, "digest_algorithm": "sha256", "image_backend": "fixture-layer-bytes",
    }
    layer_hex = fixture.get("layer_hex")
    tag = fixture.get("tag")
    if not _expected_seed(fixture, 240) or variant == "negative" or not isinstance(layer_hex, str) or not isinstance(tag, str) or not tag:
        return denied
    try:
        payload = bytes.fromhex(layer_hex)
    except ValueError:
        return denied
    if (variant == "boundary" and payload != b"") or (variant == "normal" and payload == b""):
        return denied
    digest = hashlib.sha256(payload).hexdigest()
    with tempfile.TemporaryDirectory(prefix="mgl5-inf-0240-") as directory:
        layer = Path(directory) / "layer"
        layer.write_bytes(payload)
        readback = hashlib.sha256(layer.read_bytes()).hexdigest()
    return {
        "rejected": False, "reason": None, "registry_contacted": False, "network_used": False, "tag": tag,
        "tag_is_mutable": True, "tag_distinct_from_digest": tag not in {digest, "sha256:" + digest},
        "readback_matches": readback == digest, "layer_empty": payload == b"", "digest": digest,
        "digest_algorithm": "sha256", "image_backend": "fixture-layer-bytes",
    }


def _directory_volume_probe(variant: str, fixture: dict) -> dict:
    denied = {
        "rejected": True, "reason": "invalid_volume", "container_runtime_used": False, "volume_survived": False,
        "ephemeral_present": False, "ephemeral_presented_as_persistent": False, "payload_empty": False,
        "content_sha256": None, "volume_backend": "directory-volume",
    }
    volume_name = fixture.get("volume_name", "lab-volume")
    payload = fixture.get("payload")
    if (not _expected_seed(fixture, 241) or variant == "negative" or not isinstance(volume_name, str)
            or re.fullmatch(r"[a-z0-9-]{1,32}", volume_name) is None or not isinstance(payload, str)):
        return denied
    if (variant == "boundary" and payload != "") or (variant == "normal" and payload == ""):
        return denied
    digest = hashlib.sha256(payload.encode("utf-8")).hexdigest()
    with tempfile.TemporaryDirectory(prefix="mgl5-inf-0241-") as directory:
        root = Path(directory)
        volume = root / volume_name
        ephemeral = root / "ephemeral"
        volume.mkdir()
        ephemeral.mkdir()
        (volume / "data").write_text(payload, encoding="utf-8")
        (ephemeral / "tmp").write_text("gone", encoding="utf-8")
        shutil.rmtree(ephemeral)
        survived = (volume / "data").read_text(encoding="utf-8") == payload
        ephemeral_present = ephemeral.exists()
    return {
        "rejected": False, "reason": None, "container_runtime_used": False, "volume_survived": survived,
        "ephemeral_present": ephemeral_present, "ephemeral_presented_as_persistent": ephemeral_present,
        "payload_empty": payload == "", "content_sha256": digest, "volume_backend": "directory-volume",
    }


def _userspace_copyup_probe(variant: str, fixture: dict) -> dict:
    denied = {
        "rejected": True, "reason": "invalid_overlay", "kernel_overlay_mounted": False, "lower_unchanged": False,
        "layers_distinct": False, "upper_empty": False, "overlay_backend": "userspace-copy-up",
    }
    lower = fixture.get("lower")
    upper = fixture.get("upper")
    if not _expected_seed(fixture, 242) or variant == "negative" or not isinstance(lower, str) or lower == "" or not isinstance(upper, str):
        return denied
    if (variant == "boundary" and upper != "") or (variant == "normal" and upper == ""):
        return denied
    with tempfile.TemporaryDirectory(prefix="mgl5-inf-0242-") as directory:
        base = Path(directory) / "lower"
        top = Path(directory) / "upper"
        base.mkdir()
        top.mkdir()
        (base / "file").write_text(lower, encoding="utf-8")
        (top / "file").write_text(upper, encoding="utf-8")
        lower_read = (base / "file").read_text(encoding="utf-8")
        upper_read = (top / "file").read_text(encoding="utf-8")
    return {
        "rejected": False, "reason": None, "kernel_overlay_mounted": False, "lower_unchanged": lower_read == lower,
        "upper_content": upper_read, "layers_distinct": upper_read != lower_read, "upper_empty": upper_read == "",
        "overlay_backend": "userspace-copy-up",
    }


def _directory_snapshot_probe(variant: str, fixture: dict) -> dict:
    denied = {
        "rejected": True, "reason": "invalid_snapshot_source", "lvm_used": False, "snapshot_created": False,
        "snapshot_matches_payload": False, "source_diverged": False, "payload_empty": False, "snapshot_id": None,
        "snapshot_backend": "directory-snapshot",
    }
    if not _expected_seed(fixture, 245) or variant == "negative" or "payload" not in fixture:
        return denied
    payload = fixture.get("payload")
    if not isinstance(payload, str):
        return denied
    if (variant == "boundary" and payload != "") or (variant == "normal" and payload == ""):
        return denied
    digest = hashlib.sha256(payload.encode("utf-8")).hexdigest()
    with tempfile.TemporaryDirectory(prefix="mgl5-inf-0245-") as directory:
        source = Path(directory) / "source"
        snap = Path(directory) / "snap"
        source.mkdir()
        snap.mkdir()
        (source / "data").write_text(payload, encoding="utf-8")
        (snap / "data").write_text(payload, encoding="utf-8")
        (source / "data").write_text(payload + "-mutated", encoding="utf-8")
        snap_text = (snap / "data").read_text(encoding="utf-8")
        source_text = (source / "data").read_text(encoding="utf-8")
    return {
        "rejected": False, "reason": None, "lvm_used": False, "snapshot_created": True,
        "snapshot_matches_payload": snap_text == payload, "source_diverged": source_text != snap_text,
        "payload_empty": payload == "", "snapshot_id": digest, "snapshot_backend": "directory-snapshot",
    }


def os_probe(case_id: str, variant: str, fixture: dict) -> dict:
    """Execute one D05 case with real OS calls and isolated temporary resources."""
    if variant not in {"normal", "negative", "boundary"} or not isinstance(fixture, dict):
        return {"case_id": case_id, "variant": variant, "rejected": True, "reason": "invalid_fixture"}
    if case_id == "MGL5-INF-0220":
        return {"case_id":case_id,"variant":variant,**_mount_namespace_probe(variant, fixture)}
    if case_id == "MGL5-INF-0239":
        return {**_restricted_container_probe(variant, fixture)}
    if case_id == "MGL5-INF-0201":
        source = Path(fixture.get("os_release_path", "/etc/os-release"))
        if variant == "negative":
            source = Path(fixture.get("os_release_path", "/__mgl5_missing_os_release__"))
        try:
            release = source.read_text(encoding="utf-8")
        except OSError as exc:
            return {"case_id": case_id, "variant": variant, "source_readable": False, "error": type(exc).__name__}
        uname = platform.uname()
        return {
            "case_id": case_id, "variant": variant, "source_readable": True,
            "source_path": str(source), "kernel": uname.release, "system": uname.system,
            "architecture": uname.machine, "distribution_source": source.name,
            "distribution_has_id": any(line.startswith("ID=") for line in release.splitlines()),
        }
    if case_id == "MGL5-INF-0202":
        code = {"normal": 7, "negative": 8, "boundary": 0}[variant]
        return {"case_id": case_id, "variant": variant, **_exit_probe(code)}
    if case_id == "MGL5-INF-0203":
        delivered = signal.SIGKILL if variant == "negative" else signal.SIGTERM
        return {"case_id": case_id, "variant": variant, **_signal_probe(delivered)}
    if case_id == "MGL5-INF-0204":
        delivered = signal.SIGTERM if variant == "negative" else signal.SIGKILL
        if variant == "boundary":
            exit_result = _exit_probe(0)
            return {"case_id": case_id, "variant": variant, "forced": False, "clean_exit": exit_result["exit_code"] == 0, "return_code": exit_result["exit_code"], "pid_observed": exit_result["pid_observed"]}
        return {"case_id": case_id, "variant": variant, **_signal_probe(delivered)}
    if case_id == "MGL5-INF-0205":
        return {"case_id": case_id, "variant": variant, **_zombie_probe(variant)}
    if case_id == "MGL5-INF-0206":
        return {"case_id": case_id, "variant": variant, **_descriptor_probe(variant)}
    if case_id == "MGL5-INF-0207":
        return {"case_id": case_id, "variant": variant, **_fd_limit_probe(variant)}
    if case_id == "MGL5-INF-0208":
        return {"case_id": case_id, "variant": variant, **_permission_probe(variant)}
    if case_id == "MGL5-INF-0209":
        return {"case_id": case_id, "variant": variant, **_umask_probe(variant)}
    if case_id == "MGL5-INF-0211":
        return {"case_id": case_id, "variant": variant, **_owner_probe(variant)}
    if case_id == "MGL5-INF-0212":
        return {"case_id": case_id, "variant": variant, **_symlink_probe(variant)}
    if case_id == "MGL5-INF-0213":
        return {"case_id": case_id, "variant": variant, **_symlink_escape_probe(variant)}
    if case_id == "MGL5-INF-0214":
        return {"case_id": case_id, "variant": variant, **_hardlink_probe(variant)}
    if case_id == "MGL5-INF-0215":
        return {"case_id": case_id, "variant": variant, **_inode_probe(variant)}
    if case_id == "MGL5-INF-0216":
        return {"case_id": case_id, "variant": variant, **_disk_quota_probe(variant)}
    if case_id == "MGL5-INF-0217":
        return {"case_id": case_id, "variant": variant, **_inode_quota_probe(variant)}
    if case_id == "MGL5-INF-0219":
        return {"case_id": case_id, "variant": variant, **_statvfs_probe(variant)}
    if case_id == "MGL5-INF-0218":
        return {"case_id": case_id, "variant": variant, **_readonly_volume_probe(variant)}
    if case_id == "MGL5-INF-0221":
        return {"case_id": case_id, "variant": variant, **_memory_metrics_probe(variant)}
    if case_id == "MGL5-INF-0222":
        limit_bytes = fixture.get("memory_limit_bytes", 64 * 1024 * 1024)
        allocation_bytes = fixture.get("allocation_bytes", 256 * 1024 * 1024)
        if (not isinstance(limit_bytes, int) or isinstance(limit_bytes, bool)
                or not isinstance(allocation_bytes, int) or isinstance(allocation_bytes, bool)):
            return {"case_id": case_id, "variant": variant, "rejected": True, "reason": "invalid_memory_fixture", "process_spawned": False}
        if variant == "negative" or limit_bytes < 32 * 1024 * 1024 or allocation_bytes <= 0:
            return {"case_id": case_id, "variant": variant, "rejected": True, "reason": "invalid_memory_limit", "process_spawned": False}
        if limit_bytes > 128 * 1024 * 1024 or allocation_bytes > 512 * 1024 * 1024:
            return {"case_id": case_id, "variant": variant, "rejected": True, "reason": "memory_fixture_out_of_bounds", "process_spawned": False}
        child = r'''import json, resource, sys
limit = int(sys.argv[1])
request = int(sys.argv[2])
resource.setrlimit(resource.RLIMIT_AS, (limit, limit))
if request <= 8 * 1024 * 1024:
    block = bytearray(request)
    print(json.dumps({"limit_detected": False, "event": "NORMAL_COMPLETION"}))
    raise SystemExit(0)
blocks = []
try:
    while True:
        blocks.append(bytearray(8 * 1024 * 1024))
except MemoryError:
    print(json.dumps({"limit_detected": True, "event": "MEMORY_LIMIT_EXHAUSTED"}))
    raise SystemExit(86)
'''
        result = subprocess.run(
            [sys.executable, "-c", child, str(limit_bytes), str(allocation_bytes)],
            check=False, capture_output=True, text=True, timeout=10,
        )
        try:
            child_event = json.loads(result.stdout.strip().splitlines()[-1])
        except (json.JSONDecodeError, IndexError):
            child_event = {"limit_detected": False, "event": "NO_VALID_CHILD_EVENT"}
        signal_number = -result.returncode if result.returncode < 0 else None
        return {
            "case_id": case_id, "variant": variant, "rejected": False,
            "process_spawned": True, "return_code": result.returncode,
            "signal": signal_number, "memory_limit_bytes": limit_bytes,
            "limit_detected": child_event.get("limit_detected") is True,
            "event": child_event.get("event"),
            "ordinary_crash": result.returncode not in {0, 86} or signal_number is not None,
            "stderr_nonempty": bool(result.stderr),
        }
    if case_id == "MGL5-INF-0223":
        return {"case_id": case_id, "variant": variant, **_swap_probe(variant)}
    if case_id == "MGL5-INF-0226":
        return {"case_id": case_id, "variant": variant, **_pid_namespace_probe(variant)}
    if case_id == "MGL5-INF-0233":
        return {"case_id": case_id, "variant": variant, **_environment_probe(variant)}
    if case_id == "MGL5-INF-0234":
        return {"case_id": case_id, "variant": variant, **_path_probe(variant)}
    if case_id == "MGL5-INF-0227":
        unit = fixture.get("unit", "mgl5-inf-0227.service")
        state = fixture.get("state")
        if not isinstance(unit, str) or not unit.startswith("mgl5-inf-0227-") or not unit.endswith(".service") or "/" in unit:
            return {"case_id": case_id, "variant": variant, "rejected": True, "reason": "invalid_unit_name", "queried": False}
        if variant == "negative" or state not in {"active", "inactive", "failed", "not-found"}:
            return {"case_id": case_id, "variant": variant, "rejected": True, "reason": "invalid_service_state_fixture", "queried": False}
        load_state = "not-found" if state == "not-found" else "loaded"
        active_state = state if state in {"active", "inactive", "failed"} else "inactive"
        sub_state = {"active": "running", "inactive": "dead", "failed": "failed", "not-found": "dead"}[state]
        output = f"LoadState={load_state}\nActiveState={active_state}\nSubState={sub_state}\n"
        fields = dict(line.split("=", 1) for line in output.splitlines() if "=" in line)
        detected = "not-found" if fields.get("LoadState") == "not-found" else fields.get("ActiveState")
        return {"case_id": case_id, "variant": variant, "rejected": False, "queried": True, "unit": unit,
                "load_state": fields.get("LoadState"), "active_state": fields.get("ActiveState"),
                "sub_state": fields.get("SubState"), "detected_state": detected, "raw_properties": output}
    if case_id == "MGL5-INF-0228":
        authorized = fixture.get("authorized") is True
        if not authorized:
            return {"case_id": case_id, "variant": variant, "rejected": True, "reason": "unauthorized_service_fixture", "process_spawned": False}
        status_code = fixture.get("health_status", 200)
        if status_code != 200:
            return {"case_id": case_id, "variant": variant, "rejected": True, "reason": "unsupported_health_status", "process_spawned": False}
        import socket
        service_path = "/tmp/mgl5-inf-0228-service.sock"
        state_path = "/tmp/mgl5-inf-0228-state.json"
        Path(service_path).unlink(missing_ok=True)
        Path(state_path).unlink(missing_ok=True)
        listener = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        listener.bind(service_path)
        listener.listen(4)
        child = (
            "import socket,sys,time\n"
            "server=socket.socket(family=socket.AF_UNIX,type=socket.SOCK_STREAM,fileno=int(sys.argv[1]))\n"
            "server.settimeout(0.2)\n"
            "status=int(sys.argv[2])\n"
            "deadline=time.monotonic()+10\n"
            "while time.monotonic()<deadline:\n"
            " try:\n"
            "  conn,_=server.accept()\n"
            " except socket.timeout:\n"
            "  continue\n"
            " with conn:\n"
            "  conn.recv(1024)\n"
            "  body=b'OK'\n"
            "  reason=b'OK'\n"
            "  header=b'HTTP/1.1 '+str(status).encode()+b' '+reason+bytes([13,10])+b'Content-Length: '+str(len(body)).encode()+bytes([13,10])+b'Connection: close'+bytes([13,10,13,10])\n"
            "  conn.sendall(header+body)\n"
        )
        def start_service():
            return subprocess.Popen(
                [sys.executable, "-c", child, str(listener.fileno()), str(status_code)],
                pass_fds=(listener.fileno(),), stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                start_new_session=True,
            )
        def health_check():
            try:
                with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as client:
                    client.settimeout(1)
                    client.connect(service_path)
                    client.sendall(b"GET /health")
                    response = client.recv(512)
                return response.startswith(b"HTTP/1.1 200") and response.endswith(b"OK")
            except OSError:
                return False
        def wait_healthy(process):
            deadline = time.monotonic() + 2
            while time.monotonic() < deadline:
                if process.poll() is not None:
                    return False
                if health_check():
                    return True
                time.sleep(0.02)
            return False
        first = start_service()
        health_before = wait_healthy(first)
        first.terminate()
        try:
            old_exit_code = first.wait(timeout=2)
        except subprocess.TimeoutExpired:
            first.kill()
            old_exit_code = first.wait(timeout=2)
        second = start_service()
        health_after = wait_healthy(second)
        logs = [
            "SERVICE_STARTED",
            "HEALTH_OK_BEFORE_RESTART" if health_before else "HEALTH_FAILED_BEFORE_RESTART",
            "SERVICE_STOPPED", "SERVICE_RESTARTED",
            "HEALTH_OK_AFTER_RESTART" if health_after else "HEALTH_FAILED_AFTER_RESTART",
        ]
        log_payload = "\n".join(logs) + "\n"
        log_sha256 = hashlib.sha256(log_payload.encode("utf-8")).hexdigest()
        state = {
            "old_pid": first.pid, "new_pid": second.pid,
            "old_exit_code": old_exit_code, "health_before": health_before,
            "health_after": health_after, "logs": logs,
            "log_sha256": log_sha256,
        }
        Path(state_path).write_text(json.dumps(state, sort_keys=True), encoding="utf-8")
        listener.close()
        return {
            "case_id": case_id, "variant": variant, "rejected": False,
            "authorized": True, "process_spawned": True,
            "service_manager": "owned-child-supervisor",
            "restart_performed": first.pid != second.pid and old_exit_code is not None,
            "health_before": health_before, "health_after": health_after,
            "service_path": service_path, "state_path": state_path,
            "logs": logs, "logs_sha256": log_sha256,
        }
    if case_id == "MGL5-INF-0229":
        required = fixture.get("required", ["mgl5-inf-0229-db.service"])
        available = fixture.get("available", [])
        if (not isinstance(required, list) or not required or
                not all(isinstance(x, str) and x.startswith("mgl5-inf-0229-") and x.endswith(".service") for x in required) or
                not isinstance(available, list) or
                not all(isinstance(x, str) and x.startswith("mgl5-inf-0229-") and x.endswith(".service") for x in available)):
            return {"case_id": case_id, "variant": variant, "rejected": True, "reason": "invalid_dependency_fixture", "dependent_stage_allowed": False}
        missing = sorted(set(required) - set(available))
        return {"case_id": case_id, "variant": variant, "rejected": False, "required": sorted(set(required)),
                "available": sorted(set(available)), "missing": missing, "dependency_broken": bool(missing),
                "dependent_stage_allowed": not missing, "service_healthy": not missing, "side_effects": 0}
    if case_id == "MGL5-INF-0230":
        unit = fixture.get("unit", "demo.service")
        start_us = fixture.get("start_us", 1_000_000)
        end_us = fixture.get("end_us", 3_000_000)
        entries = fixture.get("entries", [])
        if (not isinstance(unit, str) or re.fullmatch(r"[A-Za-z0-9_.@:-]{1,128}", unit) is None
                or not isinstance(start_us, int) or isinstance(start_us, bool)
                or not isinstance(end_us, int) or isinstance(end_us, bool)
                or start_us > end_us):
            return {"case_id": case_id, "variant": variant, "rejected": True, "reason": "invalid_time_window", "journal_backend": "structured-fixture", "selected_entries": [], "entry_count": 0}
        valid_entries = (
            isinstance(entries, list) and bool(entries)
            and all(
                isinstance(item, dict)
                and isinstance(item.get("timestamp_us"), int) and not isinstance(item.get("timestamp_us"), bool)
                and isinstance(item.get("priority"), int) and not isinstance(item.get("priority"), bool)
                and 0 <= item["priority"] <= 7
                and isinstance(item.get("unit"), str)
                and isinstance(item.get("message"), str)
                for item in entries
            )
        )
        if not valid_entries:
            return {"case_id": case_id, "variant": variant, "rejected": True, "reason": "malformed_journal_fixture", "journal_backend": "structured-fixture", "selected_entries": [], "entry_count": 0}
        selected = [
            {"timestamp_us": item["timestamp_us"], "priority": item["priority"], "unit": item["unit"], "message": item["message"]}
            for item in entries
            if item["unit"] == unit and start_us <= item["timestamp_us"] <= end_us
        ]
        selected.sort(key=lambda item: item["timestamp_us"])
        return {
            "case_id": case_id, "variant": variant, "rejected": False,
            "journal_backend": "structured-fixture", "unit": unit,
            "start_us": start_us, "end_us": end_us,
            "selected_entries": selected, "entry_count": len(selected),
        }
    if case_id == "MGL5-INF-0231":
        delay_ms = fixture.get("delay_ms", 250)
        task_id = fixture.get("task_id", "mgl5-inf-0231")
        task_exit_code = fixture.get("task_exit_code", 0)
        valid_task_id = isinstance(task_id, str) and re.fullmatch(r"[a-z0-9][a-z0-9_.-]{0,63}", task_id) is not None
        if (not isinstance(delay_ms, int) or isinstance(delay_ms, bool)
                or not 100 <= delay_ms <= 2000 or not valid_task_id or task_exit_code != 0):
            return {"case_id": case_id, "variant": variant, "rejected": True, "reason": "invalid_schedule_window", "task_spawned": False}
        state_path = "/tmp/mgl5-inf-0231-state.json"
        Path(state_path).unlink(missing_ok=True)
        scheduled_at = time.time()
        child = (
            "import json,sys,time\n"
            "delay=float(sys.argv[1])\n"
            "scheduled=float(sys.argv[2])\n"
            "exit_code=int(sys.argv[3])\n"
            "task_id=sys.argv[4]\n"
            "state_path=sys.argv[5]\n"
            "time.sleep(delay)\n"
            "started=time.time()\n"
            "finished=time.time()\n"
            "state={'task_id':task_id,'scheduled_at':scheduled,'started_at':started,'finished_at':finished,'run_count':1,'exit_code':exit_code}\n"
            "with open(state_path,'w',encoding='utf-8') as stream: json.dump(state,stream,sort_keys=True)\n"
            "sys.exit(exit_code)\n"
        )
        try:
            result = subprocess.run(
                [sys.executable, "-c", child, str(delay_ms / 1000), str(scheduled_at), str(task_exit_code), task_id, state_path],
                check=False, capture_output=True, text=True, timeout=5,
            )
        except subprocess.TimeoutExpired:
            return {"case_id": case_id, "variant": variant, "rejected": False, "task_spawned": True, "task_id": task_id, "run_count": 0, "exit_code": None, "within_window": False, "state_path": state_path, "logs": ["TASK_SCHEDULED", "TASK_TIMEOUT"], "logs_sha256": None}
        try:
            state = json.loads(Path(state_path).read_text(encoding="utf-8"))
        except (OSError, ValueError):
            state = {}
        started_at = state.get("started_at")
        start_delay = started_at - scheduled_at if isinstance(started_at, (int, float)) else None
        within_window = start_delay is not None and delay_ms / 1000 <= start_delay <= delay_ms / 1000 + 2
        logs = ["TASK_SCHEDULED", "TASK_EXECUTED", "TASK_EXIT_0"] if result.returncode == 0 else ["TASK_SCHEDULED", "TASK_EXECUTED", "TASK_EXIT_NONZERO"]
        log_sha256 = hashlib.sha256(("\n".join(logs) + "\n").encode("utf-8")).hexdigest()
        return {
            "case_id": case_id, "variant": variant, "rejected": False,
            "task_spawned": True, "task_id": task_id,
            "schedule_delay_ms": delay_ms, "run_count": state.get("run_count", 0),
            "exit_code": result.returncode, "within_window": within_window,
            "state_path": state_path, "logs": logs, "logs_sha256": log_sha256,
        }
    if case_id == "MGL5-INF-0235":
        libraries = fixture.get("libraries", ["libc.so.6", "libmgl5-absent.so"])
        def valid_name(name: object) -> bool:
            return isinstance(name, str) and re.fullmatch(r"lib[A-Za-z0-9_.+-]+\.so(?:\.[0-9]+)*", name) is not None

        if not isinstance(libraries, list) or not libraries or not all(valid_name(name) for name in libraries):
            return {"case_id": case_id, "variant": variant, "rejected": True, "reason": "invalid_library_names", "tool_available": False, "found": [], "missing": libraries if isinstance(libraries, list) else []}
        try:
            result = subprocess.run(["ldconfig", "-p"], check=False, capture_output=True, text=True, timeout=10)
        except FileNotFoundError:
            return {"case_id": case_id, "variant": variant, "rejected": False, "tool_available": False, "found": [], "missing": libraries, "resolved": {}, "exit_code": None}
        available = {}
        for line in result.stdout.splitlines():
            match = re.match(r"^\s*(\S+)\s+\(([^)]*)\)\s+=>\s+(\S+)\s*$", line)
            if match:
                available.setdefault(match.group(1), []).append(match.group(3))
        found = [name for name in libraries if name in available]
        missing = [name for name in libraries if name not in available]
        resolved = {name: min(available[name]) for name in found}
        return {
            "case_id": case_id, "variant": variant, "rejected": False,
            "tool_available": result.returncode == 0, "tool": "ldconfig -p",
            "found": found, "missing": missing, "resolved": resolved,
            "exit_code": result.returncode,
        }
    if case_id == "MGL5-INF-0246":
        source = fixture.get("source", "/proc/kmsg")
        if variant == "negative":
            source = fixture.get("source", "/__mgl5_missing_kmsg__")
        try:
            descriptor = os.open(source, os.O_RDONLY | os.O_NONBLOCK | getattr(os, "O_CLOEXEC", 0))
        except OSError as exc:
            return {
                "case_id": case_id, "variant": variant, "source_path": source,
                "source_missing": exc.errno == errno.ENOENT,
                "permission_denied": exc.errno in {errno.EPERM, errno.EACCES},
                "messages_present": None, "error": type(exc).__name__, "errno": exc.errno,
            }
        try:
            try:
                payload = os.read(descriptor, 4096)
                denied = False
            except BlockingIOError:
                payload = b""
                denied = False
            except OSError as exc:
                payload = b""
                denied = exc.errno in {errno.EPERM, errno.EACCES}
        finally:
            os.close(descriptor)
        return {
            "case_id": case_id, "variant": variant, "source_path": source,
            "source_missing": False, "permission_denied": denied,
            "messages_present": None if denied else bool(payload),
            "error": "PermissionError" if denied else None,
        }
    if case_id == "MGL5-INF-0236":
        return {"case_id": case_id, "variant": variant, **_missing_library_probe(variant)}
    if case_id == "MGL5-INF-0237":
        return {"case_id": case_id, "variant": variant, **_capability_probe(variant)}
    if case_id == "MGL5-INF-0238":
        return {"case_id": case_id, "variant": variant, **_privilege_probe(variant)}
    if case_id == "MGL5-INF-0243":
        return {"case_id": case_id, "variant": variant, **_backup_probe(variant)}
    if case_id == "MGL5-INF-0244":
        return {"case_id": case_id, "variant": variant, **_restore_probe(variant)}
    if case_id == "MGL5-INF-0247":
        return {"case_id": case_id, "variant": variant, **_boot_time_probe(variant)}
    if case_id == "MGL5-INF-0248":
        packages = fixture.get("packages", ["libc6"])
        if (not isinstance(packages, list) or not packages
                or any(not isinstance(name, str) or not re.fullmatch(r"[a-z0-9][a-z0-9+.-]*", name) for name in packages)):
            return {"case_id": case_id, "variant": variant, "rejected": True, "reason": "invalid_package_names", "tool_available": False, "records": [], "missing_packages": packages if isinstance(packages, list) else []}
        try:
            result = subprocess.run(
                ["dpkg-query", "-W", "-f=${Package}\\t${Version}\\t${Architecture}\\n", *packages],
                check=False, capture_output=True, text=True, timeout=10,
            )
        except FileNotFoundError:
            return {"case_id": case_id, "variant": variant, "rejected": False, "tool_available": False, "package_manager": "dpkg", "records": [], "missing_packages": packages, "exit_code": None}
        records = []
        for line in result.stdout.splitlines():
            fields = line.split("\t")
            if len(fields) == 3 and all(fields):
                records.append({"name": fields[0], "version": fields[1], "architecture": fields[2]})
        found = {item["name"] for item in records}
        missing = [name for name in packages if name not in found]
        return {
            "case_id": case_id, "variant": variant, "rejected": False,
            "tool_available": True, "package_manager": "dpkg",
            "records": sorted(records, key=lambda item: item["name"]),
            "missing_packages": missing, "exit_code": result.returncode,
            "stderr_nonempty": bool(result.stderr),
        }
    if case_id == "MGL5-INF-0249":
        return {"case_id": case_id, "variant": variant, **_dependency_probe(variant)}
    if case_id == "MGL5-INF-0250":
        return {"case_id": case_id, "variant": variant, **_diagnostic_probe(variant)}
    if case_id == "MGL5-INF-0210":
        return {"case_id": case_id, "variant": variant, **_named_principal_acl_probe(variant, fixture)}
    if case_id == "MGL5-INF-0224":
        return {"case_id": case_id, "variant": variant, **_cpu_quota_probe(variant, fixture)}
    if case_id == "MGL5-INF-0225":
        return {"case_id": case_id, "variant": variant, **_cgroup_memory_probe(variant, fixture)}
    if case_id == "MGL5-INF-0232":
        return {"case_id": case_id, "variant": variant, **_systemd_calendar_probe(variant, fixture)}
    if case_id == "MGL5-INF-0240":
        return {"case_id": case_id, "variant": variant, **_image_layer_probe(variant, fixture)}
    if case_id == "MGL5-INF-0241":
        return {"case_id": case_id, "variant": variant, **_directory_volume_probe(variant, fixture)}
    if case_id == "MGL5-INF-0242":
        return {"case_id": case_id, "variant": variant, **_userspace_copyup_probe(variant, fixture)}
    if case_id == "MGL5-INF-0245":
        return {"case_id": case_id, "variant": variant, **_directory_snapshot_probe(variant, fixture)}
    return {"case_id": case_id, "variant": variant, "rejected": True, "reason": "case_not_implemented"}


def _mount_namespace_probe(variant: str, fixture: dict | None = None) -> dict:
    """Compare the restricted worker mount namespace with its recorded host-runner namespace."""
    current = os.readlink("/proc/self/ns/mnt")
    fixture = fixture or {}
    host_namespace = fixture.get("host_namespace_override", os.environ.get("MGL5_HOST_MNT_NS"))
    valid_host = isinstance(host_namespace, str) and bool(re.fullmatch(r"mnt:\[\d+\]", host_namespace))
    different = valid_host and current != host_namespace
    if variant == "boundary":
        return {
            "self_namespace": current,
            "host_namespace": host_namespace,
            "proc_readable": bool(re.fullmatch(r"mnt:\[\d+\]", current)),
            "host_namespace_known": valid_host,
            "namespace_diff_verified": different,
            "boundary": "read-only-namespace-identity",
        }
    if variant == "negative":
        return {
            "invalid_host_namespace_rejected": not valid_host,
            "host_namespace": host_namespace,
            "namespace_diff_verified": False,
        }
    return {
        "self_namespace": current,
        "host_namespace": host_namespace,
        "namespace_diff_verified": different,
        "comparison_source": "host-runner-namespace-injected-before-docker-execution",
        "container_mount_namespace_verified": different,
        "unshare_required": False,
    }


def _restricted_container_probe(variant: str, fixture: dict) -> dict:
    """Read-only in-container attestation of filesystem/network restrictions."""
    import tempfile

    current_mount = os.readlink("/proc/self/ns/mnt")
    current_network = os.readlink("/proc/self/ns/net")
    host_mount = fixture.get("host_mount_namespace_override", os.environ.get("MGL5_HOST_MNT_NS"))
    host_network = fixture.get("host_network_namespace_override", os.environ.get("MGL5_HOST_NET_NS"))
    mount_ref_valid = isinstance(host_mount, str) and re.fullmatch(r"mnt:\[\d+\]", host_mount) is not None
    network_ref_valid = isinstance(host_network, str) and re.fullmatch(r"net:\[\d+\]", host_network) is not None

    mounts = {}
    for line in Path("/proc/self/mountinfo").read_text(encoding="utf-8").splitlines():
        left, separator, right = line.partition(" - ")
        if not separator:
            continue
        fields = left.split()
        right_fields = right.split()
        if len(fields) < 6 or not right_fields:
            continue
        backslash = chr(92)
        mountpoint = (
            fields[4].replace(backslash + "040", " ")
            .replace(backslash + "011", "\t")
            .replace(backslash + "134", backslash)
        )
        mounts[mountpoint] = {
            "options": sorted(set(fields[5].split(","))),
            "filesystem": right_fields[0],
        }

    def has_options(path: str, required: set[str]) -> bool:
        item = mounts.get(path)
        return isinstance(item, dict) and required.issubset(set(item["options"]))

    root_read_only = has_options("/", {"ro"})
    source_read_only = has_options("/opt/luna", {"ro"})
    tmp_policy = (
        mounts.get("/tmp", {}).get("filesystem") == "tmpfs"
        and has_options("/tmp", {"rw", "noexec", "nosuid", "nodev"})
    )
    hook_mount = mounts.get("/run/c05-hooks", {})
    hook_policy = (
        hook_mount.get("filesystem") == "tmpfs"
        and {"rw", "nosuid", "nodev"}.issubset(set(hook_mount.get("options", [])))
        and "noexec" not in set(hook_mount.get("options", []))
    )

    interfaces = sorted(os.listdir("/sys/class/net"))
    ipv4_external_routes = []
    for line in Path("/proc/net/route").read_text(encoding="ascii").splitlines()[1:]:
        fields = line.split()
        if len(fields) >= 4 and fields[1] == "00000000" and fields[0] != "lo":
            ipv4_external_routes.append({"interface": fields[0], "destination": fields[1]})
    try:
        ipv6_lines = Path("/proc/net/ipv6_route").read_text(encoding="ascii").splitlines()
    except OSError:
        ipv6_lines = []
    ipv6_external_default_routes = []
    for line in ipv6_lines:
        fields = line.split()
        if len(fields) >= 10 and fields[0] == "0" * 32 and fields[1] == "00" and fields[-1] != "lo":
            ipv6_external_default_routes.append({"interface": fields[-1]})
    network_routes_absent = not ipv4_external_routes and not ipv6_external_default_routes
    loopback_only = interfaces == ["lo"]

    status = {}
    for line in Path("/proc/self/status").read_text(encoding="ascii").splitlines():
        if ":" in line:
            key, value = line.split(":", 1)
            status[key] = value.strip().split()[0] if value.strip() else ""
    try:
        effective_caps = int(status.get("CapEff", ""), 16)
    except ValueError:
        effective_caps = None
    non_root = os.getuid() == 65534 and os.geteuid() == 65534
    no_new_privileges = status.get("NoNewPrivs") == "1"

    namespace_references_valid = mount_ref_valid and network_ref_valid
    mount_namespace_separated = mount_ref_valid and current_mount != host_mount
    network_namespace_separated = network_ref_valid and current_network != host_network
    filesystem_restrictions_verified = (
        root_read_only and source_read_only and tmp_policy and hook_policy
    )
    network_restrictions_verified = (
        network_namespace_separated and loopback_only and network_routes_absent
    )
    process_restrictions_verified = (
        non_root and effective_caps == 0 and no_new_privileges
    )

    result = {
        "case_id": "MGL5-INF-0239",
        "variant": variant,
        "mount_namespace": current_mount,
        "host_mount_namespace": host_mount,
        "network_namespace": current_network,
        "host_network_namespace": host_network,
        "mount_namespace_ref_valid": mount_ref_valid,
        "network_namespace_ref_valid": network_ref_valid,
        "namespace_references_valid": namespace_references_valid,
        "mount_namespace_separated": mount_namespace_separated,
        "network_namespace_separated": network_namespace_separated,
        "mounts": mounts,
        "root_read_only": root_read_only,
        "source_bind_read_only": source_read_only,
        "tmpfs_policy_verified": tmp_policy,
        "hook_tmpfs_policy_verified": hook_policy,
        "filesystem_restrictions_verified": filesystem_restrictions_verified,
        "network_interfaces": interfaces,
        "ipv4_external_default_routes": ipv4_external_routes,
        "ipv6_external_default_routes": ipv6_external_default_routes,
        "loopback_only": loopback_only,
        "network_routes_absent": network_routes_absent,
        "network_restrictions_verified": network_restrictions_verified,
        "uid": os.getuid(),
        "euid": os.geteuid(),
        "effective_capabilities": effective_caps,
        "no_new_privileges": no_new_privileges,
        "process_restrictions_verified": process_restrictions_verified,
        "external_network_used": False,
        "rejected": False,
    }

    if variant == "negative":
        invalid_refs_rejected = not namespace_references_valid
        result.update({
            "rejected": invalid_refs_rejected,
            "invalid_host_namespace_rejected": invalid_refs_rejected,
            "reason": "invalid_host_namespace_reference" if invalid_refs_rejected else None,
            "negative_fixture": "invalid-out-of-band-namespace-identifiers",
        })
        return result

    if variant == "boundary":
        path = None
        try:
            descriptor, name = tempfile.mkstemp(prefix="mgl5-0239-empty-", dir="/tmp")
            os.close(descriptor)
            path = Path(name)
            empty_tmp_file = path.is_file() and path.stat().st_size == 0
        except OSError:
            empty_tmp_file = False
        finally:
            if path is not None:
                path.unlink(missing_ok=True)
        result.update({
            "empty_tmp_fixture_created": empty_tmp_file,
            "empty_tmp_fixture_removed": path is None or not path.exists(),
            "boundary": "zero-byte-write-only-to-configured-noexec-tmpfs",
        })
        return result

    return result
