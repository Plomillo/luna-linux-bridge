"""Typed normal plans for D12 SLI, SLO and alert operations INF-0562..0568."""
from __future__ import annotations

CASES = [
    {
        "case_id": f"MGL5-INF-{number:04d}",
        "capability_id": "d12_sli_alert",
        "arguments": {
            "case_id": f"MGL5-INF-{number:04d}",
            "variant": "normal",
            "fixture": {"seed": number},
        },
        "fixture_provenance": (
            "PROGRAMA_DE_ENTRENAMIENTO_DE_ALTA_RESOLUCION.txt; "
            f"INF-{number:04d}; deterministic local SLI/SLO/alert fixture with persisted artifact"
        ),
    }
    for number in range(562, 569)
]
