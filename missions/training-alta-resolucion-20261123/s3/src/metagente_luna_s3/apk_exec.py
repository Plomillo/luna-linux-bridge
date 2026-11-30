"""Minimal APK ZIP inventory capability for source case INF-0065."""
from __future__ import annotations

import hashlib
import io
import zipfile

_REQUIRED = ("AndroidManifest.xml", "resources.arsc", "classes.dex")
def inventory(entries: list[dict]) -> dict:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", compression=zipfile.ZIP_STORED) as archive:
        for entry in entries:
            info = zipfile.ZipInfo(entry["name"], (2020, 1, 1, 0, 0, 0))
            archive.writestr(info, bytes.fromhex(entry["data_hex"]))
    raw = buffer.getvalue()
    try:
        with zipfile.ZipFile(io.BytesIO(raw)) as archive:
            names = [item.filename for item in archive.infolist()]
            bad = archive.testzip()
        present = [name for name in _REQUIRED if name in names]
        missing = [name for name in _REQUIRED if name not in names]
        return {"zip_valid": bad is None, "members": names, "entry_count": len(names), "required_present": present, "missing_required": missing, "crc_error_member": bad, "archive_sha256": hashlib.sha256(raw).hexdigest(), "inventory_only": True}
    except (zipfile.BadZipFile, OSError, ValueError) as exc:
        return {"zip_valid": False, "members": [], "entry_count": 0, "required_present": [], "missing_required": list(_REQUIRED), "crc_error_member": None, "archive_sha256": hashlib.sha256(raw).hexdigest(), "error": type(exc).__name__, "inventory_only": True}
