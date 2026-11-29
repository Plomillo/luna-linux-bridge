"""Read-only second-pass validation of UF functional receipts and generated artifacts.

This validator is a separate implementation from product generators. It verifies receipt
self-hashes, output bytes, JSON duplicate keys, ZIP member safety/CRC and newc structure.
It is not an external auditor, a semantic product acceptance test, or certification.
"""
from __future__ import annotations

import hashlib
import json
import os
import stat
import struct
import tempfile
import zipfile
from pathlib import Path, PurePosixPath
from typing import Any


class IndependentValidationError(ValueError):
    """Raised when functional evidence or its outputs do not survive a second-pass check."""


def _canonical(value: Any) -> bytes:
    return json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(",", ":"), allow_nan=False).encode("utf-8")


def _strict_object(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise IndependentValidationError(f"duplicate JSON key: {key}")
        result[key] = value
    return result


def _safe_relative(value: Any) -> Path:
    if not isinstance(value, str) or not value or "\\" in value:
        raise IndependentValidationError("artifact path must be a non-empty relative POSIX path")
    candidate = PurePosixPath(value)
    if candidate.is_absolute() or any(part in {"", ".", ".."} for part in value.split("/")):
        raise IndependentValidationError(f"unsafe artifact path: {value!r}")
    return Path(*candidate.parts)


def _validate_zip(path: Path) -> dict[str, Any]:
    try:
        with zipfile.ZipFile(path, "r") as archive:
            infos = archive.infolist()
            names = [item.filename for item in infos]
            if len(names) != len(set(names)):
                raise IndependentValidationError(f"ZIP contains duplicate members: {path.name}")
            if not infos:
                raise IndependentValidationError(f"ZIP is empty: {path.name}")
            total_uncompressed = 0
            members = []
            for info in infos:
                relative = _safe_relative(info.filename)
                mode = (info.external_attr >> 16) & 0xFFFF
                file_type = stat.S_IFMT(mode)
                if file_type not in {0, stat.S_IFREG, stat.S_IFDIR}:
                    raise IndependentValidationError(f"ZIP member is not a regular file/directory: {info.filename}")
                total_uncompressed += info.file_size
                if total_uncompressed > 100_000_000:
                    raise IndependentValidationError(f"ZIP expands beyond 100 MB: {path.name}")
                if info.flag_bits & 0x1:
                    raise IndependentValidationError(f"encrypted ZIP members are prohibited: {info.filename}")
                members.append({"path": relative.as_posix(), "size_bytes": info.file_size, "crc32": f"{info.CRC:08x}"})
            bad_member = archive.testzip()
            if bad_member is not None:
                raise IndependentValidationError(f"ZIP CRC check failed for {bad_member}")
            return {"member_count": len(members), "uncompressed_bytes": total_uncompressed, "members": members}
    except (OSError, zipfile.BadZipFile, RuntimeError) as exc:
        if isinstance(exc, IndependentValidationError):
            raise
        raise IndependentValidationError(f"ZIP cannot be reopened or verified: {path.name}") from exc


def _elf_metadata(payload: bytes) -> dict[str, Any]:
    """Extract bounded ELF dynamic dependencies and search paths."""
    if len(payload) < 64 or payload[:4] != b"\x7fELF":
        raise IndependentValidationError("ELF image is truncated or has invalid magic")
    elf_class, encoding, ident_version = payload[4], payload[5], payload[6]
    if elf_class not in {1, 2} or encoding not in {1, 2} or ident_version != 1:
        raise IndependentValidationError("ELF class, byte order or version is unsupported")
    endian = "<" if encoding == 1 else ">"
    header_format = endian + ("HHIIIIIHHHHHH" if elf_class == 1 else "HHIQQQIHHHHHH")
    if len(payload) < 16 + struct.calcsize(header_format):
        raise IndependentValidationError("ELF header is truncated")
    fields = struct.unpack_from(header_format, payload, 16)
    machine = fields[1]
    phoff, phentsize, phnum = fields[4], fields[8], fields[9]
    phfmt = endian + ("IIIIIIII" if elf_class == 1 else "IIQQQQQQ")
    minimum = struct.calcsize(phfmt)
    if phentsize < minimum or phnum > 1024 or phoff + phentsize * phnum > len(payload):
        raise IndependentValidationError("ELF program-header table is invalid or truncated")
    loads, dynamics = [], []
    for i in range(phnum):
        v = struct.unpack_from(phfmt, payload, phoff + i * phentsize)
        if elf_class == 1:
            kind, off, addr, filesz = v[0], v[1], v[2], v[4]
        else:
            kind, off, addr, filesz = v[0], v[2], v[3], v[5]
        if off + filesz > len(payload):
            raise IndependentValidationError("ELF program segment exceeds file bounds")
        if kind == 1:
            loads.append((off, addr, filesz))
        elif kind == 2:
            dynamics.append((off, filesz))
    if len(dynamics) > 1:
        raise IndependentValidationError("ELF contains multiple PT_DYNAMIC segments")
    needed, rpath, runpath = [], [], []
    if not dynamics:
        return {
            "needed_libraries": needed, "rpath": rpath, "runpath": runpath,
            "elf_class": 32 if elf_class == 1 else 64,
            "elf_machine": machine,
            "elf_endianness": "little" if encoding == 1 else "big",
        }
    off, size = dynamics[0]
    fmt = endian + ("iI" if elf_class == 1 else "qQ")
    step = struct.calcsize(fmt)
    if size % step or size // step > 65536:
        raise IndependentValidationError("ELF dynamic table has invalid size")
    tags, terminated = [], False
    for pos in range(off, off + size, step):
        tag, value = struct.unpack_from(fmt, payload, pos)
        if tag == 0:
            terminated = True
            break
        tags.append((tag, value))
    if not terminated:
        raise IndependentValidationError("ELF dynamic table has no DT_NULL terminator")
    straddr = next((v for t, v in tags if t == 5), None)
    strsize = next((v for t, v in tags if t == 10), None)
    offsets = [(t, v) for t, v in tags if t in {1, 15, 29}]
    if offsets:
        if straddr is None or strsize is None or strsize > 1_048_576:
            raise IndependentValidationError("ELF dynamic string table is missing or oversized")
        stroff = None
        for fileoff, vaddr, filesz in loads:
            delta = straddr - vaddr
            if 0 <= delta and delta + strsize <= filesz:
                stroff = fileoff + delta
                break
        if stroff is None or stroff + strsize > len(payload):
            raise IndependentValidationError("ELF dynamic string table cannot be mapped into file")
        strings = payload[stroff:stroff + strsize]
        for tag, index in offsets:
            if index >= len(strings):
                raise IndependentValidationError("ELF dynamic string offset is out of range")
            finish = strings.find(b"\x00", index)
            if finish < 0:
                raise IndependentValidationError("ELF dynamic string is unterminated")
            try:
                value = strings[index:finish].decode("utf-8")
            except UnicodeDecodeError as exc:
                raise IndependentValidationError("ELF dynamic string is not UTF-8") from exc
            if not value:
                raise IndependentValidationError("ELF dynamic dependency/search path is empty")
            if tag == 1:
                if "/" in value or value in {".", ".."}:
                    raise IndependentValidationError("ELF DT_NEEDED must be a library basename")
                needed.append(value)
            else:
                target = rpath if tag == 15 else runpath
                for component in value.split(":"):
                    if not component:
                        raise IndependentValidationError("ELF RPATH/RUNPATH contains an empty component")
                    target.append(component)
    return {
        "needed_libraries": needed, "rpath": rpath, "runpath": runpath,
        "elf_class": 32 if elf_class == 1 else 64,
        "elf_machine": machine,
        "elf_endianness": "little" if encoding == 1 else "big",
    }


def _resolve_elf_dependency_closure(root_payload: bytes, root_path: str, by_path: dict[str, dict[str, Any]], interpreter_path: str | None = None, max_objects: int = 512) -> dict[str, Any]:
    """Resolve direct and transitive DT_NEEDED entries within the persisted archive."""
    visited: set[str] = set()
    edges = []
    root_metadata = _elf_metadata(root_payload)
    expected_abi = (root_metadata["elf_class"], root_metadata["elf_machine"], root_metadata["elf_endianness"])
    queue = [(root_path, root_payload)]
    if interpreter_path:
        loader_path = interpreter_path.lstrip("/")
        loader = by_path.get(loader_path)
        if loader is None or loader["type"] != "file":
            raise IndependentValidationError(f"ELF dynamic loader is unavailable for dependency closure: {interpreter_path}")
        queue.append((loader_path, loader["payload"]))
    defaults = ("lib", "lib64", "usr/lib", "usr/lib64")
    while queue:
        object_path, payload = queue.pop(0)
        if object_path in visited:
            continue
        if len(visited) >= max_objects:
            raise IndependentValidationError("ELF dependency closure exceeds the 512-object safety limit")
        visited.add(object_path)
        dynamic = _elf_metadata(payload)
        actual_abi = (dynamic["elf_class"], dynamic["elf_machine"], dynamic["elf_endianness"])
        if actual_abi != expected_abi:
            raise IndependentValidationError(f"ELF dependency ABI mismatch: {object_path} has {actual_abi}, expected {expected_abi}")
        parent = str(Path(object_path).parent)
        if parent == ".":
            parent = ""
        search = []
        for raw in dynamic["runpath"] or dynamic["rpath"]:
            expanded = raw.replace("$" + "ORIGIN", parent).replace("$" + "{ORIGIN}", parent)
            if "$" in expanded:
                raise IndependentValidationError(f"unsupported ELF search token in {object_path}: {raw}")
            if expanded.startswith("/"):
                expanded = expanded.lstrip("/")
            if any(part in {"", ".", ".."} for part in expanded.split("/")):
                raise IndependentValidationError(f"unsafe ELF search path in {object_path}: {raw}")
            search.append(expanded)
        search.extend(defaults)
        for needed in dynamic["needed_libraries"]:
            candidates = [f"{d}/{needed}" if d else needed for d in search]
            resolved = next((p for p in candidates if p in by_path and by_path[p]["type"] == "file"), None)
            if resolved is None:
                raise IndependentValidationError(f"ELF dependency is unresolved: {object_path} needs {needed}; searched {candidates}")
            edges.append({"object": object_path, "needed": needed, "resolved_path": resolved})
            if resolved not in visited:
                queue.append((resolved, by_path[resolved]["payload"]))
    return {"object_count": len(visited), "dependency_count": len(edges), "objects": sorted(visited), "dependencies": edges, "complete": True}


def _inspect_elf_interpreter(payload: bytes, by_path: dict[str, dict[str, Any]]) -> dict[str, Any]:
    """Validate ELF headers and resolve PT_INTERP against regular executable CPIO members."""
    if len(payload) < 16 or payload[:4] != b"\x7fELF":
        raise IndependentValidationError("initramfs /init ELF identification is truncated or invalid")
    elf_class, data_encoding, ident_version = payload[4], payload[5], payload[6]
    if elf_class not in {1, 2} or data_encoding not in {1, 2} or ident_version != 1:
        raise IndependentValidationError("initramfs /init ELF class, byte order or version is unsupported")
    endian = "<" if data_encoding == 1 else ">"
    header_format = endian + ("HHIIIIIHHHHHH" if elf_class == 1 else "HHIQQQIHHHHHH")
    header_size = 16 + struct.calcsize(header_format)
    if len(payload) < header_size:
        raise IndependentValidationError("initramfs /init ELF header is truncated")
    fields = struct.unpack_from(header_format, payload, 16)
    machine = fields[1]
    program_offset = fields[4]
    program_entry_size = fields[8]
    program_count = fields[9]
    program_format = endian + ("IIIIIIII" if elf_class == 1 else "IIQQQQQQ")
    minimum_entry_size = struct.calcsize(program_format)
    if (program_entry_size < minimum_entry_size or program_count > 1024
            or program_offset > len(payload)
            or program_offset + program_entry_size * program_count > len(payload)):
        raise IndependentValidationError("initramfs /init ELF program-header table is invalid or truncated")
    interpreter = None
    for index in range(program_count):
        offset = program_offset + index * program_entry_size
        header = struct.unpack_from(program_format, payload, offset)
        program_type = header[0]
        if elf_class == 1:
            file_offset, file_size = header[1], header[4]
        else:
            file_offset, file_size = header[2], header[5]
        if program_type != 3:  # PT_INTERP
            continue
        if interpreter is not None:
            raise IndependentValidationError("initramfs /init ELF contains multiple PT_INTERP segments")
        if file_size < 2 or file_size > 4096 or file_offset + file_size > len(payload):
            raise IndependentValidationError("initramfs /init ELF PT_INTERP range is invalid")
        raw_path = payload[file_offset:file_offset + file_size]
        if raw_path[-1:] != b"\x00" or b"\x00" in raw_path[:-1]:
            raise IndependentValidationError("initramfs /init ELF PT_INTERP path is not singly NUL-terminated")
        try:
            interpreter = raw_path[:-1].decode("utf-8")
        except UnicodeDecodeError as exc:
            raise IndependentValidationError("initramfs /init ELF PT_INTERP path is not UTF-8") from exc
        if (not interpreter.startswith("/") or interpreter == "/"
                or any(part in {"", ".", ".."} for part in interpreter.lstrip("/").split("/"))
                or "\\\\" in interpreter):
            raise IndependentValidationError("initramfs /init ELF PT_INTERP path is unsafe")
    if interpreter is None:
        return {
            "elf_class": 32 if elf_class == 1 else 64,
            "elf_machine": machine,
            "elf_endianness": "little" if data_encoding == 1 else "big",
            "interpreter_required": False,
            "interpreter_path": None,
            "interpreter_verified": True,
        }
    relative_interpreter = interpreter.lstrip("/")
    entry = by_path.get(relative_interpreter)
    if entry is None or entry["type"] != "file":
        raise IndependentValidationError(f"initramfs /init ELF interpreter is absent or not a regular file: {interpreter}")
    if not entry["mode"] & 0o111:
        raise IndependentValidationError(f"initramfs /init ELF interpreter is not executable: {interpreter}")
    return {
        "elf_class": 32 if elf_class == 1 else 64,
        "elf_machine": machine,
        "elf_endianness": "little" if data_encoding == 1 else "big",
        "interpreter_required": True,
        "interpreter_path": interpreter,
        "interpreter_verified": True,
    }


def _validate_newc(path: Path) -> dict[str, Any]:
    data = path.read_bytes()
    if not data or len(data) > 48_000_000:
        raise IndependentValidationError("newc archive is empty or exceeds 48 MB")
    offset = 0
    names = set()
    entries = []
    trailer = False
    while offset < len(data):
        if offset + 110 > len(data):
            raise IndependentValidationError("newc header is truncated")
        header = data[offset:offset + 110]
        if header[:6] != b"070701":
            raise IndependentValidationError("newc magic is invalid")
        try:
            fields = [int(header[6 + n * 8:14 + n * 8], 16) for n in range(13)]
        except ValueError as exc:
            raise IndependentValidationError("newc header has invalid hexadecimal fields") from exc
        inode, mode, uid, gid, nlink, mtime, size, devmajor, devminor, rdevmajor, rdevminor, name_size, check = fields
        if not 2 <= name_size <= 4096:
            raise IndependentValidationError("newc filename size is invalid")
        name_start = offset + 110
        name_end = name_start + name_size
        if name_end > len(data) or data[name_end - 1:name_end] != b"\x00":
            raise IndependentValidationError("newc filename is truncated or unterminated")
        try:
            name = data[name_start:name_end - 1].decode("utf-8")
        except UnicodeDecodeError as exc:
            raise IndependentValidationError("newc filename is not UTF-8") from exc
        content_start = (name_end + 3) & ~3
        content_end = content_start + size
        record_end = (content_end + 3) & ~3
        if record_end > len(data):
            raise IndependentValidationError("newc data field or alignment padding is truncated")
        if name == "TRAILER!!!":
            if size != 0 or record_end != len(data):
                raise IndependentValidationError("newc trailer is invalid or not final")
            trailer = True
            break
        if name.startswith("/") or any(part in {"", ".", ".."} for part in name.split("/")) or "\\" in name:
            raise IndependentValidationError(f"newc contains unsafe path: {name!r}")
        if name in names:
            raise IndependentValidationError(f"newc contains duplicate path: {name!r}")
        names.add(name)
        kind = stat.S_IFMT(mode)
        if kind not in {stat.S_IFREG, stat.S_IFDIR}:
            raise IndependentValidationError(f"newc contains unsupported file type: {name!r}")
        if kind == stat.S_IFDIR and size != 0:
            raise IndependentValidationError(f"newc directory contains data: {name!r}")
        payload = data[content_start:content_end]
        entries.append({
            "path": name,
            "type": "directory" if kind == stat.S_IFDIR else "file",
            "mode": mode,
            "size_bytes": size,
            "payload": payload,
        })
        offset = record_end
    if not trailer:
        raise IndependentValidationError("newc trailer is missing")
    by_path = {item["path"]: item for item in entries}
    init_entry = by_path.get("init")
    if init_entry is None or init_entry["type"] != "file":
        raise IndependentValidationError("initramfs does not contain a regular top-level init")
    if not init_entry["mode"] & 0o111:
        raise IndependentValidationError("initramfs /init is not executable")
    init_payload = init_entry["payload"]
    if not init_payload.startswith(b"\x7fELF") and not init_payload.startswith(b"#!"):
        raise IndependentValidationError("initramfs /init is neither an ELF executable nor a shebang script")
    interpreter_path = None
    elf_report = None
    if init_payload.startswith(b"\x7fELF"):
        elf_report = _inspect_elf_interpreter(init_payload, by_path)
        elf_report["dependency_closure"] = _resolve_elf_dependency_closure(init_payload, "init", by_path, elf_report["interpreter_path"])
        interpreter_path = elf_report["interpreter_path"]
    if init_payload.startswith(b"#!"):
        first_line = init_payload.splitlines()[0]
        if len(first_line) > 256:
            raise IndependentValidationError("initramfs /init shebang exceeds the Linux interpreter-line limit")
        try:
            fields = first_line[2:].decode("utf-8").strip().split()
        except UnicodeDecodeError as exc:
            raise IndependentValidationError("initramfs /init shebang is not UTF-8") from exc
        if not fields or not fields[0].startswith("/") or fields[0] == "/":
            raise IndependentValidationError("initramfs /init shebang does not name an absolute interpreter")
        interpreter_path = fields[0].lstrip("/")
        if "\\" in interpreter_path or any(part in {"", ".", ".."} for part in interpreter_path.split("/")):
            raise IndependentValidationError("initramfs /init interpreter path is unsafe")
        interpreter = by_path.get(interpreter_path)
        if interpreter is None or interpreter["type"] != "file":
            raise IndependentValidationError(f"initramfs /init interpreter is absent or not a regular file: {fields[0]}")
        if not interpreter["mode"] & 0o111:
            raise IndependentValidationError(f"initramfs /init interpreter is not executable: {fields[0]}")
    return {
        "format": "newc (070701)",
        "entry_count": len(entries),
        "file_count": sum(item["type"] == "file" for item in entries),
        "directory_count": sum(item["type"] == "directory" for item in entries),
        "init_present": True,
        "init_executable": True,
        "init_format": "ELF" if elf_report is not None else "SHEBANG" if init_payload.startswith(b"#!") else "UNKNOWN",
        "interpreter_path": (elf_report["interpreter_path"] if elf_report is not None else ("/" + interpreter_path if interpreter_path else None)),
        "interpreter_verified": elf_report["interpreter_verified"] if elf_report is not None else interpreter_path is not None,
        "elf": elf_report,
    }


def _contained_regular_file(root: Path, relative: Path, label: str) -> Path:
    """Resolve a workspace file without following any symlink component."""
    if relative.is_absolute() or not relative.parts or any(part in {"", ".", ".."} for part in relative.parts):
        raise IndependentValidationError(f"{label} path is not a safe relative path")
    cursor = root
    for index, part in enumerate(relative.parts):
        cursor = cursor / part
        try:
            metadata = cursor.lstat()
        except OSError as exc:
            raise IndependentValidationError(f"{label} is missing or unreadable: {relative.as_posix()}") from exc
        if stat.S_ISLNK(metadata.st_mode):
            raise IndependentValidationError(f"{label} contains a symbolic-link component: {relative.as_posix()}")
        if index < len(relative.parts) - 1 and not stat.S_ISDIR(metadata.st_mode):
            raise IndependentValidationError(f"{label} parent is not a directory: {relative.as_posix()}")
        if index == len(relative.parts) - 1 and not stat.S_ISREG(metadata.st_mode):
            raise IndependentValidationError(f"{label} is not a regular file: {relative.as_posix()}")
    resolved = cursor.resolve(strict=True)
    if root not in resolved.parents:
        raise IndependentValidationError(f"{label} escapes the workspace: {relative.as_posix()}")
    return resolved


def _read_strict_json(path: Path) -> Any:
    try:
        return json.loads(
            path.read_text(encoding="utf-8"),
            object_pairs_hook=_strict_object,
            parse_constant=lambda value: (_ for _ in ()).throw(IndependentValidationError(f"non-finite JSON constant: {value}")),
        )
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise IndependentValidationError(f"JSON artifact is unreadable: {path.name}") from exc


def _atomic_report(path: Path, report: dict[str, Any]) -> None:
    cursor = path.parent
    while cursor != cursor.parent:
        if cursor.exists() and cursor.is_symlink():
            raise IndependentValidationError(f"refusing symlinked report directory: {cursor}")
        if (cursor / "project.manifest.json").is_file():
            break
        cursor = cursor.parent
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.is_symlink():
        raise IndependentValidationError("refusing to replace symlinked validation report")
    fd, temporary = tempfile.mkstemp(prefix=".uf-independent-validation-", dir=path.parent)
    try:
        with os.fdopen(fd, "wb") as stream:
            stream.write(json.dumps(report, ensure_ascii=False, indent=2, allow_nan=False).encode("utf-8") + b"\n")
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, path)
    except Exception:
        try:
            os.unlink(temporary)
        except FileNotFoundError:
            pass
        raise


def validate_functional_evidence(
    workspace: Path,
    mission_id: str,
    operation: str,
    authorization: dict[str, Any],
    evidence_path: Path,
    expected_receipt: dict[str, Any],
) -> dict[str, Any]:
    """Verify the function receipt and all output records without invoking the producer."""
    root = workspace.expanduser().resolve()
    manifest_path = root / "project.manifest.json"
    if not root.is_dir() or not manifest_path.is_file() or manifest_path.is_symlink():
        raise IndependentValidationError("workspace or regular manifest is missing")
    manifest = _read_strict_json(manifest_path)
    if not isinstance(manifest, dict) or manifest.get("project_id") != mission_id:
        raise IndependentValidationError("project manifest mission does not match validation subject")
    if (not isinstance(authorization, dict)
            or authorization.get("mission_id") != mission_id
            or authorization.get("operation") != operation
            or not isinstance(authorization.get("authorization_id"), str)
            or not authorization["authorization_id"].strip()):
        raise IndependentValidationError("independent validation authorization does not bind this mission and operation")
    try:
        evidence_relative = evidence_path.relative_to(root)
    except ValueError as exc:
        raise IndependentValidationError("functional evidence path escapes workspace") from exc
    if not evidence_relative.parts or evidence_relative.parts[0] != "evidence":
        raise IndependentValidationError("functional evidence must reside under evidence/")
    evidence_file = _contained_regular_file(root, evidence_relative, "functional evidence")
    persisted = _read_strict_json(evidence_file)
    if persisted != expected_receipt:
        raise IndependentValidationError("persisted functional receipt differs from orchestrator-returned receipt")
    receipt_operation = persisted.get("operation")
    if (persisted.get("mission_id") != mission_id
            or not isinstance(receipt_operation, str) or not receipt_operation
            or receipt_operation != expected_receipt.get("operation")):
        raise IndependentValidationError("persisted functional receipt mission/operation differs from the orchestrator-returned receipt")
    authorized_operation = authorization.get("operation")
    if authorized_operation is not None and authorized_operation != operation:
        raise IndependentValidationError("authorization operation does not match validation request")
    expected_auth_id = authorization["authorization_id"]
    if persisted.get("authorization_id") != expected_auth_id:
        raise IndependentValidationError("functional receipt authorization does not exactly match request")
    supplied_hash = persisted.get("receipt_sha256")
    if not isinstance(supplied_hash, str) or len(supplied_hash) != 64:
        raise IndependentValidationError("functional receipt SHA-256 is missing")
    unhashed = dict(persisted)
    unhashed.pop("receipt_sha256", None)
    actual_hash = hashlib.sha256(_canonical(unhashed)).hexdigest()
    if actual_hash != supplied_hash:
        raise IndependentValidationError(f"functional receipt self-hash does not verify (declared={supplied_hash}, computed={actual_hash})")

    functional_result = persisted.get("result")
    if not isinstance(functional_result, str) or not functional_result:
        raise IndependentValidationError("functional result state is missing or malformed")
    candidates: dict[str, dict[str, Any]] = {}
    outputs = persisted.get("outputs", {})
    if outputs is not None:
        if not isinstance(outputs, dict):
            raise IndependentValidationError("functional receipt outputs must be an object")
        for key, item in outputs.items():
            if not isinstance(key, str) or not key or not isinstance(item, dict):
                raise IndependentValidationError("functional receipt contains a malformed output record")
            if "path" not in item:
                continue  # Step-level values are not artifact declarations.
            if not isinstance(item["path"], str):
                raise IndependentValidationError("functional receipt output path must be a string")
            declared_path = item["path"]
            if declared_path in candidates:
                raise IndependentValidationError(f"functional receipt declares an output path more than once: {declared_path}")
            candidates[declared_path] = item
    artifact = persisted.get("artifact")
    if artifact is not None:
        if not isinstance(artifact, dict) or not isinstance(artifact.get("path"), str):
            raise IndependentValidationError("functional receipt artifact declaration is malformed")
        declared_path = artifact["path"]
        if declared_path in candidates:
            if candidates[declared_path] != artifact:
                raise IndependentValidationError(f"functional receipt has conflicting declarations for output path: {declared_path}")
        else:
            candidates[declared_path] = artifact
    if not candidates and functional_result in {"PASS", "TRAINED_EVALUATED"}:
        raise IndependentValidationError("successful functional receipt declares no output artifacts to independently verify")
    checked = []
    for declared_path, record in sorted(candidates.items()):
        relative = _safe_relative(declared_path)
        if not relative.parts or relative.parts[0] != "artifacts":
            raise IndependentValidationError(f"functional output must reside under artifacts/: {declared_path}")
        output_file = _contained_regular_file(root, relative, "functional output")
        raw = output_file.read_bytes()
        digest = hashlib.sha256(raw).hexdigest()
        if record.get("sha256") != digest:
            raise IndependentValidationError(f"functional output hash mismatch: {declared_path}")
        if "size_bytes" in record and record["size_bytes"] != len(raw):
            raise IndependentValidationError(f"functional output size mismatch: {declared_path}")
        format_report = None
        suffix = output_file.suffix.lower()
        if suffix == ".zip":
            format_report = _validate_zip(output_file)
        elif suffix == ".cpio":
            format_report = _validate_newc(output_file)
        elif suffix == ".json":
            parsed = _read_strict_json(output_file)
            if not isinstance(parsed, (dict, list)):
                raise IndependentValidationError(f"JSON artifact root must be object or array: {declared_path}")
        elif suffix == ".sarif":
            sarif = _read_strict_json(output_file)
            if not isinstance(sarif, dict) or sarif.get("version") != "2.1.0" or not isinstance(sarif.get("runs"), list):
                raise IndependentValidationError("SARIF output does not meet the 2.1.0 container structure")
        checked.append({
            "path": relative.as_posix(), "size_bytes": len(raw),
            "sha256": digest, "format_check": format_report or "BYTE_HASH_ONLY",
        })
    report: dict[str, Any] = {
        "schema_version": "1.0",
        "mission_id": mission_id,
        "operation": operation,
        "validator": "UF-INDEPENDENT-READBACK-V1",
        "validation_scope": "receipt self-hash, mission/authorization binding, declared artifact hashes and supported container structure",
        "result": "PASS",
        "functional_result": functional_result,
        "functional_receipt": {
            "path": evidence_relative.as_posix(),
            "sha256": hashlib.sha256(evidence_file.read_bytes()).hexdigest(),
            "receipt_sha256": supplied_hash,
        },
        "checked_output_count": len(checked),
        "checked_outputs": checked,
        "certification_status": "NOT_CERTIFIED",
        "attestation_status": "UNATTESTED",
        "limitations": [
            "This is an internal independent-reader pass, not an external auditor or trusted third-party attestation.",
            "The report is intentionally unsigned; an independently operated attestation service must sign it using a key trusted out-of-band by M17.",
            "Artifact integrity/structure checks do not establish semantic quality, factual correctness, security or fitness for purpose.",
            "REVIEW_REQUIRED, FAIL, BLOCKED and DUPLICATE_SKIPPED functional states are preserved, never promoted to PASS.",
        ],
    }
    report["report_sha256"] = hashlib.sha256(_canonical(report)).hexdigest()
    report_path = root / "evidence" / "independent-validation-report.json"
    _atomic_report(report_path, report)
    return report
