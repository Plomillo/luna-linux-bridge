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


def signature_oracle(arguments: dict, observed: dict) -> dict:
    """Independent second-pass JAR-v1 verification; test certificate is not a trust anchor."""
    import subprocess
    import tempfile
    import zipfile
    from pathlib import Path

    from cryptography import x509
    from cryptography.hazmat.primitives import hashes

    try:
        case_id = arguments["case_id"]
        variant = arguments["variant"]
        apk_bytes = bytes.fromhex(observed["apk_hex"])
        certificate = x509.load_der_x509_certificate(bytes.fromhex(observed["certificate_der_hex"]))
        with tempfile.TemporaryDirectory(prefix="c05-apk-signature-oracle-") as directory:
            root = Path(directory)
            apk = root / "candidate.apk"
            apk.write_bytes(apk_bytes)
            result = subprocess.run(
                ["jarsigner", "-verify", "-verbose", "-certs", str(apk)],
                capture_output=True, text=True, timeout=20, check=False,
            )
            output = (result.stdout + "\n" + result.stderr).lower()
            verified = result.returncode == 0 and "jar verified." in output and "jar is unsigned" not in output
            changed = root / "changed.apk"
            with zipfile.ZipFile(apk, "r") as source, zipfile.ZipFile(changed, "w", compression=zipfile.ZIP_STORED) as target:
                modified = False
                for info in source.infolist():
                    data = source.read(info.filename)
                    if info.filename == "classes.dex" and not modified:
                        data = (bytes([data[0] ^ 1]) + data[1:]) if data else b"\x00"
                        modified = True
                    clone = zipfile.ZipInfo(info.filename, (2020, 1, 1, 0, 0, 0))
                    clone.compress_type = zipfile.ZIP_STORED
                    target.writestr(clone, data)
            changed_result = subprocess.run(
                ["jarsigner", "-verify", "-verbose", "-certs", str(changed)],
                capture_output=True, text=True, timeout=20, check=False,
            )
            changed_output = (changed_result.stdout + "\n" + changed_result.stderr).lower()
            changed_verified = changed_result.returncode == 0 and "jar verified." in changed_output and "jar is unsigned" not in changed_output
        expected_valid = variant != "negative"
        ok = (
            observed.get("case_id") == case_id == "MGL5-INF-0066"
            and observed.get("variant") == variant
            and observed.get("signing_scheme") == "JAR_V1"
            and verified is expected_valid
            and observed.get("signature_valid") is expected_valid
            and observed.get("original_signature_valid") is True
            and observed.get("altered_bytes_rejected") is (not changed_verified)
            and changed_verified is False
            and observed.get("private_key_exposed") is False
            and observed.get("test_key_only") is True
            and observed.get("trust_status") == "SELF_SIGNED_TEST_CERTIFICATE_NOT_TRUSTED"
            and observed.get("certificate_sha256") == certificate.fingerprint(hashes.SHA256()).hex()
            and observed.get("apk_sha256") == hashlib.sha256(apk_bytes).hexdigest()
        )
        return {"ok": ok, "method": "independent-jarsigner-second-pass-and-X509-fingerprint", "verified": verified,
                "tampered_verified": changed_verified, "trust_decision": "NOT_EVALUATED"}
    except (KeyError, TypeError, ValueError, OSError, subprocess.SubprocessError):
        return {"ok": False, "method": "independent-jarsigner-second-pass-and-X509-fingerprint"}
