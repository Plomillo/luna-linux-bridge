"""Source-bound confinement cases. No packets and no sleeps."""
from __future__ import annotations

_NUMBERS = (381, 382, 383, 386, 387, 390, 392)

_PROVENANCE = {
    381: "Source requires an adversarial datum to stay a bound value and not expand the result set.",
    382: "Source requires an innocuous HTML marker to be escaped and not executed.",
    383: "Source requires a stored marker to be read back as text from another session.",
    386: "Source requires a path above the allowed directory to be rejected by canonicalization.",
    387: "Source requires a disallowed object type to be rejected without calling a constructor.",
    390: "Source requires a length at the 32-bit limit to be rejected before any allocation.",
    392: "Source requires a synthetic-secret file mode not to exceed owner read-write.",
}

_NORMAL = {
    381: {"rows": ["ada"], "query": "' OR '1'='1", "mode": "parameterized"},
    382: {"marker": "<b>luna</b>", "raw": False},
    383: {"marker": "<i>note</i>", "viewer": "other", "render_html": False},
    386: {"root": "app", "request": "../secret", "allow_symlink": False},
    387: {"type": "widget", "allowed": ["record"], "call_constructor": False, "value": 1},
    390: {"length": 2147483647, "extra": 1, "limit": 2147483647},
    392: {"mode": 0o600, "required": 0o600, "secret": "synthetic-secret"},
}

CASES = [
    {
        "case_id": f"MGL5-INF-{number:04d}",
        "capability_id": "d08_confine_probe",
        "arguments": {
            "case_id": f"MGL5-INF-{number:04d}",
            "variant": "normal",
            "fixture": {"seed": number, **_NORMAL[number]},
        },
        "fixture_provenance": _PROVENANCE[number],
    }
    for number in _NUMBERS
]
