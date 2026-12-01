"""Independent D15 reference oracles; no executor imports are used."""
from __future__ import annotations

import math


def _answer(ok: bool, method: str) -> dict:
    return {"ok": bool(ok), "result": "PASS" if ok else "FAIL", "method": method}


def _identity(arguments: dict, observed: dict, case_id: str) -> bool:
    return (
        isinstance(arguments, dict) and isinstance(observed, dict)
        and arguments.get("case_id") == case_id
        and observed.get("case_id") == case_id
        and observed.get("variant") == arguments.get("variant")
    )


def _num(value: object) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)


def d15_0701_oracle(arguments: dict, observed: dict) -> dict:
    case_id = "MGL5-INF-0701"
    fixture = arguments.get("fixture", {})
    if not _identity(arguments, observed, case_id):
        return _answer(False, "independent-classifier-schema-reference")
    fields = fixture.get("features") if isinstance(fixture, dict) else None
    target = fixture.get("target") if isinstance(fixture, dict) else None
    valid = (
        isinstance(fixture, dict) and isinstance(fixture.get("table"), str) and bool(fixture["table"])
        and isinstance(fields, list) and bool(fields) and isinstance(target, dict)
        and all(isinstance(row, dict) and isinstance(row.get("name"), str) and bool(row["name"])
                and row.get("type") in {"integer", "number", "string", "boolean"}
                and isinstance(row.get("unit"), str) and bool(row["unit"]) for row in fields)
        and len({row["name"] for row in fields if isinstance(row, dict) and isinstance(row.get("name"), str)}) == len(fields)
        and isinstance(target.get("name"), str) and target.get("type") == "boolean"
        and isinstance(target.get("unit"), str) and bool(target.get("unit"))
        and target.get("name") not in {row["name"] for row in fields if isinstance(row, dict) and "name" in row}
    )
    if not valid:
        return _answer(observed.get("rejected") is True and observed.get("reason") == "invalid-classifier-spec", "independent-classifier-schema-reference")
    model = observed.get("model")
    properties = model.get("input", {}).get("properties", {}) if isinstance(model, dict) else {}
    ok = (
        observed.get("rejected") is False
        and set(properties) == {row["name"] for row in fields}
        and all(properties[row["name"]] == {"type": row["type"], "unit": row["unit"]} for row in fields)
        and model.get("target") == {"name": target["name"], "type": target["type"], "unit": target["unit"]}
        and observed.get("feature_count") == len(fields)
    )
    return _answer(ok, "independent-classifier-schema-reference")


def d15_0702_oracle(arguments: dict, observed: dict) -> dict:
    case_id = "MGL5-INF-0702"
    if not _identity(arguments, observed, case_id):
        return _answer(False, "independent-structure-cardinality-and-signature-check")
    count = arguments.get("fixture", {}).get("count")
    if not isinstance(count, int) or isinstance(count, bool) or not 1 <= count <= 20:
        return _answer(observed.get("rejected") is True, "independent-structure-cardinality-and-signature-check")
    rows = observed.get("candidates")
    signatures = [row.get("structure_signature") for row in rows] if isinstance(rows, list) else []
    expected = count == 20
    ok = (
        observed.get("rejected") is False and isinstance(rows, list) and len(rows) == count
        and len(signatures) == len(set(signatures)) == count
        and observed.get("candidate_count") == count
        and observed.get("unique_structures") == count
        and observed.get("structural_diversity") == 1.0
    )
    return _answer(ok, "independent-structure-cardinality-and-signature-check")


def d15_0703_oracle(arguments: dict, observed: dict) -> dict:
    case_id = "MGL5-INF-0703"
    if not _identity(arguments, observed, case_id):
        return _answer(False, "independent-memory-budget-recomputation")
    fixture = arguments.get("fixture", {})
    limit = fixture.get("memory_limit_mib") if isinstance(fixture, dict) else None
    candidates = fixture.get("candidates") if isinstance(fixture, dict) else None
    valid = _num(limit) and limit > 0 and isinstance(candidates, list) and bool(candidates)
    if valid:
        valid = all(isinstance(row, dict) and isinstance(row.get("candidate_id"), str)
                    and _num(row.get("estimated_memory_mib")) and row["estimated_memory_mib"] >= 0
                    and isinstance(row.get("over_limit_declared"), bool) for row in candidates)
    missing = [row for row in candidates or [] if _num(row.get("estimated_memory_mib")) and row["estimated_memory_mib"] > limit and row.get("over_limit_declared") is not True] if valid else []
    if not valid or missing:
        return _answer(observed.get("rejected") is True, "independent-memory-budget-recomputation")
    expected_selected = [row["candidate_id"] for row in candidates if row["estimated_memory_mib"] <= limit]
    selected = observed.get("selected") or []
    ok = (
        observed.get("rejected") is False
        and [row.get("candidate_id") for row in selected] == expected_selected
        and all(row.get("estimated_memory_mib", limit + 1) <= limit for row in selected)
        and set(observed.get("declared_over_limit", [])) == {
            row["candidate_id"] for row in candidates if row["estimated_memory_mib"] > limit
        }
    )
    return _answer(ok, "independent-memory-budget-recomputation")


def d15_0704_oracle(arguments: dict, observed: dict) -> dict:
    case_id = "MGL5-INF-0704"
    if not _identity(arguments, observed, case_id):
        return _answer(False, "independent-output-type-unit-audit")
    outputs = arguments.get("fixture", {}).get("outputs") if isinstance(arguments.get("fixture"), dict) else None
    valid = isinstance(outputs, list) and bool(outputs)
    if valid:
        valid = all(isinstance(row, dict) and isinstance(row.get("name"), str) and bool(row["name"])
                    and row.get("type") in {"integer", "number", "string", "boolean"}
                    and isinstance(row.get("unit"), str) and bool(row["unit"].strip()) for row in outputs)
        valid = valid and len({row["name"] for row in outputs}) == len(outputs)
    if not valid:
        return _answer(observed.get("rejected") is True, "independent-output-type-unit-audit")
    return _answer(
        observed.get("rejected") is False and observed.get("all_typed") is True
        and observed.get("typed_outputs") == outputs,
        "independent-output-type-unit-audit",
    )


def d15_0705_oracle(arguments: dict, observed: dict) -> dict:
    case_id = "MGL5-INF-0705"
    if not _identity(arguments, observed, case_id):
        return _answer(False, "independent-depth-first-cycle-check")
    fixture = arguments.get("fixture", {})
    nodes = fixture.get("nodes") if isinstance(fixture, dict) else None
    edges = fixture.get("dependencies") if isinstance(fixture, dict) else None
    valid = isinstance(nodes, list) and bool(nodes) and len(nodes) == len(set(nodes)) and isinstance(edges, list)
    if not valid:
        return _answer(observed.get("rejected") is True, "independent-depth-first-cycle-check")
    graph = {node: [] for node in nodes}
    try:
        for left, right in edges:
            if left not in graph or right not in graph or left == right:
                return _answer(observed.get("rejected") is True, "independent-depth-first-cycle-check")
            graph[left].append(right)
    except (TypeError, ValueError):
        return _answer(observed.get("rejected") is True, "independent-depth-first-cycle-check")
    visiting, visited = set(), set()
    def visit(node: str) -> bool:
        if node in visiting:
            return False
        if node in visited:
            return True
        visiting.add(node)
        if not all(visit(child) for child in graph[node]):
            return False
        visiting.remove(node)
        visited.add(node)
        return True
    dag = all(visit(node) for node in nodes)
    if fixture.get("require_dag", True) and not dag:
        return _answer(observed.get("rejected") is True and observed.get("reason") == "dependency-cycle", "independent-depth-first-cycle-check")
    return _answer(
        observed.get("rejected") is False and observed.get("is_dag") is dag
        and (not dag or set(observed.get("topological_order", [])) == set(nodes)),
        "independent-depth-first-cycle-check",
    )


def d15_0706_oracle(arguments: dict, observed: dict) -> dict:
    case_id = "MGL5-INF-0706"
    if not _identity(arguments, observed, case_id):
        return _answer(False, "independent-json-schema-contract-check")
    fields = arguments.get("fixture", {}).get("fields") if isinstance(arguments.get("fixture"), dict) else None
    valid_types = {"string", "integer", "number", "boolean"}
    valid = isinstance(fields, list) and bool(fields)
    if valid:
        valid = all(isinstance(row, dict) and isinstance(row.get("name"), str) and bool(row["name"])
                    and row.get("type") in valid_types for row in fields)
        valid = valid and len({row["name"] for row in fields}) == len(fields)
    if not valid:
        return _answer(observed.get("rejected") is True, "independent-json-schema-contract-check")
    schema = observed.get("schema")
    valid_example = arguments["fixture"].get("valid_example")
    invalid_example = arguments["fixture"].get("invalid_example")
    def check(document: object) -> bool:
        if not isinstance(document, dict) or set(document) != {row["name"] for row in fields}:
            return False
        for row in fields:
            value = document[row["name"]]
            kind = row["type"]
            if kind == "string" and not isinstance(value, str): return False
            if kind == "integer" and (not isinstance(value, int) or isinstance(value, bool)): return False
            if kind == "number" and not _num(value): return False
            if kind == "boolean" and not isinstance(value, bool): return False
        return True
    expected_properties = {row["name"]: {"type": row["type"]} for row in fields}
    ok = (
        observed.get("rejected") is False and isinstance(schema, dict)
        and schema.get("properties") == expected_properties
        and schema.get("required") == list(expected_properties)
        and check(valid_example) and not check(invalid_example)
        and observed.get("valid_example_accepted") is True
        and observed.get("invalid_example_rejected") is True
    )
    return _answer(ok, "independent-json-schema-contract-check")


def d15_0707_oracle(arguments: dict, observed: dict) -> dict:
    case_id = "MGL5-INF-0707"
    if not _identity(arguments, observed, case_id):
        return _answer(False, "independent-ontology-entailment-check")
    fixture = arguments.get("fixture", {})
    classes, links = fixture.get("classes"), fixture.get("subclass_of")
    disjoint, instance = fixture.get("disjoint"), fixture.get("instance")
    valid = isinstance(classes, list) and len(classes) == 3 and len(set(classes)) == 3 and isinstance(links, list) and isinstance(disjoint, list) and isinstance(instance, dict)
    if not valid:
        return _answer(observed.get("rejected") is True, "independent-ontology-entailment-check")
    ancestors = {name: {name} for name in classes}
    changed = True
    while changed:
        changed = False
        for child, parent in links:
            if child not in ancestors or parent not in ancestors:
                return _answer(observed.get("rejected") is True, "independent-ontology-entailment-check")
            before = len(ancestors[child])
            ancestors[child].update(ancestors[parent])
            changed = changed or len(ancestors[child]) != before
            if child in ancestors[parent] and child != parent:
                return _answer(observed.get("rejected") is True, "independent-ontology-entailment-check")
    direct = instance.get("types")
    if not isinstance(direct, list) or any(name not in ancestors for name in direct):
        return _answer(observed.get("rejected") is True, "independent-ontology-entailment-check")
    inferred = set().union(*(ancestors[name] for name in direct)) if direct else set()
    contradiction = any(pair[0] in inferred and pair[1] in inferred for pair in disjoint)
    if contradiction:
        return _answer(observed.get("rejected") is True, "independent-ontology-entailment-check")
    return _answer(
        observed.get("rejected") is False and observed.get("consistent") is True
        and set(observed.get("entailed_types", [])) == inferred
        and observed.get("reasoner_profile") == "finite-axiom-subset",
        "independent-ontology-entailment-check",
    )


def d15_0708_oracle(arguments: dict, observed: dict) -> dict:
    case_id = "MGL5-INF-0708"
    if not _identity(arguments, observed, case_id):
        return _answer(False, "independent-threshold-truth-table")
    fixture = arguments.get("fixture", {})
    rules, scores = fixture.get("rules"), fixture.get("scores")
    valid = isinstance(rules, list) and bool(rules) and isinstance(scores, list)
    if not valid:
        return _answer(observed.get("rejected") is True, "independent-threshold-truth-table")
    ordered = sorted(rules, key=lambda row: row["lower"])
    coherent = all(row["lower"] < row["upper"] for row in ordered) and all(left["upper"] == right["lower"] for left, right in zip(ordered, ordered[1:]))
    if not coherent:
        return _answer(observed.get("rejected") is True, "independent-threshold-truth-table")
    expected = []
    for score in scores:
        matches = [row["label"] for row in ordered if row["lower"] <= score < row["upper"]]
        if len(matches) != 1:
            return _answer(observed.get("rejected") is True, "independent-threshold-truth-table")
        expected.append({"score": score, "label": matches[0]})
    return _answer(
        observed.get("rejected") is False and observed.get("classifications") == expected,
        "independent-threshold-truth-table",
    )


def d15_0709_oracle(arguments: dict, observed: dict) -> dict:
    case_id = "MGL5-INF-0709"
    if not _identity(arguments, observed, case_id):
        return _answer(False, "independent-component-cardinality-check")
    fixture = arguments.get("fixture", {})
    maximum, candidates = fixture.get("max_components"), fixture.get("candidates")
    valid = isinstance(maximum, int) and not isinstance(maximum, bool) and maximum > 0 and isinstance(candidates, list) and bool(candidates)
    if not valid:
        return _answer(observed.get("rejected") is True, "independent-component-cardinality-check")
    too_many = any(not isinstance(item, dict) or not isinstance(item.get("components"), list) or len(item["components"]) > maximum for item in candidates)
    if too_many:
        return _answer(observed.get("rejected") is True and observed.get("reason") == "component-limit-exceeded", "independent-component-cardinality-check")
    expected = [
        {"candidate_id": item.get("candidate_id"), "components": item["components"], "component_count": len(item["components"])}
        for item in candidates
    ]
    return _answer(observed.get("rejected") is False and observed.get("max_components") == maximum and observed.get("selected") == expected, "independent-component-cardinality-check")


def d15_0710_oracle(arguments: dict, observed: dict) -> dict:
    case_id = "MGL5-INF-0710"
    if not _identity(arguments, observed, case_id):
        return _answer(False, "independent-pareto-frontier-recomputation")
    candidates = arguments.get("fixture", {}).get("candidates") if isinstance(arguments.get("fixture"), dict) else None
    valid = isinstance(candidates, list) and bool(candidates)
    if valid:
        valid = all(isinstance(row, dict) and isinstance(row.get("candidate_id"), str)
                    and _num(row.get("cost")) and row["cost"] >= 0
                    and _num(row.get("precision")) and 0 <= row["precision"] <= 1 for row in candidates)
        valid = valid and len({row["candidate_id"] for row in candidates}) == len(candidates)
    if not valid:
        return _answer(observed.get("rejected") is True, "independent-pareto-frontier-recomputation")
    expected = []
    for row in candidates:
        dominated = any(
            other["candidate_id"] != row["candidate_id"]
            and other["cost"] <= row["cost"] and other["precision"] >= row["precision"]
            and (other["cost"] < row["cost"] or other["precision"] > row["precision"])
            for other in candidates
        )
        if not dominated:
            expected.append({key: row[key] for key in ("candidate_id", "cost", "precision")})
    return _answer(
        observed.get("rejected") is False
        and observed.get("pareto_frontier") == expected
        and observed.get("metrics_preserved") is True,
        "independent-pareto-frontier-recomputation",
    )
