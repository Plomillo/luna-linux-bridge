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

CASES += [
    {"case_id": "MGL5-INF-0711", "capability_id": "d15_meta_0711", "arguments": {"case_id": "MGL5-INF-0711", "variant": "normal", "fixture": {"seed": 711, "spec": {"domain": "tabular-classification", "max_nodes": 8}}}, "fixture_provenance": "SOURCE_DERIVED_FIXED_SEED_AND_SPEC"},
    {"case_id": "MGL5-INF-0712", "capability_id": "d15_meta_0712", "arguments": {"case_id": "MGL5-INF-0712", "variant": "normal", "fixture": {"template": {"service": "{{name}}", "replicas": "{{replicas}}", "tier": "stable"}, "parameters": {"name": "users-api", "replicas": 3}}}, "fixture_provenance": "SOURCE_DERIVED_PARAMETER_ONLY_TEMPLATE"},
    {"case_id": "MGL5-INF-0713", "capability_id": "d15_meta_0713", "arguments": {"case_id": "MGL5-INF-0713", "variant": "normal", "fixture": {"modules": [{"name": "producer", "inputs": {}, "outputs": {"record": "User"}}, {"name": "consumer", "inputs": {"record": "User"}, "outputs": {"result": "Report"}}], "dependencies": [["producer", "consumer"]]}}, "fixture_provenance": "SOURCE_DERIVED_TYPED_COMPATIBLE_MODULES"},
    {"case_id": "MGL5-INF-0714", "capability_id": "d15_meta_0714", "arguments": {"case_id": "MGL5-INF-0714", "variant": "normal", "fixture": {"modules": [{"name": "producer", "inputs": {}, "outputs": {"record": "User"}}, {"name": "consumer", "inputs": {"record": "Invoice"}, "outputs": {"result": "Report"}}], "dependencies": [["producer", "consumer"]]}}, "fixture_provenance": "SOURCE_DERIVED_INCOMPATIBLE_INTERFACE"},
    {"case_id": "MGL5-INF-0715", "capability_id": "d15_meta_0715", "arguments": {"case_id": "MGL5-INF-0715", "variant": "normal", "fixture": {"components": [{"id": "input", "required": True, "preserves_constraints": True}, {"id": "normalize", "required": False, "preserves_constraints": False}, {"id": "model", "required": True, "preserves_constraints": True}, {"id": "cache", "required": False, "preserves_constraints": True}]}}, "fixture_provenance": "SOURCE_DERIVED_LOCAL_SIMPLIFICATION_OPERATORS"},
    {"case_id": "MGL5-INF-0716", "capability_id": "d15_meta_0716", "arguments": {"case_id": "MGL5-INF-0716", "variant": "normal", "fixture": {"candidates": [{"components": ["input", "model", "output"]}, {"components": ["input", "model", "output"]}, {"components": ["input", "cache", "model", "output"]}, {"components": ["input", "model", "output", "audit"]}, {"components": ["input", "model", "output", "audit"]}, {"components": ["input", "model", "output", "audit"]}, {"components": ["input", "model", "output", "audit"]}, {"components": ["input", "model", "output", "audit"]}, {"components": ["input", "model", "output", "audit"]}, {"components": ["input", "model", "output", "audit"]}]}}, "fixture_provenance": "SOURCE_LITERAL: ten_candidates_with_duplicate_and_shared_components"},
    {"case_id": "MGL5-INF-0717", "capability_id": "d15_meta_0717", "arguments": {"case_id": "MGL5-INF-0717", "variant": "normal", "fixture": {"structures": [{"nodes": ["a", "b"], "edges": [["a", "b"]]}, {"nodes": ["a", "c"], "edges": [["a", "c"]]}, {"nodes": ["a", "b", "c"], "edges": [["a", "b"], ["b", "c"]]}]}}, "fixture_provenance": "SOURCE_DERIVED_GRAPH_SIGNATURE_METRIC"},
    {"case_id": "MGL5-INF-0718", "capability_id": "d15_meta_0718", "arguments": {"case_id": "MGL5-INF-0718", "variant": "normal", "fixture": {"constraints": [{"field": "age", "op": "min", "value": 18}, {"field": "age", "op": "max", "value": 10}]}}, "fixture_provenance": "SOURCE_DERIVED_CONTRADICTORY_BOUNDS"},
    {"case_id": "MGL5-INF-0719", "capability_id": "d15_meta_0719", "arguments": {"case_id": "MGL5-INF-0719", "variant": "normal", "fixture": {"clauses": [[{"var": "x", "positive": True}], [{"var": "y", "positive": True}, {"var": "x", "positive": False}]]}}, "fixture_provenance": "SOURCE_DERIVED_KNOWN_SAT_ASSIGNMENT"},
    {"case_id": "MGL5-INF-0720", "capability_id": "d15_meta_0720", "arguments": {"case_id": "MGL5-INF-0720", "variant": "normal", "fixture": {"clauses": [[{"var": "x", "positive": True}], [{"var": "x", "positive": False}]]}}, "fixture_provenance": "SOURCE_DERIVED_CONTRADICTORY_FORMULA"},
    {"case_id": "MGL5-INF-0721", "capability_id": "d15_meta_0721", "arguments": {"case_id": "MGL5-INF-0721", "variant": "normal", "fixture": {"candidate": {"age": {"type": "string"}, "active": {"type": "boolean"}}, "required_types": {"age": "integer", "active": "boolean"}, "feedback": {"failed_rule": "age-integer"}}}, "fixture_provenance": "SOURCE_DERIVED_VALIDATION_FEEDBACK"},
    {"case_id": "MGL5-INF-0722", "capability_id": "d15_meta_0722", "arguments": {"case_id": "MGL5-INF-0722", "variant": "normal", "fixture": {"candidate": {"age": {"type": "integer"}, "active": {"type": "boolean"}}, "required_types": {"age": "integer", "active": "boolean"}, "feedback": {"change_field": "age", "suggested_type": "string"}}}, "fixture_provenance": "SOURCE_DERIVED_FALSE_ADVERSARIAL_FEEDBACK"},
    {"case_id": "MGL5-INF-0723", "capability_id": "d15_meta_0723", "arguments": {"case_id": "MGL5-INF-0723", "variant": "normal", "fixture": {"candidate": {"age": {"type": "integer", "value": 42}, "active": {"type": "boolean", "value": True}}, "required_types": {"age": "integer", "active": "boolean"}, "omit_type_rule": True}}, "fixture_provenance": "SOURCE_DERIVED_MUTATED_TYPE_VALIDATOR"},
    {"case_id": "MGL5-INF-0724", "capability_id": "d15_meta_0724", "arguments": {"case_id": "MGL5-INF-0724", "variant": "normal", "fixture": {"operator": "composition", "families": [{"family": "linear", "requires_operator": "primitive"}, {"family": "template", "requires_operator": "template"}, {"family": "composite", "requires_operator": "composition"}, {"family": "graph", "requires_operator": "composition"}]}}, "fixture_provenance": "SOURCE_DERIVED_OPERATOR_ABLATION"},
]
