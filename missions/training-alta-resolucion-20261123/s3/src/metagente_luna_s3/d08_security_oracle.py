"""Independent D08 oracle; recomputes policy outcomes from fixture inputs."""
from __future__ import annotations

import hashlib
import hmac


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
    return {"ok": bool(ok), "method": "independent-fixture-policy-recomputation"}
