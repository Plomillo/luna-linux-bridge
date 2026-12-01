from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from tools.materialize_c05_pending_plans import build_m02_payload, extract_source_fields


def test_extract_source_fields_keeps_exact_case_requirements():
    excerpt = """### MGL5-INF-0401 — Clasificar 100 muestras sintéticas balanceadas
DOMINIO: D09 — IA y sistemas de conocimiento
FUENTE/OPERACIÓN: Clasificar 100 muestras sintéticas balanceadas.
FIXTURE+EJECUCIÓN: Semilla 401; 100 muestras, 50 por clase.
PASS: Matriz de confusión de 2x2 y métricas reproducibles.
ORÁCULO: Recalcular TP, TN, FP y FN desde las etiquetas."""
    fields = extract_source_fields(excerpt, "MGL5-INF-0401")
    assert fields["title"] == "Clasificar 100 muestras sintéticas balanceadas"
    assert fields["domain"].startswith("D09")
    assert fields["operation"].startswith("Clasificar 100")
    assert fields["fixture_instruction"].startswith("Semilla 401")
    assert fields["pass_criterion"].startswith("Matriz de confusión")
    assert fields["oracle_requirement"].startswith("Recalcular")
    assert fields["missing_fields"] == []


def test_m02_draft_uses_source_and_does_not_authorize_execution():
    fields = {
        "title": "Clasificar 100 muestras",
        "domain": "D09",
        "operation": "Clasificar 100 muestras balanceadas.",
        "fixture_instruction": "Semilla 401; 100 muestras.",
        "pass_criterion": "Matriz de confusión correcta.",
        "oracle_requirement": "Recalcular las métricas.",
        "negative_requirement": None,
        "boundary_requirement": None,
        "missing_fields": [],
    }
    payload = build_m02_payload("MGL5-INF-0401", fields, None)
    assert payload["objective"].startswith("Source-derived objective")
    assert any("Matriz de confusión correcta" in item for item in payload["acceptance_criteria"])
    assert any("Do not invent fixture literals" in item for item in payload["constraints"])
    assert "execution_authorized" not in payload
