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


def verify_signature(case_id: str, variant: str, entries: list[dict]) -> dict:
    """Create and verify a synthetic APK using the Android-compatible JAR v1 signature scheme.

    The ephemeral self-signed certificate is a test fixture only. Its identity is
    deliberately not trusted or promoted to an authority.
    """
    import subprocess
    import tempfile
    from pathlib import Path

    from cryptography import x509
    from cryptography.hazmat.primitives import hashes

    if case_id != "MGL5-INF-0066" or variant not in {"normal", "negative", "boundary"}:
        raise ValueError("unsupported APK signature probe")
    if not isinstance(entries, list) or len(entries) < 2:
        raise ValueError("APK signature fixture requires manifest and classes.dex entries")
    names = [item.get("name") for item in entries]
    if len(names) != len(set(names)) or "AndroidManifest.xml" not in names or "classes.dex" not in names:
        raise ValueError("APK fixture must contain unique AndroidManifest.xml and classes.dex entries")
    for item in entries:
        name = item.get("name")
        if not isinstance(name, str) or name.startswith("/") or ".." in name.split("/") or name.startswith("META-INF/"):
            raise ValueError("unsafe or reserved APK entry name")
        raw_hex = item.get("data_hex")
        if not isinstance(raw_hex, str) or len(raw_hex) % 2 or any(ch not in "0123456789abcdefABCDEF" for ch in raw_hex):
            raise ValueError("entry data must be even-length hexadecimal")
        bytes.fromhex(raw_hex)

    def run(command: list[str], timeout: int = 20):
        return subprocess.run(command, capture_output=True, text=True, timeout=timeout, check=False)

    def verify(path: Path) -> tuple[bool, int, str]:
        result = run(["jarsigner", "-verify", "-verbose", "-certs", str(path)])
        output = (result.stdout + "\n" + result.stderr).lower()
        valid = result.returncode == 0 and "jar verified." in output and "jar is unsigned" not in output
        return valid, result.returncode, (result.stdout + "\n" + result.stderr)[:500]

    def rewrite_tampered(source: Path, target: Path) -> None:
        with zipfile.ZipFile(source, "r") as original, zipfile.ZipFile(target, "w", compression=zipfile.ZIP_STORED) as changed:
            modified = False
            for info in original.infolist():
                data = original.read(info.filename)
                if info.filename == "classes.dex" and not modified:
                    data = (bytes([data[0] ^ 1]) + data[1:]) if data else b"\x00"
                    modified = True
                clone = zipfile.ZipInfo(info.filename, (2020, 1, 1, 0, 0, 0))
                clone.compress_type = zipfile.ZIP_STORED
                changed.writestr(clone, data)
            if not modified:
                raise ValueError("APK fixture has no classes.dex entry to tamper")

    with tempfile.TemporaryDirectory(prefix="c05-apk-signature-") as directory:
        root = Path(directory)
        unsigned, signed = root / "unsigned.apk", root / "signed.apk"
        keystore, certificate = root / "test.p12", root / "certificate.der"
        with zipfile.ZipFile(unsigned, "w", compression=zipfile.ZIP_STORED) as archive:
            for item in entries:
                info = zipfile.ZipInfo(item["name"], (2020, 1, 1, 0, 0, 0))
                info.compress_type = zipfile.ZIP_STORED
                archive.writestr(info, bytes.fromhex(item["data_hex"]))
        generated = run([
            "keytool", "-genkeypair", "-alias", "c05-test-only", "-keyalg", "RSA",
            "-keysize", "2048", "-validity", "3650", "-dname", "CN=Louksna C05 Synthetic Test Only",
            "-storetype", "PKCS12", "-keystore", str(keystore), "-storepass", "changeit",
            "-keypass", "changeit", "-noprompt",
        ])
        if generated.returncode != 0:
            raise RuntimeError("test keystore generation failed: " + (generated.stderr or generated.stdout)[:300])
        signed_result = run([
            "jarsigner", "-keystore", str(keystore), "-storetype", "PKCS12",
            "-storepass", "changeit", "-keypass", "changeit",
            "-sigalg", "SHA256withRSA", "-digestalg", "SHA-256",
            str(unsigned), "c05-test-only",
        ])
        if signed_result.returncode != 0:
            raise RuntimeError("APK JAR-v1 signing failed: " + (signed_result.stderr or signed_result.stdout)[:300])
        exported = run([
            "keytool", "-exportcert", "-alias", "c05-test-only", "-keystore", str(keystore),
            "-storetype", "PKCS12", "-storepass", "changeit", "-file", str(certificate),
        ])
        if exported.returncode != 0:
            raise RuntimeError("test certificate export failed")
        signed.write_bytes(unsigned.read_bytes())
        tampered = root / "tampered.apk"
        rewrite_tampered(signed, tampered)
        valid_original, original_code, original_output = verify(signed)
        valid_tampered, tampered_code, tampered_output = verify(tampered)
        actual = tampered if variant == "negative" else signed
        actual_valid, actual_code, actual_output = verify(actual)
        cert_der = certificate.read_bytes()
        cert = x509.load_der_x509_certificate(cert_der)
        apk_bytes = actual.read_bytes()
        with zipfile.ZipFile(actual, "r") as archive:
            signature_entries = sorted(
                name for name in archive.namelist()
                if name.upper().startswith("META-INF/") and name.upper().endswith((".SF", ".RSA", ".DSA", ".EC"))
            )
        return {
            "case_id": case_id,
            "variant": variant,
            "signing_scheme": "JAR_V1",
            "signature_valid": actual_valid,
            "original_signature_valid": valid_original,
            "altered_bytes_rejected": not valid_tampered,
            "apk_sha256": hashlib.sha256(apk_bytes).hexdigest(),
            "apk_hex": apk_bytes.hex(),
            "certificate_der_hex": cert_der.hex(),
            "certificate_sha256": cert.fingerprint(hashes.SHA256()).hex(),
            "signature_entries": signature_entries,
            "source_member_count": len(entries),
            "private_key_exposed": False,
            "test_key_only": True,
            "trust_status": "SELF_SIGNED_TEST_CERTIFICATE_NOT_TRUSTED",
            "verification_exit_code": actual_code,
            "verification_excerpt": actual_output,
            "tampered_verification_exit_code": tampered_code,
            "tampered_verification_excerpt": tampered_output,
        }
