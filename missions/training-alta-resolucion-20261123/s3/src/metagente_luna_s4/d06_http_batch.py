"""Source-bound HTTP cases INF-0272..0275 and INF-0277..0280."""
from __future__ import annotations

_CASE_NUMBERS = (272, 273, 274, 275, 276, 277, 278, 279, 280)
CASES = [
    {
        "case_id": f"MGL5-INF-{number:04d}",
        "capability_id": "d06_http_probe",
        "arguments": {
            "case_id": f"MGL5-INF-{number:04d}",
            "variant": "normal",
            "fixture": {"timeout_seconds": 2.0},
        },
        "fixture_provenance": "Source directs creation of a typed minimal HTTP fixture. The executor starts a deterministic HTTP server bound only to 127.0.0.1, captures request/response state, and makes no external network calls.",
    }
    for number in _CASE_NUMBERS
]
