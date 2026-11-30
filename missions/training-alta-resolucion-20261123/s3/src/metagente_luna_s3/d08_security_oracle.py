"""Independent D08 oracle; recomputes policy outcomes from fixture inputs."""
from __future__ import annotations

import hashlib
import hmac
import subprocess
import tempfile
from pathlib import Path


def security_probe_oracle(arguments: dict, observed: dict) -> dict:
    case_id = arguments.get("case_id")
    fixture = arguments.get("fixture")
    variant = arguments.get("variant")
    if observed.get("case_id") != case_id:
        return {"ok": False, "method": "case identity mismatch"}
    if not isinstance(fixture, dict) or variant not in {"normal", "negative", "boundary"}:
        return {"ok": False, "method": "independent-fixture-policy-recomputation"}
    ok = False
    if case_id == "MGL5-INF-0351":
        assets, actors, bounds = fixture.get("assets", []), fixture.get("actors", []), fixture.get("trust_boundaries", [])
        expected = {(a, u, b) for a in assets for u in actors for b in bounds}
        actual = {(x.get("asset"), x.get("actor"), x.get("boundary")) for x in observed.get("threats", [])}
        ok = bool(expected) and actual == expected and observed.get("justified") is True
    elif case_id == "MGL5-INF-0352":
        ports = fixture.get("ports", [])
        ok = (observed.get("ports") == sorted(set(ports)) and observed.get("scope") == "127.0.0.1"
              and observed.get("loopback_only") is True and observed.get("rejected") is False
              and observed.get("reachable") == sorted(set(ports)))
    elif case_id == "MGL5-INF-0353":
        users = fixture.get("users", {})
        user = fixture.get("username")
        expected = user in users and hmac.compare_digest(str(users[user].get("password", "")), str(fixture.get("password", "")))
        ok = observed.get("authenticated") is expected and observed.get("identity") == (user if expected else None) and observed.get("secret_exposed") is False
    elif case_id == "MGL5-INF-0354":
        users = fixture.get("users", {})
        user = fixture.get("username")
        accepted = user in users and hmac.compare_digest(str(users[user].get("password", "")), str(fixture.get("password", "")))
        ok = observed.get("authenticated") is accepted and observed.get("denied") is (not accepted) and observed.get("secret_exposed") is False
    elif case_id == "MGL5-INF-0355":
        ok = (observed.get("responses_equivalent") is True
              and observed.get("missing_user_response") == observed.get("wrong_password_response")
              and observed.get("secret_exposed") is False)
    elif case_id == "MGL5-INF-0356":
        required, privileged, supplied = (bool(fixture.get("mfa_required", True)),
                                           bool(fixture.get("privileged", True)),
                                           bool(fixture.get("mfa_verified", False)))
        expected = not (required and privileged and not supplied)
        ok = observed.get("access_granted") is expected
    elif case_id == "MGL5-INF-0357":
        token = fixture.get("token", {})
        expected = (token.get("signature_valid") is True and isinstance(token.get("expires_at"), int)
                    and token["expires_at"] >= int(fixture.get("now", 1000)))
        ok = observed.get("accepted") is expected and observed.get("expired") is (not expected)
    elif case_id == "MGL5-INF-0358":
        key = str(fixture.get("key", "synthetic-test-key")).encode()
        payload = str(fixture.get("payload", "synthetic-payload")).encode()
        expected = hmac.new(key, payload, hashlib.sha256).hexdigest()
        supplied = str(fixture.get("signature", expected))
        ok = (observed.get("valid_signature") is hmac.compare_digest(expected, supplied)
              and observed.get("altered_payload_accepted") is False
              and observed.get("algorithm") == "HMAC-SHA256"
              and observed.get("synthetic_key_only") is True)
    elif case_id == "MGL5-INF-0359":
        token = fixture.get("token", {})
        expected = token.get("signature_valid") is True and token.get("audience") == fixture.get("expected_audience")
        ok = observed.get("accepted") is expected and observed.get("audience_match") is (token.get("audience") == fixture.get("expected_audience"))
    elif case_id == "MGL5-INF-0360":
        old, new = str(fixture.get("old_session", "old-session")), str(fixture.get("new_session", "new-session"))
        rotated = bool(fixture.get("authenticated", True)) and old != new
        ok = (observed.get("rotated") is rotated and observed.get("distinct_identifiers") is (old != new)
              and observed.get("old_session_authorized") is (not rotated and bool(fixture.get("authenticated", True)))
              and observed.get("new_session_authorized") is rotated)
    elif case_id == "MGL5-INF-0361":
        expected = fixture.get("actor_role") == fixture.get("required_role")
        ok = observed.get("server_authorized") is expected
    elif case_id == "MGL5-INF-0362":
        expected = fixture.get("requester") == fixture.get("resource_owner")
        ok = (observed.get("authorized") is expected and observed.get("data_returned") is expected
              and observed.get("owner_match") is expected)
    elif case_id == "MGL5-INF-0363":
        permissions = set(fixture.get("permissions", []))
        expected = fixture.get("operation", "read") in permissions
        ok = (observed.get("task_completed") is expected
              and observed.get("write_permission") is ("write" in permissions)
              and observed.get("effective_permissions") == sorted(permissions))
    elif case_id == "MGL5-INF-0364":
        marker = str(fixture.get("marker", "SYNTHETIC_SECRET_"))
        expected = []
        for filename, content in fixture.get("files", {}).items():
            expected.extend(
                {"file": filename, "line": number, "redacted": True}
                for number, line in enumerate(str(content).splitlines(), start=1) if marker and marker in line
            )
        ok = observed.get("findings") == expected and observed.get("secret_values_exposed") is False
    elif case_id == "MGL5-INF-0365":
        token = str(fixture.get("token", ""))
        redacted = observed.get("redacted_log", "")
        ok = (observed.get("token_present") is False and observed.get("redaction_marker_present") is bool(token)
              and (not token or token not in redacted))
    elif case_id == "MGL5-INF-0366":
        payload = bytes.fromhex(str(fixture.get("payload_hex", "73796e7468657469632d6170706c69636174696f6e")))
        wire = bytes.fromhex(str(observed.get("encrypted_application_data_hex", "")))
        ok = (
            observed.get("handshake_completed") is True
            and observed.get("memory_bio_only") is True
            and observed.get("external_network_used") is False
            and observed.get("tls_version") in {"TLSv1.2", "TLSv1.3"}
            and isinstance(observed.get("cipher"), str) and bool(observed.get("cipher"))
            and observed.get("plaintext_visible_on_wire") is False
            and (not payload or payload not in wire)
            and observed.get("received_payload_hex") == payload.hex()
            and observed.get("payload_roundtrip") is True
        )
    elif case_id == "MGL5-INF-0367":
        key = str(fixture.get("key", "synthetic-at-rest-key"))
        plaintext = bytes.fromhex(str(fixture.get("plaintext_hex", "73796e7468657469632d64617461")))
        salt = str(fixture.get("salt_hex", "00112233445566778899aabbccddeeff"))
        if observed.get("rejected") is True:
            ok = False
        else:
            ciphertext = bytes.fromhex(str(observed.get("ciphertext_hex", "")))
            with tempfile.TemporaryDirectory(prefix="c05-d08-oracle-rest-") as directory:
                root = Path(directory)
                cipher_path, plain_path = root / "cipher", root / "plain"
                cipher_path.write_bytes(ciphertext)
                result = subprocess.run(
                    ["openssl", "enc", "-d", "-aes-256-cbc", "-pbkdf2", "-iter", "10000",
                     "-S", salt, "-pass", "pass:" + key, "-in", str(cipher_path), "-out", str(plain_path)],
                    capture_output=True, timeout=8, check=False,
                )
                recovered = plain_path.read_bytes() if result.returncode == 0 else b""
            ok = (
                observed.get("openssl_available") is True
                and observed.get("algorithm") == "AES-256-CBC-PBKDF2"
                and bool(ciphertext)
                and hashlib.sha256(ciphertext).hexdigest() == observed.get("ciphertext_sha256")
                and observed.get("plaintext_visible") is False
                and result.returncode == 0 and recovered == plaintext
                and observed.get("roundtrip") is True
            )
    elif case_id == "MGL5-INF-0368":
        password = str(fixture.get("password", "synthetic-password")).encode()
        salt_hex = str(fixture.get("salt_hex", "00112233445566778899aabbccddeeff"))
        n, r, p = fixture.get("n", 16384), fixture.get("r", 8), fixture.get("p", 1)
        if observed.get("rejected") is True:
            ok = False
        else:
            digest = hashlib.scrypt(password, salt=bytes.fromhex(salt_hex), n=n, r=r, p=p, dklen=32)
            ok = (
                observed.get("algorithm") == "scrypt"
                and observed.get("parameters") == {"n": n, "r": r, "p": p}
                and observed.get("salt_hex") == salt_hex.lower()
                and observed.get("digest_hex") == digest.hex()
                and observed.get("plaintext_stored") is False
                and observed.get("verification") is True
            )
    elif case_id == "MGL5-INF-0369":
        left = str(fixture.get("left", "synthetic-secret")).encode()
        right = str(fixture.get("right", "synthetic-secret")).encode()
        ok = (
            observed.get("equal") is hmac.compare_digest(left, right)
            and observed.get("comparison_primitive") == "hmac.compare_digest"
            and observed.get("primitive_module") == hmac.compare_digest.__module__
        )
    elif case_id == "MGL5-INF-0370":
        from metagente_luna_s3.d06_tls_fixtures import fixture_material
        certificate, ca, _ = fixture_material("valid")
        hostname = str(fixture.get("hostname", "localhost"))
        with tempfile.TemporaryDirectory(prefix="c05-d08-oracle-chain-") as directory:
            root = Path(directory)
            cert_path, ca_path = root / "cert.pem", root / "ca.pem"
            cert_path.write_text(certificate, encoding="ascii")
            ca_path.write_text(ca, encoding="ascii")
            result = subprocess.run(
                ["openssl", "verify", "-CAfile", str(ca_path), "-no-CApath",
                 "-purpose", "sslserver", "-verify_hostname", hostname, str(cert_path)],
                capture_output=True, text=True, timeout=5, check=False,
            )
        ok = (observed.get("hostname") == hostname
              and observed.get("chain_verified") is (result.returncode == 0)
              and observed.get("hostname_verified") is (result.returncode == 0)
              and observed.get("openssl_used") is True
              and observed.get("chain_verified") is (hostname == "localhost"))
    return {"ok": bool(ok), "method": "independent-fixture-policy-recomputation"}
