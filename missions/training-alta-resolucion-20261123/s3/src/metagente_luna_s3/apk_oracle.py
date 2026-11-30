"""Independent reference checks for the INF-0065 APK inventory output."""
from __future__ import annotations

import hashlib
import io
import zipfile

_REQUIRED = ("AndroidManifest.xml", "resources.arsc", "classes.dex")
def inventory_oracle(arguments: dict, observed: dict) -> dict:
    expected_names = [entry["name"] for entry in arguments["entries"]]
    expected_required = [name for name in _REQUIRED if name in expected_names]
    expected_missing = [name for name in _REQUIRED if name not in expected_names]
    try:
        buffer = io.BytesIO()
        with zipfile.ZipFile(buffer, "w", compression=zipfile.ZIP_STORED) as archive:
            for entry in arguments["entries"]:
                info = zipfile.ZipInfo(entry["name"], (2020, 1, 1, 0, 0, 0))
                archive.writestr(info, bytes.fromhex(entry["data_hex"]))
        digest = hashlib.sha256(buffer.getvalue()).hexdigest()
        ok = observed.get("zip_valid") is True and observed.get("members") == expected_names and observed.get("entry_count") == len(expected_names) and observed.get("required_present") == expected_required and observed.get("missing_required") == expected_missing and observed.get("archive_sha256") == digest and observed.get("inventory_only") is True
    except (KeyError, TypeError, ValueError, OSError):
        ok, digest = False, None
    return {"ok": ok, "expected": {"members": expected_names, "required_present": expected_required, "missing_required": expected_missing, "archive_sha256": digest}, "method": "independent ZIP construction and required APK-component inventory"}
