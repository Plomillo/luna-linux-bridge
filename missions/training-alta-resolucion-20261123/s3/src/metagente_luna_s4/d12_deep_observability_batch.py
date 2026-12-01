"""Typed normal plans for D12 deep observability cases INF-0591..0600."""
from __future__ import annotations

CASES = [
    {
        "case_id": f"MGL5-INF-{number:04d}",
        "capability_id": "d12_deep_observability",
        "arguments": {
            "case_id": f"MGL5-INF-{number:04d}",
            "variant": "normal",
            "fixture": {"seed": number},
        },
        "fixture_provenance": (
            "PROGRAMA_DE_ENTRENAMIENTO_DE_ALTA_RESOLUCION.txt; "
            f"INF-{number:04d}; isolated local measurement or controlled lab scenario"
        ),
    }
    for number in range(591, 601)
]
