"""Independent TLS oracle: OpenSSL CLI certificate verification and protocol-range recomputation."""
from __future__ import annotations

import base64
import hashlib
import ipaddress
import subprocess
import tempfile
from pathlib import Path

from metagente_luna_s3.d06_tls_fixtures import FIXTURES, fixture_material

_VERSION_ORDER = {"TLS1.2": 12, "TLS1.3": 13}
_OBSERVED_VERSION = {12: "TLSv1.2", 13: "TLSv1.3"}
_EXPECTED_CERT_ERRORS = {
    "expired": ("CERT_EXPIRED", "certificate has expired", 10),
    "wrong_host": ("HOSTNAME_MISMATCH", "hostname mismatch", 62),
    "untrusted": ("UNTRUSTED_CA", "unable to get local issuer certificate", 20),
}


def _openssl_verify(certificate_pem: str, ca_pem: str, hostname: str) -> tuple[int, str]:
    with tempfile.TemporaryDirectory(prefix="c05-tls-oracle-") as temporary:
        root = Path(temporary)
        cert_path = root / "certificate.pem"
        ca_path = root / "ca.pem"
        cert_path.write_text(certificate_pem, encoding="ascii")
        ca_path.write_text(ca_pem, encoding="ascii")
        command = [
            "openssl", "verify", "-CAfile", str(ca_path), "-no-CApath",
            "-purpose", "sslserver",
        ]
        try:
            ipaddress.ip_address(hostname)
        except ValueError:
            command.extend(["-verify_hostname", hostname])
        else:
            command.extend(["-verify_ip", hostname])
        command.append(str(cert_path))
        result = subprocess.run(command, capture_output=True, text=True, timeout=5, check=False)
        return result.returncode, (result.stdout + result.stderr).lower()


def _expected_version(arguments: dict) -> int | None:
    client_min = _VERSION_ORDER[arguments["client_min_version"]]
    client_max = _VERSION_ORDER[arguments["client_max_version"]]
    server_min = _VERSION_ORDER[arguments["server_min_version"]]
    server_max = _VERSION_ORDER[arguments["server_max_version"]]
    lower = max(client_min, server_min)
    upper = min(client_max, server_max)
    return upper if lower <= upper else None


def tls_probe_oracle(arguments: dict, observed: dict) -> dict:
    fixture_id = arguments["fixture_id"]
    if fixture_id not in {"valid", "expired", "wrong_host", "wildcard", "untrusted"}:
        return {"ok": False, "method": "independent openssl verify and TLS range recomputation"}
    certificate_pem, ca_pem, _ = fixture_material(fixture_id)
    verify_code, verify_output = _openssl_verify(certificate_pem, ca_pem, arguments["hostname"])
    if fixture_id in _EXPECTED_CERT_ERRORS:
        expected_failure, error_text, expected_code = _EXPECTED_CERT_ERRORS[fixture_id]
        certificate_policy_ok = verify_code != 0 and error_text in verify_output
    else:
        expected_failure = None
        expected_code = 0
        certificate_policy_ok = verify_code == 0

    common = (
        observed.get("rejected") is False
        and observed.get("fixture_id") == fixture_id
        and observed.get("hostname") == arguments["hostname"]
        and observed.get("loopback_only") is True
        and observed.get("external_network_used") is False
        and certificate_policy_ok
    )
    if expected_failure is not None:
        ok = (
            common
            and observed.get("connected") is False
            and observed.get("failure_class") == expected_failure
            and observed.get("verification_code") == expected_code
            and observed.get("negotiated_version") is None
        )
        return {
            "ok": bool(ok),
            "method": "independent openssl verify error code plus loopback TLS observation",
        }

    expected_version = _expected_version(arguments)
    if expected_version is None:
        ok = (
            common
            and observed.get("connected") is False
            and observed.get("failure_class") == "TLS_VERSION_MISMATCH"
            and observed.get("negotiated_version") is None
        )
        return {
            "ok": bool(ok),
            "method": "independent certificate verification plus interval intersection of TLS versions",
        }

    expected_certificate = {"valid": "VALID_CERT", "wildcard": "WILDCARD_CERT"}[fixture_id]
    certificate_der = base64.b64decode("".join(FIXTURES[expected_certificate].splitlines()[1:-1]))
    expected_fingerprint = hashlib.sha256(certificate_der).hexdigest()
    ok = (
        common
        and observed.get("connected") is True
        and observed.get("failure_class") is None
        and observed.get("negotiated_version") == _OBSERVED_VERSION[expected_version]
        and observed.get("server_version") == _OBSERVED_VERSION[expected_version]
        and isinstance(observed.get("cipher"), str)
        and bool(observed["cipher"])
        and observed.get("peer_certificate_sha256") == expected_fingerprint
        and observed.get("request_response_ok") is True
    )
    return {
        "ok": bool(ok),
        "method": "independent openssl certificate verification, DER fingerprint and TLS range recomputation",
    }
