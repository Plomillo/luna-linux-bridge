"""Typed normal plans for D12 resilience controls INF-0573..0577."""
from __future__ import annotations

CASES = [
    {
        "case_id": f"MGL5-INF-{number:04d}",
        "capability_id": "d12_resilience",
        "arguments": {
            "case_id": f"MGL5-INF-{number:04d}",
            "variant": "normal",
            "fixture": {"seed": number},
        },
        "fixture_provenance": (
            "PROGRAMA_DE_ENTRENAMIENTO_DE_ALTA_RESOLUCION.txt; "
            f"INF-{number:04d}; deterministic local resilience state-machine fixture and artifact"
        ),
    }
    for number in range(573, 578)
]
