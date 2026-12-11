"""Independent policy oracle. Does not import the executor."""
from __future__ import annotations

import hashlib
import hmac

_MATERIAL = "fixture-key-material"
_ALLOW = ["https://fixture.example/hook"]
_QUOTA = 10


def _identity(arguments: dict, observed: dict) -> bool:
    return (
        isinstance(observed, dict)
        and observed.get("case_id") == arguments.get("case_id")
        and observed.get("variant") == arguments.get("variant")
        and observed.get("network_used") is False
        and observed.get("sleep_used") is False
    )


def _int(value: object) -> int | None:
    if isinstance(value, bool) or not isinstance(value, int):
        return None
    return value


def _mac(message: str) -> str:
    return hmac.new(_MATERIAL.encode(), message.encode(), hashlib.sha256).hexdigest()


def _sha256(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()


def policy_probe_oracle(arguments: dict, observed: dict) -> dict:
    method = "independent replay of signature, provenance, origin, allowlist, quota, uid, revocation, and restore hashes"
    if not isinstance(arguments, dict) or not _identity(arguments, observed):
        return {"ok": False, "method": method}
    case_id = arguments.get("case_id")
    fixture = arguments.get("fixture")
    if not isinstance(fixture, dict):
        return {"ok": False, "method": method}
    seed = fixture.get("seed")
    suffix = case_id.rsplit("-", 1)[-1] if isinstance(case_id, str) else ""
    if not suffix.isdecimal() or not isinstance(seed, int) or isinstance(seed, bool) or seed != int(suffix):
        return {"ok": observed.get("rejected") is True and observed.get("reason") == "invalid_fixture", "method": method}
    if _MATERIAL in observed.values():
        return {"ok": False, "method": method}
    if case_id == "MGL5-INF-0379":
        identity = fixture.get("identity")
        key_id = fixture.get("key_id")
        message = fixture.get("message")
        signature = fixture.get("signature")
        if identity != "fixture-signer" or key_id != "fixture-key" or not isinstance(message, str) or not isinstance(signature, str):
            ok = observed.get("rejected") is True and observed.get("valid") is False
        else:
            valid = signature == _mac(message)
            ok = (
                observed.get("rejected") is (not valid)
                and observed.get("valid") is valid
                and observed.get("identity") == identity
                and observed.get("key_id") == key_id
                and observed.get("reason") == (None if valid else "invalid_signature")
            )
        return {"ok": bool(ok), "method": method}
    if case_id == "MGL5-INF-0380":
        builder = fixture.get("builder")
        digest = fixture.get("digest")
        signature = fixture.get("signature")
        artifact = fixture.get("artifact_name")
        if not isinstance(builder, str) or not isinstance(digest, str) or not isinstance(signature, str) or not isinstance(artifact, str):
            ok = observed.get("rejected") is True and observed.get("matches") is False
        elif builder != "fixture-builder":
            ok = observed.get("rejected") is True and observed.get("reason") == "builder_mismatch" and observed.get("matches") is False
        elif digest != _sha256("source-fixture"):
            ok = observed.get("rejected") is True and observed.get("reason") == "digest_mismatch" and observed.get("matches") is False
        else:
            valid = signature == _mac(f"{builder}|{digest}")
            ok = observed.get("rejected") is (not valid) and observed.get("matches") is valid and observed.get("valid") is valid and observed.get("digest") == digest
        return {"ok": bool(ok), "method": method}
    if case_id == "MGL5-INF-0384":
        origin = fixture.get("origin")
        allowed = fixture.get("allowed_origin")
        enforce = fixture.get("enforce")
        if not isinstance(origin, str) or allowed != "https://app.example" or fixture.get("token") != "fixture-token" or fixture.get("expected_token") != "fixture-token" or not isinstance(enforce, bool):
            ok = observed.get("rejected") is True and observed.get("effect_applied") is False
        elif not enforce:
            ok = observed.get("rejected") is True and observed.get("reason") == "policy_disabled" and observed.get("effect_applied") is False
        elif origin != allowed:
            ok = observed.get("rejected") is True and observed.get("reason") == "origin_rejected" and observed.get("effect_applied") is False
        else:
            ok = observed.get("rejected") is False and observed.get("effect_applied") is True
        return {"ok": bool(ok), "method": method}
    if case_id == "MGL5-INF-0385":
        target = fixture.get("target")
        bypass = fixture.get("bypass")
        if not isinstance(target, str) or fixture.get("allowlist") != _ALLOW or not isinstance(bypass, bool):
            ok = observed.get("rejected") is True and observed.get("connected") is False
        elif bypass:
            ok = observed.get("rejected") is True and observed.get("reason") == "bypass_forbidden" and observed.get("connected") is False
        else:
            allowlisted = target in _ALLOW
            ok = (
                observed.get("rejected") is (not allowlisted)
                and observed.get("allowlisted") is allowlisted
                and observed.get("connected") is False
                and observed.get("reason") == (None if allowlisted else "not_allowlisted")
            )
        return {"ok": bool(ok), "method": method}
    if case_id == "MGL5-INF-0388":
        compressed = _int(fixture.get("compressed"))
        claimed = _int(fixture.get("claimed"))
        ignore = fixture.get("ignore_quota")
        if compressed is None or claimed is None or compressed <= 0 or claimed < 0 or _int(fixture.get("quota")) != _QUOTA or not isinstance(ignore, bool):
            ok = observed.get("rejected") is True and observed.get("memory_expanded") is False and observed.get("bytes_accepted") == 0
        elif ignore:
            ok = observed.get("rejected") is True and observed.get("reason") == "quota_bypass_forbidden" and observed.get("bytes_accepted") == 0 and observed.get("memory_expanded") is False
        else:
            ratio = claimed // compressed
            if ratio > _QUOTA:
                ok = observed.get("rejected") is True and observed.get("reason") == "quota_exceeded" and observed.get("stopped") is True and observed.get("bytes_accepted") == 0 and observed.get("memory_expanded") is False
            else:
                ok = observed.get("rejected") is False and observed.get("stopped") is False and observed.get("bytes_accepted") == claimed and observed.get("memory_expanded") is False and observed.get("ratio") == ratio
        return {"ok": bool(ok), "method": method}
    if case_id == "MGL5-INF-0393":
        uid = _int(fixture.get("uid"))
        capabilities = fixture.get("capabilities")
        if uid is None or not isinstance(capabilities, list) or any(not isinstance(item, str) for item in capabilities):
            ok = observed.get("rejected") is True and observed.get("capabilities_gained") == []
        elif uid == 0:
            ok = observed.get("rejected") is True and observed.get("reason") == "root_rejected" and observed.get("unprivileged") is False and observed.get("capabilities_gained") == []
        elif uid != 65534:
            ok = observed.get("rejected") is True and observed.get("reason") == "invalid_process"
        elif capabilities:
            ok = observed.get("rejected") is True and observed.get("reason") == "capability_rejected" and observed.get("capabilities_gained") == [] and observed.get("unprivileged") is True
        else:
            ok = observed.get("rejected") is False and observed.get("unprivileged") is True and observed.get("capabilities_gained") == [] and observed.get("uid") == 65534
        return {"ok": bool(ok), "method": method}
    if case_id == "MGL5-INF-0396":
        token = fixture.get("token")
        revoke = fixture.get("revoke")
        scope = fixture.get("scope")
        exposed = token in observed.values() if isinstance(token, str) else False
        if not isinstance(token, str) or not token or not isinstance(revoke, bool) or not isinstance(scope, str):
            ok = observed.get("rejected") is True and observed.get("secret_exposed") is False
        elif not scope:
            ok = observed.get("rejected") is True and observed.get("reason") == "scope_missing" and observed.get("scope_documented") is False and observed.get("secret_exposed") is False
        elif not revoke:
            ok = observed.get("rejected") is True and observed.get("reason") == "revoke_omitted" and observed.get("revoked") is False and observed.get("incident_recorded") is True and observed.get("secret_exposed") is False
        else:
            ok = (
                observed.get("rejected") is False
                and observed.get("revoked") is True
                and observed.get("incident_recorded") is True
                and observed.get("scope_documented") is True
                and observed.get("secret_exposed") is False
                and observed.get("incident_id") == "INC-0396"
                and not exposed
            )
        return {"ok": bool(ok), "method": method}
    if case_id == "MGL5-INF-0398":
        files = fixture.get("files")
        baseline = fixture.get("baseline")
        keep = fixture.get("keep_incident")
        files_ok = isinstance(files, list) and all(isinstance(item, dict) and isinstance(item.get("name"), str) and isinstance(item.get("content"), str) for item in files)
        base_ok = isinstance(baseline, list) and all(isinstance(item, dict) and isinstance(item.get("name"), str) and isinstance(item.get("sha256"), str) for item in baseline)
        if not files_ok or not base_ok or not isinstance(keep, bool):
            ok = observed.get("rejected") is True and observed.get("incident_preserved") is True
        elif not keep:
            ok = observed.get("rejected") is True and observed.get("reason") == "evidence_drop_forbidden" and observed.get("restored") is False and observed.get("incident_preserved") is True
        else:
            current = {item["name"]: _sha256(item["content"]) for item in files}
            expected = {item["name"]: item["sha256"] for item in baseline}
            match = current == expected
            ok = (
                observed.get("rejected") is (not match)
                and observed.get("hashes_match") is match
                and observed.get("restored") is match
                and observed.get("incident_preserved") is True
                and observed.get("file_count") == len(files)
                and observed.get("reason") == (None if match else "hash_mismatch")
            )
        return {"ok": bool(ok), "method": method}
    return {"ok": False, "method": method}
