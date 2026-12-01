"""Source-bound typed normal plans for D11 orchestration INF-0501..0550."""
from __future__ import annotations

SOURCE_SHA256 = "f67c32d898be78e73ba1acac050349baef9c1fb6adeb59fef15e53821b88daf"

CASES = [
    {
        "case_id": f"MGL5-INF-{number:04d}",
        "capability_id": "d11_orchestration_probe",
        "arguments": {"case_id": f"MGL5-INF-{number:04d}", "variant": "normal", "fixture": {"seed": number}},
        "fixture_provenance": f"PROGRAMA_DE_ENTRENAMIENTO_DE_ALTA_RESOLUCION.txt SHA-256 {SOURCE_SHA256}; D11 source case MGL5-INF-{number:04d}; exact source operation and PASS criterion are embedded by the C05 plan compiler."
    }
    for number in range(501, 551)
]
