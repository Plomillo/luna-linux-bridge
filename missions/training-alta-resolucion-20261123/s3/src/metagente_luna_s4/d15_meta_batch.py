"""Source-literal-derived normal D15 plans for generator/metamodel cases 0701-0710."""
from __future__ import annotations

CASES = [
    {"case_id": "MGL5-INF-0701", "capability_id": "d15_meta_0701", "arguments": {
        "case_id": "MGL5-INF-0701", "variant": "normal",
        "fixture": {"table": "users", "features": [
            {"name": "age", "type": "integer", "unit": "years"},
            {"name": "income", "type": "number", "unit": "USD"},
        ], "target": {"name": "eligible", "type": "boolean", "unit": "1"},
        "domain_constraints": [{"field": "age", "minimum": 0}, {"field": "income", "minimum": 0}]},
    }, "fixture_provenance": "SOURCE_DERIVED_TYPED_MINIMAL"},
    {"case_id": "MGL5-INF-0702", "capability_id": "d15_meta_0702", "arguments": {
        "case_id": "MGL5-INF-0702", "variant": "normal",
        "fixture": {"problem": "tabular-classification", "count": 20},
    }, "fixture_provenance": "SOURCE_LITERAL: count=20"},
    {"case_id": "MGL5-INF-0703", "capability_id": "d15_meta_0703", "arguments": {
        "case_id": "MGL5-INF-0703", "variant": "normal",
        "fixture": {"memory_limit_mib": 64, "candidates": [
            {"candidate_id": "A", "estimated_memory_mib": 24, "over_limit_declared": False},
            {"candidate_id": "B", "estimated_memory_mib": 64, "over_limit_declared": False},
            {"candidate_id": "C", "estimated_memory_mib": 72, "over_limit_declared": True},
        ]},
    }, "fixture_provenance": "SOURCE_LITERAL: memory ceiling=64 MiB"},
    {"case_id": "MGL5-INF-0704", "capability_id": "d15_meta_0704", "arguments": {
        "case_id": "MGL5-INF-0704", "variant": "normal",
        "fixture": {"outputs": [
            {"name": "age", "type": "integer", "unit": "years"},
            {"name": "score", "type": "number", "unit": "points"},
            {"name": "enabled", "type": "boolean", "unit": "1"},
        ]},
    }, "fixture_provenance": "SOURCE_DERIVED_TYPED_MINIMAL"},
    {"case_id": "MGL5-INF-0705", "capability_id": "d15_meta_0705", "arguments": {
        "case_id": "MGL5-INF-0705", "variant": "normal",
        "fixture": {"nodes": ["fetch", "parse", "validate"], "dependencies": [["fetch", "parse"], ["parse", "validate"]], "require_dag": True},
    }, "fixture_provenance": "SOURCE_DERIVED_TYPED_MINIMAL"},
    {"case_id": "MGL5-INF-0706", "capability_id": "d15_meta_0706", "arguments": {
        "case_id": "MGL5-INF-0706", "variant": "normal",
        "fixture": {"fields": [
            {"name": "user_id", "type": "string"},
            {"name": "age", "type": "integer"},
            {"name": "active", "type": "boolean"},
        ], "valid_example": {"user_id": "u-1", "age": 32, "active": True},
        "invalid_example": {"user_id": "u-2", "age": "thirty-two", "active": False}},
    }, "fixture_provenance": "SOURCE_DERIVED_TYPED_MINIMAL"},
    {"case_id": "MGL5-INF-0707", "capability_id": "d15_meta_0707", "arguments": {
        "case_id": "MGL5-INF-0707", "variant": "normal",
        "fixture": {"classes": ["Person", "Employee", "Contractor"],
        "subclass_of": [["Employee", "Person"], ["Contractor", "Person"]],
        "disjoint": [["Employee", "Contractor"]],
        "instance": {"id": "worker-1", "types": ["Employee"]}},
    }, "fixture_provenance": "SOURCE_DERIVED_FINITE_ONTOLOGY_PROFILE"},
    {"case_id": "MGL5-INF-0708", "capability_id": "d15_meta_0708", "arguments": {
        "case_id": "MGL5-INF-0708", "variant": "normal",
        "fixture": {"rules": [
            {"label": "low", "lower": 0, "upper": 50},
            {"label": "medium", "lower": 50, "upper": 80},
            {"label": "high", "lower": 80, "upper": 101},
        ], "scores": [0, 49, 50, 79, 80, 100]},
    }, "fixture_provenance": "SOURCE_DERIVED_TRUTH_TABLE"},
    {"case_id": "MGL5-INF-0709", "capability_id": "d15_meta_0709", "arguments": {
        "case_id": "MGL5-INF-0709", "variant": "normal",
        "fixture": {"max_components": 5, "candidates": [
            {"candidate_id": "M3", "components": ["input", "model", "output"]},
            {"candidate_id": "M5", "components": ["input", "normalize", "model", "validate", "output"]},
        ]},
    }, "fixture_provenance": "SOURCE_LITERAL: maximum=5 components"},
    {"case_id": "MGL5-INF-0710", "capability_id": "d15_meta_0710", "arguments": {
        "case_id": "MGL5-INF-0710", "variant": "normal",
        "fixture": {"candidates": [
            {"candidate_id": "A", "cost": 10, "precision": 0.90},
            {"candidate_id": "B", "cost": 8, "precision": 0.85},
            {"candidate_id": "C", "cost": 11, "precision": 0.91},
            {"candidate_id": "D", "cost": 13, "precision": 0.89},
        ]},
    }, "fixture_provenance": "SOURCE_DERIVED_COST_PRECISION_FRONTIER"},
]
