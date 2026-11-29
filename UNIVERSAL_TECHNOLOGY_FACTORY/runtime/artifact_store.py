"""Mission-scoped, hash-verified artifact lifecycle operations for M06."""
from __future__ import annotations

import base64
import hashlib
import json
import os
import re
import shutil
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


class ArtifactStoreError(ValueError):
    pass


def _canonical(value: Any) -> bytes:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False).encode("utf-8")


def _sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _safe_id(value: Any, field: str) -> str:
    if not isinstance(value, str) or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]{0,95}", value):
        raise ArtifactStoreError(f"{field} must be a bounded safe identifier")
    return value


def _safe_name(value: Any) -> str:
    if not isinstance(value, str) or not value or len(value) > 180 or value.startswith("/") or "\\" in value:
        raise ArtifactStoreError("artifact name must be a bounded relative path")
    parts = value.split("/")
    if any(part in {"", ".", ".."} for part in parts):
        raise ArtifactStoreError("artifact name contains an unsafe path segment")
    if not re.fullmatch(r"[A-Za-z0-9._/-]+", value):
        raise ArtifactStoreError("artifact name contains unsupported characters")
    return value


def _root() -> Path:
    configured = os.environ.get("UF_ARTIFACT_STORE_ROOT")
    if not configured:
        raise ArtifactStoreError("UF_ARTIFACT_STORE_ROOT must be configured for lifecycle operations")
    root = Path(configured)
    root.mkdir(parents=True, exist_ok=True)
    if root.is_symlink() or not root.is_dir():
        raise ArtifactStoreError("artifact store root must be a real directory")
    return root.resolve()


def _ensure_real_directory(path: Path) -> Path:
    if path.is_symlink():
        raise ArtifactStoreError(f"symlink directory rejected: {path}")
    path.mkdir(parents=True, exist_ok=True)
    if path.is_symlink() or not path.is_dir():
        raise ArtifactStoreError(f"artifact directory is not a real directory: {path}")
    return path


def _atomic_write(path: Path, data: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.parent.is_symlink() or path.exists() or path.is_symlink():
        raise ArtifactStoreError(f"refusing overwrite or symlink at {path}")
    temp = path.with_name(path.name + ".tmp")
    if temp.exists() or temp.is_symlink():
        raise ArtifactStoreError("temporary artifact path already exists")
    with temp.open("xb") as stream:
        stream.write(data)
        stream.flush()
        os.fsync(stream.fileno())
    os.replace(temp, path)


def _load_manifest(root: Path, store_id: str, mission_id: str) -> tuple[dict[str, Any], Path]:
    stores_dir = _ensure_real_directory(root / "stores")
    store_dir = stores_dir / store_id
    manifest_path = store_dir / "manifest.json"
    if store_dir.is_symlink() or manifest_path.is_symlink() or not manifest_path.is_file():
        raise ArtifactStoreError("artifact store manifest is missing or unsafe")
    raw = manifest_path.read_bytes()
    manifest = json.loads(raw.decode("utf-8"))
    if manifest.get("schema_version") != "1.0" or manifest.get("store_id") != store_id or manifest.get("mission_id") != mission_id:
        raise ArtifactStoreError("artifact manifest identity mismatch")
    if _sha(_canonical({key: value for key, value in manifest.items() if key != "manifest_sha256"})) != manifest.get("manifest_sha256"):
        raise ArtifactStoreError("artifact manifest SHA-256 mismatch")
    return manifest, store_dir


def _verify_files(store_dir: Path, manifest: dict[str, Any]) -> list[dict[str, Any]]:
    checks = []
    for item in manifest["artifacts"]:
        name = _safe_name(item["name"])
        path = store_dir / name
        if path.is_symlink() or not path.is_file():
            checks.append({"name": name, "status": "MISSING_OR_UNSAFE"})
            continue
        data = path.read_bytes()
        status = "PASS" if len(data) == item["size_bytes"] and _sha(data) == item["sha256"] else "HASH_OR_SIZE_MISMATCH"
        checks.append({"name": name, "status": status, "size_bytes": len(data), "sha256": _sha(data)})
    return checks


def execute_artifact_lifecycle(payload: dict[str, Any], mission_id: str, authorization: Any) -> dict[str, Any]:
    operation = payload.get("operation")
    root = _root()
    store_id = _safe_id(payload.get("store_id"), "store_id")
    if not isinstance(authorization, dict) or authorization.get("mission_id") != mission_id:
        raise ArtifactStoreError("artifact lifecycle authorization mission mismatch")
    auth_id = authorization.get("authorization_id")
    if not isinstance(auth_id, str) or not auth_id:
        raise ArtifactStoreError("artifact lifecycle authorization_id is required")

    store_dir = root / "stores" / store_id
    tombstone_path = root / "tombstones" / f"{store_id}.json"

    if operation == "STORE_ARTIFACTS":
        if store_dir.exists() or store_dir.is_symlink():
            raise ArtifactStoreError("store_id already exists; overwrite is forbidden")
        artifacts = payload.get("artifacts")
        if not isinstance(artifacts, list) or not artifacts or len(artifacts) > 256:
            raise ArtifactStoreError("STORE_ARTIFACTS requires 1..256 artifacts")
        records = []
        total = 0
        for item in artifacts:
            if not isinstance(item, dict) or set(item) != {"name", "content_base64", "sha256"}:
                raise ArtifactStoreError("artifact entries require name, content_base64 and sha256")
            name = _safe_name(item["name"])
            data = base64.b64decode(item["content_base64"], validate=True)
            if len(data) > 64 * 1024 * 1024 or _sha(data) != item["sha256"]:
                raise ArtifactStoreError(f"artifact content hash or size invalid: {name}")
            total += len(data)
            if total > 128 * 1024 * 1024:
                raise ArtifactStoreError("artifact store request exceeds 128 MiB")
            records.append({"name": name, "size_bytes": len(data), "sha256": _sha(data), "_bytes": data})
        if len({item["name"] for item in records}) != len(records):
            raise ArtifactStoreError("duplicate artifact names are forbidden")
        stores_dir = _ensure_real_directory(root / "stores")
        store_dir = stores_dir / store_id
        store_dir.mkdir(parents=False, exist_ok=False)
        try:
            for item in records:
                _atomic_write(store_dir / item["name"], item["_bytes"])
            manifest = {
                "schema_version": "1.0",
                "store_id": store_id,
                "mission_id": mission_id,
                "authorization_id": auth_id,
                "created_at": datetime.now(timezone.utc).isoformat(),
                "artifacts": [{key: value for key, value in item.items() if key != "_bytes"} for item in records],
            }
            manifest["manifest_sha256"] = _sha(_canonical(manifest))
            _atomic_write(store_dir / "manifest.json", _canonical(manifest))
        except Exception:
            shutil.rmtree(store_dir, ignore_errors=True)
            raise
        return {
            "operation": operation, "lifecycle_status": "STORED", "store_id": store_id,
            "artifact_count": len(records), "total_size_bytes": total,
            "manifest_sha256": manifest["manifest_sha256"],
            "artifacts": manifest["artifacts"],
        }

    manifest, loaded_store_dir = _load_manifest(root, store_id, mission_id)
    if operation == "VERIFY_ARTIFACTS":
        checks = _verify_files(loaded_store_dir, manifest)
        passed = all(item["status"] == "PASS" for item in checks)
        return {
            "operation": operation, "lifecycle_status": "VERIFIED" if passed else "INTEGRITY_FAILURE",
            "store_id": store_id, "manifest_sha256": manifest["manifest_sha256"],
            "integrity_status": "PASS" if passed else "FAIL", "checks": checks,
        }

    if operation == "LIST_ARTIFACTS":
        return {
            "operation": operation, "lifecycle_status": "LISTED", "store_id": store_id,
            "tombstoned": tombstone_path.is_file(), "manifest_sha256": manifest["manifest_sha256"],
            "artifacts": manifest["artifacts"],
        }

    if operation == "RESTORE_ARTIFACTS":
        restore_id = _safe_id(payload.get("restore_id"), "restore_id")
        checks = _verify_files(loaded_store_dir, manifest)
        if not all(item["status"] == "PASS" for item in checks):
            raise ArtifactStoreError("restore denied because source integrity verification failed")
        restores_dir = _ensure_real_directory(root / "restores")
        restore_store_dir = _ensure_real_directory(restores_dir / store_id)
        restore_dir = restore_store_dir / restore_id
        if restore_dir.exists() or restore_dir.is_symlink():
            raise ArtifactStoreError("restore_id already exists; overwrite is forbidden")
        restore_dir.mkdir(parents=True, exist_ok=False)
        restored = []
        try:
            for item in manifest["artifacts"]:
                name = _safe_name(item["name"])
                data = (loaded_store_dir / name).read_bytes()
                _atomic_write(restore_dir / name, data)
                restored.append({"name": name, "sha256": _sha(data), "size_bytes": len(data)})
        except Exception:
            shutil.rmtree(restore_dir, ignore_errors=True)
            raise
        return {
            "operation": operation, "lifecycle_status": "RESTORED", "store_id": store_id,
            "restore_id": restore_id, "artifact_count": len(restored), "artifacts": restored,
        }

    if operation == "TOMBSTONE_ARTIFACTS":
        reason = payload.get("reason")
        if not isinstance(reason, str) or not reason.strip() or len(reason) > 500:
            raise ArtifactStoreError("tombstone reason is required and bounded")
        tombstones_dir = _ensure_real_directory(root / "tombstones")
        tombstone_path = tombstones_dir / f"{store_id}.json"
        if tombstone_path.exists() or tombstone_path.is_symlink():
            raise ArtifactStoreError("artifact store is already tombstoned")
        tombstone = {
            "schema_version": "1.0", "store_id": store_id, "mission_id": mission_id,
            "authorization_id": auth_id, "reason": reason.strip(),
            "tombstoned_at": datetime.now(timezone.utc).isoformat(),
            "manifest_sha256": manifest["manifest_sha256"],
        }
        tombstone["tombstone_sha256"] = _sha(_canonical(tombstone))
        tombstones_dir = _ensure_real_directory(root / "tombstones")
        tombstone_path = tombstones_dir / f"{store_id}.json"
        _atomic_write(tombstone_path, _canonical(tombstone))
        return {"operation": operation, "lifecycle_status": "TOMBSTONED", "store_id": store_id, "tombstone_sha256": tombstone["tombstone_sha256"]}

    if operation == "PURGE_ARTIFACTS":
        permissions = authorization.get("permissions", [])
        if payload.get("force") is not True or "ARTIFACT_PURGE" not in permissions:
            raise ArtifactStoreError("physical purge requires force=true and ARTIFACT_PURGE permission")
        if not tombstone_path.is_file() or tombstone_path.is_symlink():
            raise ArtifactStoreError("physical purge requires an existing tombstone")
        tombstone = json.loads(tombstone_path.read_text(encoding="utf-8"))
        if tombstone.get("mission_id") != mission_id or tombstone.get("manifest_sha256") != manifest["manifest_sha256"]:
            raise ArtifactStoreError("tombstone identity or manifest binding mismatch")
        expected_tombstone_sha = _sha(_canonical({key: value for key, value in tombstone.items() if key != "tombstone_sha256"}))
        if expected_tombstone_sha != tombstone.get("tombstone_sha256"):
            raise ArtifactStoreError("tombstone SHA-256 mismatch")
        shutil.rmtree(loaded_store_dir)
        restore_parent = root / "restores"
        if restore_parent.exists():
            if restore_parent.is_symlink() or (restore_parent / store_id).is_symlink():
                raise ArtifactStoreError("restore directory symlink rejected during purge")
            shutil.rmtree(restore_parent / store_id, ignore_errors=True)
        return {
            "operation": operation, "lifecycle_status": "PURGED", "store_id": store_id,
            "manifest_sha256": manifest["manifest_sha256"], "tombstone_sha256": tombstone["tombstone_sha256"],
        }

    raise ArtifactStoreError("unsupported artifact lifecycle operation")
