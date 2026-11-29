"""F01 reproducible Linux newc initramfs construction and package verification."""
from __future__ import annotations

import base64
import hashlib
import io
import json
import os
import stat
import tempfile
import zipfile
from pathlib import Path, PurePosixPath
from typing import Any

from runtime.engine_execution import execute_engine, EngineExecutionError


class OSPipelineError(ValueError):
    """Raised when a root filesystem cannot safely become a newc initramfs."""


_LIMIT_FILES = 2000
_LIMIT_FILE_BYTES = 10_000_000
_LIMIT_TOTAL_BYTES = 45_000_000
_LIMIT_ARCHIVE_BYTES = 48_000_000


def _canonical(value: Any) -> bytes:
    return json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(",", ":"), allow_nan=False).encode("utf-8")


def _atomic_write(path: Path, data: bytes) -> None:
    cursor = path.parent
    while cursor != cursor.parent:
        if cursor.exists() and cursor.is_symlink():
            raise OSPipelineError(f"refusing symlinked output directory: {cursor}")
        if (cursor / "project.manifest.json").is_file():
            break
        cursor = cursor.parent
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.is_symlink():
        raise OSPipelineError(f"refusing to replace symbolic link: {path}")
    fd, temporary = tempfile.mkstemp(prefix=".uf-os-", dir=path.parent)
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


def _pad4(buffer: bytearray) -> None:
    buffer.extend(b"\x00" * ((-len(buffer)) % 4))


def _newc_record(name: str, data: bytes, mode: int, inode: int, nlink: int = 1) -> bytes:
    encoded_name = name.encode("utf-8") + b"\x00"
    values = [
        inode, mode, 0, 0, nlink, 0, len(data),
        0, 0, 0, 0, len(encoded_name), 0,
    ]
    header = b"070701" + b"".join(f"{value:08x}".encode("ascii") for value in values)
    if len(header) != 110:
        raise OSPipelineError("internal newc header size invariant failed")
    record = bytearray(header)
    record.extend(encoded_name)
    _pad4(record)
    record.extend(data)
    _pad4(record)
    return bytes(record)


def _parse_newc(data: bytes) -> list[dict[str, Any]]:
    """Strictly validate newc headers, names, bounds, types, alignment and trailer."""
    if not data or len(data) > _LIMIT_ARCHIVE_BYTES:
        raise OSPipelineError("initramfs archive is empty or exceeds the size limit")
    offset = 0
    entries = []
    seen = set()
    trailer_seen = False
    while offset < len(data):
        if offset + 110 > len(data):
            raise OSPipelineError("truncated newc header")
        header = data[offset:offset + 110]
        if header[:6] != b"070701":
            raise OSPipelineError("unsupported or invalid newc magic")
        try:
            fields = [int(header[6 + index * 8:14 + index * 8], 16) for index in range(13)]
        except ValueError as exc:
            raise OSPipelineError("newc header contains non-hexadecimal fields") from exc
        (inode, mode, uid, gid, nlink, mtime, file_size, devmajor, devminor,
         rdevmajor, rdevminor, name_size, check) = fields
        if name_size < 2 or name_size > 4096:
            raise OSPipelineError("newc filename length is outside bounds")
        name_start = offset + 110
        name_end = name_start + name_size
        if name_end > len(data) or data[name_end - 1:name_end] != b"\x00":
            raise OSPipelineError("newc filename is truncated or unterminated")
        try:
            name = data[name_start:name_end - 1].decode("utf-8")
        except UnicodeDecodeError as exc:
            raise OSPipelineError("newc filename is not UTF-8") from exc
        content_start = (name_end + 3) & ~3
        content_end = content_start + file_size
        if content_end > len(data):
            raise OSPipelineError("newc payload is truncated")
        record_end = (content_end + 3) & ~3
        if record_end > len(data):
            raise OSPipelineError("newc payload padding is truncated")
        if name == "TRAILER!!!":
            if file_size != 0 or trailer_seen:
                raise OSPipelineError("invalid newc trailer")
            trailer_seen = True
            if record_end != len(data):
                raise OSPipelineError("trailing bytes exist after newc trailer")
            break
        pure = PurePosixPath(name)
        if (pure.is_absolute() or name in {"", "."} or any(part in {"", ".", ".."} for part in name.split("/"))
                or "\\" in name or name in seen):
            raise OSPipelineError(f"unsafe or duplicated newc path: {name!r}")
        seen.add(name)
        file_type = stat.S_IFMT(mode)
        if file_type not in {stat.S_IFREG, stat.S_IFDIR}:
            raise OSPipelineError(f"unsupported newc file type for {name}")
        if file_type == stat.S_IFDIR and file_size != 0:
            raise OSPipelineError(f"newc directory {name} unexpectedly contains data")
        payload = data[content_start:content_end]
        entries.append({
            "path": name, "mode": mode, "file_size": file_size,
            "sha256": hashlib.sha256(payload).hexdigest(),
            "type": "directory" if file_type == stat.S_IFDIR else "file",
        })
        offset = record_end
    if not trailer_seen:
        raise OSPipelineError("newc trailer is missing")
    if len(entries) > _LIMIT_FILES:
        raise OSPipelineError("newc archive contains too many entries")
    return entries


def build_linux_initramfs(workspace: Path, rootfs_path: Path, authorization: dict[str, Any]) -> dict[str, Any]:
    """Create a deterministic newc initramfs from a safe user-supplied root filesystem tree.

    The archive includes an executable /init entry, but no kernel. No boot claim is made.
    """
    root = workspace.expanduser().resolve()
    manifest_path = root / "project.manifest.json"
    if not root.is_dir() or not manifest_path.is_file() or manifest_path.is_symlink():
        raise OSPipelineError("F01 workspace or regular project manifest is missing")
    try:
        project = json.loads(manifest_path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise OSPipelineError("F01 project manifest is unreadable") from exc
    if (not isinstance(project, dict) or project.get("factory_adapter") != "family-template-v1"
            or project.get("product_families") != ["F01"] or project.get("execution_authorized") is not False):
        raise OSPipelineError("initramfs builder requires an execution-locked F01 workspace")
    mission_id = project.get("project_id")
    expected = {"approved", "mission_id", "operation", "engine_ids", "authorization_id"}
    if (not isinstance(authorization, dict) or set(authorization) != expected
            or authorization.get("approved") is not True
            or authorization.get("mission_id") != mission_id
            or authorization.get("operation") != "BUILD_INITRAMFS"
            or authorization.get("engine_ids") != ["M05", "M16"]
            or not isinstance(authorization.get("authorization_id"), str)
            or not authorization["authorization_id"].strip()
            or len(authorization["authorization_id"]) > 128):
        raise OSPipelineError("authorization must bind BUILD_INITRAMFS to M05 and M16")

    requested = rootfs_path.expanduser().absolute()
    cursor = requested
    while cursor != cursor.parent:
        if cursor.is_symlink():
            raise OSPipelineError(f"rootfs path traverses a symbolic link: {cursor}")
        cursor = cursor.parent
    if not requested.is_dir():
        raise OSPipelineError("root filesystem input must be a directory")
    source = requested.resolve()
    if source == root or root in source.parents or source in root.parents:
        raise OSPipelineError("root filesystem input and project workspace must be disjoint directories")
    directories: list[str] = []
    files: list[tuple[str, bytes]] = []
    total_bytes = 0

    def validate_relative(relative: str) -> None:
        parts = relative.split("/")
        if (not relative or relative.startswith("/") or any(part in {"", ".", ".."} for part in parts)
                or "\\" in relative or len(relative.encode("utf-8")) > 1024
                or any(len(part.encode("utf-8")) > 255 for part in parts)
                or any(ord(char) < 32 or ord(char) == 127 for char in relative)):
            raise OSPipelineError(f"rootfs path is unsafe or exceeds limits: {relative!r}")

    def walk_error(error: OSError) -> None:
        raise OSPipelineError(f"rootfs traversal failed: {error}")

    for current, dirs, filenames in os.walk(source, topdown=True, onerror=walk_error, followlinks=False):
        current_path = Path(current)
        dirs.sort()
        filenames.sort()
        for directory in list(dirs):
            item = current_path / directory
            if item.is_symlink() or not item.is_dir():
                raise OSPipelineError(f"rootfs contains a symbolic link or non-directory: {item}")
            relative = item.relative_to(source).as_posix()
            validate_relative(relative)
            directories.append(relative)
            if len(directories) + len(files) > _LIMIT_FILES:
                raise OSPipelineError("rootfs contains more than 2000 entries")
        for filename in filenames:
            item = current_path / filename
            if item.is_symlink() or not item.is_file():
                raise OSPipelineError(f"rootfs contains a symbolic link or special file: {item}")
            relative = item.relative_to(source).as_posix()
            validate_relative(relative)
            content = item.read_bytes()
            if len(content) > _LIMIT_FILE_BYTES:
                raise OSPipelineError(f"rootfs file exceeds 10 MB: {relative}")
            total_bytes += len(content)
            if total_bytes > _LIMIT_TOTAL_BYTES:
                raise OSPipelineError("rootfs total payload exceeds 50 MB")
            files.append((relative, content))
            if len(directories) + len(files) > _LIMIT_FILES:
                raise OSPipelineError("rootfs contains more than 2000 entries")
    if "init" not in {name for name, _ in files}:
        raise OSPipelineError("rootfs must contain a top-level /init file")
    init_data = next(content for name, content in files if name == "init")
    if not init_data:
        raise OSPipelineError("/init must not be empty")
    if not init_data.startswith(b"\x7fELF") and not init_data.startswith(b"#!"):
        raise OSPipelineError("/init must be an ELF executable or a script with a shebang")

    # A syntactically valid shebang is not sufficient: the kernel must be
    # able to find the named interpreter inside the initramfs at exec time.
    interpreter_path = None
    if init_data.startswith(b"#!"):
        first_line = init_data.splitlines()[0]
        if len(first_line) > 256:
            raise OSPipelineError("/init shebang exceeds the Linux interpreter-line limit")
        try:
            shebang = first_line[2:].decode("utf-8").strip()
        except UnicodeDecodeError as exc:
            raise OSPipelineError("/init shebang must be valid UTF-8") from exc
        fields = shebang.split()
        if not fields or not fields[0].startswith("/") or fields[0] == "/":
            raise OSPipelineError("/init shebang must name an absolute interpreter path")
        interpreter_path = fields[0].lstrip("/")
        validate_relative(interpreter_path)
        available_files = {name for name, _ in files}
        if interpreter_path not in available_files:
            raise OSPipelineError(f"/init interpreter is missing from rootfs: {fields[0]}")
        interpreter_source = source / interpreter_path
        interpreter_mode = interpreter_source.stat(follow_symlinks=False).st_mode
        if not stat.S_ISREG(interpreter_mode):
            raise OSPipelineError("/init interpreter must be a regular file")
        if not interpreter_mode & 0o111:
            raise OSPipelineError("/init interpreter must have an executable source mode")

    executable_paths = {"init"}
    if interpreter_path is not None:
        executable_paths.add(interpreter_path)

    entries = []
    for name in sorted(directories, key=lambda value: (value.count("/"), value)):
        entries.append((name, b"", stat.S_IFDIR | 0o755, 2))
    for name, content in sorted(files, key=lambda pair: pair[0]):
        mode = stat.S_IFREG | (0o755 if name in executable_paths else 0o644)
        entries.append((name, content, mode, 1))

    archive = bytearray()
    for inode, (name, content, mode, nlink) in enumerate(entries, start=1):
        archive.extend(_newc_record(name, content, mode, inode, nlink))
    archive.extend(_newc_record("TRAILER!!!", b"", 0, len(entries) + 1, 1))
    archive_bytes = bytes(archive)
    if len(archive_bytes) > _LIMIT_ARCHIVE_BYTES:
        raise OSPipelineError("constructed initramfs exceeds 60 MB")
    parsed_entries = _parse_newc(archive_bytes)
    if len(parsed_entries) != len(entries):
        raise OSPipelineError("newc self-validation entry count mismatch")
    inventory = [
        {"path": item["path"], "type": item["type"], "mode": item["mode"],
         "size_bytes": item["file_size"], "sha256": item["sha256"]}
        for item in parsed_entries
    ]
    archive_sha = hashlib.sha256(archive_bytes).hexdigest()
    initramfs_manifest = {
        "schema_version": "1.0",
        "mission_id": mission_id,
        "format": "newc (070701)",
        "rootfs_source_inventory_sha256": hashlib.sha256(_canonical(inventory)).hexdigest(),
        "entry_count": len(inventory),
        "file_count": sum(item["type"] == "file" for item in inventory),
        "directory_count": sum(item["type"] == "directory" for item in inventory),
        "payload_bytes": total_bytes,
        "archive_size_bytes": len(archive_bytes),
        "archive_sha256": archive_sha,
        "init_entry": {"path": "init", "sha256": hashlib.sha256(init_data).hexdigest(), "executable": True,\n                      "interpreter": ("/" + interpreter_path) if interpreter_path else None},
        "inventory": inventory,
        "limitations": [
            "This is a newc initramfs archive, not a complete operating system image.",
            "No kernel is included; no kernel/initramfs boot or QEMU test is performed.",
            "No package installation, dynamic linker or dependency resolution is performed.",
            "Only regular files and directories are included; symlinks and special device files are rejected.",
        ],
    }
    manifest_bytes = json.dumps(initramfs_manifest, ensure_ascii=False, sort_keys=True, indent=2).encode("utf-8") + b"\n"

    engine_auth = {
        "approved": True, "mission_id": mission_id,
        "engine_ids": ["M05", "M16"],
        "authorization_id": authorization["authorization_id"],
    }
    try:
        inspect_receipt = execute_engine("M05", mission_id, {
            "image_base64": base64.b64encode(archive_bytes).decode("ascii"),
            "expected_format": "NEWC_INITRAMFS",
        }, engine_auth)
    except EngineExecutionError as exc:
        raise OSPipelineError(f"M05 initramfs format inspection failed: {exc}") from exc
    if inspect_receipt["result"]["image_validation"] != "PASS":
        raise OSPipelineError("M05 did not validate the constructed newc archive")

    if len(archive_bytes) + len(manifest_bytes) > 50_000_000:
        raise OSPipelineError("initramfs archive and manifest exceed M16 packaging capacity")
    package_files = [
        {"path": "initramfs.cpio", "content_base64": base64.b64encode(archive_bytes).decode("ascii")},
        {"path": "initramfs-manifest.json", "content_base64": base64.b64encode(manifest_bytes).decode("ascii")},
    ]
    try:
        package_receipt = execute_engine("M16", mission_id, {"files": package_files}, engine_auth)
        package_bytes = base64.b64decode(package_receipt["result"]["package_base64"], validate=True)
        with zipfile.ZipFile(io.BytesIO(package_bytes), "r") as package:
            if sorted(package.namelist()) != ["initramfs-manifest.json", "initramfs.cpio"]:
                raise OSPipelineError("M16 OS package members mismatch")
            if package.read("initramfs.cpio") != archive_bytes or package.read("initramfs-manifest.json") != manifest_bytes:
                raise OSPipelineError("M16 OS package contents mismatch")
    except (EngineExecutionError, KeyError, ValueError, TypeError, zipfile.BadZipFile) as exc:
        if isinstance(exc, OSPipelineError):
            raise
        raise OSPipelineError(f"M16 initramfs package verification failed: {exc}") from exc
    if hashlib.sha256(package_bytes).hexdigest() != package_receipt["result"]["package_sha256"]:
        raise OSPipelineError("M16 package hash mismatch")

    outputs = {
        "initramfs.cpio": archive_bytes,
        "initramfs-manifest.json": manifest_bytes,
        "os-build-package.zip": package_bytes,
    }
    output_records = {}
    for name, data in outputs.items():
        relative = "artifacts/os/" + name
        _atomic_write(root / relative, data)
        output_records[name] = {
            "path": relative, "size_bytes": len(data), "sha256": hashlib.sha256(data).hexdigest(),
        }
    receipt = {
        "schema_version": "1.0",
        "mission_id": mission_id,
        "operation": "F01_NEWC_INITRAMFS_BUILD",
        "authorization_id": authorization["authorization_id"],
        "result": "PASS",
        "format": "newc (070701)",
        "entry_count": len(inventory),
        "payload_bytes": total_bytes,
        "init_sha256": hashlib.sha256(init_data).hexdigest(),
        "archive_sha256": archive_sha,
        "m05_inspection_receipt_sha256": inspect_receipt["receipt_sha256"],
        "m16_package_receipt_sha256": package_receipt["receipt_sha256"],
        "outputs": output_records,
        "artifact": output_records["os-build-package.zip"],
        "bootability_verified": False,
        "limitations": initramfs_manifest["limitations"],
    }
    receipt["receipt_sha256"] = hashlib.sha256(_canonical(receipt)).hexdigest()
    _atomic_write(root / "evidence" / "os-initramfs-receipt.json", json.dumps(receipt, ensure_ascii=False, indent=2).encode("utf-8") + b"\n")
    return receipt
