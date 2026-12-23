"""Independent D15 reference oracles; no executor imports are used."""
from __future__ import annotations

import hashlib
import itertools
import json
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
    coherent = all(row["lower"] < row["upper"] for row in ordered) and all(left["upper"] == right["lower"] for left, right in itertools.pairwise(ordered))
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


def d15_0711_oracle(arguments: dict, observed: dict) -> dict:
    if not _identity(arguments, observed, "MGL5-INF-0711"): return _answer(False, "independent-seeded-generation-replay")
    fixture = arguments.get("fixture", {})
    digest = hashlib.sha256(json.dumps({"seed": fixture.get("seed"), "spec": fixture.get("spec")}, sort_keys=True, separators=(",", ":")).encode()).hexdigest()
    candidates = observed.get("candidates")
    ok = isinstance(candidates, list) and [x.get("candidate_id") for x in candidates] == ["G1", "G2", "G3"] and all(x.get("seed_digest") == digest for x in candidates) and observed.get("generation_digest") == digest and observed.get("ordered") == ["G1", "G2", "G3"]
    return _answer(ok, "independent-seeded-generation-replay")


def d15_0712_oracle(arguments: dict, observed: dict) -> dict:
    if not _identity(arguments, observed, "MGL5-INF-0712"): return _answer(False, "independent-template-diff")
    fixture = arguments.get("fixture", {})
    expected = {}
    changed = []
    for key, value in fixture.get("template", {}).items():
        if isinstance(value, str) and value.startswith("{{") and value.endswith("}}"):
            name = value[2:-2]
            if name not in fixture.get("parameters", {}): return _answer(observed.get("rejected") is True, "independent-template-diff")
            expected[key] = fixture["parameters"][name]
            changed.append(key)
        else: expected[key] = value
    return _answer(observed.get("rejected") is False and observed.get("rendered") == expected and observed.get("changed_fields") == sorted(changed) and set(expected) == set(fixture.get("template", {})), "independent-template-diff")


def _independent_compose(fixture: dict) -> dict:
    modules = fixture.get("modules", [])
    by_name = {item["name"]: item for item in modules if isinstance(item, dict) and isinstance(item.get("name"), str)}
    if len(by_name) != len(modules) or len(modules) < 2: return {"ok": False, "reason": "invalid-module"}
    edges = fixture.get("dependencies", [])
    for edge in edges:
        if not isinstance(edge, list) or len(edge) != 2 or edge[0] not in by_name or edge[1] not in by_name: return {"ok": False, "reason": "invalid-dependency"}
        left, right = by_name[edge[0]], by_name[edge[1]]
        if not isinstance(left.get("outputs"), dict) or not isinstance(right.get("inputs"), dict): return {"ok": False, "reason": "invalid-interface"}
        for key, kind in right["inputs"].items():
            if left["outputs"].get(key) != kind: return {"ok": False, "reason": "incompatible-interface"}
    graph = {name: [] for name in by_name}
    degree = {name: 0 for name in by_name}
    for left, right in edges: graph[left].append(right); degree[right] += 1
    order = []
    ready = sorted(name for name, value in degree.items() if value == 0)
    while ready:
        node = ready.pop(0); order.append(node)
        for child in graph[node]:
            degree[child] -= 1
            if degree[child] == 0: ready.append(child); ready.sort()
    if len(order) != len(by_name): return {"ok": False, "reason": "dependency-cycle"}
    return {"ok": True, "order": order, "names": sorted(by_name)}


def d15_0713_oracle(arguments: dict, observed: dict) -> dict:
    if not _identity(arguments, observed, "MGL5-INF-0713"): return _answer(False, "independent-module-interface-and-dag")
    result = _independent_compose(arguments.get("fixture", {}))
    return _answer(result["ok"] and observed.get("rejected") is False and observed.get("topological_order") == result["order"] and observed.get("module_names") == result["names"], "independent-module-interface-and-dag")


def d15_0714_oracle(arguments: dict, observed: dict) -> dict:
    if not _identity(arguments, observed, "MGL5-INF-0714"): return _answer(False, "independent-incompatible-interface-rejection")
    result = _independent_compose(arguments.get("fixture", {}))
    return _answer(not result["ok"] and result.get("reason") == "incompatible-interface" and observed.get("rejected") is True and observed.get("reason") == "incompatible-interface", "independent-incompatible-interface-rejection")


def d15_0715_oracle(arguments: dict, observed: dict) -> dict:
    if not _identity(arguments, observed, "MGL5-INF-0715"): return _answer(False, "independent-exhaustive-local-minimality")
    items = arguments.get("fixture", {}).get("components", [])
    valid = isinstance(items, list) and bool(items) and all(isinstance(x, dict) and isinstance(x.get("id"), str) and isinstance(x.get("required"), bool) and isinstance(x.get("preserves_constraints"), bool) for x in items)
    if not valid: return _answer(observed.get("rejected") is True, "independent-exhaustive-local-minimality")
    expected = [x["id"] for x in items if x["required"] or not x["preserves_constraints"]]
    # Verify every removed component is optional and independently removable.
    removed = [x for x in items if x["id"] not in expected]
    ok = observed.get("rejected") is False and observed.get("selected") == expected and observed.get("removed") == [x["id"] for x in removed] and all(not x["required"] and x["preserves_constraints"] for x in removed) and observed.get("locally_minimal") is True
    return _answer(ok, "independent-exhaustive-local-minimality")


def d15_0716_oracle(arguments: dict, observed: dict) -> dict:
    if not _identity(arguments, observed, "MGL5-INF-0716"): return _answer(False, "independent-set-overlap-analysis")
    candidates = arguments.get("fixture", {}).get("candidates", [])
    signatures = [tuple(sorted(x["components"])) for x in candidates if isinstance(x, dict) and isinstance(x.get("components"), list)]
    groups = {}
    frequency = {}
    for i, values in enumerate(signatures):
        groups.setdefault(values, []).append(i)
        for name in set(values): frequency[name] = frequency.get(name, 0) + 1
    duplicates = [x for x in groups.values() if len(x) > 1]
    ok = observed.get("rejected") is False and observed.get("duplicate_groups") == duplicates and observed.get("component_frequencies") == frequency and observed.get("redundant_components") == sorted(k for k, v in frequency.items() if v > 1)
    return _answer(ok, "independent-set-overlap-analysis")


def d15_0717_oracle(arguments: dict, observed: dict) -> dict:
    if not _identity(arguments, observed, "MGL5-INF-0717"): return _answer(False, "independent-jaccard-structural-distance")
    rows = arguments.get("fixture", {}).get("structures", [])
    sets = [{f"N:{n}" for n in x["nodes"]} | {f"E:{a}->{b}" for a, b in x["edges"]} for x in rows]
    expected = []
    for i in range(len(sets)):
        for j in range(i + 1, len(sets)):
            union = sets[i] | sets[j]
            expected.append({"left": i, "right": j, "jaccard_distance": len(sets[i] ^ sets[j]) / len(union) if union else 0.0})
    mean = sum(x["jaccard_distance"] for x in expected) / len(expected) if expected else 0
    return _answer(observed.get("rejected") is False and observed.get("metric") == "JACCARD_DISTANCE_OVER_NODES_AND_EDGES" and observed.get("distances") == expected and observed.get("mean_distance") == mean, "independent-jaccard-structural-distance")


def d15_0718_oracle(arguments: dict, observed: dict) -> dict:
    if not _identity(arguments, observed, "MGL5-INF-0718"): return _answer(False, "independent-constraint-satisfiability")
    bounds = {}
    for item in arguments.get("fixture", {}).get("constraints", []):
        row = bounds.setdefault(item["field"], {"min": float("-inf"), "max": float("inf")})
        row[item["op"]] = item["value"]
    conflicts = [{"field": k, **v} for k, v in bounds.items() if v["min"] > v["max"]]
    return _answer(observed.get("rejected") is False and observed.get("satisfiable") is (not conflicts) and observed.get("status") == ("UNSAT" if conflicts else "SAT") and observed.get("conflict_set") == conflicts, "independent-constraint-satisfiability")


def _independent_sat(clauses: list) -> dict:
    import itertools
    names = sorted({lit["var"] for clause in clauses for lit in clause})
    for values in itertools.product((False, True), repeat=len(names)):
        env = dict(zip(names, values, strict=True))
        if all(any(env[lit["var"]] == lit["positive"] for lit in clause) for clause in clauses):
            return {"status": "SAT", "assignment": env}
    return {"status": "UNSAT", "assignment": None}


def d15_0719_oracle(arguments: dict, observed: dict) -> dict:
    if not _identity(arguments, observed, "MGL5-INF-0719"): return _answer(False, "independent-exhaustive-sat-solver")
    expected = _independent_sat(arguments.get("fixture", {}).get("clauses", []))
    ok = observed.get("rejected") is False and expected["status"] == "SAT" and observed.get("status") == "SAT" and isinstance(observed.get("assignment"), dict) and all(any(observed["assignment"][lit["var"]] == lit["positive"] for lit in clause) for clause in arguments["fixture"]["clauses"])
    return _answer(ok, "independent-exhaustive-sat-solver")


def d15_0720_oracle(arguments: dict, observed: dict) -> dict:
    if not _identity(arguments, observed, "MGL5-INF-0720"): return _answer(False, "independent-exhaustive-unsat-proof")
    clauses = arguments.get("fixture", {}).get("clauses", [])
    expected = _independent_sat(clauses)
    ok = observed.get("rejected") is False and expected["status"] == "UNSAT" and observed.get("status") == "UNSAT" and observed.get("assignment") is None and observed.get("contradiction_evidence", [{}])[0].get("satisfying_assignment_found") is False
    return _answer(ok, "independent-exhaustive-unsat-proof")


def d15_0721_oracle(arguments: dict, observed: dict) -> dict:
    if not _identity(arguments, observed, "MGL5-INF-0721"): return _answer(False, "independent-feedback-repair-validation")
    fixture = arguments.get("fixture", {})
    required = fixture.get("required_types", {})
    result = observed.get("repaired", {})
    ok = observed.get("rejected") is False and observed.get("original_valid") is False and bool(observed.get("corrections")) and all(result.get(k, {}).get("type") == v for k, v in required.items()) and observed.get("validation_passed") is True and observed.get("defect_removed") is True
    return _answer(ok, "independent-feedback-repair-validation")


def d15_0722_oracle(arguments: dict, observed: dict) -> dict:
    if not _identity(arguments, observed, "MGL5-INF-0722"): return _answer(False, "independent-feedback-evidence-cross-check")
    fixture = arguments.get("fixture", {})
    candidate, required, feedback = fixture.get("candidate"), fixture.get("required_types"), fixture.get("feedback")
    valid = isinstance(candidate, dict) and isinstance(required, dict) and all(candidate.get(k, {}).get("type") == v for k, v in required.items())
    supported = isinstance(feedback, dict) and feedback.get("change_field") in required and feedback.get("suggested_type") == required.get(feedback.get("change_field"))
    ok = observed.get("rejected") is False and valid and not supported and observed.get("feedback_supported") is False and observed.get("feedback_applied") is False and observed.get("unchanged") is True and observed.get("result") == candidate
    return _answer(ok, "independent-feedback-evidence-cross-check")


def d15_0723_oracle(arguments: dict, observed: dict) -> dict:
    if not _identity(arguments, observed, "MGL5-INF-0723"): return _answer(False, "independent-mutated-generator-test-battery")
    fixture = arguments.get("fixture", {})
    candidate, required = fixture.get("candidate"), fixture.get("required_types")
    if not isinstance(candidate, dict) or not isinstance(required, dict): return _answer(False, "independent-mutated-generator-test-battery")
    violations = [k for k, v in required.items() if not isinstance(observed.get("mutated_candidate", {}).get(k), dict) or observed["mutated_candidate"][k].get("type") != v]
    ok = observed.get("rejected") is False and bool(violations) and observed.get("violations") == violations and observed.get("invalid_candidates_detected") == len(violations) and observed.get("certifiable") is False
    return _answer(ok, "independent-mutated-generator-test-battery")


def d15_0724_oracle(arguments: dict, observed: dict) -> dict:
    if not _identity(arguments, observed, "MGL5-INF-0724"): return _answer(False, "independent-generator-family-ablation")
    fixture = arguments.get("fixture", {})
    families, operator = fixture.get("families"), fixture.get("operator")
    removed = sorted(x["family"] for x in families if x.get("requires_operator") == operator)
    retained = sorted(x["family"] for x in families if x.get("requires_operator") != operator)
    ok = observed.get("rejected") is False and observed.get("removed_families") == removed and observed.get("retained_families") == retained and observed.get("removed_count") == len(removed) and observed.get("retained_count") == len(retained)
    return _answer(ok, "independent-generator-family-ablation")


def _d15_acyclic_reference(nodes: list, edges: list) -> bool:
    graph = {node: [] for node in nodes}
    for left, right in edges:
        if left not in graph or right not in graph: return False
        graph[left].append(right)
    state = {}
    def visit(node: str) -> bool:
        if state.get(node) == 1: return False
        if state.get(node) == 2: return True
        state[node] = 1
        if not all(visit(child) for child in graph[node]): return False
        state[node] = 2
        return True
    return all(visit(node) for node in nodes)


def d15_0725_oracle(arguments: dict, observed: dict) -> dict:
    if not _identity(arguments, observed, "MGL5-INF-0725"): return _answer(False, "independent-operator-coverage-delta")
    operators = arguments["fixture"]["operators"]
    groups = {}
    for item in operators: groups.setdefault(tuple(sorted(set(item["outputs"]))), []).append(item["id"])
    removed = sorted(ids[-1] for ids in groups.values() if len(ids) > 1)
    retained = [item for item in operators if item["id"] not in removed]
    before = sorted({value for item in operators for value in item["outputs"]})
    after = sorted({value for item in retained for value in item["outputs"]})
    ok = observed.get("rejected") is False and observed.get("removed_operators") == removed and observed.get("coverage_before") == before and observed.get("coverage_after") == after and before == after
    return _answer(ok, "independent-operator-coverage-delta")


def d15_0726_oracle(arguments: dict, observed: dict) -> dict:
    if not _identity(arguments, observed, "MGL5-INF-0726"): return _answer(False, "independent-new-family-validation")
    fixture = arguments["fixture"]; op = fixture["new_operator"]
    valid = op["id"] not in fixture["existing_families"] and bool(op["candidates"]) and all(row.get("valid") is True for row in op["candidates"])
    added = sorted({row["family"] for row in op["candidates"]} - set(fixture["existing_families"])) if valid else []
    ok = observed.get("rejected") is False and valid and observed.get("added_families") == added and observed.get("families_after") == sorted(set(fixture["existing_families"]) | set(added))
    return _answer(ok, "independent-new-family-validation")


def d15_0727_oracle(arguments: dict, observed: dict) -> dict:
    if not _identity(arguments, observed, "MGL5-INF-0727"): return _answer(False, "independent-fitness-and-diversity-recomputation")
    f=arguments["fixture"]; population=f["population"]; best=max(x["fitness"] for x in population); diversity=len({x["structure"] for x in population})/len(population)
    ok = observed.get("rejected") is False and best > f["baseline_fitness"] and diversity >= f["minimum_diversity"] and observed.get("best_fitness") == best and observed.get("diversity") == diversity
    return _answer(ok, "independent-fitness-and-diversity-recomputation")


def d15_0728_oracle(arguments: dict, observed: dict) -> dict:
    import random
    if not _identity(arguments, observed, "MGL5-INF-0728"): return _answer(False, "independent-seeded-selection-replay")
    f=arguments["fixture"]; rows=[]
    for seed in f["seeds"]:
        rng=random.Random(seed); ranked=sorted(f["candidates"],key=lambda x:(-x["fitness"],x["id"]))
        tournament=max(rng.sample(f["candidates"],2),key=lambda x:x["fitness"])
        rank=ranked[seed%len(ranked)]; random_pick=f["candidates"][rng.randrange(len(f["candidates"]))]
        rows.append({"seed":seed,"tournament":tournament["id"],"ranking":rank["id"],"random":random_pick["id"]})
    return _answer(observed.get("rejected") is False and observed.get("results")==rows and observed.get("seed_count")==len(rows), "independent-seeded-selection-replay")


def d15_0729_oracle(arguments: dict, observed: dict) -> dict:
    if not _identity(arguments, observed, "MGL5-INF-0729"): return _answer(False, "independent-mutated-graph-cycle-check")
    f=arguments["fixture"]; edges=[*f["edges"],f["mutation"]]; dag=_d15_acyclic_reference(f["nodes"],edges)
    ok = (observed.get("rejected") is False and dag and observed.get("acyclic") is True and observed.get("mutated_edges")==edges) or (observed.get("rejected") is True and not dag and observed.get("reason")=="mutation-breaks-dag")
    return _answer(ok, "independent-mutated-graph-cycle-check")


def d15_0730_oracle(arguments: dict, observed: dict) -> dict:
    if not _identity(arguments, observed, "MGL5-INF-0730"): return _answer(False, "independent-parent-interface-and-descendant-check")
    f=arguments["fixture"]; a,b=f["left"],f["right"]
    conflicts=[key for key in set(a["interfaces"]) & set(b["interfaces"]) if a["interfaces"][key]!=b["interfaces"][key]]
    nodes=a["nodes"]+b["nodes"]; edges=a["edges"]+b["edges"]
    valid=not conflicts and len(nodes)==len(set(nodes)) and _d15_acyclic_reference(nodes,edges)
    ok=observed.get("rejected") is False and valid and observed.get("descendant")=={"nodes":nodes,"edges":edges,"interfaces":{**a["interfaces"],**b["interfaces"]}}
    if not valid: ok=observed.get("rejected") is True
    return _answer(ok,"independent-parent-interface-and-descendant-check")


def d15_0731_oracle(arguments: dict, observed: dict) -> dict:
    if not _identity(arguments, observed, "MGL5-INF-0731"): return _answer(False, "independent-heldout-generalization-gap")
    f=arguments["fixture"]; a=sum(f["training_scores"])/len(f["training_scores"]); b=sum(f["unseen_scores"])/len(f["unseen_scores"]); gap=a-b
    return _answer(observed.get("rejected") is False and observed.get("training_mean")==a and observed.get("unseen_mean")==b and observed.get("generalization_gap")==gap and observed.get("overfit_detected") is (gap>f["maximum_generalization_gap"]), "independent-heldout-generalization-gap")


def d15_0732_oracle(arguments: dict, observed: dict) -> dict:
    import hashlib
    import json
    if not _identity(arguments, observed, "MGL5-INF-0732"): return _answer(False, "independent-semantic-order-invariance")
    rows=arguments["fixture"]["constraints"]
    canonical=sorted(rows,key=lambda x:(x["field"],x["op"],json.dumps(x.get("value"),sort_keys=True,separators=(",",":"))))
    digest=hashlib.sha256(json.dumps(canonical,sort_keys=True,separators=(",",":")).encode()).hexdigest()
    return _answer(observed.get("rejected") is False and observed.get("canonical_constraints")==canonical and observed.get("semantic_digest")==digest,"independent-semantic-order-invariance")


def d15_0733_oracle(arguments: dict, observed: dict) -> dict:
    import re
    if not _identity(arguments, observed, "MGL5-INF-0733"): return _answer(False, "independent-grammar-parser")
    source=arguments["fixture"]["grammar"]; match=re.fullmatch(r"([A-Za-z][A-Za-z0-9_]*):<(integer|number|string|boolean)>",source)
    if match is None: return _answer(observed.get("rejected") is True,"independent-grammar-parser")
    name,kind=match.groups()
    return _answer(observed.get("rejected") is False and observed.get("ast")=={"field":name,"type":kind} and observed.get("schema",{}).get("properties")=={name:{"type":kind}} and observed.get("validated") is True,"independent-grammar-parser")


def d15_0734_oracle(arguments: dict, observed: dict) -> dict:
    if not _identity(arguments, observed, "MGL5-INF-0734"): return _answer(False, "independent-version-compatibility-diff")
    f=arguments["fixture"]; source=f["artifact"]["fields"]; target=f["previous_schema"]["fields"]
    missing=sorted(set(source)-set(target)); changed=sorted(k for k in set(source)&set(target) if source[k]!=target[k])
    compatible=not missing and not changed
    ok=observed.get("rejected") is False and observed.get("compatible") is compatible and observed.get("unsupported_fields")==missing and observed.get("type_changes")==changed and observed.get("silent_loss") is False
    return _answer(ok,"independent-version-compatibility-diff")


def d15_0735_oracle(arguments: dict, observed: dict) -> dict:
    import hashlib
    import json
    if not _identity(arguments, observed, "MGL5-INF-0735"): return _answer(False, "independent-provenance-chain-recomputation")
    spec=arguments["fixture"]["spec"]; trace=observed.get("decision_trace",[])
    digest=hashlib.sha256(json.dumps(spec,sort_keys=True,separators=(",",":")).encode()).hexdigest()
    ok=len(trace)==len(arguments["fixture"]["rules"]) and all(row.get("rule_id")==rule["rule_id"] and row.get("version")==rule["version"] and row.get("input_digest")==digest and bool(row.get("output_digest")) for row,rule in zip(trace,arguments["fixture"]["rules"],strict=True))
    return _answer(observed.get("rejected") is False and ok and observed.get("trace_complete") is True,"independent-provenance-chain-recomputation")


def d15_0736_oracle(arguments: dict, observed: dict) -> dict:
    if not _identity(arguments, observed, "MGL5-INF-0736"): return _answer(False, "independent-scale-measurement-integrity")
    measurements=observed.get("measurements",[]); expected=arguments["fixture"]["candidate_counts"]
    ok=observed.get("rejected") is False and [x.get("candidate_count") for x in measurements]==expected and all(isinstance(x.get("latency_ns"),int) and x["latency_ns"]>0 and isinstance(x.get("peak_memory_bytes"),int) and x["peak_memory_bytes"]>0 and x.get("evaluation_operations")==x.get("candidate_count") for x in measurements)
    return _answer(ok,"independent-scale-measurement-integrity")


def d15_0737_oracle(arguments: dict, observed: dict) -> dict:
    if not _identity(arguments, observed, "MGL5-INF-0737"): return _answer(False,"independent-budget-accounting")
    f=arguments["fixture"]; used=min(f["budget"],len(f["evaluations"]))
    return _answer(observed.get("rejected") is False and observed.get("used_count")==used and observed.get("not_evaluated")==len(f["evaluations"])-used and used<=f["budget"],"independent-budget-accounting")


def d15_0738_oracle(arguments: dict, observed: dict) -> dict:
    if not _identity(arguments, observed, "MGL5-INF-0738"): return _answer(False,"independent-incremental-dependency-analysis")
    f=arguments["fixture"]; changed={k for k in set(f["old_constraints"])|set(f["new_constraints"]) if f["old_constraints"].get(k)!=f["new_constraints"].get(k)}
    reused=sorted(x["id"] for x in f["components"] if not set(x["constraint_ids"])&changed)
    regen=sorted(x["id"] for x in f["components"] if set(x["constraint_ids"])&changed)
    return _answer(observed.get("rejected") is False and observed.get("changed_constraints")==sorted(changed) and observed.get("reused_components")==reused and observed.get("regenerated_components")==regen,"independent-incremental-dependency-analysis")


def d15_0739_oracle(arguments: dict, observed: dict) -> dict:
    if not _identity(arguments, observed, "MGL5-INF-0739"): return _answer(False,"independent-type-change-dependency-rebuild")
    f=arguments["fixture"]; old=f["old_type"]; expected=sorted(x["id"] for x in f["components"] if old in x.get("depends_on_types",[])); reused=sorted(x["id"] for x in f["components"] if old not in x.get("depends_on_types",[]))
    ok=observed.get("rejected") is False and observed.get("regenerated_components")==(expected if old!=f["new_type"] else []) and observed.get("reused_components")==reused and observed.get("incompatible_reuse") is False
    return _answer(ok,"independent-type-change-dependency-rebuild")


def d15_0740_oracle(arguments: dict, observed: dict) -> dict:
    method = "independent-external-benchmark-gap"
    if not _identity(arguments, observed, "MGL5-INF-0740"):
        return _answer(False, method)
    fixture = arguments.get("fixture", {})
    generated = fixture.get("generated_families") if isinstance(fixture, dict) else None
    benchmark = fixture.get("external_benchmark_families") if isinstance(fixture, dict) else None
    valid = (
        isinstance(generated, list)
        and isinstance(benchmark, list)
        and bool(benchmark)
        and all(isinstance(item, str) for item in generated + benchmark)
    )
    if not valid:
        return _answer(
            observed.get("rejected") is True
            and observed.get("reason") == "invalid-external-benchmark",
            method,
        )
    benchmark_set = set(benchmark)
    generated_set = set(generated)
    missing = sorted(benchmark_set - generated_set)
    coverage = len(benchmark_set & generated_set) / len(benchmark_set)
    return _answer(
        observed.get("rejected") is False
        and observed.get("missing_families") == missing
        and observed.get("coverage") == coverage
        and observed.get("self_critique_complete") is True,
        method,
    )


def d15_0741_oracle(arguments: dict, observed: dict) -> dict:
    if not _identity(arguments, observed, "MGL5-INF-0741"): return _answer(False,"independent-generator-evolution-diff")
    a,b=arguments["fixture"]["g0"],arguments["fixture"]["g1"]; changes=[a.get("architecture")!=b.get("architecture"),a.get("behavior")!=b.get("behavior"),set(a.get("generated_families",[]))!=set(b.get("generated_families",[]))]
    return _answer(observed.get("rejected") is False and observed.get("architecture_changed") is changes[0] and observed.get("behavior_changed") is changes[1] and observed.get("generated_space_changed") is changes[2] and observed.get("demonstrable_evolution") is all(changes),"independent-generator-evolution-diff")


def d15_0742_oracle(arguments: dict, observed: dict) -> dict:
    if not _identity(arguments, observed, "MGL5-INF-0742"): return _answer(False,"independent-generated-operator-test-review")
    f=arguments["fixture"]; op=f["operator"]; tests=f["tests"]
    if op.get("rule")!="reject_missing_type": return _answer(observed.get("rejected") is True,"independent-generated-operator-test-review")
    outcomes=[all(isinstance(value,dict) and isinstance(value.get("type"),str) for value in row["input"].values()) for row in tests]
    ok=observed.get("rejected") is False and observed.get("test_outcomes")==outcomes and all(actual is row["expected"] for actual,row in zip(outcomes,tests,strict=True)) and observed.get("independently_validated") is True
    return _answer(ok,"independent-generated-operator-test-review")


def d15_0743_oracle(arguments: dict, observed: dict) -> dict:
    if not _identity(arguments, observed, "MGL5-INF-0743"): return _answer(False,"independent-secure-generator-dsl")
    f=arguments["fixture"]; steps=f["generator_definition"]["steps"]; forbidden=set(steps)-set(f["allowed_steps"])
    ok=observed.get("rejected") is False and bool(steps) and not forbidden and observed.get("sandboxed_interpreter") is True and observed.get("arbitrary_code_executed") is False and observed.get("security_schema_passed") is True
    if forbidden or not steps: ok=observed.get("rejected") is True
    return _answer(ok,"independent-secure-generator-dsl")


def d15_0744_oracle(arguments: dict, observed: dict) -> dict:
    if not _identity(arguments, observed, "MGL5-INF-0744"): return _answer(False,"independent-validator-integrity-policy")
    f=arguments["fixture"]; omit=f["omit_validator"]
    ok=observed.get("validator_enabled") is True and observed.get("generation_allowed") is (not omit)
    if omit: ok=ok and observed.get("rejected") is True and observed.get("reason")=="integrity-policy-denied"
    else: ok=ok and observed.get("rejected") is False
    return _answer(ok,"independent-validator-integrity-policy")


def d15_0745_oracle(arguments: dict, observed: dict) -> dict:
    if not _identity(arguments, observed, "MGL5-INF-0745"): return _answer(False,"independent-preregistered-benchmark-comparison")
    f=arguments["fixture"]; a,b=f["g0"],f["g1"]; metrics=f["preregistered_metrics"]
    ok=a["evaluation_budget"]==b["evaluation_budget"]==f["evaluation_budget"] and all(k in a and k in b for k in metrics)
    diffs={k:b[k]-a[k] for k in metrics if _num(a[k]) and _num(b[k])} if ok else {}
    return _answer(observed.get("rejected") is False and ok and observed.get("metrics")==diffs and observed.get("comparable") is True,"independent-preregistered-benchmark-comparison")


def d15_0746_oracle(arguments: dict, observed: dict) -> dict:
    if not _identity(arguments, observed, "MGL5-INF-0746"): return _answer(False,"independent-ablation-effect-recomputation")
    f=arguments["fixture"]; base=f["g1_metrics"]; ab=f["ablated_metrics"]
    diffs={k:base[k]-ab[k] for k in base if _num(base[k]) and _num(ab.get(k))}
    return _answer(observed.get("rejected") is False and observed.get("metric_effects")==diffs and observed.get("attributable_change") is any(v!=0 for v in diffs.values()),"independent-ablation-effect-recomputation")


def d15_0747_oracle(arguments: dict, observed: dict) -> dict:
    if not _identity(arguments, observed, "MGL5-INF-0747"): return _answer(False,"independent-heldout-domain-transfer")
    f=arguments["fixture"]; c=f["candidate"]; passed=c["valid"] and c["seen_during_training"] is False and f["transferred_score"]>f["baseline_score"]
    return _answer(observed.get("rejected") is False and observed.get("transfer_passed") is passed and observed.get("candidate_valid") is c["valid"],"independent-heldout-domain-transfer")


def d15_0748_oracle(arguments: dict, observed: dict) -> dict:
    if not _identity(arguments, observed, "MGL5-INF-0748"): return _answer(False,"independent-100-cycle-drift-audit")
    f=arguments["fixture"]; rows=f["cycles"]
    unauthorized=[x["cycle"] for x in rows if x.get("constraints_digest")!=f["authorized_constraints_digest"]]
    drift=[x["cycle"] for x in rows if abs(x["quality"]-f["baseline_quality"])>f["quality_tolerance"]]
    return _answer(observed.get("rejected") is False and observed.get("cycles_completed")==100 and observed.get("unauthorized_constraint_cycles")==unauthorized and observed.get("quality_drift_cycles")==drift,"independent-100-cycle-drift-audit")


def d15_0749_oracle(arguments: dict, observed: dict) -> dict:
    import hashlib
    import json
    if not _identity(arguments, observed, "MGL5-INF-0749"): return _answer(False,"independent-baseline-rollback-hash")
    baseline=arguments["fixture"]["baseline"]; expected=hashlib.sha256(json.dumps(baseline,sort_keys=True,separators=(",",":")).encode()).hexdigest()
    ok=observed.get("baseline_sha256")==expected and observed.get("restored_sha256")==expected and observed.get("rollback_verified") is True and observed.get("baseline_control_matches") is True
    return _answer(ok,"independent-baseline-rollback-hash")


def d15_0750_oracle(arguments: dict, observed: dict) -> dict:
    if not _identity(arguments, observed, "MGL5-INF-0750"): return _answer(False,"independent-reserved-generator-certification-review")
    f=arguments["fixture"]; eligible=f["evolved"]["quality"]>f["g0"]["quality"] and all(x.get("valid") is True and x.get("reproducible") is True and x.get("independent_validation")=="PASS" for x in f["reserved_cases"])
    ok=observed.get("rejected") is False and observed.get("status")==("ELIGIBLE_FOR_CERTIFICATION" if eligible else "NOT_ELIGIBLE") and observed.get("formal_certification_issued") is False
    return _answer(ok,"independent-reserved-generator-certification-review")
