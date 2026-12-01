"""Source-bound typed normal plans for D11 orchestration INF-0501..0550."""
from __future__ import annotations

CASES = [
    {
        "case_id": f"MGL5-INF-{number:04d}",
        "capability_id": "d11_orchestration_probe",
        "arguments": {"case_id": f"MGL5-INF-{number:04d}", "variant": "normal", "fixture": {"seed": number}},
        "fixture_provenance": f"PROGRAMA_DE_ENTRENAMIENTO_DE_ALTA_RESOLUCION.txt; D11 source case MGL5-INF-{number:04d}; C05 plan compiler calculates SHA-256 from checked-out bytes and embeds the exact source operation and PASS criterion."
    }
    for number in range(501, 551)
]
