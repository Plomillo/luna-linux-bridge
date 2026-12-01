"""Typed normal plans for genuinely executed D12 runtime cases INF-0551..0560."""
from __future__ import annotations

CASES = [
    {
        "case_id": f"MGL5-INF-{number:04d}",
        "capability_id": "d12_observability_runtime",
        "arguments": {
            "case_id": f"MGL5-INF-{number:04d}",
            "variant": "normal",
            "fixture": {"seed": number},
        },
        "fixture_provenance": (
            "PROGRAMA_DE_ENTRENAMIENTO_DE_ALTA_RESOLUCION.txt; "
            f"INF-{number:04d}; real local logging/tracing/metrics operation with disposable artifacts"
        ),
    }
    for number in (*range(551, 555), *range(556, 561))
]
