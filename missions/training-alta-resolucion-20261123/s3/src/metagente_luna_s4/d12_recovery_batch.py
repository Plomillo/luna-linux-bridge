"""Typed normal plans for D12 failover, RTO and RPO cases INF-0578..0580."""
from __future__ import annotations

CASES = [
    {
        "case_id": f"MGL5-INF-{number:04d}",
        "capability_id": "d12_recovery",
        "arguments": {
            "case_id": f"MGL5-INF-{number:04d}",
            "variant": "normal",
            "fixture": {"seed": number},
        },
        "fixture_provenance": (
            "PROGRAMA_DE_ENTRENAMIENTO_DE_ALTA_RESOLUCION.txt; "
            f"INF-{number:04d}; local loopback service or SQLite durability fixture"
        ),
    }
    for number in range(578, 581)
]
