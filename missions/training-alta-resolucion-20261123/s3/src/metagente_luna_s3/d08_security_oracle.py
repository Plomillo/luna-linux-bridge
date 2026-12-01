"""Independent D08 oracle; recomputes policy outcomes from fixture inputs."""
from __future__ import annotations

import difflib
import hashlib
import hmac
import json
import subprocess
import tempfile
from pathlib import Path

from cryptography import x509
from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import serialization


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
        certificate_object = x509.load_pem_x509_certificate(certificate.encode("ascii"))
        valid_from = certificate_object.not_valid_before_utc
        valid_until = certificate_object.not_valid_after_utc
        verification_time = int((valid_from + (valid_until - valid_from) / 2).timestamp())
        with tempfile.TemporaryDirectory(prefix="c05-d08-oracle-chain-") as directory:
            root = Path(directory)
            cert_path, ca_path = root / "cert.pem", root / "ca.pem"
            cert_path.write_text(certificate, encoding="ascii")
            ca_path.write_text(ca, encoding="ascii")
            result = subprocess.run(
                ["openssl", "verify", "-attime", str(verification_time),
                 "-CAfile", str(ca_path), "-no-CApath", "-no-CAstore",
                 "-purpose", "any", "-verify_hostname", hostname, str(cert_path)],
                capture_output=True, text=True, timeout=5, check=False,
            )
        ok = (observed.get("hostname") == hostname
              and observed.get("verification_time_unix") == verification_time
              and observed.get("chain_verified") is (result.returncode == 0)
              and observed.get("hostname_verified") is (result.returncode == 0)
              and observed.get("openssl_used") is True
              and observed.get("chain_verified") is (hostname == "localhost"))

    elif case_id == "MGL5-INF-0371":
        certificate = fixture.get("certificate", {})
        serial = str(certificate.get("serial", ""))
        policy = fixture.get("revocation_policy", "ENFORCE")
        revoked = serial in set(fixture.get("revoked_serials", []))
        enforced = policy == "ENFORCE"
        ok = (observed.get("serial") == serial
              and observed.get("issuer") == certificate.get("issuer")
              and observed.get("revoked") is revoked
              and observed.get("policy_enforced") is enforced
              and observed.get("limitation") is (not enforced)
              and observed.get("accepted") is ((not revoked) if enforced else False)
              and observed.get("decision") == ("REVOKED" if revoked and enforced else "LIMITATION" if not enforced else "ACCEPTED"))
    elif case_id == "MGL5-INF-0372":
        payload = bytes.fromhex(str(fixture.get("payload_hex", "7369676e65642d6172746966616374")))
        public_key = serialization.load_pem_public_key(str(observed.get("public_key_pem", "")).encode("ascii"))
        signature = bytes.fromhex(str(observed.get("signature_hex", "")))
        try:
            public_key.verify(signature, payload)
            verified = True
        except InvalidSignature:
            verified = False
        try:
            public_key.verify(signature, payload + b"\x00")
            changed_rejected = False
        except InvalidSignature:
            changed_rejected = True
        ok = (observed.get("crypto_backend_available") is True
              and observed.get("crypto_backend") == "cryptography-ed25519"
              and observed.get("algorithm") == "Ed25519"
              and observed.get("payload_sha256") == hashlib.sha256(payload).hexdigest()
              and observed.get("signature_valid") is verified
              and observed.get("signature_valid") is (variant != "negative")
              and observed.get("altered_bytes_rejected") is changed_rejected
              and observed.get("private_key_exposed") is False)
    elif case_id == "MGL5-INF-0373":
        payload = bytearray.fromhex(str(fixture.get("payload_hex", "414243")))
        offset = fixture.get("mutation_offset", 0)
        if not payload or not isinstance(offset, int) or offset < 0 or offset >= len(payload):
            ok = (observed.get("rejected") is True
                  and observed.get("reason") == "mutation_offset_out_of_range"
                  and observed.get("hash_before") == hashlib.sha256(payload).hexdigest())
        else:
            before = hashlib.sha256(payload).hexdigest()
            payload[offset] ^= int(fixture.get("mutation_mask", 1)) & 0xFF
            after = hashlib.sha256(payload).hexdigest()
            ok = (observed.get("rejected") is False
                  and observed.get("hash_before") == before
                  and observed.get("hash_after") == after
                  and observed.get("alert") is (before != after)
                  and observed.get("changed_byte_offset") == offset
                  and observed.get("mutated_payload_hex") == bytes(payload).hex())
    elif case_id == "MGL5-INF-0374":
        components = fixture.get("components", [])
        normalized = []
        complete = True
        for item in components:
            if not isinstance(item, dict) or not item.get("name") or not item.get("version"):
                complete = False
                break
            normalized.append({"type": "library", "name": str(item["name"]),
                               "version": str(item["version"]),
                               "scope": "required" if item.get("direct") else "optional"})
        if complete:
            normalized.sort(key=lambda item: (item["name"], item["version"]))
            bom = {"bomFormat": "CycloneDX", "specVersion": "1.5", "version": 1,
                   "metadata": {"component": {"type": "application", "name": "mgl5-fixture", "version": "1.0.0"}},
                   "components": normalized}
            ok = (observed.get("complete") is True and observed.get("sbom") == bom
                  and observed.get("component_count") == len(normalized)
                  and observed.get("direct_count") == sum(1 for item in components if item.get("direct") is True)
                  and observed.get("transitive_count") == sum(1 for item in components if item.get("direct") is not True)
                  and observed.get("serialization_sha256") == hashlib.sha256(json.dumps(bom, sort_keys=True, separators=(",", ":")).encode()).hexdigest())
        else:
            ok = (observed.get("complete") is False and observed.get("missing_component_metadata") is True
                  and observed.get("components") == [])


    elif case_id == "MGL5-INF-0375":
        dependencies = fixture.get("dependencies", [])
        advisories = fixture.get("advisories", [])
        expected = []
        for dependency in dependencies:
            for advisory in advisories:
                if (dependency.get("name") == advisory.get("package")
                        and dependency.get("version") in advisory.get("vulnerable_versions", [])):
                    expected.append({"package": dependency["name"], "version": dependency["version"],
                                     "cve": advisory["cve"], "database": advisory["database"]})
        ok = (observed.get("scanned_count") == len(dependencies)
              and observed.get("findings") == expected
              and observed.get("database_referenced") is all(bool(item.get("database")) for item in expected)
              and observed.get("install_attempted") is False)
    elif case_id == "MGL5-INF-0376":
        requirements = fixture.get("requirements", [])
        expected = [str(item).strip() for item in requirements
                    if "==" not in str(item).strip() or str(item).strip().endswith(".*")]
        ok = (observed.get("requirements") == requirements
              and observed.get("unpinned") == expected
              and observed.get("reproducible") is (not expected)
              and observed.get("risk_reported") is bool(expected))
    elif case_id == "MGL5-INF-0377":
        manifest, lockfile = fixture.get("manifest", {}), fixture.get("lockfile", {})
        mismatches = [{"package": name, "manifest_version": version,
                       "lockfile_version": lockfile.get(name)}
                      for name, version in sorted(manifest.items()) if lockfile.get(name) != version]
        extras = sorted(set(lockfile) - set(manifest))
        aligned = not mismatches and not extras
        ok = (observed.get("mismatches") == mismatches and observed.get("lockfile_only") == extras
              and observed.get("aligned") is aligned and observed.get("reproducible") is aligned
              and observed.get("build_claim_allowed") is aligned)
    elif case_id == "MGL5-INF-0378":
        candidate = str(fixture.get("candidate", ""))
        known = [str(item) for item in fixture.get("known_packages", [])]
        matches = [(name, difflib.SequenceMatcher(None, candidate.lower(), name.lower()).ratio())
                   for name in known if name.lower() != candidate.lower()]
        matches.sort(key=lambda item: (-item[1], item[0]))
        closest = matches[0] if matches else (None, 0.0)
        threshold = float(fixture.get("similarity_threshold", 0.8))
        flagged = closest[1] >= threshold
        ok = (observed.get("candidate") == candidate and observed.get("closest_package") == closest[0]
              and observed.get("similarity") == closest[1] and observed.get("threshold") == threshold
              and observed.get("typosquatting_suspected") is flagged
              and observed.get("install_attempted") is False)

    return {"ok": bool(ok), "method": "independent-fixture-policy-recomputation"}
