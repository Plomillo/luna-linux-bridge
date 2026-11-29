"""Run UF acceptance tests in a digest-pinned, default-deny Docker container.

This is a constrained execution boundary, not a proof against container-runtime
or host-kernel escapes. Use rootless Docker or a disposable dedicated VM.
"""
from __future__ import annotations

import hashlib
import os
import re
import selectors
import shutil
import subprocess
import time
from pathlib import Path
from typing import Any


class IsolationError(ValueError):
    """Raised when isolated acceptance execution cannot be safely established."""


_IMAGE_PATTERN = re.compile(r"^[A-Za-z0-9][A-Za-z0-9./:_-]*@sha256:[0-9a-f]{64}$")
_MAX_TIMEOUT_SECONDS = 900
_MAX_OUTPUT_BYTES = 2_000_000
_RUNNER_SCRIPT = (
    "import sys,unittest; "
    "sys.path.insert(0,'/workspace/src'); "
    "suite=unittest.defaultTestLoader.discover('/workspace/tests',pattern='test*.py'); "
    "result=unittest.TextTestRunner(verbosity=2).run(suite); "
    "print('UF_TESTS_RUN='+str(result.testsRun)); "
    "sys.exit(0 if result.wasSuccessful() and result.testsRun>0 else 1)"
)


def _resolve_image() -> str:
    image = os.environ.get("UF_ACCEPTANCE_SANDBOX_IMAGE", "")
    if not _IMAGE_PATTERN.fullmatch(image):
        raise IsolationError("UF_ACCEPTANCE_SANDBOX_IMAGE must be a digest-pinned image reference")
    return image


def _build_command(docker: str, workspace: Path, image: str) -> list[str]:
    return [
        docker, "run", "--rm", "--pull=never",
        "--network=none",
        "--read-only",
        "--cap-drop=ALL",
        "--security-opt=no-new-privileges:true",
        "--pids-limit=64",
        "--memory=512m",
        "--memory-swap=512m",
        "--cpus=1",
        "--user=65534:65534",
        "--ulimit=nofile=256:256",
        "--ulimit=fsize=104857600:104857600",
        "--tmpfs=/tmp:rw,noexec,nosuid,nodev,size=64m",
        "--mount", f"type=bind,src={workspace},dst=/workspace,readonly",
        "--workdir=/workspace",
        "--entrypoint=python",
        image,
        "-I", "-B", "-c", _RUNNER_SCRIPT,
    ]


def _terminate(process: subprocess.Popen[bytes]) -> None:
    if process.poll() is not None:
        return
    process.terminate()
    try:
        process.wait(timeout=1)
    except subprocess.TimeoutExpired:
        process.kill()
        process.wait(timeout=1)


def run_acceptance_suite(
    workspace: Path,
    timeout_seconds: int = 300,
    output_limit_bytes: int = 1_000_000,
) -> dict[str, Any]:
    """Run the workspace's Python unittest suite with network, writes and privileges denied."""
    if isinstance(timeout_seconds, bool) or not isinstance(timeout_seconds, int) or not 1 <= timeout_seconds <= _MAX_TIMEOUT_SECONDS:
        raise IsolationError(f"timeout_seconds must be an integer in 1..{_MAX_TIMEOUT_SECONDS}")
    if isinstance(output_limit_bytes, bool) or not isinstance(output_limit_bytes, int) or not 1024 <= output_limit_bytes <= _MAX_OUTPUT_BYTES:
        raise IsolationError(f"output_limit_bytes must be an integer in 1024..{_MAX_OUTPUT_BYTES}")
    root_input = workspace.expanduser().absolute()
    if root_input.is_symlink():
        raise IsolationError("workspace root must not be a symbolic link")
    try:
        root = root_input.resolve(strict=True)
    except OSError as exc:
        raise IsolationError("workspace root is missing or unreadable") from exc
    if "," in str(root) or "\n" in str(root) or "\r" in str(root):
        raise IsolationError("workspace path contains characters unsafe for Docker mount syntax")
    tests_dir = root / "tests"
    src_dir = root / "src"
    if (not root.is_dir() or tests_dir.is_symlink() or not tests_dir.is_dir()
            or (src_dir.exists() and (src_dir.is_symlink() or not src_dir.is_dir()))):
        raise IsolationError("workspace must contain a regular tests directory and, when present, a regular src directory")
    scanned_roots = [tests_dir] + ([src_dir] if src_dir.is_dir() else [])
    entries = [entry for scanned in scanned_roots for entry in scanned.rglob("*")]
    if len(entries) > 4096:
        raise IsolationError("acceptance source/test trees exceed 4096 filesystem entries")
    if any(entry.is_symlink() for entry in entries):
        raise IsolationError("symbolic links are prohibited in acceptance source/test trees")
    total_bytes = sum(entry.stat().st_size for entry in entries if entry.is_file())
    if total_bytes > 50_000_000:
        raise IsolationError("acceptance source/test trees exceed 50 MB")
    docker = shutil.which("docker")
    if not docker:
        raise IsolationError("Docker CLI is unavailable; refusing non-isolated test execution")
    image = _resolve_image()
    command = _build_command(docker, root, image)
    try:
        process = subprocess.Popen(
            command,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            close_fds=True,
        )
    except OSError as exc:
        raise IsolationError("could not start the isolated Docker acceptance runner") from exc

    stdout = bytearray()
    stderr = bytearray()
    selector = selectors.DefaultSelector()
    assert process.stdout is not None and process.stderr is not None
    for stream, target in ((process.stdout, stdout), (process.stderr, stderr)):
        os.set_blocking(stream.fileno(), False)
        selector.register(stream, selectors.EVENT_READ, target)
    deadline = time.monotonic() + timeout_seconds
    timed_out = False
    output_limited = False
    total_output = 0
    while selector.get_map():
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            timed_out = True
            _terminate(process)
            break
        events = selector.select(min(0.2, remaining))
        for key, _ in events:
            try:
                chunk = os.read(key.fileobj.fileno(), 65536)
            except OSError:
                chunk = b""
            if not chunk:
                selector.unregister(key.fileobj)
                key.fileobj.close()
                continue
            available = output_limit_bytes - total_output
            if len(chunk) > available:
                key.data.extend(chunk[:max(0, available)])
                total_output += max(0, available)
                output_limited = True
                _terminate(process)
                break
            key.data.extend(chunk)
            total_output += len(chunk)
        if output_limited:
            break
    selector.close()
    process.stdout.close()
    process.stderr.close()
    if timed_out or output_limited:
        _terminate(process)
    try:
        exit_code = process.wait(timeout=1)
    except subprocess.TimeoutExpired:
        process.kill()
        exit_code = process.wait(timeout=1)
    out = bytes(stdout)
    err = bytes(stderr)
    return {
        "schema_version": "1.0",
        "runner": "UF-DOCKER-ACCEPTANCE-V1",
        "image": image,
        "result": "PASS" if exit_code == 0 and not timed_out and not output_limited else "FAIL",
        "exit_code": exit_code,
        "timed_out": timed_out,
        "output_limited": output_limited,
        "stdout": out.decode("utf-8", errors="replace"),
        "stderr": err.decode("utf-8", errors="replace"),
        "stdout_sha256": hashlib.sha256(out).hexdigest(),
        "stderr_sha256": hashlib.sha256(err).hexdigest(),
        "output_bytes": total_output,
        "timeout_seconds": timeout_seconds,
        "isolation_controls": {
            "network": "NONE",
            "root_filesystem": "READ_ONLY",
            "workspace_mount": "READ_ONLY",
            "user": "65534:65534",
            "capabilities": "ALL_DROPPED",
            "no_new_privileges": True,
            "pids_limit": 64,
            "memory_limit": "512m",
            "cpu_limit": 1,
            "tmpfs": "/tmp 64m noexec,nosuid,nodev",
            "stdin": "DEVNULL",
            "environment_forwarding": "NONE",
        },
        "certification_status": "NOT_CERTIFIED",
    }
