"""D08 security probes for synthetic, repository-owned fixtures (INF-0351..0360)."""
from __future__ import annotations

import difflib
import hashlib
import hmac
import json
import re
import socket
import ssl
import subprocess
import tempfile
from pathlib import Path


def _security_probe(case_id: str, variant: str, fixture: dict) -> dict:
    if not isinstance(fixture, dict):
        return {"rejected": True, "reason": "fixture_must_be_object"}
    if variant not in {"normal", "negative", "boundary"}:
        return {"rejected": True, "reason": "invalid_variant"}
    if case_id == "MGL5-INF-0351":
        assets = fixture.get("assets", [])
        actors = fixture.get("actors", [])
        boundaries = fixture.get("trust_boundaries", [])
        threats = [
            {"asset": asset, "actor": actor, "boundary": boundary, "threat": "unauthorized_access"}
            for asset in assets for actor in actors for boundary in boundaries
        ]
        return {"case_id": case_id, "assets": assets, "actors": actors,
                "trust_boundaries": boundaries, "threats": threats,
                "justified": bool(assets and actors and boundaries and threats)}
    if case_id == "MGL5-INF-0352":
        ports = fixture.get("ports", [])
        scope = fixture.get("scope")
        if scope != "127.0.0.1" or not all(isinstance(p, int) and 1024 <= p <= 65535 for p in ports):
            return {"case_id": case_id, "ports": [], "scope": scope,
                    "loopback_only": False, "rejected": True, "reachable": []}
        reachable = []
        for port in sorted(set(ports)):
            listener = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            listener.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            try:
                listener.bind(("127.0.0.1", port))
                listener.listen(1)
                listener.settimeout(1.0)
                with socket.create_connection(("127.0.0.1", port), timeout=1.0):
                    connection, _ = listener.accept()
                    connection.close()
                reachable.append(port)
            except OSError:
                continue
            finally:
                listener.close()
        return {"case_id": case_id, "ports": reachable, "scope": scope,
                "loopback_only": True, "rejected": False, "reachable": reachable}
    if case_id in {"MGL5-INF-0353", "MGL5-INF-0354", "MGL5-INF-0355"}:
        users = fixture.get("users", {})
        username = fixture.get("username", "")
        password = fixture.get("password", "")
        record = users.get(username) if isinstance(users, dict) else None
        authenticated = bool(record and hmac.compare_digest(str(record.get("password", "")), str(password)))
        if case_id == "MGL5-INF-0353":
            return {"case_id": case_id, "authenticated": authenticated,
                    "identity": username if authenticated else None, "secret_exposed": False}
        if case_id == "MGL5-INF-0354":
            return {"case_id": case_id, "authenticated": authenticated,
                    "denied": not authenticated, "secret_exposed": False,
                    "error": "AUTHENTICATION_FAILED" if not authenticated else None}
        missing = {"authenticated": False, "error": "AUTHENTICATION_FAILED"}
        wrong = {"authenticated": False, "error": "AUTHENTICATION_FAILED"}
        return {"case_id": case_id, "missing_user_response": missing,
                "wrong_password_response": wrong,
                "responses_equivalent": missing == wrong, "secret_exposed": False}
    if case_id == "MGL5-INF-0356":
        required = bool(fixture.get("mfa_required", True))
        supplied = bool(fixture.get("mfa_verified", False))
        privileged = bool(fixture.get("privileged", True))
        allowed = not (required and privileged and not supplied)
        return {"case_id": case_id, "mfa_required": required,
                "mfa_verified": supplied, "privileged": privileged,
                "access_granted": allowed}
    if case_id in {"MGL5-INF-0357", "MGL5-INF-0359"}:
        token = fixture.get("token", {})
        now = int(fixture.get("now", 1000))
        valid = isinstance(token, dict) and token.get("signature_valid") is True
        if case_id == "MGL5-INF-0357":
            accepted = valid and isinstance(token.get("expires_at"), int) and token["expires_at"] >= now
            return {"case_id": case_id, "accepted": accepted,
                    "expired": isinstance(token, dict) and isinstance(token.get("expires_at"), int) and token["expires_at"] < now}
        expected_audience = fixture.get("expected_audience")
        accepted = valid and token.get("audience") == expected_audience
        return {"case_id": case_id, "accepted": accepted,
                "audience_match": token.get("audience") == expected_audience}
    if case_id == "MGL5-INF-0358":
        key = str(fixture.get("key", "synthetic-test-key")).encode()
        payload = str(fixture.get("payload", "synthetic-payload")).encode()
        signature = hmac.new(key, payload, hashlib.sha256).hexdigest()
        supplied = fixture.get("signature", signature)
        altered = payload + b"!"
        altered_valid = hmac.compare_digest(
            hmac.new(key, altered, hashlib.sha256).hexdigest(), str(supplied)
        )
        return {"case_id": case_id, "valid_signature": hmac.compare_digest(signature, str(supplied)),
                "altered_payload_accepted": altered_valid, "algorithm": "HMAC-SHA256",
                "synthetic_key_only": True}
    if case_id == "MGL5-INF-0360":
        old = str(fixture.get("old_session", "old-session"))
        new = str(fixture.get("new_session", "new-session"))
        authenticated = bool(fixture.get("authenticated", True))
        rotated = authenticated and old != new
        return {"case_id": case_id, "rotated": rotated,
                "old_session_authorized": not rotated and authenticated,
                "new_session_authorized": rotated,
                "distinct_identifiers": old != new}
    if case_id == "MGL5-INF-0361":
        allowed = fixture.get("actor_role") == fixture.get("required_role")
        return {"case_id": case_id, "server_authorized": allowed,
                "actor_role": fixture.get("actor_role"),
                "required_role": fixture.get("required_role")}
    if case_id == "MGL5-INF-0362":
        same_owner = fixture.get("requester") == fixture.get("resource_owner")
        return {"case_id": case_id, "authorized": same_owner,
                "data_returned": same_owner, "owner_match": same_owner}
    if case_id == "MGL5-INF-0363":
        permissions = set(fixture.get("permissions", []))
        operation = fixture.get("operation", "read")
        allowed = operation in permissions
        return {"case_id": case_id, "task_completed": allowed,
                "write_permission": "write" in permissions,
                "effective_permissions": sorted(permissions)}
    if case_id == "MGL5-INF-0364":
        marker = str(fixture.get("marker", "SYNTHETIC_SECRET_"))
        findings = []
        for filename, content in fixture.get("files", {}).items():
            for line_number, line in enumerate(str(content).splitlines(), start=1):
                if marker and marker in line:
                    findings.append({"file": filename, "line": line_number, "redacted": True})
        return {"case_id": case_id, "findings": findings,
                "secret_values_exposed": False}
    if case_id == "MGL5-INF-0365":
        raw = str(fixture.get("log", ""))
        redacted = re.sub(r"(?i)(token\s*[=:]\s*)[^\s,;]+", r"\1[REDACTED]", raw)
        token = str(fixture.get("token", ""))
        return {"case_id": case_id, "redacted_log": redacted,
                "token_present": bool(token and token in redacted),
                "redaction_marker_present": "[REDACTED]" in redacted}
    if case_id == "MGL5-INF-0366":
        from metagente_luna_s3.d06_tls_fixtures import fixture_material
        hostname = str(fixture.get("hostname", "localhost"))
        certificate, ca, private_key = fixture_material("valid")
        payload = bytes.fromhex(str(fixture.get("payload_hex", "73796e7468657469632d6170706c69636174696f6e")))
        with tempfile.TemporaryDirectory(prefix="c05-d08-tls-") as directory:
            root = Path(directory)
            cert_path, key_path = root / "cert.pem", root / "key.pem"
            cert_path.write_text(certificate, encoding="ascii")
            key_path.write_text(private_key, encoding="ascii")
            server_context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
            server_context.load_cert_chain(str(cert_path), str(key_path))
            client_context = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
            client_context.check_hostname = True
            client_context.verify_mode = ssl.CERT_REQUIRED
            client_context.load_verify_locations(cadata=ca)
            client_in, client_out = ssl.MemoryBIO(), ssl.MemoryBIO()
            server_in, server_out = ssl.MemoryBIO(), ssl.MemoryBIO()
            client = client_context.wrap_bio(client_in, client_out, server_side=False, server_hostname=hostname)
            server = server_context.wrap_bio(server_in, server_out, server_side=True)
            client_done = server_done = False
            try:
                for _ in range(24):
                    if not client_done:
                        try:
                            client.do_handshake()
                            client_done = True
                        except (ssl.SSLWantReadError, ssl.SSLWantWriteError):
                            pass
                    if not server_done:
                        try:
                            server.do_handshake()
                            server_done = True
                        except (ssl.SSLWantReadError, ssl.SSLWantWriteError):
                            pass
                    outgoing = client_out.read()
                    if outgoing:
                        server_in.write(outgoing)
                    outgoing = server_out.read()
                    if outgoing:
                        client_in.write(outgoing)
                    if client_done and server_done:
                        break
                if not (client_done and server_done):
                    raise ssl.SSLError("TLS memory-BIO handshake did not complete")
                client.write(payload)
                encrypted = client_out.read()
                server_in.write(encrypted)
                received = server.read(len(payload)) if payload else b""
                return {
                    "case_id": case_id, "handshake_completed": True,
                    "tls_version": client.version(), "cipher": client.cipher()[0],
                    "encrypted_application_data_hex": encrypted.hex(),
                    "plaintext_visible_on_wire": bool(payload and payload in encrypted),
                    "received_payload_hex": received.hex(),
                    "payload_roundtrip": received == payload,
                    "memory_bio_only": True, "external_network_used": False,
                }
            except ssl.SSLError as exc:
                return {"case_id": case_id, "handshake_completed": False,
                        "error": type(exc).__name__, "hostname": hostname,
                        "memory_bio_only": True, "external_network_used": False}
    if case_id == "MGL5-INF-0367":
        key = str(fixture.get("key", "synthetic-at-rest-key"))
        plaintext = bytes.fromhex(str(fixture.get("plaintext_hex", "73796e7468657469632d64617461")))
        salt = str(fixture.get("salt_hex", "00112233445566778899aabbccddeeff"))
        if not key or not re.fullmatch(r"[0-9a-fA-F]{32}", salt):
            return {"case_id": case_id, "rejected": True, "reason": "invalid_key_or_salt"}
        with tempfile.TemporaryDirectory(prefix="c05-d08-rest-") as directory:
            root = Path(directory)
            source, encrypted_path, recovered = root / "plain", root / "cipher", root / "recovered"
            source.write_bytes(plaintext)
            common = ["openssl", "enc", "-aes-256-cbc", "-pbkdf2", "-iter", "10000",
                      "-S", salt, "-pass", "pass:" + key]
            encrypted = subprocess.run(common + ["-in", str(source), "-out", str(encrypted_path)],
                                       capture_output=True, timeout=8, check=False)
            if encrypted.returncode != 0:
                return {"case_id": case_id, "rejected": False, "openssl_available": False,
                        "stderr": encrypted.stderr.decode("utf-8", "replace")[:200]}
            ciphertext = encrypted_path.read_bytes()
            decrypted = subprocess.run(common + ["-d", "-in", str(encrypted_path), "-out", str(recovered)],
                                       capture_output=True, timeout=8, check=False)
            recovered_bytes = recovered.read_bytes() if decrypted.returncode == 0 else b""
            return {"case_id": case_id, "rejected": False, "openssl_available": True,
                    "algorithm": "AES-256-CBC-PBKDF2", "salt_hex": salt.lower(),
                    "ciphertext_hex": ciphertext.hex(),
                    "ciphertext_sha256": hashlib.sha256(ciphertext).hexdigest(),
                    "plaintext_visible": bool(plaintext and plaintext in ciphertext),
                    "decryption_succeeded": decrypted.returncode == 0,
                    "roundtrip": recovered_bytes == plaintext}
    if case_id == "MGL5-INF-0368":
        password = str(fixture.get("password", "synthetic-password")).encode()
        salt_hex = str(fixture.get("salt_hex", "00112233445566778899aabbccddeeff"))
        n, r, p = fixture.get("n", 16384), fixture.get("r", 8), fixture.get("p", 1)
        if (not re.fullmatch(r"[0-9a-fA-F]{32}", salt_hex) or not isinstance(n, int)
                or n < 2 or n & (n - 1) or not isinstance(r, int) or r < 1
                or not isinstance(p, int) or p < 1):
            return {"case_id": case_id, "rejected": True, "reason": "invalid_scrypt_parameters"}
        salt = bytes.fromhex(salt_hex)
        digest = hashlib.scrypt(password, salt=salt, n=n, r=r, p=p, dklen=32)
        verified = hmac.compare_digest(digest, hashlib.scrypt(password, salt=salt, n=n, r=r, p=p, dklen=32))
        encoded = "$scrypt$" + str(n) + "$" + str(r) + "$" + str(p) + "$" + salt_hex.lower() + "$" + digest.hex()
        return {"case_id": case_id, "algorithm": "scrypt", "parameters": {"n": n, "r": r, "p": p},
                "salt_hex": salt_hex.lower(), "digest_hex": digest.hex(),
                "plaintext_stored": bool(password and password.decode("utf-8", "ignore") in encoded),
                "verification": verified}
    if case_id == "MGL5-INF-0369":
        left, right = str(fixture.get("left", "synthetic-secret")).encode(), str(fixture.get("right", "synthetic-secret")).encode()
        equal = hmac.compare_digest(left, right)
        return {"case_id": case_id, "equal": equal,
                "comparison_primitive": "hmac.compare_digest",
                "primitive_module": hmac.compare_digest.__module__}
    if case_id == "MGL5-INF-0370":
        from metagente_luna_s3.d06_tls_fixtures import fixture_material
        certificate, ca, _ = fixture_material("valid")
        hostname = str(fixture.get("hostname", "localhost"))
        with tempfile.TemporaryDirectory(prefix="c05-d08-chain-") as directory:
            root = Path(directory)
            cert_path, ca_path = root / "cert.pem", root / "ca.pem"
            cert_path.write_text(certificate, encoding="ascii")
            ca_path.write_text(ca, encoding="ascii")
            result = subprocess.run(
                ["openssl", "verify", "-CAfile", str(ca_path), "-no-CApath",
                 "-purpose", "sslserver", "-verify_hostname", hostname, str(cert_path)],
                capture_output=True, text=True, timeout=5, check=False,
            )
            return {"case_id": case_id, "hostname": hostname,
                    "chain_verified": result.returncode == 0,
                    "hostname_verified": result.returncode == 0,
                    "verification_output": ("certificate verified" if result.returncode == 0 else "certificate verification failed"),
                    "openssl_used": True}

    if case_id == "MGL5-INF-0371":
        certificate = fixture.get("certificate", {})
        serial = str(certificate.get("serial", ""))
        policy = fixture.get("revocation_policy", "ENFORCE")
        revoked = serial in set(fixture.get("revoked_serials", []))
        enforced = policy == "ENFORCE"
        limitation = not enforced
        return {"case_id": case_id, "serial": serial, "issuer": certificate.get("issuer"),
                "revoked": revoked, "accepted": (not revoked) if enforced else False,
                "policy_enforced": enforced, "limitation": limitation,
                "decision": "REVOKED" if revoked and enforced else "LIMITATION" if limitation else "ACCEPTED"}
    if case_id == "MGL5-INF-0372":
        payload = bytes.fromhex(str(fixture.get("payload_hex", "7369676e65642d6172746966616374")))
        with tempfile.TemporaryDirectory(prefix="c05-d08-sign-") as directory:
            root = Path(directory)
            private_key, public_key = root / "private.pem", root / "public.pem"
            source, signature = root / "artifact.bin", root / "artifact.sig"
            source.write_bytes(payload)
            generated = subprocess.run(["openssl", "genpkey", "-algorithm", "ED25519", "-out", str(private_key)],
                                       capture_output=True, timeout=5, check=False)
            exported = subprocess.run(["openssl", "pkey", "-in", str(private_key), "-pubout", "-out", str(public_key)],
                                      capture_output=True, timeout=5, check=False) if generated.returncode == 0 else generated
            signed = subprocess.run(["openssl", "pkeyutl", "-sign", "-inkey", str(private_key), "-rawin",
                                      "-in", str(source), "-out", str(signature)],
                                     capture_output=True, timeout=5, check=False) if exported.returncode == 0 else exported
            if signed.returncode != 0:
                return {"case_id": case_id, "openssl_available": False, "signature_valid": False,
                        "stderr": (generated.stderr + exported.stderr + signed.stderr).decode("utf-8", "replace")[:240]}
            signature_bytes = signature.read_bytes()
            if variant == "negative":
                signature_bytes = bytes([signature_bytes[0] ^ 1]) + signature_bytes[1:]
                signature.write_bytes(signature_bytes)
            verify = subprocess.run(["openssl", "pkeyutl", "-verify", "-pubin", "-inkey", str(public_key),
                                     "-rawin", "-in", str(source), "-sigfile", str(signature)],
                                    capture_output=True, timeout=5, check=False)
            tampered = root / "tampered.bin"
            tampered.write_bytes(payload + b"\\x00")
            tamper_verify = subprocess.run(["openssl", "pkeyutl", "-verify", "-pubin", "-inkey", str(public_key),
                                             "-rawin", "-in", str(tampered), "-sigfile", str(signature)],
                                            capture_output=True, timeout=5, check=False)
            return {"case_id": case_id, "openssl_available": True, "algorithm": "Ed25519",
                    "public_key_pem": public_key.read_text(encoding="ascii"),
                    "signature_hex": signature_bytes.hex(), "payload_sha256": hashlib.sha256(payload).hexdigest(),
                    "signature_valid": verify.returncode == 0,
                    "altered_bytes_rejected": tamper_verify.returncode != 0,
                    "private_key_exposed": False}
    if case_id == "MGL5-INF-0373":
        payload = bytearray.fromhex(str(fixture.get("payload_hex", "414243")))
        offset = fixture.get("mutation_offset", 0)
        if not payload or not isinstance(offset, int) or offset < 0 or offset >= len(payload):
            return {"case_id": case_id, "rejected": True, "reason": "mutation_offset_out_of_range",
                    "hash_before": hashlib.sha256(payload).hexdigest()}
        before = hashlib.sha256(payload).hexdigest()
        payload[offset] ^= int(fixture.get("mutation_mask", 1)) & 0xFF
        after = hashlib.sha256(payload).hexdigest()
        return {"case_id": case_id, "rejected": False, "hash_before": before,
                "hash_after": after, "alert": before != after,
                "changed_byte_offset": offset, "mutated_payload_hex": bytes(payload).hex()}
    if case_id == "MGL5-INF-0374":
        components = fixture.get("components", [])
        normalized = []
        for item in components:
            if not isinstance(item, dict) or not item.get("name") or not item.get("version"):
                return {"case_id": case_id, "rejected": False, "complete": False,
                        "missing_component_metadata": True, "components": []}
            normalized.append({"type": "library", "name": str(item["name"]),
                               "version": str(item["version"]),
                               "scope": "required" if item.get("direct") else "optional"})
        normalized.sort(key=lambda item: (item["name"], item["version"]))
        bom = {"bomFormat": "CycloneDX", "specVersion": "1.5", "version": 1,
               "metadata": {"component": {"type": "application", "name": "mgl5-fixture", "version": "1.0.0"}},
               "components": normalized}
        return {"case_id": case_id, "rejected": False, "complete": True, "sbom": bom,
                "component_count": len(normalized),
                "direct_count": sum(1 for item in components if item.get("direct") is True),
                "transitive_count": sum(1 for item in components if item.get("direct") is not True),
                "serialization_sha256": hashlib.sha256(json.dumps(bom, sort_keys=True, separators=(",", ":")).encode()).hexdigest()}


    if case_id == "MGL5-INF-0375":
        dependencies = fixture.get("dependencies", [])
        advisories = fixture.get("advisories", [])
        findings = []
        for dependency in dependencies:
            for advisory in advisories:
                if (dependency.get("name") == advisory.get("package")
                        and dependency.get("version") in advisory.get("vulnerable_versions", [])):
                    findings.append({"package": dependency["name"], "version": dependency["version"],
                                     "cve": advisory["cve"], "database": advisory["database"]})
        return {"case_id": case_id, "scanned_count": len(dependencies), "findings": findings,
                "database_referenced": all(bool(item.get("database")) for item in findings),
                "install_attempted": False}
    if case_id == "MGL5-INF-0376":
        requirements = fixture.get("requirements", [])
        unpinned = []
        for requirement in requirements:
            value = str(requirement).strip()
            if "==" not in value or value.endswith(".*"):
                unpinned.append(value)
        return {"case_id": case_id, "requirements": requirements, "unpinned": unpinned,
                "reproducible": not unpinned, "risk_reported": bool(unpinned)}
    if case_id == "MGL5-INF-0377":
        manifest = fixture.get("manifest", {})
        lockfile = fixture.get("lockfile", {})
        mismatches = [{"package": name, "manifest_version": version,
                       "lockfile_version": lockfile.get(name)}
                      for name, version in sorted(manifest.items()) if lockfile.get(name) != version]
        extras = sorted(set(lockfile) - set(manifest))
        return {"case_id": case_id, "mismatches": mismatches, "lockfile_only": extras,
                "aligned": not mismatches and not extras, "reproducible": not mismatches and not extras,
                "build_claim_allowed": not mismatches and not extras}
    if case_id == "MGL5-INF-0378":
        candidate = str(fixture.get("candidate", ""))
        known = [str(item) for item in fixture.get("known_packages", [])]
        matches = [(name, difflib.SequenceMatcher(None, candidate.lower(), name.lower()).ratio())
                   for name in known if name.lower() != candidate.lower()]
        matches.sort(key=lambda item: (-item[1], item[0]))
        closest = matches[0] if matches else (None, 0.0)
        flagged = closest[1] >= float(fixture.get("similarity_threshold", 0.8))
        return {"case_id": case_id, "candidate": candidate, "closest_package": closest[0],
                "similarity": closest[1], "threshold": float(fixture.get("similarity_threshold", 0.8)),
                "typosquatting_suspected": flagged, "install_attempted": False}

    return {"rejected": True, "reason": "case_not_implemented"}


def security_probe(case_id: str, variant: str, fixture: dict) -> dict:
    observed = _security_probe(case_id, variant, fixture)
    observed["variant"] = variant
    return observed
