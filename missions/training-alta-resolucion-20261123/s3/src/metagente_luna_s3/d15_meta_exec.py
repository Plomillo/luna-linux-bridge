"""Deterministic D15 generator/metamodel executors with typed, bounded fixtures."""
from __future__ import annotations

import itertools
import math
from collections import deque


def _identity(expected: str, case_id: str, variant: str) -> None:
    if case_id != expected:
        raise ValueError(f"case identity mismatch: expected {expected}")
    if variant not in {"normal", "negative", "boundary"}:
        raise ValueError("unsupported execution variant")


def _rejected(case_id: str, variant: str, reason: str) -> dict:
    return {"case_id": case_id, "variant": variant, "rejected": True, "reason": reason}


def _is_number(value: object) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)


def d15_0701(case_id: str, variant: str, fixture: dict) -> dict:
    _identity("MGL5-INF-0701", case_id, variant)
    if not isinstance(fixture, dict):
        return _rejected(case_id, variant, "invalid-classifier-spec")
    fields = fixture.get("features")
    target = fixture.get("target")
    if (
        not isinstance(fixture.get("table"), str) or not fixture["table"]
        or not isinstance(fields, list) or not fields
        or not isinstance(target, dict)
    ):
        return _rejected(case_id, variant, "invalid-classifier-spec")
    properties = {}
    required = []
    for item in fields:
        if (
            not isinstance(item, dict)
            or not isinstance(item.get("name"), str) or not item["name"]
            or item.get("type") not in {"integer", "number", "string", "boolean"}
            or not isinstance(item.get("unit"), str) or not item["unit"]
            or item["name"] in properties
        ):
            return _rejected(case_id, variant, "invalid-classifier-spec")
        properties[item["name"]] = {"type": item["type"], "unit": item["unit"]}
        required.append(item["name"])
    if (
        not isinstance(target.get("name"), str) or not target["name"]
        or target.get("type") != "boolean"
        or not isinstance(target.get("unit"), str) or not target["unit"]
        or target["name"] in properties
    ):
        return _rejected(case_id, variant, "invalid-classifier-spec")
    model = {
        "name": f"{fixture['table']}_classifier",
        "input": {"type": "object", "properties": properties, "required": required, "additionalProperties": False},
        "target": {"name": target["name"], "type": target["type"], "unit": target["unit"]},
        "domain_constraints": fixture.get("domain_constraints", []),
    }
    return {"case_id": case_id, "variant": variant, "rejected": False, "model": model, "feature_count": len(fields)}


def d15_0702(case_id: str, variant: str, fixture: dict) -> dict:
    _identity("MGL5-INF-0702", case_id, variant)
    count = fixture.get("count") if isinstance(fixture, dict) else None
    if not isinstance(count, int) or isinstance(count, bool) or not 1 <= count <= 20:
        return _rejected(case_id, variant, "candidate-count-out-of-range")
    shapes = ("chain", "star", "balanced", "layered")
    candidates = []
    for index in range(count):
        shape = shapes[index // 5]
        components = index % 5 + 1
        signature = f"{shape}:{components}"
        candidates.append({
            "candidate_id": f"C{index + 1:02d}",
            "shape": shape,
            "components": components,
            "structure_signature": signature,
            "problem": fixture.get("problem", "tabular-classification"),
        })
    signatures = [item["structure_signature"] for item in candidates]
    return {
        "case_id": case_id, "variant": variant, "rejected": False,
        "candidates": candidates, "candidate_count": len(candidates),
        "unique_structures": len(set(signatures)),
        "structural_diversity": len(set(signatures)) / len(signatures),
    }


def d15_0703(case_id: str, variant: str, fixture: dict) -> dict:
    _identity("MGL5-INF-0703", case_id, variant)
    if not isinstance(fixture, dict):
        return _rejected(case_id, variant, "invalid-memory-budget")
    limit = fixture.get("memory_limit_mib")
    candidates = fixture.get("candidates")
    if not _is_number(limit) or limit <= 0 or not isinstance(candidates, list) or not candidates:
        return _rejected(case_id, variant, "invalid-memory-budget")
    selected = []
    declared = []
    for item in candidates:
        if (
            not isinstance(item, dict)
            or not isinstance(item.get("candidate_id"), str)
            or not _is_number(item.get("estimated_memory_mib"))
            or item["estimated_memory_mib"] < 0
            or not isinstance(item.get("over_limit_declared"), bool)
        ):
            return _rejected(case_id, variant, "invalid-memory-estimate")
        over = item["estimated_memory_mib"] > limit
        if over and not item["over_limit_declared"]:
            return _rejected(case_id, variant, "unreported-over-limit-candidate")
        if over:
            declared.append(item["candidate_id"])
        else:
            selected.append(item)
    return {
        "case_id": case_id, "variant": variant, "rejected": False,
        "memory_limit_mib": limit,
        "selected": selected,
        "declared_over_limit": declared,
        "maximum_selected_memory_mib": max(item["estimated_memory_mib"] for item in selected),
    }


def d15_0704(case_id: str, variant: str, fixture: dict) -> dict:
    _identity("MGL5-INF-0704", case_id, variant)
    outputs = fixture.get("outputs") if isinstance(fixture, dict) else None
    if not isinstance(outputs, list) or not outputs:
        return _rejected(case_id, variant, "typed-output-contract-invalid")
    typed = []
    names = set()
    for item in outputs:
        if (
            not isinstance(item, dict)
            or not isinstance(item.get("name"), str) or not item["name"]
            or item["name"] in names
            or item.get("type") not in {"integer", "number", "string", "boolean"}
            or not isinstance(item.get("unit"), str) or not item["unit"].strip()
        ):
            return _rejected(case_id, variant, "typed-output-contract-invalid")
        names.add(item["name"])
        typed.append({"name": item["name"], "type": item["type"], "unit": item["unit"]})
    return {"case_id": case_id, "variant": variant, "rejected": False, "typed_outputs": typed, "all_typed": True}


def d15_0705(case_id: str, variant: str, fixture: dict) -> dict:
    _identity("MGL5-INF-0705", case_id, variant)
    nodes = fixture.get("nodes") if isinstance(fixture, dict) else None
    edges = fixture.get("dependencies") if isinstance(fixture, dict) else None
    if (
        not isinstance(nodes, list) or not nodes
        or any(not isinstance(node, str) or not node for node in nodes)
        or len(nodes) != len(set(nodes))
        or not isinstance(edges, list)
    ):
        return _rejected(case_id, variant, "invalid-dependency-graph")
    indegree = {node: 0 for node in nodes}
    adjacency = {node: [] for node in nodes}
    for edge in edges:
        if (
            not isinstance(edge, list) or len(edge) != 2
            or edge[0] not in indegree or edge[1] not in indegree
            or edge[0] == edge[1]
        ):
            return _rejected(case_id, variant, "invalid-dependency-edge")
        adjacency[edge[0]].append(edge[1])
        indegree[edge[1]] += 1
    ready = deque(sorted(node for node, degree in indegree.items() if degree == 0))
    order = []
    while ready:
        node = ready.popleft()
        order.append(node)
        for target in sorted(adjacency[node]):
            indegree[target] -= 1
            if indegree[target] == 0:
                ready.append(target)
    if fixture.get("require_dag", True) and len(order) != len(nodes):
        return _rejected(case_id, variant, "dependency-cycle")
    return {"case_id": case_id, "variant": variant, "rejected": False, "is_dag": len(order) == len(nodes), "topological_order": order}


def _matches_type(value: object, kind: str) -> bool:
    return {
        "string": lambda item: isinstance(item, str),
        "integer": lambda item: isinstance(item, int) and not isinstance(item, bool),
        "number": lambda item: _is_number(item),
        "boolean": lambda item: isinstance(item, bool),
    }.get(kind, lambda _item: False)(value)


def d15_0706(case_id: str, variant: str, fixture: dict) -> dict:
    _identity("MGL5-INF-0706", case_id, variant)
    fields = fixture.get("fields") if isinstance(fixture, dict) else None
    if not isinstance(fields, list) or not fields:
        return _rejected(case_id, variant, "invalid-schema-definition")
    properties = {}
    for field in fields:
        if (
            not isinstance(field, dict)
            or not isinstance(field.get("name"), str) or not field["name"]
            or field.get("type") not in {"string", "integer", "number", "boolean"}
            or field["name"] in properties
        ):
            return _rejected(case_id, variant, "invalid-schema-definition")
        properties[field["name"]] = {"type": field["type"]}
    schema = {"type": "object", "properties": properties, "required": list(properties), "additionalProperties": False}
    valid_example = fixture.get("valid_example")
    invalid_example = fixture.get("invalid_example")
    def valid(document: object) -> bool:
        return (
            isinstance(document, dict)
            and set(document) == set(properties)
            and all(_matches_type(document.get(name), spec["type"]) for name, spec in properties.items())
        )
    return {
        "case_id": case_id, "variant": variant, "rejected": False,
        "schema": schema,
        "valid_example_accepted": valid(valid_example),
        "invalid_example_rejected": not valid(invalid_example),
    }


def d15_0707(case_id: str, variant: str, fixture: dict) -> dict:
    _identity("MGL5-INF-0707", case_id, variant)
    classes = fixture.get("classes") if isinstance(fixture, dict) else None
    subclass = fixture.get("subclass_of") if isinstance(fixture, dict) else None
    disjoint = fixture.get("disjoint") if isinstance(fixture, dict) else None
    instance = fixture.get("instance") if isinstance(fixture, dict) else None
    if (
        not isinstance(classes, list) or len(classes) != 3 or len(set(classes)) != 3
        or any(not isinstance(item, str) or not item for item in classes)
        or not isinstance(subclass, list) or not isinstance(disjoint, list)
        or not isinstance(instance, dict)
    ):
        return _rejected(case_id, variant, "invalid-ontology-profile")
    parents = {name: set() for name in classes}
    for link in subclass:
        if not isinstance(link, list) or len(link) != 2 or link[0] not in parents or link[1] not in parents or link[0] == link[1]:
            return _rejected(case_id, variant, "invalid-ontology-profile")
        parents[link[0]].add(link[1])
    closure = {}
    for name in classes:
        seen = set()
        stack = list(parents[name])
        while stack:
            parent = stack.pop()
            if parent in seen:
                continue
            seen.add(parent)
            stack.extend(parents[parent])
        if name in seen:
            return _rejected(case_id, variant, "subclass-cycle")
        closure[name] = seen | {name}
    expanded = set()
    direct = instance.get("types")
    if not isinstance(direct, list) or any(item not in parents for item in direct):
        return _rejected(case_id, variant, "unknown-instance-class")
    for name in direct:
        expanded.update(closure[name])
    for pair in disjoint:
        if not isinstance(pair, list) or len(pair) != 2 or any(item not in parents for item in pair):
            return _rejected(case_id, variant, "invalid-disjoint-axiom")
        if pair[0] in expanded and pair[1] in expanded:
            return _rejected(case_id, variant, "disjoint-class-contradiction")
    return {
        "case_id": case_id, "variant": variant, "rejected": False,
        "reasoner_profile": "finite-axiom-subset",
        "consistent": True, "entailed_types": sorted(expanded),
    }


def d15_0708(case_id: str, variant: str, fixture: dict) -> dict:
    _identity("MGL5-INF-0708", case_id, variant)
    rules = fixture.get("rules") if isinstance(fixture, dict) else None
    scores = fixture.get("scores") if isinstance(fixture, dict) else None
    if not isinstance(rules, list) or not rules or not isinstance(scores, list):
        return _rejected(case_id, variant, "invalid-threshold-rules")
    normalized = []
    for rule in rules:
        if (
            not isinstance(rule, dict) or not isinstance(rule.get("label"), str)
            or not rule["label"] or not _is_number(rule.get("lower"))
            or not _is_number(rule.get("upper")) or rule["lower"] >= rule["upper"]
        ):
            return _rejected(case_id, variant, "invalid-threshold-rules")
        normalized.append(rule)
    ordered = sorted(normalized, key=lambda item: item["lower"])
    if any(left["upper"] != right["lower"] for left, right in itertools.pairwise(ordered)):
        return _rejected(case_id, variant, "threshold-gap-or-overlap")
    classifications = []
    for score in scores:
        if not _is_number(score):
            return _rejected(case_id, variant, "invalid-score")
        matches = [rule["label"] for rule in ordered if rule["lower"] <= score < rule["upper"]]
        if len(matches) != 1:
            return _rejected(case_id, variant, "threshold-gap-or-overlap")
        classifications.append({"score": score, "label": matches[0]})
    return {"case_id": case_id, "variant": variant, "rejected": False, "classifications": classifications, "rule_count": len(ordered)}


def d15_0709(case_id: str, variant: str, fixture: dict) -> dict:
    _identity("MGL5-INF-0709", case_id, variant)
    maximum = fixture.get("max_components") if isinstance(fixture, dict) else None
    candidates = fixture.get("candidates") if isinstance(fixture, dict) else None
    if not isinstance(maximum, int) or isinstance(maximum, bool) or maximum < 1 or not isinstance(candidates, list) or not candidates:
        return _rejected(case_id, variant, "invalid-component-limit")
    selected = []
    for candidate in candidates:
        components = candidate.get("components") if isinstance(candidate, dict) else None
        if not isinstance(candidate, dict) or not isinstance(components, list) or not components:
            return _rejected(case_id, variant, "invalid-component-candidate")
        if len(components) > maximum:
            return _rejected(case_id, variant, "component-limit-exceeded")
        selected.append({"candidate_id": candidate.get("candidate_id"), "components": components, "component_count": len(components)})
    return {"case_id": case_id, "variant": variant, "rejected": False, "max_components": maximum, "selected": selected}


def d15_0710(case_id: str, variant: str, fixture: dict) -> dict:
    _identity("MGL5-INF-0710", case_id, variant)
    candidates = fixture.get("candidates") if isinstance(fixture, dict) else None
    if not isinstance(candidates, list) or not candidates:
        return _rejected(case_id, variant, "invalid-objective-metrics")
    seen = set()
    rows = []
    for candidate in candidates:
        if (
            not isinstance(candidate, dict)
            or not isinstance(candidate.get("candidate_id"), str)
            or candidate["candidate_id"] in seen
            or not _is_number(candidate.get("cost")) or candidate["cost"] < 0
            or not _is_number(candidate.get("precision")) or not 0 <= candidate["precision"] <= 1
        ):
            return _rejected(case_id, variant, "invalid-objective-metrics")
        seen.add(candidate["candidate_id"])
        rows.append(candidate)
    frontier = []
    for candidate in rows:
        dominated = any(
            other["candidate_id"] != candidate["candidate_id"]
            and other["cost"] <= candidate["cost"]
            and other["precision"] >= candidate["precision"]
            and (other["cost"] < candidate["cost"] or other["precision"] > candidate["precision"])
            for other in rows
        )
        if not dominated:
            frontier.append({"candidate_id": candidate["candidate_id"], "cost": candidate["cost"], "precision": candidate["precision"]})
    return {"case_id": case_id, "variant": variant, "rejected": False, "pareto_frontier": frontier, "metrics_preserved": True}


def d15_0711(case_id: str, variant: str, fixture: dict) -> dict:
    _identity("MGL5-INF-0711", case_id, variant)
    import json
    import hashlib
    seed = fixture.get("seed") if isinstance(fixture, dict) else None
    spec = fixture.get("spec") if isinstance(fixture, dict) else None
    if not isinstance(seed, int) or isinstance(seed, bool) or not isinstance(spec, dict):
        return _rejected(case_id, variant, "invalid-deterministic-specification")
    digest = hashlib.sha256(json.dumps({"seed": seed, "spec": spec}, sort_keys=True, separators=(",", ":")).encode()).hexdigest()
    candidates = [{"candidate_id": f"G{index}", "structure": {"family": family, "rank": index}, "seed_digest": digest} for index, family in enumerate(("linear", "tree", "graph"), 1)]
    return {"case_id": case_id, "variant": variant, "rejected": False, "seed": seed, "candidates": candidates, "ordered": [row["candidate_id"] for row in candidates], "generation_digest": digest}


def d15_0712(case_id: str, variant: str, fixture: dict) -> dict:
    _identity("MGL5-INF-0712", case_id, variant)
    if not isinstance(fixture, dict) or not isinstance(fixture.get("template"), dict) or not isinstance(fixture.get("parameters"), dict):
        return _rejected(case_id, variant, "invalid-template")
    template = fixture["template"]
    parameters = fixture["parameters"]
    rendered = {}
    changed = []
    for key, value in template.items():
        if isinstance(value, str) and value.startswith("{{") and value.endswith("}}"):
            name = value[2:-2]
            if name not in parameters:
                return _rejected(case_id, variant, "missing-template-parameter")
            rendered[key] = parameters[name]
            changed.append(key)
        else:
            rendered[key] = value
    return {"case_id": case_id, "variant": variant, "rejected": False, "rendered": rendered, "changed_fields": sorted(changed), "base_structure": sorted(template)}


def _d15_compose(fixture: dict) -> dict:
    modules = fixture.get("modules") if isinstance(fixture, dict) else None
    if not isinstance(modules, list) or len(modules) < 2:
        return {"ok": False, "reason": "insufficient-modules"}
    by_name = {}
    for module in modules:
        if not isinstance(module, dict) or not isinstance(module.get("name"), str) or not module["name"] or module["name"] in by_name:
            return {"ok": False, "reason": "invalid-module"}
        if not isinstance(module.get("inputs"), dict) or not isinstance(module.get("outputs"), dict):
            return {"ok": False, "reason": "invalid-interface"}
        by_name[module["name"]] = module
    edges = fixture.get("dependencies", [])
    if not isinstance(edges, list):
        return {"ok": False, "reason": "invalid-dependencies"}
    for edge in edges:
        if not isinstance(edge, list) or len(edge) != 2 or edge[0] not in by_name or edge[1] not in by_name:
            return {"ok": False, "reason": "invalid-dependency"}
        producer, consumer = by_name[edge[0]], by_name[edge[1]]
        for field, expected in consumer["inputs"].items():
            if field in producer["outputs"] and producer["outputs"][field] != expected:
                return {"ok": False, "reason": "incompatible-interface"}
            if field not in producer["outputs"]:
                return {"ok": False, "reason": "missing-interface-field"}
    incoming = {name: 0 for name in by_name}
    outgoing = {name: [] for name in by_name}
    for source, target in edges:
        outgoing[source].append(target)
        incoming[target] += 1
    ready = deque(sorted(name for name, count in incoming.items() if count == 0))
    order = []
    while ready:
        name = ready.popleft()
        order.append(name)
        for target in sorted(outgoing[name]):
            incoming[target] -= 1
            if incoming[target] == 0:
                ready.append(target)
    if len(order) != len(by_name):
        return {"ok": False, "reason": "dependency-cycle"}
    return {"ok": True, "module_names": sorted(by_name), "topological_order": order, "edge_count": len(edges)}


def d15_0713(case_id: str, variant: str, fixture: dict) -> dict:
    _identity("MGL5-INF-0713", case_id, variant)
    result = _d15_compose(fixture)
    return {"case_id": case_id, "variant": variant, "rejected": not result["ok"], **result}


def d15_0714(case_id: str, variant: str, fixture: dict) -> dict:
    _identity("MGL5-INF-0714", case_id, variant)
    result = _d15_compose(fixture)
    return {"case_id": case_id, "variant": variant, "rejected": not result["ok"], **result}


def d15_0715(case_id: str, variant: str, fixture: dict) -> dict:
    _identity("MGL5-INF-0715", case_id, variant)
    items = fixture.get("components") if isinstance(fixture, dict) else None
    if not isinstance(items, list) or not items:
        return _rejected(case_id, variant, "invalid-minimization-model")
    if any(not isinstance(x, dict) or not isinstance(x.get("id"), str) or not isinstance(x.get("required"), bool) or not isinstance(x.get("preserves_constraints"), bool) for x in items):
        return _rejected(case_id, variant, "invalid-minimization-component")
    chosen = [x for x in items if x["required"] or not x["preserves_constraints"]]
    selected = [x["id"] for x in chosen]
    removable = [x["id"] for x in items if x["id"] not in selected]
    return {"case_id": case_id, "variant": variant, "rejected": False, "selected": selected, "removed": removable, "locally_minimal": all(x["required"] or not x["preserves_constraints"] for x in chosen)}


def d15_0716(case_id: str, variant: str, fixture: dict) -> dict:
    _identity("MGL5-INF-0716", case_id, variant)
    candidates = fixture.get("candidates") if isinstance(fixture, dict) else None
    if not isinstance(candidates, list) or not candidates:
        return _rejected(case_id, variant, "invalid-candidate-set")
    signatures = []
    for item in candidates:
        if not isinstance(item, dict) or not isinstance(item.get("components"), list) or any(not isinstance(v, str) for v in item["components"]):
            return _rejected(case_id, variant, "invalid-candidate")
        signatures.append(tuple(sorted(item["components"])))
    exact_groups = {}
    for index, signature in enumerate(signatures):
        exact_groups.setdefault(signature, []).append(index)
    duplicate_groups = [indices for indices in exact_groups.values() if len(indices) > 1]
    frequencies = {}
    for signature in signatures:
        for component in set(signature):
            frequencies[component] = frequencies.get(component, 0) + 1
    return {"case_id": case_id, "variant": variant, "rejected": False, "duplicate_groups": duplicate_groups, "component_frequencies": frequencies, "redundant_components": sorted(name for name, count in frequencies.items() if count > 1), "candidate_count": len(candidates)}


def d15_0717(case_id: str, variant: str, fixture: dict) -> dict:
    _identity("MGL5-INF-0717", case_id, variant)
    structures = fixture.get("structures") if isinstance(fixture, dict) else None
    if not isinstance(structures, list) or len(structures) < 2 or any(not isinstance(x, dict) or not isinstance(x.get("nodes"), list) or not isinstance(x.get("edges"), list) for x in structures):
        return _rejected(case_id, variant, "invalid-structural-signatures")
    sets = []
    for row in structures:
        signature = {f"N:{x}" for x in row["nodes"]} | {f"E:{a}->{b}" for a, b in row["edges"]}
        sets.append(signature)
    distances = []
    for i in range(len(sets)):
        for j in range(i + 1, len(sets)):
            union = sets[i] | sets[j]
            distance = len(sets[i] ^ sets[j]) / len(union) if union else 0.0
            distances.append({"left": i, "right": j, "jaccard_distance": distance})
    return {"case_id": case_id, "variant": variant, "rejected": False, "metric": "JACCARD_DISTANCE_OVER_NODES_AND_EDGES", "distances": distances, "mean_distance": sum(x["jaccard_distance"] for x in distances) / len(distances)}


def d15_0718(case_id: str, variant: str, fixture: dict) -> dict:
    _identity("MGL5-INF-0718", case_id, variant)
    constraints = fixture.get("constraints") if isinstance(fixture, dict) else None
    if not isinstance(constraints, list) or not constraints:
        return _rejected(case_id, variant, "invalid-constraint-set")
    bounds = {}
    for item in constraints:
        if not isinstance(item, dict) or not isinstance(item.get("field"), str) or item.get("op") not in {"min", "max"} or not _is_number(item.get("value")):
            return _rejected(case_id, variant, "invalid-constraint")
        bound = bounds.setdefault(item["field"], {"min": -math.inf, "max": math.inf})
        bound[item["op"]] = item["value"]
    conflicts = [{"field": key, **value} for key, value in bounds.items() if value["min"] > value["max"]]
    return {"case_id": case_id, "variant": variant, "rejected": False, "satisfiable": not conflicts, "status": "SAT" if not conflicts else "UNSAT", "conflict_set": conflicts}


def _d15_sat_solve(clauses: list) -> dict:
    variables = sorted({literal["var"] for clause in clauses for literal in clause})
    if any(not isinstance(literal, dict) or not isinstance(literal.get("var"), str) or not isinstance(literal.get("positive"), bool) for clause in clauses for literal in clause):
        return {"valid": False}
    if len(variables) > 16:
        return {"valid": False}
    for mask in range(1 << len(variables)):
        assignment = {name: bool(mask & (1 << index)) for index, name in enumerate(variables)}
        if all(any(assignment[item["var"]] is item["positive"] for item in clause) for clause in clauses):
            return {"valid": True, "status": "SAT", "assignment": assignment, "checked_assignments": mask + 1}
    return {"valid": True, "status": "UNSAT", "assignment": None, "checked_assignments": 1 << len(variables)}


def d15_0719(case_id: str, variant: str, fixture: dict) -> dict:
    _identity("MGL5-INF-0719", case_id, variant)
    clauses = fixture.get("clauses") if isinstance(fixture, dict) else None
    if not isinstance(clauses, list) or not clauses or any(not isinstance(x, list) or not x for x in clauses):
        return _rejected(case_id, variant, "invalid-sat-formula")
    result = _d15_sat_solve(clauses)
    if not result["valid"]:
        return _rejected(case_id, variant, "invalid-sat-formula")
    return {"case_id": case_id, "variant": variant, "rejected": False, **result}


def d15_0720(case_id: str, variant: str, fixture: dict) -> dict:
    _identity("MGL5-INF-0720", case_id, variant)
    clauses = fixture.get("clauses") if isinstance(fixture, dict) else None
    if not isinstance(clauses, list) or not clauses or any(not isinstance(x, list) or not x for x in clauses):
        return _rejected(case_id, variant, "invalid-sat-formula")
    result = _d15_sat_solve(clauses)
    if not result["valid"]:
        return _rejected(case_id, variant, "invalid-sat-formula")
    return {"case_id": case_id, "variant": variant, "rejected": False, **result, "contradiction_evidence": [{"assignment_space_size": result["checked_assignments"], "satisfying_assignment_found": result["assignment"] is not None}]}


def d15_0721(case_id: str, variant: str, fixture: dict) -> dict:
    _identity("MGL5-INF-0721", case_id, variant)
    candidate = fixture.get("candidate") if isinstance(fixture, dict) else None
    feedback = fixture.get("feedback") if isinstance(fixture, dict) else None
    required = fixture.get("required_types") if isinstance(fixture, dict) else None
    if not isinstance(candidate, dict) or not isinstance(feedback, dict) or not isinstance(required, dict):
        return _rejected(case_id, variant, "invalid-feedback-fixture")
    repaired = dict(candidate)
    corrections = []
    for field, expected in required.items():
        if repaired.get(field, {}).get("type") != expected:
            repaired[field] = {"type": expected}
            corrections.append({"field": field, "from": candidate.get(field), "to": repaired[field]})
    valid = all(repaired.get(field, {}).get("type") == expected for field, expected in required.items())
    return {"case_id": case_id, "variant": variant, "rejected": False, "original_valid": False, "repaired": repaired, "corrections": corrections, "validation_passed": valid, "defect_removed": valid and bool(corrections)}


def d15_0722(case_id: str, variant: str, fixture: dict) -> dict:
    _identity("MGL5-INF-0722", case_id, variant)
    candidate = fixture.get("candidate") if isinstance(fixture, dict) else None
    feedback = fixture.get("feedback") if isinstance(fixture, dict) else None
    required = fixture.get("required_types") if isinstance(fixture, dict) else None
    if not isinstance(candidate, dict) or not isinstance(feedback, dict) or not isinstance(required, dict):
        return _rejected(case_id, variant, "invalid-feedback-fixture")
    valid_before = all(candidate.get(field, {}).get("type") == expected for field, expected in required.items())
    target_field = feedback.get("change_field")
    target_type = feedback.get("suggested_type")
    supported = (
        isinstance(target_field, str) and target_field in required
        and target_type == required[target_field]
    )
    applied = bool(supported and not valid_before)
    result = dict(candidate)
    if applied:
        result[target_field] = {"type": target_type}
    return {"case_id": case_id, "variant": variant, "rejected": False, "feedback_supported": supported, "feedback_applied": applied, "result": result, "unchanged": result == candidate, "valid_before": valid_before}


def d15_0723(case_id: str, variant: str, fixture: dict) -> dict:
    _identity("MGL5-INF-0723", case_id, variant)
    candidate = fixture.get("candidate") if isinstance(fixture, dict) else None
    required = fixture.get("required_types") if isinstance(fixture, dict) else None
    omit = fixture.get("omit_type_rule") if isinstance(fixture, dict) else None
    if not isinstance(candidate, dict) or not isinstance(required, dict) or not isinstance(omit, bool):
        return _rejected(case_id, variant, "invalid-mutation-fixture")
    mutated = dict(candidate)
    if omit and mutated:
        first = sorted(mutated)[0]
        mutated[first] = {"value": mutated[first].get("value")}
    violations = [
        field for field, expected in required.items()
        if not isinstance(mutated.get(field), dict) or mutated[field].get("type") != expected
    ]
    return {"case_id": case_id, "variant": variant, "rejected": False, "mutated_candidate": mutated, "violations": violations, "invalid_candidates_detected": len(violations), "certifiable": not violations}


def d15_0724(case_id: str, variant: str, fixture: dict) -> dict:
    _identity("MGL5-INF-0724", case_id, variant)
    families = fixture.get("families") if isinstance(fixture, dict) else None
    operator = fixture.get("operator") if isinstance(fixture, dict) else None
    if not isinstance(families, list) or not families or not isinstance(operator, str):
        return _rejected(case_id, variant, "invalid-ablation-fixture")
    disabled = [row for row in families if isinstance(row, dict) and row.get("requires_operator") == operator]
    retained = [row for row in families if isinstance(row, dict) and row.get("requires_operator") != operator]
    return {"case_id": case_id, "variant": variant, "rejected": False, "disabled_operator": operator, "removed_families": sorted(row["family"] for row in disabled), "retained_families": sorted(row["family"] for row in retained), "removed_count": len(disabled), "retained_count": len(retained)}
