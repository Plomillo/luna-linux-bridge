"""F14 bounded ISO-BMFF/MP4 structural probe backed by M27 container inspection."""
from __future__ import annotations

import base64
import hashlib
import json
import os
import struct
import tempfile
from pathlib import Path
from typing import Any

from runtime.engine_execution import execute_engine, EngineExecutionError


class VideoPipelineError(ValueError):
    """Raised when an MP4 container or its declared metadata is invalid."""


_MAX_VIDEO_BYTES = 100_000_000
_CONTAINER_BOXES = {b"moov", b"trak", b"mdia", b"minf", b"stbl", b"edts", b"dinf", b"udta", b"mvex"}


def _canonical(value: Any) -> bytes:
    return json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(",", ":"), allow_nan=False).encode("utf-8")


def _atomic_write(path: Path, data: bytes) -> None:
    cursor = path.parent
    while cursor != cursor.parent:
        if cursor.exists() and cursor.is_symlink():
            raise VideoPipelineError(f"refusing symlinked output directory: {cursor}")
        if (cursor / "project.manifest.json").is_file():
            break
        cursor = cursor.parent
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.is_symlink():
        raise VideoPipelineError(f"refusing to replace symbolic link: {path}")
    fd, temporary = tempfile.mkstemp(prefix=".uf-video-", dir=path.parent)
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


def _boxes(data: bytes, start: int = 0, end: int | None = None) -> list[dict[str, Any]]:
    end = len(data) if end is None else end
    if start < 0 or end > len(data) or start > end:
        raise VideoPipelineError("MP4 box parser received invalid bounds")
    result = []
    cursor = start
    while cursor < end:
        if end - cursor < 8:
            raise VideoPipelineError("truncated MP4 box header")
        size32 = struct.unpack_from(">I", data, cursor)[0]
        kind = data[cursor + 4:cursor + 8]
        header_size = 8
        if size32 == 1:
            if end - cursor < 16:
                raise VideoPipelineError("truncated extended MP4 box header")
            size = struct.unpack_from(">Q", data, cursor + 8)[0]
            header_size = 16
        elif size32 == 0:
            size = end - cursor
        else:
            size = size32
        if size < header_size or size > end - cursor:
            raise VideoPipelineError(f"invalid MP4 box size for {kind!r}")
        result.append({
            "type": kind,
            "start": cursor,
            "size": size,
            "header_size": header_size,
            "payload_start": cursor + header_size,
            "end": cursor + size,
        })
        cursor += size
    if cursor != end:
        raise VideoPipelineError("MP4 boxes do not fill their parent container")
    return result


def _children(data: bytes, box: dict[str, Any]) -> list[dict[str, Any]]:
    if box["type"] not in _CONTAINER_BOXES:
        return []
    start = box["payload_start"]
    if box["type"] == b"meta":
        start += 4
    return _boxes(data, start, box["end"])


def _one(children: list[dict[str, Any]], kind: bytes, required: bool = True) -> dict[str, Any] | None:
    found = [item for item in children if item["type"] == kind]
    if len(found) > 1:
        raise VideoPipelineError(f"duplicate MP4 {kind.decode('ascii', 'replace')} box")
    if not found:
        if required:
            raise VideoPipelineError(f"required MP4 {kind.decode('ascii', 'replace')} box is missing")
        return None
    return found[0]


def _parse_mvhd(data: bytes, box: dict[str, Any]) -> dict[str, Any]:
    payload = data[box["payload_start"]:box["end"]]
    if len(payload) < 20:
        raise VideoPipelineError("mvhd box is truncated")
    version = payload[0]
    if version == 0:
        timescale = struct.unpack_from(">I", payload, 12)[0]
        duration = struct.unpack_from(">I", payload, 16)[0]
    elif version == 1:
        if len(payload) < 32:
            raise VideoPipelineError("version 1 mvhd box is truncated")
        timescale = struct.unpack_from(">I", payload, 20)[0]
        duration = struct.unpack_from(">Q", payload, 24)[0]
    else:
        raise VideoPipelineError("unsupported mvhd version")
    if timescale == 0:
        raise VideoPipelineError("movie timescale must be non-zero")
    return {"timescale": timescale, "duration_units": duration, "duration_seconds": round(duration / timescale, 9)}


def _parse_mdhd(data: bytes, box: dict[str, Any]) -> dict[str, Any]:
    payload = data[box["payload_start"]:box["end"]]
    if len(payload) < 20:
        raise VideoPipelineError("mdhd box is truncated")
    version = payload[0]
    if version == 0:
        timescale = struct.unpack_from(">I", payload, 12)[0]
        duration = struct.unpack_from(">I", payload, 16)[0]
    elif version == 1:
        if len(payload) < 32:
            raise VideoPipelineError("version 1 mdhd box is truncated")
        timescale = struct.unpack_from(">I", payload, 20)[0]
        duration = struct.unpack_from(">Q", payload, 24)[0]
    else:
        raise VideoPipelineError("unsupported mdhd version")
    if timescale == 0:
        raise VideoPipelineError("media timescale must be non-zero")
    return {"timescale": timescale, "duration_units": duration, "duration_seconds": round(duration / timescale, 9)}


def _parse_handler(data: bytes, box: dict[str, Any]) -> str:
    payload = data[box["payload_start"]:box["end"]]
    if len(payload) < 12:
        raise VideoPipelineError("hdlr box is truncated")
    try:
        return payload[8:12].decode("ascii")
    except UnicodeDecodeError as exc:
        raise VideoPipelineError("hdlr handler type is not ASCII") from exc


def _parse_sample_description(data: bytes, box: dict[str, Any]) -> list[str]:
    payload = data[box["payload_start"]:box["end"]]
    if len(payload) < 8:
        raise VideoPipelineError("stsd box is truncated")
    count = struct.unpack_from(">I", payload, 4)[0]
    cursor = box["payload_start"] + 8
    codecs = []
    for _ in range(count):
        if cursor + 8 > box["end"]:
            raise VideoPipelineError("stsd sample entry header is truncated")
        size = struct.unpack_from(">I", data, cursor)[0]
        codec = data[cursor + 4:cursor + 8]
        if size < 8 or cursor + size > box["end"]:
            raise VideoPipelineError("stsd sample entry size is invalid")
        try:
            codecs.append(codec.decode("ascii"))
        except UnicodeDecodeError as exc:
            raise VideoPipelineError("sample entry codec tag is not ASCII") from exc
        cursor += size
    if cursor != box["end"]:
        raise VideoPipelineError("stsd sample entries do not fill the box")
    if count == 0:
        raise VideoPipelineError("stsd has no sample descriptions")
    return codecs


def _parse_stsz(data: bytes, box: dict[str, Any]) -> dict[str, int]:
    payload = data[box["payload_start"]:box["end"]]
    if len(payload) < 12:
        raise VideoPipelineError("stsz box is truncated")
    sample_size, count = struct.unpack_from(">II", payload, 4)
    if count > 1_000_000:
        raise VideoPipelineError("stsz sample count exceeds one million entries")
    expected = 12 if sample_size else 12 + count * 4
    if len(payload) != expected:
        raise VideoPipelineError("stsz sample-size table length does not match its count")
    if sample_size:
        sample_payload_bytes = sample_size * count
    else:
        sizes = struct.iter_unpack(">I", payload[12:]) if count else ()
        sample_payload_bytes = sum(item[0] for item in sizes)
    if sample_payload_bytes > _MAX_VIDEO_BYTES:
        raise VideoPipelineError("declared sample payload exceeds MP4 parser bounds")
    return {
        "sample_count": count,
        "constant_sample_size": sample_size,
        "sample_payload_bytes": sample_payload_bytes,
    }


def _parse_stts(data: bytes, box: dict[str, Any]) -> dict[str, Any]:
    payload = data[box["payload_start"]:box["end"]]
    if len(payload) < 8:
        raise VideoPipelineError("stts box is truncated")
    entry_count = struct.unpack_from(">I", payload, 4)[0]
    if len(payload) != 8 + entry_count * 8:
        raise VideoPipelineError("stts timing table length does not match its entry count")
    sample_count = 0
    duration_units = 0
    for index in range(entry_count):
        count, delta = struct.unpack_from(">II", payload, 8 + index * 8)
        if count == 0 or delta == 0:
            raise VideoPipelineError("stts entries must have positive sample counts and deltas")
        sample_count += count
        duration_units += count * delta
        if sample_count > 10_000_000 or duration_units > 2**64 - 1:
            raise VideoPipelineError("stts aggregate sample count or duration exceeds parser bounds")
    return {"sample_count": sample_count, "duration_units": duration_units, "entry_count": entry_count}


def _parse_track(data: bytes, trak: dict[str, Any], index: int) -> dict[str, Any]:
    trak_children = _children(data, trak)
    mdia = _one(trak_children, b"mdia")
    mdia_children = _children(data, mdia)
    handler = _parse_handler(data, _one(mdia_children, b"hdlr"))
    media_header = _parse_mdhd(data, _one(mdia_children, b"mdhd"))
    minf = _one(mdia_children, b"minf")
    stbl = _one(_children(data, minf), b"stbl")
    sample_boxes = _children(data, stbl)
    stsd = _one(sample_boxes, b"stsd")
    stsz = _one(sample_boxes, b"stsz")
    codecs = _parse_sample_description(data, stsd)
    samples = _parse_stsz(data, stsz)
    timing = _parse_stts(data, _one(sample_boxes, b"stts"))
    if timing["sample_count"] != samples["sample_count"]:
        raise VideoPipelineError("stts and stsz sample counts disagree")
    if timing["duration_units"] != media_header["duration_units"]:
        raise VideoPipelineError("stts aggregate duration does not match mdhd duration")
    return {
        "track_index": index,
        "handler_type": handler,
        "media_timescale": media_header["timescale"],
        "media_duration_seconds": media_header["duration_seconds"],
        "sample_count": samples["sample_count"],
        "sample_payload_bytes": samples["sample_payload_bytes"],
        "timing_table_entries": timing["entry_count"],
        "sample_duration_units": timing["duration_units"],
        "constant_sample_size": samples["constant_sample_size"],
        "sample_entry_codecs": codecs,
    }


def inspect_mp4(data: bytes) -> dict[str, Any]:
    """Parse bounded ISO-BMFF metadata without decoding any media samples."""
    if not data or len(data) > _MAX_VIDEO_BYTES:
        raise VideoPipelineError("MP4 must contain 1..100 MB")
    top = _boxes(data)
    ftyp = _one(top, b"ftyp")
    if ftyp["size"] < 16:
        raise VideoPipelineError("ftyp box is too short")
    brand = data[ftyp["payload_start"]:ftyp["payload_start"] + 4]
    moov = _one(top, b"moov")
    mdat = _one(top, b"mdat")
    moov_children = _children(data, moov)
    movie_header = _parse_mvhd(data, _one(moov_children, b"mvhd"))
    track_boxes = [item for item in moov_children if item["type"] == b"trak"]
    if not 1 <= len(track_boxes) <= 32:
        raise VideoPipelineError("MP4 must contain 1..32 tracks")
    tracks = [_parse_track(data, item, index + 1) for index, item in enumerate(track_boxes)]
    if not any(track["handler_type"] == "vide" for track in tracks):
        raise VideoPipelineError("MP4 has no declared video track")
    declared_sample_bytes = sum(track["sample_payload_bytes"] for track in tracks)
    mdat_payload_bytes = mdat["size"] - mdat["header_size"]
    if declared_sample_bytes > mdat_payload_bytes:
        raise VideoPipelineError("declared sample payload exceeds the MP4 mdat payload")
    if movie_header["duration_seconds"] < 0:
        raise VideoPipelineError("MP4 movie duration is invalid")
    return {
        "container": "ISO-BMFF/MP4",
        "major_brand": brand.decode("ascii", "replace"),
        "movie_timescale": movie_header["timescale"],
        "duration_seconds": movie_header["duration_seconds"],
        "track_count": len(tracks),
        "tracks": tracks,
        "file_size_bytes": len(data),
        "top_level_boxes": [item["type"].decode("ascii", "replace") for item in top],
        "mdat_payload_bytes": mdat_payload_bytes,
        "declared_sample_payload_bytes": declared_sample_bytes,
        "media_decoded": False,
    }


def probe_mp4_video(workspace: Path, video_path: Path, authorization: dict[str, Any]) -> dict[str, Any]:
    """Run M27's bounded container signature check and produce an independently parsed MP4 report."""
    root = workspace.expanduser().resolve()
    manifest_path = root / "project.manifest.json"
    if not root.is_dir() or not manifest_path.is_file() or manifest_path.is_symlink():
        raise VideoPipelineError("F14 workspace or regular project manifest is missing")
    try:
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise VideoPipelineError("F14 project manifest is unreadable") from exc
    if (not isinstance(manifest, dict) or manifest.get("factory_adapter") != "family-template-v1"
            or manifest.get("product_families") != ["F14"] or manifest.get("execution_authorized") is not False):
        raise VideoPipelineError("video probe requires an execution-locked F14 workspace")
    mission_id = manifest.get("project_id")
    required = {"approved", "mission_id", "operation", "engine_ids", "authorization_id"}
    if (not isinstance(authorization, dict) or set(authorization) != required
            or authorization.get("approved") is not True or authorization.get("mission_id") != mission_id
            or authorization.get("operation") != "PROBE_MP4_VIDEO"
            or authorization.get("engine_ids") != ["M27"]
            or not isinstance(authorization.get("authorization_id"), str)
            or not authorization["authorization_id"].strip() or len(authorization["authorization_id"]) > 128):
        raise VideoPipelineError("authorization must bind PROBE_MP4_VIDEO to M27")

    source = video_path.expanduser().absolute()
    cursor = source
    while cursor != cursor.parent:
        if cursor.is_symlink():
            raise VideoPipelineError(f"video input path traverses a symbolic link: {cursor}")
        cursor = cursor.parent
    if not source.is_file():
        raise VideoPipelineError("video input must be a regular file")
    if source.stat().st_size > _MAX_VIDEO_BYTES:
        raise VideoPipelineError("video input exceeds 100 MB")
    data = source.read_bytes()
    parsed = inspect_mp4(data)
    try:
        engine_receipt = execute_engine("M27", mission_id, {
            "video_base64": base64.b64encode(data).decode("ascii"),
        }, {
            "approved": True, "mission_id": mission_id,
            "engine_ids": ["M27"], "authorization_id": authorization["authorization_id"],
        })
    except EngineExecutionError as exc:
        raise VideoPipelineError(f"M27 MP4 container preflight failed: {exc}") from exc
    report = {
        "schema_version": "1.0", "mission_id": mission_id,
        "operation": "F14_MP4_CONTAINER_PROBE",
        "authorization_id": authorization["authorization_id"],
        "result": "PASS",
        "m27_receipt_sha256": engine_receipt["receipt_sha256"],
        "video_sha256": hashlib.sha256(data).hexdigest(),
        "metadata": parsed,
        "limitations": [
            "This operation parses ISO-BMFF structural metadata; it does not decode or render frames.",
            "Codec tags are declared sample-entry identifiers; decoder support or stream validity is not established.",
            "Audio/video synchronization, colorimetry, HDR metadata and perceptual quality are not assessed.",
            "WebM/Matroska is not accepted by this MP4-specific parser.",
        ],
    }
    report["receipt_sha256"] = hashlib.sha256(_canonical(report)).hexdigest()
    report_bytes = json.dumps(report, ensure_ascii=False, sort_keys=True, indent=2).encode("utf-8") + b"\n"
    artifact_path = root / "artifacts" / "media" / "mp4-probe.json"
    _atomic_write(artifact_path, report_bytes)
    receipt = {
        "schema_version": "1.0", "mission_id": mission_id,
        "operation": "F14_MP4_CONTAINER_PROBE",
        "authorization_id": authorization["authorization_id"],
        "result": "PASS",
        "video_sha256": hashlib.sha256(data).hexdigest(),
        "metadata": parsed,
        "m27_receipt_sha256": engine_receipt["receipt_sha256"],
        "artifact": {
            "path": "artifacts/media/mp4-probe.json",
            "size_bytes": len(report_bytes),
            "sha256": hashlib.sha256(report_bytes).hexdigest(),
        },
        "limitations": report["limitations"],
    }
    receipt["receipt_sha256"] = hashlib.sha256(_canonical(receipt)).hexdigest()
    _atomic_write(root / "evidence" / "video-probe-receipt.json", json.dumps(receipt, ensure_ascii=False, indent=2).encode("utf-8") + b"\n")
    return receipt
