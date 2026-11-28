"""Source-bound DNS cases INF-0257..0262 with loopback-only fixtures."""
from __future__ import annotations

CASES = [
    {
        "case_id": f"MGL5-INF-{number:04d}",
        "capability_id": "d06_dns_probe",
        "arguments": {
            "case_id": f"MGL5-INF-{number:04d}",
            "variant": "normal",
            "fixture": {"timeout_seconds": 0.15},
        },
        "fixture_provenance": "Source specifies a controlled DNS laboratory. The executor creates a UDP DNS server bound only to 127.0.0.1; no external resolver or network is used.",
    }
    for number in range(257, 264)
]
