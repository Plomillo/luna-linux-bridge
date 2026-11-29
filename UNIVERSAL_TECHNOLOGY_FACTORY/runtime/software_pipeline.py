"""Authorized F02 compile, test and deterministic package pipeline.

This is a bounded local runner, not an operating-system security sandbox.
Only trusted generated workspaces may be executed.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import tempfile
import time
import zipfile
from pathlib import Path
from typing import Any


class PipelineError(ValueError):
    """Raised when a software verification pipeline cannot complete safely."""


def _sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _canonical(value: Any) -> bytes:
    return json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(",", ":"), allow_nan=False).encode("utf-8")


def _atomic_write(path: Path, data: bytes) -> None:
    cursor = path.parent
    while cursor != cursor.parent:
        if cursor.exists() and cursor.is_symlink():
            raise PipelineError(f"refusing symlinked output directory: {cursor}")
        if (cursor / "project.manifest.json").is_file():
            break
        cursor = cursor.parent
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.is_symlink():
        raise PipelineError(f"refusing to replace symbolic link: {path}")
    fd, temporary = tempfile.mkstemp(prefix=".uf-write-", dir=path.parent)
    try:
        with os.fdopen(fd, "wb") as stream:
            stream.write(data)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, path)
    except Exception:
        try:
            os.unlink(temporary)
        except FileNotFoundError:
            pass
        raise


def verify_python_workspace(workspace: Path, authorization: dict[str, Any], timeout_seconds: int = 30) -> dict[str, Any]:
    """Compile, run discovered unittest cases and emit an installable source package receipt."""
    if isinstance(timeout_seconds, bool) or not isinstance(timeout_seconds, int) or not 1 <= timeout_seconds <= 120:
        raise PipelineError("timeout_seconds must be an integer between 1 and 120")
    root = workspace.expanduser().resolve()
    manifest_path = root / "project.manifest.json"
    if not root.is_dir() or not manifest_path.is_file() or manifest_path.is_symlink():
        raise PipelineError("workspace or regular project manifest is missing")
    try:
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise PipelineError("project manifest is unreadable") from exc
    if not isinstance(manifest, dict):
        raise PipelineError("project manifest root must be an object")
    mission_id = manifest.get("project_id")
    if not isinstance(authorization, dict):
        raise PipelineError("authorization must be a JSON object")
    required = {"approved", "mission_id", "operation", "authorization_id"}
    if (set(authorization) != required
            or authorization.get("approved") is not True
            or authorization.get("mission_id") != mission_id
            or authorization.get("operation") != "VERIFY_PYTHON_PRODUCT"
            or not isinstance(authorization.get("authorization_id"), str)
            or not authorization["authorization_id"].strip()
            or len(authorization["authorization_id"]) > 128):
        raise PipelineError("authorization must exactly bind approval, mission, operation and authorization_id")
    if manifest.get("factory_adapter") != "python-software-v1":
        raise PipelineError("only python-software-v1 workspaces are supported")
    if manifest.get("execution_authorized") is not False:
        raise PipelineError("workspace manifest must remain execution-locked")

    src, tests = root / "src", root / "tests"
    if not src.is_dir() or not tests.is_dir() or src.is_symlink() or tests.is_symlink():
        raise PipelineError("regular src and tests directories are required")
    entries = list(src.rglob("*")) + list(tests.rglob("*"))
    if len(entries) > 256:
        raise PipelineError("source/test tree exceeds 256 filesystem entries")
    if any(path.is_symlink() for path in entries):
        raise PipelineError("symlinks are prohibited in source/test trees")
    total_size = sum(path.stat().st_size for path in entries if path.is_file())
    if total_size > 2_000_000:
        raise PipelineError("source/test trees exceed 2 MB")
    pyfiles = sorted(path for path in entries if path.is_file() and path.suffix == ".py")
    if not pyfiles:
        raise PipelineError("no Python sources or tests were found")
    for path in pyfiles:
        if root not in path.resolve().parents:
            raise PipelineError("source path escapes workspace")
    build_files = [root / "pyproject.toml", root / "README.md"]
    for path in build_files:
        if path.is_symlink() or not path.is_file() or root not in path.resolve().parents:
            raise PipelineError(f"required regular build file missing or unsafe: {path.name}")

    compile_errors = []
    for path in pyfiles:
        try:
            compile(path.read_text(encoding="utf-8"), path.relative_to(root).as_posix(), "exec")
        except (SyntaxError, UnicodeError) as exc:
            compile_errors.append({"file": path.relative_to(root).as_posix(), "error": str(exc)})
    if compile_errors:
        raise PipelineError("Python compile checks failed: " + json.dumps(compile_errors, ensure_ascii=False))

    # Source syntax is checked above without executing project code. All product
    # tests must run inside the digest-pinned, default-deny container; there is
    # deliberately no host-execution fallback.
    from runtime.isolated_acceptance import IsolationError, run_acceptance_suite
    started = time.monotonic()
    try:
        isolation = run_acceptance_suite(
            root,
            timeout_seconds=min(timeout_seconds, 900),
            output_limit_bytes=1_000_000,
        )
    except IsolationError as exc:
        raise PipelineError(
            "isolated acceptance could not be established; refusing host execution: " + str(exc)
        ) from exc
    duration = round(time.monotonic() - started, 3)
    if (not isinstance(isolation, dict)
            or isolation.get("schema_version") != "1.0"
            or isolation.get("runner") != "UF-DOCKER-ACCEPTANCE-V1"
            or not isinstance(isolation.get("image"), str)
            or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9./:_-]*@sha256:[0-9a-f]{64}", isolation["image"])
            or isolation.get("result") not in {"PASS", "FAIL"}
            or isinstance(isolation.get("exit_code"), bool)
            or not isinstance(isolation.get("exit_code"), int)
            or not isinstance(isolation.get("timed_out"), bool)
            or not isinstance(isolation.get("output_limited"), bool)
            or not isinstance(isolation.get("stdout"), str)
            or not isinstance(isolation.get("stderr"), str)
            or not isinstance(isolation.get("stdout_sha256"), str)
            or not re.fullmatch(r"[0-9a-f]{64}", isolation["stdout_sha256"])
            or not isinstance(isolation.get("stderr_sha256"), str)
            or not re.fullmatch(r"[0-9a-f]{64}", isolation["stderr_sha256"])
            or isolation.get("certification_status") != "NOT_CERTIFIED"):
        raise PipelineError("isolated acceptance runner returned a malformed execution record")
    stdout_bytes = isolation["stdout"].encode("utf-8")
    stderr_bytes = isolation["stderr"].encode("utf-8")
    if (hashlib.sha256(stdout_bytes).hexdigest() != isolation["stdout_sha256"]
            or hashlib.sha256(stderr_bytes).hexdigest() != isolation["stderr_sha256"]
            or isolation.get("output_bytes") != len(stdout_bytes) + len(stderr_bytes)
            or isolation.get("timeout_seconds") != min(timeout_seconds, 900)):
        raise PipelineError("isolated acceptance output digest, byte count or timeout does not verify")
    controls = isolation.get("isolation_controls")
    required_controls = {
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
    }
    if not isinstance(controls, dict) or any(controls.get(key) != value for key, value in required_controls.items()):
        raise PipelineError("isolated acceptance runner did not enforce the complete required policy")
    test_output = isolation["stdout"] + "\n" + isolation["stderr"]
    test_match = re.search(r"UF_TESTS_RUN=(\d+)", test_output)
    tests_run = int(test_match.group(1)) if test_match else 0
    if (isolation["result"] != "PASS" or isolation["exit_code"] != 0
            or isolation["timed_out"] or isolation["output_limited"] or tests_run < 1):
        raise PipelineError(
            "isolated generated-product acceptance failed or discovered no tests: "
            + test_output[-6000:]
        )

    readme_path = root / "README.md"
    readme_text = readme_path.read_text(encoding="utf-8")
    marker = "\n## UF authorized pipeline verification\n"
    if marker in readme_text:
        readme_text = readme_text.split(marker, 1)[0]
    readme_text += (
        marker
        + "\n- Compile check: PASS\n"
        + f"- Generated tests executed: {tests_run}\n"
        + "- Deterministic ZIP source bundle: created\n"
        + "- Execution boundary: digest-pinned Docker acceptance; network and workspace writes denied\n"
        + "- Certification: NOT_CERTIFIED\n"
    )
    _atomic_write(readme_path, readme_text.encode("utf-8"))

    artifact_dir = root / "artifacts"
    if artifact_dir.is_symlink():
        raise PipelineError("refusing symlinked artifact directory")
    artifact_dir.mkdir(parents=True, exist_ok=True)
    archive = artifact_dir / "python-product.zip"
    if archive.is_symlink():
        raise PipelineError("refusing to replace symbolic link artifact")
    files = sorted(
        [path for path in src.rglob("*") if path.is_file()] + build_files,
        key=lambda path: path.relative_to(root).as_posix(),
    )
    fd, temporary_archive = tempfile.mkstemp(prefix=".python-product-", suffix=".zip", dir=artifact_dir)
    os.close(fd)
    try:
        with zipfile.ZipFile(temporary_archive, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=9) as package:
            for path in files:
                relative = path.relative_to(root).as_posix()
                info = zipfile.ZipInfo(relative, date_time=(1980, 1, 1, 0, 0, 0))
                info.compress_type = zipfile.ZIP_DEFLATED
                info.external_attr = 0o100644 << 16
                package.writestr(info, path.read_bytes())
        os.replace(temporary_archive, archive)
    except Exception:
        try:
            os.unlink(temporary_archive)
        except FileNotFoundError:
            pass
        raise

    archive_bytes = archive.read_bytes()
    receipt: dict[str, Any] = {
        "schema_version": "1.0",
        "mission_id": mission_id,
        "operation": "F02_PYTHON_COMPILE_TEST_PACKAGE",
        "authorization_id": authorization["authorization_id"],
        "result": "PASS",
        "compiled_files": [path.relative_to(root).as_posix() for path in pyfiles],
        "tests_executed": True,
        "tests_run": tests_run,
        "test_command": "digest-pinned Docker Python unittest discovery",
        "execution_boundary": "UF-DOCKER-ACCEPTANCE-V1",
        "acceptance_image": isolation["image"],
        "isolation_controls": controls,
        "runner_output": {
            "stdout_sha256": isolation["stdout_sha256"],
            "stderr_sha256": isolation["stderr_sha256"],
            "output_bytes": isolation.get("output_bytes"),
            "exit_code": isolation["exit_code"],
            "timed_out": isolation["timed_out"],
            "output_limited": isolation["output_limited"],
        },
        "duration_seconds": duration,
        "artifact": {
            "path": "artifacts/python-product.zip",
            "size_bytes": len(archive_bytes),
            "sha256": _sha256(archive_bytes),
            "included_files": [path.relative_to(root).as_posix() for path in files],
        },
        "limitations": [
            "Docker/container isolation is constrained and does not prove resistance to daemon or host-kernel compromise.",
            "The acceptance image must be provisioned out of band and pinned by immutable SHA-256 digest.",
            "No third-party dependencies are installed or resolved.",
            "This does not certify product requirements or independent validation.",
        ],
    }
    receipt["receipt_sha256"] = _sha256(_canonical(receipt))
    evidence = root / "evidence" / "python-pipeline-receipt.json"
    _atomic_write(evidence, json.dumps(receipt, ensure_ascii=False, indent=2, allow_nan=False).encode("utf-8") + b"\n")
    return receipt
