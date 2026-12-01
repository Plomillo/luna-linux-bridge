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


def test_extract_actual_c05_backlog_format():
    excerpt = """[MGL5-INF-0401] D09 — Clasificar 100 muestras sintéticas balanceadas
FUENTE/OPERACIÓN: Clasificar 100 muestras sintéticas balanceadas.
FIXTURE+EJECUCIÓN: Semilla 401; 100 muestras, 50 por clase.
PASS: Matriz de confusión de 2x2 y métricas reproducibles.
ORÁCULO: Recalcular TP, TN, FP y FN desde las etiquetas."""
    fields = extract_source_fields(excerpt, "MGL5-INF-0401")
    assert fields["title"].startswith("D09")
    assert fields["domain"].startswith("D09")
    assert fields["operation"].startswith("Clasificar 100")
    assert fields["fixture_instruction"].startswith("Semilla 401")
    assert fields["missing_fields"] == []


def test_coverage_partition_is_dynamic_and_source_bound():
    from tools.materialize_c05_pending_plans import partition_source_population

    backlog = [{"CASE_ID": f"MGL5-INF-{i:04d}"} for i in range(1, 1001)]
    for ready_count, pending_count in ((353, 647), (366, 634)):
        coverage = [
            {"CASE_ID": f"MGL5-INF-{i:04d}", "ready_for_execution": i <= ready_count}
            for i in range(1, 1001)
        ]
        by_id, ready, pending = partition_source_population(backlog, coverage)
        assert len(by_id) == 1000
        assert len(ready) == ready_count
        assert len(pending) == pending_count
        assert set(ready).isdisjoint(pending)
        assert set(ready) | set(pending) == set(by_id)


def test_common_protocol_does_not_fabricate_case_specific_control_inputs():
    excerpt = """[MGL5-INF-0001] UTF-8 ASCII | D01 REPRESENTACIÓN, CODIFICACIÓN Y SERIALIZACIÓN
FUENTE/OPERACIÓN: Codificar "Luna-2026" en UTF-8 y decodificarlo.
FIXTURE+EJECUCIÓN: FX-MGL5-INF-0001; seed=0001; literales=8, 2026.
PASS: El texto recuperado es idéntico y los bytes coinciden con el vector UTF-8.
ORÁCULO: Decoder alternativo/bytes independiente del sistema probado.
"""
    fields = extract_source_fields(excerpt, "MGL5-INF-0001")
    assert fields["operation"].startswith("Codificar")
    assert fields["fixture_instruction"].startswith("FX-MGL5-INF-0001")
    assert fields["pass_criterion"].startswith("El texto recuperado")
    assert fields["oracle_requirement"].startswith("Decoder alternativo")
    assert fields["negative_requirement"] is None
    assert fields["boundary_requirement"] is None


def test_coverage_partition_rejects_population_mismatch():
    import pytest
    from tools.materialize_c05_pending_plans import partition_source_population

    backlog = [{"CASE_ID": f"MGL5-INF-{i:04d}"} for i in range(1, 1001)]
    coverage = [
        {"CASE_ID": f"MGL5-INF-{i:04d}", "ready_for_execution": False}
        for i in range(1, 1000)
    ]
    with pytest.raises(ValueError, match="exactly 1,000"):
        partition_source_population(backlog, coverage)
