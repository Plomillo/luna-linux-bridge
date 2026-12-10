"""Source-bound policy cases. No packets and no sleeps."""
from __future__ import annotations

_NUMBERS = (379, 380, 384, 385, 388, 393, 396, 398)
_COMMIT_MAC = "7db34e949914ea9ca5265cc64fdb593f0e46f9f92213733ff0b87845f04beb2e"
_EMPTY_MAC = "17410c078506744c28167c212429072dfcf372f0c2981d0b55bb6c80a56f4a16"
_DIGEST = "93b9a5429155bfcee56fd1f993b106cc588f138b27598b0e066d8e1af21bf086"
_STATEMENT_MAC = "1d31690b3b305d2310e578137d51a18320a12d8aacfb2a8d9de3aee68f1a641e"
_BASELINE_SHA = "8ba8496a2525ae171ffd104d632dede6ef418d9b95962a9d88e2fcdbc8d48d24"

_PROVENANCE = {
    379: "Source requires a fixture commit signature to identify the signer, the key, and whether the signature is valid.",
    380: "Source requires a synthetic build attestation whose builder and digest match the policy.",
    384: "Source requires an unauthorized-origin change to be blocked by the origin and token policy.",
    385: "Source requires a destination outside the allowlist to be blocked before any connection.",
    388: "Source requires an extreme compression ratio to stop at the quota without expanding memory.",
    393: "Source requires an unprivileged uid and no gained capability.",
    396: "Source requires a fictional token exposure to be recorded, revoked, and scoped.",
    398: "Source requires restored bytes to match the baseline hashes while the incident record is kept.",
}

_NORMAL = {
    379: {"identity": "fixture-signer", "key_id": "fixture-key", "message": "commit-fixture", "signature": _COMMIT_MAC},
    380: {"builder": "fixture-builder", "digest": _DIGEST, "signature": _STATEMENT_MAC, "artifact_name": "artifact"},
    384: {
        "origin": "https://foreign.example",
        "allowed_origin": "https://app.example",
        "token": "fixture-token",
        "expected_token": "fixture-token",
        "enforce": True,
    },
    385: {"target": "https://foreign.example/hook", "allowlist": ["https://fixture.example/hook"], "bypass": False},
    388: {"compressed": 10, "claimed": 1000, "quota": 10, "ignore_quota": False},
    393: {"uid": 65534, "capabilities": []},
    396: {"token": "synthetic-exposed", "revoke": True, "scope": "fixture-only"},
    398: {
        "files": [{"name": "note.txt", "content": "baseline"}],
        "baseline": [{"name": "note.txt", "sha256": _BASELINE_SHA}],
        "keep_incident": True,
    },
}

CASES = [
    {
        "case_id": f"MGL5-INF-{number:04d}",
        "capability_id": "d08_policy_probe",
        "arguments": {
            "case_id": f"MGL5-INF-{number:04d}",
            "variant": "normal",
            "fixture": {"seed": number, **_NORMAL[number]},
        },
        "fixture_provenance": _PROVENANCE[number],
    }
    for number in _NUMBERS
]

NEGATIVE = {
    379: {"identity": "fixture-signer", "key_id": "fixture-key", "message": "commit-fixture", "signature": "0" * 64},
    380: {"builder": "fixture-builder", "digest": "0" * 64, "signature": _STATEMENT_MAC, "artifact_name": "artifact"},
    384: {
        "origin": "https://foreign.example",
        "allowed_origin": "https://app.example",
        "token": "fixture-token",
        "expected_token": "fixture-token",
        "enforce": False,
    },
    385: {"target": "https://fixture.example/hook", "allowlist": ["https://fixture.example/hook"], "bypass": True},
    388: {"compressed": 10, "claimed": 1000, "quota": 10, "ignore_quota": True},
    393: {"uid": 0, "capabilities": []},
    396: {"token": "synthetic-exposed", "revoke": False, "scope": "fixture-only"},
    398: {
        "files": [{"name": "note.txt", "content": "altered"}],
        "baseline": [{"name": "note.txt", "sha256": _BASELINE_SHA}],
        "keep_incident": True,
    },
}

BOUNDARY = {
    379: {"identity": "fixture-signer", "key_id": "fixture-key", "message": "", "signature": _EMPTY_MAC},
    380: {"builder": "fixture-builder", "digest": _DIGEST, "signature": _STATEMENT_MAC, "artifact_name": ""},
    384: {
        "origin": "https://app.example",
        "allowed_origin": "https://app.example",
        "token": "fixture-token",
        "expected_token": "fixture-token",
        "enforce": True,
    },
    385: {"target": "https://fixture.example/hook", "allowlist": ["https://fixture.example/hook"], "bypass": False},
    388: {"compressed": 10, "claimed": 100, "quota": 10, "ignore_quota": False},
    393: {"uid": 65534, "capabilities": ["CHOWN"]},
    396: {"token": "synthetic-exposed", "revoke": True, "scope": "fixture"},
    398: {"files": [], "baseline": [], "keep_incident": True},
}
