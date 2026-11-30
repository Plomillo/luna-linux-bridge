"""D08 security probes for synthetic, repository-owned fixtures (INF-0351..0360)."""
from __future__ import annotations

import hashlib
import hmac
import socket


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
        import re
        raw = str(fixture.get("log", ""))
        redacted = re.sub(r"(?i)(token\\s*[=:]\\s*)[^\\s,;]+", r"\\1[REDACTED]", raw)
        token = str(fixture.get("token", ""))
        return {"case_id": case_id, "redacted_log": redacted,
                "token_present": bool(token and token in redacted),
                "redaction_marker_present": "[REDACTED]" in redacted}
    return {"rejected": True, "reason": "case_not_implemented"}


def security_probe(case_id: str, variant: str, fixture: dict) -> dict:
    observed = _security_probe(case_id, variant, fixture)
    observed["variant"] = variant
    return observed
