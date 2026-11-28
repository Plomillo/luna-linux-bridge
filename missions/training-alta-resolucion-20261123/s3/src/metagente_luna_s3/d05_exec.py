"""D05 operating-system probes using owned child processes and temporary fixtures."""
from __future__ import annotations

import errno
import json
import os
import platform
import resource
import signal
import stat
import subprocess
import sys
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
    result = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, timeout=5)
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


def os_probe(case_id: str, variant: str, fixture: dict) -> dict:
    """Execute one D05 case with real OS calls and isolated temporary resources."""
    if variant not in {"normal", "negative", "boundary"} or not isinstance(fixture, dict):
        return {"case_id": case_id, "variant": variant, "rejected": True, "reason": "invalid_fixture"}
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
    return {"case_id": case_id, "variant": variant, "rejected": True, "reason": "case_not_implemented"}
