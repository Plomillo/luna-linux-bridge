"""Source-bound policy probes for eight D08 cases.

No sockets, no sleeps, no filesystem, and no real allocation.
Signature material stays inside the probe and is never copied to the result.
"""
from __future__ import annotations

import hashlib
import hmac

_CASES = {
    "MGL5-INF-0379",
    "MGL5-INF-0380",
    "MGL5-INF-0384",
    "MGL5-INF-0385",
    "MGL5-INF-0388",
    "MGL5-INF-0393",
    "MGL5-INF-0396",
    "MGL5-INF-0398",
}
_MATERIAL = "fixture-key-material"
_ALLOW = ["https://fixture.example/hook"]
_QUOTA = 10


def _base(case_id: str, variant: str, rejected: bool, reason: str | None) -> dict:
    return {
        "case_id": case_id,
        "variant": variant,
        "rejected": rejected,
        "reason": reason,
        "network_used": False,
        "sleep_used": False,
    }


def _seed_ok(case_id: str, fixture: dict) -> bool:
    if not isinstance(fixture, dict):
        return False
    seed = fixture.get("seed")
    suffix = case_id.rsplit("-", 1)[-1]
    return suffix.isdecimal() and isinstance(seed, int) and not isinstance(seed, bool) and seed == int(suffix)


def _int(value: object) -> int | None:
    if isinstance(value, bool) or not isinstance(value, int):
        return None
    return value


def _mac(message: str) -> str:
    return hmac.new(_MATERIAL.encode(), message.encode(), hashlib.sha256).hexdigest()


def _sha256(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()


def policy_probe(case_id: str, variant: str, fixture: dict) -> dict:
    if case_id not in _CASES or variant not in {"normal", "negative", "boundary"} or not _seed_ok(case_id, fixture):
        return _base(case_id, variant, True, "invalid_fixture")
    if case_id == "MGL5-INF-0379":
        identity = fixture.get("identity")
        key_id = fixture.get("key_id")
        message = fixture.get("message")
        signature = fixture.get("signature")
        if identity != "fixture-signer" or key_id != "fixture-key" or not isinstance(message, str) or not isinstance(signature, str):
            row = _base(case_id, variant, True, "invalid_signature_input")
            row.update({"valid": False, "identity": None, "key_id": None})
            return row
        valid = signature == _mac(message)
        row = _base(case_id, variant, not valid, None if valid else "invalid_signature")
        row.update({"valid": valid, "identity": identity, "key_id": key_id, "algorithm": "hmac-sha256"})
        return row
    if case_id == "MGL5-INF-0380":
        builder = fixture.get("builder")
        digest = fixture.get("digest")
        signature = fixture.get("signature")
        artifact = fixture.get("artifact_name")
        if not isinstance(builder, str) or not isinstance(digest, str) or not isinstance(signature, str) or not isinstance(artifact, str):
            row = _base(case_id, variant, True, "invalid_attestation")
            row.update({"matches": False, "valid": False})
            return row
        expected = _sha256("source-fixture")
        if builder != "fixture-builder":
            row = _base(case_id, variant, True, "builder_mismatch")
            row.update({"matches": False, "valid": False, "builder": builder, "digest": digest})
            return row
        if digest != expected:
            row = _base(case_id, variant, True, "digest_mismatch")
            row.update({"matches": False, "valid": False, "builder": builder, "digest": digest})
            return row
        valid = signature == _mac(f"{builder}|{digest}")
        row = _base(case_id, variant, not valid, None if valid else "attestation_invalid")
        row.update({"matches": valid, "valid": valid, "builder": builder, "digest": digest})
        return row
    if case_id == "MGL5-INF-0384":
        origin = fixture.get("origin")
        allowed = fixture.get("allowed_origin")
        token = fixture.get("token")
        expected = fixture.get("expected_token")
        enforce = fixture.get("enforce")
        if (
            not isinstance(origin, str)
            or allowed != "https://app.example"
            or token != "fixture-token"
            or expected != "fixture-token"
            or not isinstance(enforce, bool)
        ):
            row = _base(case_id, variant, True, "invalid_request")
            row.update({"effect_applied": False})
            return row
        if not enforce:
            row = _base(case_id, variant, True, "policy_disabled")
            row.update({"effect_applied": False})
            return row
        if origin != allowed:
            row = _base(case_id, variant, True, "origin_rejected")
            row.update({"effect_applied": False})
            return row
        row = _base(case_id, variant, False, None)
        row.update({"effect_applied": True})
        return row
    if case_id == "MGL5-INF-0385":
        target = fixture.get("target")
        allowlist = fixture.get("allowlist")
        bypass = fixture.get("bypass")
        if not isinstance(target, str) or allowlist != _ALLOW or not isinstance(bypass, bool):
            row = _base(case_id, variant, True, "invalid_target")
            row.update({"connected": False, "allowlisted": False})
            return row
        if bypass:
            row = _base(case_id, variant, True, "bypass_forbidden")
            row.update({"connected": False, "allowlisted": False})
            return row
        allowlisted = target in allowlist
        row = _base(case_id, variant, not allowlisted, None if allowlisted else "not_allowlisted")
        row.update({"connected": False, "allowlisted": allowlisted})
        return row
    if case_id == "MGL5-INF-0388":
        compressed = _int(fixture.get("compressed"))
        claimed = _int(fixture.get("claimed"))
        quota = _int(fixture.get("quota"))
        ignore = fixture.get("ignore_quota")
        if compressed is None or claimed is None or compressed <= 0 or claimed < 0 or quota != _QUOTA or not isinstance(ignore, bool):
            row = _base(case_id, variant, True, "invalid_ratio")
            row.update({"stopped": True, "bytes_accepted": 0, "memory_expanded": False})
            return row
        if ignore:
            row = _base(case_id, variant, True, "quota_bypass_forbidden")
            row.update({"stopped": True, "bytes_accepted": 0, "memory_expanded": False})
            return row
        ratio = claimed // compressed
        if ratio > quota:
            row = _base(case_id, variant, True, "quota_exceeded")
            row.update({"stopped": True, "bytes_accepted": 0, "memory_expanded": False, "ratio": ratio})
            return row
        row = _base(case_id, variant, False, None)
        row.update({"stopped": False, "bytes_accepted": claimed, "memory_expanded": False, "ratio": ratio})
        return row
    if case_id == "MGL5-INF-0393":
        uid = _int(fixture.get("uid"))
        capabilities = fixture.get("capabilities")
        if uid is None or not isinstance(capabilities, list) or any(not isinstance(item, str) for item in capabilities):
            row = _base(case_id, variant, True, "invalid_process")
            row.update({"unprivileged": False, "capabilities_gained": []})
            return row
        if uid == 0:
            row = _base(case_id, variant, True, "root_rejected")
            row.update({"unprivileged": False, "capabilities_gained": [], "uid": uid})
            return row
        if uid != 65534:
            row = _base(case_id, variant, True, "invalid_process")
            row.update({"unprivileged": False, "capabilities_gained": [], "uid": uid})
            return row
        if capabilities:
            row = _base(case_id, variant, True, "capability_rejected")
            row.update({"unprivileged": True, "capabilities_gained": [], "uid": uid})
            return row
        row = _base(case_id, variant, False, None)
        row.update({"unprivileged": True, "capabilities_gained": [], "uid": uid})
        return row
    if case_id == "MGL5-INF-0396":
        token = fixture.get("token")
        revoke = fixture.get("revoke")
        scope = fixture.get("scope")
        if not isinstance(token, str) or not token or not isinstance(revoke, bool) or not isinstance(scope, str):
            row = _base(case_id, variant, True, "invalid_incident")
            row.update({"incident_recorded": False, "revoked": False, "scope_documented": False, "secret_exposed": False})
            return row
        if not scope:
            row = _base(case_id, variant, True, "scope_missing")
            row.update({"incident_recorded": True, "revoked": False, "scope_documented": False, "secret_exposed": False})
            return row
        if not revoke:
            row = _base(case_id, variant, True, "revoke_omitted")
            row.update({"incident_recorded": True, "revoked": False, "scope_documented": True, "secret_exposed": False})
            return row
        row = _base(case_id, variant, False, None)
        row.update({
            "incident_recorded": True,
            "revoked": True,
            "scope_documented": True,
            "secret_exposed": False,
            "incident_id": "INC-0396",
        })
        return row
    files = fixture.get("files")
    baseline = fixture.get("baseline")
    keep = fixture.get("keep_incident")
    if (
        not isinstance(files, list)
        or not isinstance(baseline, list)
        or not isinstance(keep, bool)
        or any(not isinstance(item, dict) or not isinstance(item.get("name"), str) or not isinstance(item.get("content"), str) for item in files)
        or any(not isinstance(item, dict) or not isinstance(item.get("name"), str) or not isinstance(item.get("sha256"), str) for item in baseline)
    ):
        row = _base(case_id, variant, True, "invalid_restore")
        row.update({"hashes_match": False, "restored": False, "incident_preserved": True, "file_count": 0})
        return row
    if not keep:
        row = _base(case_id, variant, True, "evidence_drop_forbidden")
        row.update({"hashes_match": False, "restored": False, "incident_preserved": True, "file_count": len(files)})
        return row
    current = {item["name"]: _sha256(item["content"]) for item in files}
    expected = {item["name"]: item["sha256"] for item in baseline}
    match = current == expected
    row = _base(case_id, variant, not match, None if match else "hash_mismatch")
    row.update({
        "hashes_match": match,
        "restored": match,
        "incident_preserved": True,
        "file_count": len(files),
    })
    return row
