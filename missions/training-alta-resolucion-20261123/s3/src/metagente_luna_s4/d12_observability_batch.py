"""Typed source-bound normal plans for D12 observability INF-0551..0600."""
from __future__ import annotations

CASES = [
    {
        "case_id": f"MGL5-INF-{number:04d}",
        "capability_id": "d12_observability_probe",
        "arguments": {"case_id": f"MGL5-INF-{number:04d}", "variant": "normal", "fixture": {"seed": number}},
        "fixture_provenance": f"PROGRAMA_DE_ENTRENAMIENTO_DE_ALTA_RESOLUCION.txt; D12 candidate simulation MGL5-INF-{number:04d}; no executable plan is asserted by this batch."
    }
    for number in range(551, 601)
]
