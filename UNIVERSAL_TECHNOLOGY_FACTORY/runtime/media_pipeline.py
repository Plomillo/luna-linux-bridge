"""F14 media pipelines for bounded PPM transformations and PCM WAV normalization."""
from __future__ import annotations

import base64
import hashlib
import json
import os
import re
import tempfile
from pathlib import Path
from typing import Any


class MediaPipelineError(ValueError):
    """Raised when a media operation fails its scope, authorization or format checks."""


def _canonical(value: Any) -> bytes:
    return json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(",", ":"), allow_nan=False).encode("utf-8")


def _atomic_write(path: Path, payload: bytes) -> None:
    cursor = path.parent
    while cursor != cursor.parent:
        if cursor.exists() and cursor.is_symlink():
            raise MediaPipelineError(f"refusing symlinked output directory: {cursor}")
        cursor = cursor.parent
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.is_symlink():
        raise MediaPipelineError(f"refusing to replace symbolic link: {path}")
    fd, temporary = tempfile.mkstemp(prefix=".uf-media-", dir=path.parent)
    try:
        with os.fdopen(fd, "wb") as stream:
            stream.write(payload)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, path)
    except Exception:
        try:
            os.unlink(temporary)
        except FileNotFoundError:
            pass
        raise


def _authorize(workspace: Path, authorization: Any, engine_id: str, operation: str) -> tuple[dict[str, Any], str]:
    manifest_path = workspace / "project.manifest.json"
    if not manifest_path.is_file() or manifest_path.is_symlink():
        raise MediaPipelineError("F14 project manifest is missing or unsafe")
    try:
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise MediaPipelineError("F14 project manifest is unreadable") from exc
    if (not isinstance(manifest, dict) or manifest.get("factory_adapter") != "family-template-v1"
            or manifest.get("product_families") != ["F14"]
            or manifest.get("execution_authorized") is not False):
        raise MediaPipelineError("media pipeline requires an execution-locked F14 workspace")
    required = {"approved", "mission_id", "operation", "engine_ids", "authorization_id"}
    if (not isinstance(authorization, dict) or set(authorization) != required
            or authorization.get("approved") is not True
            or authorization.get("mission_id") != manifest.get("project_id")
            or authorization.get("operation") != operation
            or authorization.get("engine_ids") != [engine_id]
            or not isinstance(authorization.get("authorization_id"), str)
            or not authorization["authorization_id"].strip()
            or len(authorization["authorization_id"]) > 128):
        raise MediaPipelineError(f"authorization must exactly bind {operation} and {engine_id} to this mission")
    return manifest, authorization["authorization_id"]


def transform_ppm_image(workspace: Path, image_path: Path, transform: str, authorization: dict[str, Any]) -> dict[str, Any]:
    """Apply a real M25 P6 PPM pixel transformation and publish the transformed image."""
    root = workspace.expanduser().resolve()
    if not root.is_dir():
        raise MediaPipelineError("workspace directory is missing")
    manifest, authorization_id = _authorize(root, authorization, "M25", "TRANSFORM_IMAGE")
    if transform not in {"flip_horizontal", "flip_vertical", "rotate_90_cw"}:
        raise MediaPipelineError("unsupported PPM transform")
    source = image_path.expanduser()
    if source.is_symlink() or not source.is_file():
        raise MediaPipelineError("image source must be a regular non-symlink file")
    raw = source.read_bytes()
    if not raw or len(raw) > 50_000_000:
        raise MediaPipelineError("image source exceeds the M25 50 MB limit")
    from runtime.engine_execution import execute_engine, EngineExecutionError
    try:
        engine_receipt = execute_engine("M25", manifest["project_id"], {
            "image_base64": base64.b64encode(raw).decode("ascii"),
            "transform": transform,
        }, {
            "approved": True, "mission_id": manifest["project_id"],
            "engine_ids": ["M25"], "authorization_id": authorization_id,
        })
    except EngineExecutionError as exc:
        raise MediaPipelineError(f"M25 image transformation failed: {exc}") from exc
    result = engine_receipt["result"]
    if result.get("image_transformed") is not True or result.get("inspection_status") != "PASS":
        raise MediaPipelineError("M25 did not produce a verified transformed image")
    try:
        output = base64.b64decode(result["image_base64"], validate=True)
    except (KeyError, ValueError, TypeError) as exc:
        raise MediaPipelineError("M25 returned an invalid image artifact") from exc
    if hashlib.sha256(output).hexdigest() != result.get("output_sha256"):
        raise MediaPipelineError("M25 output hash mismatch")
    stem = source.stem
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,79}", stem):
        raise MediaPipelineError("image source filename must have a safe 1..80 character stem")
    relative = f"artifacts/media/{stem}-{transform}.ppm"
    artifact = root / relative
    _atomic_write(artifact, output)
    receipt = {
        "schema_version": "1.0", "mission_id": manifest["project_id"],
        "operation": "F14_PPM_PIXEL_TRANSFORMATION", "authorization_id": authorization_id,\n        "result": "PASS",
        "engine_id": "M25", "engine_receipt_sha256": engine_receipt["receipt_sha256"],
        "transform": transform, "source_sha256": hashlib.sha256(raw).hexdigest(),
        "artifact": {"path": relative, "size_bytes": len(output), "sha256": hashlib.sha256(output).hexdigest()},
        "width": result["width"], "height": result["height"],
        "limitations": ["Only binary P6 PPM with maxval 255 is transformed.", "PNG/JPEG are inspected by M25 but not transformed by this pipeline.", "No color-management or perceptual-quality assessment is performed."],
    }
    receipt["receipt_sha256"] = hashlib.sha256(_canonical(receipt)).hexdigest()
    _atomic_write(root / "evidence" / "image-transform-receipt.json", json.dumps(receipt, ensure_ascii=False, indent=2).encode("utf-8") + b"\n")
    return receipt


def normalize_wav_audio(workspace: Path, audio_path: Path, target_peak: float, authorization: dict[str, Any]) -> dict[str, Any]:
    """Normalize uncompressed PCM WAV peak using M26 and re-inspect the generated WAV."""
    root = workspace.expanduser().resolve()
    if not root.is_dir():
        raise MediaPipelineError("workspace directory is missing")
    manifest, authorization_id = _authorize(root, authorization, "M26", "NORMALIZE_AUDIO")
    if isinstance(target_peak, bool) or not isinstance(target_peak, (int, float)) or not 0 < target_peak <= 1:
        raise MediaPipelineError("target_peak must be a number in (0, 1]")
    source = audio_path.expanduser()
    if source.is_symlink() or not source.is_file():
        raise MediaPipelineError("audio source must be a regular non-symlink file")
    raw = source.read_bytes()
    if not raw or len(raw) > 50_000_000:
        raise MediaPipelineError("audio source exceeds the M26 50 MB limit")
    from runtime.engine_execution import execute_engine, EngineExecutionError
    engine_authorization = {
        "approved": True, "mission_id": manifest["project_id"],
        "engine_ids": ["M26"], "authorization_id": authorization_id,
    }
    try:
        first = execute_engine("M26", manifest["project_id"], {
            "wav_base64": base64.b64encode(raw).decode("ascii"),
            "normalize_peak": True, "target_peak": target_peak,
        }, engine_authorization)
        normalized = base64.b64decode(first["result"]["normalized_wav_base64"], validate=True)
        second = execute_engine("M26", manifest["project_id"], {
            "wav_base64": base64.b64encode(normalized).decode("ascii"),
        }, engine_authorization)
    except (EngineExecutionError, KeyError, ValueError, TypeError) as exc:
        raise MediaPipelineError(f"M26 WAV normalization or post-transform inspection failed: {exc}") from exc
    if second["result"].get("audio_transformed") or second["result"].get("audio_rendered"):
        raise MediaPipelineError("post-transform inspection returned unexpected transformation status")
    stem = source.stem
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,79}", stem):
        raise MediaPipelineError("audio source filename must have a safe 1..80 character stem")
    relative = f"artifacts/media/{stem}-normalized.wav"
    artifact = root / relative
    _atomic_write(artifact, normalized)
    receipt = {
        "schema_version": "1.0", "mission_id": manifest["project_id"],
        "operation": "F14_PCM_WAV_PEAK_NORMALIZATION", "authorization_id": authorization_id,\n        "result": "PASS",
        "engine_id": "M26", "normalization_receipt_sha256": first["receipt_sha256"],
        "post_transform_inspection_receipt_sha256": second["receipt_sha256"],
        "source_sha256": hashlib.sha256(raw).hexdigest(),
        "artifact": {"path": relative, "size_bytes": len(normalized), "sha256": hashlib.sha256(normalized).hexdigest()},
        "target_peak": target_peak, "normalization_gain": first["result"]["normalization_gain"],
        "output_peak_normalized": second["result"]["peak_normalized"],
        "channels": second["result"]["channels"], "sample_rate_hz": second["result"]["sample_rate_hz"],
        "frame_count": second["result"]["frame_count"],
        "limitations": ["Only uncompressed PCM WAV is supported.", "Peak normalization does not provide loudness normalization or perceptual-quality analysis.", "Video rendering and codec transcoding are not implemented."],
    }
    receipt["receipt_sha256"] = hashlib.sha256(_canonical(receipt)).hexdigest()
    _atomic_write(root / "evidence" / "audio-normalization-receipt.json", json.dumps(receipt, ensure_ascii=False, indent=2).encode("utf-8") + b"\n")
    return receipt
