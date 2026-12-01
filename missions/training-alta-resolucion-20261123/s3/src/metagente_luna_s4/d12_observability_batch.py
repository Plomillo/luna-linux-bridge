"""Typed source-bound normal plans for D12 observability INF-0551..0600."""
from __future__ import annotations

SOURCE_SHA256 = "f67c32d898be78e73ba1acac050349baef9c1fb6adeb59fef15e53821b88daf"

CASES = [
    {
        "case_id": f"MGL5-INF-{number:04d}",
        "capability_id": "d12_observability_probe",
        "arguments": {"case_id": f"MGL5-INF-{number:04d}", "variant": "normal", "fixture": {"seed": number}},
        "fixture_provenance": f"PROGRAMA_DE_ENTRENAMIENTO_DE_ALTA_RESOLUCION.txt SHA-256 {SOURCE_SHA256}; D12 source case MGL5-INF-{number:04d}; compiler embeds exact source operation, acceptance criterion and oracle requirement."
    }
    for number in range(551, 601)
]
