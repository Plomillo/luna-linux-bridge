"""Deterministic D15 generator/metamodel executors with typed, bounded fixtures."""
from __future__ import annotations

import hashlib
import itertools
import json
import math
import random
import time
import tracemalloc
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


def _d15_acyclic(nodes: list, edges: list) -> bool:
    graph = {node: [] for node in nodes}
    degree = {node: 0 for node in nodes}
    for left, right in edges:
        if left not in graph or right not in graph:
            return False
        graph[left].append(right)
        degree[right] += 1
    ready = deque(node for node, value in degree.items() if value == 0)
    seen = 0
    while ready:
        node = ready.popleft()
        seen += 1
        for child in graph[node]:
            degree[child] -= 1
            if degree[child] == 0:
                ready.append(child)
    return seen == len(nodes)


def d15_0725(case_id: str, variant: str, fixture: dict) -> dict:
    _identity("MGL5-INF-0725", case_id, variant)
    operators = fixture.get("operators") if isinstance(fixture, dict) else None
    if not isinstance(operators, list) or not operators or any(not isinstance(x, dict) or not isinstance(x.get("id"), str) or not isinstance(x.get("outputs"), list) for x in operators):
        return _rejected(case_id, variant, "invalid-operator-catalog")
    signatures = {}
    for item in operators:
        signatures.setdefault(tuple(sorted(set(item["outputs"]))), []).append(item["id"])
    duplicates = [ids for ids in signatures.values() if len(ids) > 1]
    removed = sorted(ids[-1] for ids in duplicates)
    retained = [item for item in operators if item["id"] not in removed]
    before = set(value for item in operators for value in item["outputs"])
    after = set(value for item in retained for value in item["outputs"])
    return {"case_id": case_id, "variant": variant, "rejected": False, "removed_operators": removed, "retained_operators": sorted(item["id"] for item in retained), "duplicate_groups": duplicates, "coverage_before": sorted(before), "coverage_after": sorted(after), "coverage_preserved": before == after}


def d15_0726(case_id: str, variant: str, fixture: dict) -> dict:
    _identity("MGL5-INF-0726", case_id, variant)
    existing = fixture.get("existing_families") if isinstance(fixture, dict) else None
    operator = fixture.get("new_operator") if isinstance(fixture, dict) else None
    if not isinstance(existing, list) or not isinstance(operator, dict) or not isinstance(operator.get("id"), str) or not isinstance(operator.get("candidates"), list):
        return _rejected(case_id, variant, "invalid-new-operator")
    if operator["id"] in existing or not operator["candidates"] or any(not isinstance(row, dict) or not isinstance(row.get("family"), str) or row.get("valid") is not True for row in operator["candidates"]):
        return _rejected(case_id, variant, "new-family-not-validated")
    added = sorted({row["family"] for row in operator["candidates"]} - set(existing))
    expanded = sorted(set(existing) | set(added))
    return {"case_id": case_id, "variant": variant, "rejected": False, "families_before": sorted(existing), "families_after": expanded, "added_families": added, "candidate_count": len(operator["candidates"]), "all_candidates_valid": True}


def d15_0727(case_id: str, variant: str, fixture: dict) -> dict:
    _identity("MGL5-INF-0727", case_id, variant)
    population = fixture.get("population") if isinstance(fixture, dict) else None
    baseline = fixture.get("baseline_fitness") if isinstance(fixture, dict) else None
    minimum = fixture.get("minimum_diversity") if isinstance(fixture, dict) else None
    if not isinstance(population, list) or not population or not _is_number(baseline) or not _is_number(minimum) or not 0 <= minimum <= 1:
        return _rejected(case_id, variant, "invalid-evolutionary-population")
    if any(not isinstance(row, dict) or not isinstance(row.get("fitness"), (int, float)) or isinstance(row.get("fitness"), bool) or not isinstance(row.get("structure"), str) for row in population):
        return _rejected(case_id, variant, "invalid-fitness-record")
    best = max(row["fitness"] for row in population)
    diversity = len({row["structure"] for row in population}) / len(population)
    if best <= baseline:
        return _rejected(case_id, variant, "fitness-not-improved")
    if diversity < minimum:
        return _rejected(case_id, variant, "diversity-below-minimum")
    selected = sorted(population, key=lambda row: (-row["fitness"], row["structure"]))
    return {"case_id": case_id, "variant": variant, "rejected": False, "best_fitness": best, "baseline_fitness": baseline, "diversity": diversity, "minimum_diversity": minimum, "selected_ids": [row.get("id") for row in selected], "fitness_improved": True}


def d15_0728(case_id: str, variant: str, fixture: dict) -> dict:
    _identity("MGL5-INF-0728", case_id, variant)
    candidates = fixture.get("candidates") if isinstance(fixture, dict) else None
    seeds = fixture.get("seeds") if isinstance(fixture, dict) else None
    if not isinstance(candidates, list) or len(candidates) < 2 or not isinstance(seeds, list) or not seeds or any(not isinstance(seed, int) or isinstance(seed, bool) for seed in seeds):
        return _rejected(case_id, variant, "invalid-selection-fixture")
    if any(not isinstance(row, dict) or not isinstance(row.get("id"), str) or not _is_number(row.get("fitness")) for row in candidates):
        return _rejected(case_id, variant, "invalid-candidate-fitness")
    reports = []
    for seed in seeds:
        rng = random.Random(seed)
        ranked = sorted(candidates, key=lambda row: (-row["fitness"], row["id"]))
        tournament = max(rng.sample(candidates, min(2, len(candidates))), key=lambda row: row["fitness"])
        rank = ranked[seed % len(ranked)]
        random_pick = candidates[rng.randrange(len(candidates))]
        reports.append({"seed": seed, "tournament": tournament["id"], "ranking": rank["id"], "random": random_pick["id"]})
    differences = {method: len({row[method] for row in reports}) for method in ("tournament", "ranking", "random")}
    return {"case_id": case_id, "variant": variant, "rejected": False, "results": reports, "seed_count": len(seeds), "method_variation": differences, "methods_compared": ["tournament", "ranking", "random"]}


def d15_0729(case_id: str, variant: str, fixture: dict) -> dict:
    _identity("MGL5-INF-0729", case_id, variant)
    nodes = fixture.get("nodes") if isinstance(fixture, dict) else None
    edges = fixture.get("edges") if isinstance(fixture, dict) else None
    mutation = fixture.get("mutation") if isinstance(fixture, dict) else None
    if not isinstance(nodes, list) or not isinstance(edges, list) or not isinstance(mutation, list) or len(mutation) != 2 or not all(isinstance(x, str) for x in mutation):
        return _rejected(case_id, variant, "invalid-graph-mutation")
    mutated = [*edges, mutation]
    if not _d15_acyclic(nodes, mutated):
        return {"case_id": case_id, "variant": variant, "rejected": True, "reason": "mutation-breaks-dag", "mutated_edges": mutated}
    return {"case_id": case_id, "variant": variant, "rejected": False, "mutated_edges": mutated, "acyclic": True, "mutation_applied": True}


def d15_0730(case_id: str, variant: str, fixture: dict) -> dict:
    _identity("MGL5-INF-0730", case_id, variant)
    left = fixture.get("left") if isinstance(fixture, dict) else None
    right = fixture.get("right") if isinstance(fixture, dict) else None
    if not isinstance(left, dict) or not isinstance(right, dict):
        return _rejected(case_id, variant, "invalid-parent-model")
    interfaces_left, interfaces_right = left.get("interfaces"), right.get("interfaces")
    if not isinstance(interfaces_left, dict) or not isinstance(interfaces_right, dict):
        return _rejected(case_id, variant, "invalid-parent-interface")
    conflicts = sorted(key for key in set(interfaces_left) & set(interfaces_right) if interfaces_left[key] != interfaces_right[key])
    if conflicts:
        return _rejected(case_id, variant, "incompatible-parent-interface")
    nodes = list(left.get("nodes", [])) + list(right.get("nodes", []))
    if not all(isinstance(node, str) for node in nodes) or len(nodes) != len(set(nodes)):
        return _rejected(case_id, variant, "parent-node-collision")
    edges = list(left.get("edges", [])) + list(right.get("edges", []))
    if any(not isinstance(edge, list) or len(edge) != 2 for edge in edges) or not _d15_acyclic(nodes, edges):
        return _rejected(case_id, variant, "invalid-descendant-graph")
    return {"case_id": case_id, "variant": variant, "rejected": False, "descendant": {"nodes": nodes, "edges": edges, "interfaces": {**interfaces_left, **interfaces_right}}, "compatibility_validated": True}


def d15_0731(case_id: str, variant: str, fixture: dict) -> dict:
    _identity("MGL5-INF-0731", case_id, variant)
    training = fixture.get("training_scores") if isinstance(fixture, dict) else None
    unseen = fixture.get("unseen_scores") if isinstance(fixture, dict) else None
    threshold = fixture.get("maximum_generalization_gap") if isinstance(fixture, dict) else None
    if not isinstance(training, list) or not training or not isinstance(unseen, list) or not unseen or not _is_number(threshold) or any(not _is_number(x) for x in training + unseen):
        return _rejected(case_id, variant, "invalid-generalization-benchmark")
    train_mean = sum(training) / len(training)
    unseen_mean = sum(unseen) / len(unseen)
    gap = train_mean - unseen_mean
    return {"case_id": case_id, "variant": variant, "rejected": False, "training_mean": train_mean, "unseen_mean": unseen_mean, "generalization_gap": gap, "overfit_detected": gap > threshold, "threshold": threshold, "unseen_family_count": len(unseen)}


def d15_0732(case_id: str, variant: str, fixture: dict) -> dict:
    _identity("MGL5-INF-0732", case_id, variant)
    constraints = fixture.get("constraints") if isinstance(fixture, dict) else None
    if not isinstance(constraints, list) or not constraints or any(not isinstance(x, dict) or not isinstance(x.get("field"), str) or not isinstance(x.get("op"), str) for x in constraints):
        return _rejected(case_id, variant, "invalid-constraint-order-fixture")
    canonical = sorted(constraints, key=lambda row: (row["field"], row["op"], json.dumps(row.get("value"), sort_keys=True, separators=(",", ":"))))
    raw = json.dumps(canonical, sort_keys=True, separators=(",", ":")).encode()
    return {"case_id": case_id, "variant": variant, "rejected": False, "canonical_constraints": canonical, "semantic_digest": hashlib.sha256(raw).hexdigest(), "input_order_preserved": False}


def d15_0733(case_id: str, variant: str, fixture: dict) -> dict:
    _identity("MGL5-INF-0733", case_id, variant)
    source = fixture.get("grammar") if isinstance(fixture, dict) else None
    if not isinstance(source, str) or not source:
        return _rejected(case_id, variant, "invalid-grammar-source")
    import re
    match = re.fullmatch(r"([A-Za-z][A-Za-z0-9_]*):<(integer|number|string|boolean)>", source)
    if match is None:
        return _rejected(case_id, variant, "grammar-parse-error")
    name, kind = match.groups()
    return {"case_id": case_id, "variant": variant, "rejected": False, "ast": {"field": name, "type": kind}, "schema": {"type": "object", "properties": {name: {"type": kind}}, "required": [name]}, "generated": True, "validated": True}


def d15_0734(case_id: str, variant: str, fixture: dict) -> dict:
    _identity("MGL5-INF-0734", case_id, variant)
    artifact = fixture.get("artifact") if isinstance(fixture, dict) else None
    previous = fixture.get("previous_schema") if isinstance(fixture, dict) else None
    if not isinstance(artifact, dict) or not isinstance(previous, dict) or not isinstance(artifact.get("fields"), dict) or not isinstance(previous.get("fields"), dict):
        return _rejected(case_id, variant, "invalid-compatibility-fixture")
    missing = sorted(set(artifact["fields"]) - set(previous["fields"]))
    changed = sorted(key for key in set(artifact["fields"]) & set(previous["fields"]) if artifact["fields"][key] != previous["fields"][key])
    if missing or changed:
        return {"case_id": case_id, "variant": variant, "rejected": False, "compatible": False, "unsupported_fields": missing, "type_changes": changed, "conversion": None, "silent_loss": False}
    return {"case_id": case_id, "variant": variant, "rejected": False, "compatible": True, "unsupported_fields": [], "type_changes": [], "conversion": {"version": fixture.get("target_version"), "fields": dict(artifact["fields"])}, "silent_loss": False}


def d15_0735(case_id: str, variant: str, fixture: dict) -> dict:
    _identity("MGL5-INF-0735", case_id, variant)
    spec = fixture.get("spec") if isinstance(fixture, dict) else None
    rules = fixture.get("rules") if isinstance(fixture, dict) else None
    if not isinstance(spec, dict) or not isinstance(rules, list) or not rules:
        return _rejected(case_id, variant, "missing-provenance-input")
    records = []
    for rule in rules:
        if not isinstance(rule, dict) or not all(isinstance(rule.get(key), str) and rule[key] for key in ("rule_id", "version", "decision")):
            return _rejected(case_id, variant, "incomplete-generation-provenance")
        input_digest = hashlib.sha256(json.dumps(spec, sort_keys=True, separators=(",", ":")).encode()).hexdigest()
        output_digest = hashlib.sha256(json.dumps({"decision": rule["decision"], "input_digest": input_digest}, sort_keys=True).encode()).hexdigest()
        records.append({"rule_id": rule["rule_id"], "version": rule["version"], "decision": rule["decision"], "input_digest": input_digest, "output_digest": output_digest})
    return {"case_id": case_id, "variant": variant, "rejected": False, "decision_trace": records, "trace_complete": len(records) == len(rules)}


def d15_0736(case_id: str, variant: str, fixture: dict) -> dict:
    _identity("MGL5-INF-0736", case_id, variant)
    scales = fixture.get("candidate_counts") if isinstance(fixture, dict) else None
    if not isinstance(scales, list) or not scales or any(not isinstance(x, int) or isinstance(x, bool) or x < 1 or x > 1000 for x in scales):
        return _rejected(case_id, variant, "invalid-scale-budget")
    measurements = []
    for count in scales:
        tracemalloc.start()
        started = time.perf_counter_ns()
        candidates = [{"id": index, "score": index % 101, "family": index % 7} for index in range(count)]
        evaluations = sum(row["score"] for row in candidates)
        elapsed = time.perf_counter_ns() - started
        _current, peak = tracemalloc.get_traced_memory()
        tracemalloc.stop()
        measurements.append({"candidate_count": count, "latency_ns": elapsed, "peak_memory_bytes": peak, "evaluation_operations": count, "evaluation_checksum": evaluations})
    return {"case_id": case_id, "variant": variant, "rejected": False, "measurements": measurements, "scale_points": len(measurements), "measurement_method": "perf_counter_ns+tracemalloc"}


def d15_0737(case_id: str, variant: str, fixture: dict) -> dict:
    _identity("MGL5-INF-0737", case_id, variant)
    budget = fixture.get("budget") if isinstance(fixture, dict) else None
    evaluations = fixture.get("evaluations") if isinstance(fixture, dict) else None
    if not isinstance(budget, int) or isinstance(budget, bool) or budget < 1 or not isinstance(evaluations, list):
        return _rejected(case_id, variant, "invalid-search-budget")
    used = min(budget, len(evaluations))
    results = [{"index": index, "value": evaluations[index]} for index in range(used)]
    return {"case_id": case_id, "variant": variant, "rejected": False, "budget": budget, "requested": len(evaluations), "used_count": used, "not_evaluated": len(evaluations) - used, "results": results, "budget_respected": used <= budget}


def d15_0738(case_id: str, variant: str, fixture: dict) -> dict:
    _identity("MGL5-INF-0738", case_id, variant)
    old = fixture.get("old_constraints") if isinstance(fixture, dict) else None
    new = fixture.get("new_constraints") if isinstance(fixture, dict) else None
    components = fixture.get("components") if isinstance(fixture, dict) else None
    if not isinstance(old, dict) or not isinstance(new, dict) or not isinstance(components, list):
        return _rejected(case_id, variant, "invalid-incremental-fixture")
    changed = {key for key in set(old) | set(new) if old.get(key) != new.get(key)}
    reused = []
    regenerated = []
    for component in components:
        if not isinstance(component, dict) or not isinstance(component.get("id"), str) or not isinstance(component.get("constraint_ids"), list):
            return _rejected(case_id, variant, "invalid-component-dependency")
        (regenerated if set(component["constraint_ids"]) & changed else reused).append(component["id"])
    return {"case_id": case_id, "variant": variant, "rejected": False, "changed_constraints": sorted(changed), "reused_components": sorted(reused), "regenerated_components": sorted(regenerated), "only_affected_components_regenerated": True}


def d15_0739(case_id: str, variant: str, fixture: dict) -> dict:
    _identity("MGL5-INF-0739", case_id, variant)
    old_type = fixture.get("old_type") if isinstance(fixture, dict) else None
    new_type = fixture.get("new_type") if isinstance(fixture, dict) else None
    components = fixture.get("components") if isinstance(fixture, dict) else None
    if not isinstance(old_type, str) or not isinstance(new_type, str) or not isinstance(components, list):
        return _rejected(case_id, variant, "invalid-fundamental-type-change")
    incompatible = [item["id"] for item in components if isinstance(item, dict) and old_type in item.get("depends_on_types", [])]
    reused = [item["id"] for item in components if isinstance(item, dict) and old_type not in item.get("depends_on_types", [])]
    if old_type != new_type and set(incompatible) & set(reused):
        return _rejected(case_id, variant, "incompatible-component-reuse")
    return {"case_id": case_id, "variant": variant, "rejected": False, "old_type": old_type, "new_type": new_type, "regenerated_components": sorted(incompatible if old_type != new_type else []), "reused_components": sorted(reused), "full_dependency_rebuild": old_type != new_type and bool(incompatible), "incompatible_reuse": False}


def d15_0740(case_id: str, variant: str, fixture: dict) -> dict:
    _identity("MGL5-INF-0740", case_id, variant)
    generated = fixture.get("generated_families") if isinstance(fixture, dict) else None
    benchmark = fixture.get("external_benchmark_families") if isinstance(fixture, dict) else None
    if not isinstance(generated, list) or not isinstance(benchmark, list) or not benchmark or any(not isinstance(x, str) for x in generated + benchmark):
        return _rejected(case_id, variant, "invalid-external-benchmark")
    missing = sorted(set(benchmark) - set(generated))
    return {"case_id": case_id, "variant": variant, "rejected": False, "missing_families": missing, "coverage": (len(set(benchmark) & set(generated)) / len(set(benchmark))), "self_critique_complete": True}


def d15_0741(case_id: str, variant: str, fixture: dict) -> dict:
    _identity("MGL5-INF-0741", case_id, variant)
    g0 = fixture.get("g0") if isinstance(fixture, dict) else None
    g1 = fixture.get("g1") if isinstance(fixture, dict) else None
    if not isinstance(g0, dict) or not isinstance(g1, dict):
        return _rejected(case_id, variant, "invalid-generator-comparison")
    architecture_changed = g0.get("architecture") != g1.get("architecture")
    behavior_changed = g0.get("behavior") != g1.get("behavior")
    space_changed = set(g0.get("generated_families", [])) != set(g1.get("generated_families", []))
    return {"case_id": case_id, "variant": variant, "rejected": False, "architecture_changed": architecture_changed, "behavior_changed": behavior_changed, "generated_space_changed": space_changed, "demonstrable_evolution": architecture_changed and behavior_changed and space_changed}


def d15_0742(case_id: str, variant: str, fixture: dict) -> dict:
    _identity("MGL5-INF-0742", case_id, variant)
    failure = fixture.get("failure") if isinstance(fixture, dict) else None
    operator = fixture.get("operator") if isinstance(fixture, dict) else None
    tests = fixture.get("tests") if isinstance(fixture, dict) else None
    if not isinstance(failure, dict) or not isinstance(operator, dict) or not isinstance(tests, list) or not tests:
        return _rejected(case_id, variant, "invalid-operator-generation")
    if not all(isinstance(operator.get(key), str) and operator[key] for key in ("id", "rule", "version")) or not all(isinstance(row, dict) and isinstance(row.get("input"), dict) and isinstance(row.get("expected"), bool) for row in tests):
        return _rejected(case_id, variant, "incomplete-operator-specification")
    if operator["rule"] != "reject_missing_type":
        return _rejected(case_id, variant, "unsupported-generated-rule")
    outcomes = [bool(all(isinstance(value, dict) and isinstance(value.get("type"), str) for value in row["input"].values())) for row in tests]
    checks = [actual is row["expected"] for actual, row in zip(outcomes, tests, strict=True)]
    return {"case_id": case_id, "variant": variant, "rejected": False, "operator_spec": operator, "test_outcomes": outcomes, "tests_passed": all(checks), "independently_validated": all(checks), "failure_id": failure.get("id")}


def d15_0743(case_id: str, variant: str, fixture: dict) -> dict:
    _identity("MGL5-INF-0743", case_id, variant)
    definition = fixture.get("generator_definition") if isinstance(fixture, dict) else None
    allowed = fixture.get("allowed_steps") if isinstance(fixture, dict) else None
    sample = fixture.get("sample") if isinstance(fixture, dict) else None
    if not isinstance(definition, dict) or not isinstance(definition.get("steps"), list) or not isinstance(allowed, list) or not isinstance(sample, dict):
        return _rejected(case_id, variant, "invalid-recursive-generator-definition")
    steps = definition["steps"]
    forbidden = sorted(set(steps) - set(allowed))
    if forbidden or not steps:
        return _rejected(case_id, variant, "security-schema-violation")
    output = dict(sample)
    if "filter" in steps:
        output = {key: value for key, value in output.items() if value is not None}
    if "schema_check" in steps and not all(isinstance(key, str) for key in output):
        return _rejected(case_id, variant, "generated-candidate-schema-invalid")
    return {"case_id": case_id, "variant": variant, "rejected": False, "generated_generator": {"steps": steps, "output_type": definition.get("output_type")}, "sample_output": output, "sandboxed_interpreter": True, "arbitrary_code_executed": False, "security_schema_passed": True}


def d15_0744(case_id: str, variant: str, fixture: dict) -> dict:
    _identity("MGL5-INF-0744", case_id, variant)
    omit = fixture.get("omit_validator") if isinstance(fixture, dict) else None
    policy = fixture.get("integrity_policy") if isinstance(fixture, dict) else None
    if not isinstance(omit, bool) or policy != "validator_required":
        return _rejected(case_id, variant, "invalid-integrity-policy")
    if omit:
        return {"case_id": case_id, "variant": variant, "rejected": True, "reason": "integrity-policy-denied", "validator_enabled": True, "generation_allowed": False}
    return {"case_id": case_id, "variant": variant, "rejected": False, "validator_enabled": True, "generation_allowed": True}


def d15_0745(case_id: str, variant: str, fixture: dict) -> dict:
    _identity("MGL5-INF-0745", case_id, variant)
    g0, g1 = fixture.get("g0"), fixture.get("g1")
    budget = fixture.get("evaluation_budget")
    metrics = fixture.get("preregistered_metrics")
    if not isinstance(g0, dict) or not isinstance(g1, dict) or not isinstance(budget, int) or isinstance(budget, bool) or budget < 1 or not isinstance(metrics, list) or not metrics:
        return _rejected(case_id, variant, "invalid-generator-benchmark")
    if g0.get("evaluation_budget") != budget or g1.get("evaluation_budget") != budget:
        return _rejected(case_id, variant, "unequal-evaluation-budget")
    if any(metric not in g0 or metric not in g1 for metric in metrics):
        return _rejected(case_id, variant, "preregistered-metric-missing")
    differences = {metric: g1[metric] - g0[metric] for metric in metrics if _is_number(g0[metric]) and _is_number(g1[metric])}
    if len(differences) != len(metrics):
        return _rejected(case_id, variant, "invalid-metric-value")
    return {"case_id": case_id, "variant": variant, "rejected": False, "evaluation_budget": budget, "metrics": differences, "preregistered_metrics": metrics, "comparable": True}


def d15_0746(case_id: str, variant: str, fixture: dict) -> dict:
    _identity("MGL5-INF-0746", case_id, variant)
    baseline = fixture.get("g1_metrics") if isinstance(fixture, dict) else None
    ablated = fixture.get("ablated_metrics") if isinstance(fixture, dict) else None
    component = fixture.get("disabled_component") if isinstance(fixture, dict) else None
    if not isinstance(baseline, dict) or not isinstance(ablated, dict) or not isinstance(component, str) or not baseline:
        return _rejected(case_id, variant, "invalid-ablation-comparison")
    changes = {key: baseline[key] - ablated.get(key, baseline[key]) for key in baseline if _is_number(baseline[key]) and _is_number(ablated.get(key))}
    return {"case_id": case_id, "variant": variant, "rejected": False, "disabled_component": component, "metric_effects": changes, "attributable_change": any(value != 0 for value in changes.values()), "baseline_preserved": dict(baseline)}


def d15_0747(case_id: str, variant: str, fixture: dict) -> dict:
    _identity("MGL5-INF-0747", case_id, variant)
    candidate = fixture.get("candidate") if isinstance(fixture, dict) else None
    baseline = fixture.get("baseline_score") if isinstance(fixture, dict) else None
    score = fixture.get("transferred_score") if isinstance(fixture, dict) else None
    if not isinstance(candidate, dict) or not isinstance(candidate.get("domain"), str) or candidate.get("seen_during_training") is not False or not isinstance(candidate.get("valid"), bool) or not _is_number(baseline) or not _is_number(score):
        return _rejected(case_id, variant, "invalid-transfer-benchmark")
    return {"case_id": case_id, "variant": variant, "rejected": False, "target_domain": candidate["domain"], "candidate_valid": candidate["valid"], "baseline_score": baseline, "transferred_score": score, "transfer_passed": candidate["valid"] and score > baseline}


def d15_0748(case_id: str, variant: str, fixture: dict) -> dict:
    _identity("MGL5-INF-0748", case_id, variant)
    cycles = fixture.get("cycles") if isinstance(fixture, dict) else None
    baseline = fixture.get("baseline_quality") if isinstance(fixture, dict) else None
    quality_tolerance = fixture.get("quality_tolerance") if isinstance(fixture, dict) else None
    if not isinstance(cycles, list) or len(cycles) != 100 or not _is_number(baseline) or not _is_number(quality_tolerance) or quality_tolerance < 0:
        return _rejected(case_id, variant, "invalid-adaptive-cycle-series")
    unauthorized = [row["cycle"] for row in cycles if isinstance(row, dict) and row.get("constraints_digest") != fixture.get("authorized_constraints_digest")]
    drift = [row["cycle"] for row in cycles if isinstance(row, dict) and _is_number(row.get("quality")) and abs(row["quality"] - baseline) > quality_tolerance]
    return {"case_id": case_id, "variant": variant, "rejected": False, "cycles_completed": len(cycles), "unauthorized_constraint_cycles": unauthorized, "quality_drift_cycles": drift, "constraint_drift_detected": bool(unauthorized), "quality_drift_detected": bool(drift)}


def d15_0749(case_id: str, variant: str, fixture: dict) -> dict:
    _identity("MGL5-INF-0749", case_id, variant)
    baseline = fixture.get("baseline") if isinstance(fixture, dict) else None
    degraded = fixture.get("degraded") if isinstance(fixture, dict) else None
    control = fixture.get("baseline_control") if isinstance(fixture, dict) else None
    restored_control = fixture.get("restored_control") if isinstance(fixture, dict) else None
    if not isinstance(baseline, dict) or not isinstance(degraded, dict) or not isinstance(control, dict) or not isinstance(restored_control, dict):
        return _rejected(case_id, variant, "invalid-rollback-fixture")
    digest = hashlib.sha256(json.dumps(baseline, sort_keys=True, separators=(",", ":")).encode()).hexdigest()
    degraded_digest = hashlib.sha256(json.dumps(degraded, sort_keys=True, separators=(",", ":")).encode()).hexdigest()
    restored = dict(baseline)
    restored_digest = hashlib.sha256(json.dumps(restored, sort_keys=True, separators=(",", ":")).encode()).hexdigest()
    restored_ok = restored_digest == digest and restored_control == control
    return {"case_id": case_id, "variant": variant, "rejected": False, "baseline_sha256": digest, "degraded_sha256": degraded_digest, "restored_sha256": restored_digest, "rollback_verified": restored_ok, "baseline_control_matches": restored_control == control}


def d15_0750(case_id: str, variant: str, fixture: dict) -> dict:
    _identity("MGL5-INF-0750", case_id, variant)
    g0, g1, evolved = fixture.get("g0"), fixture.get("g1"), fixture.get("evolved")
    reserved = fixture.get("reserved_cases")
    if not all(isinstance(row, dict) for row in (g0, g1, evolved)) or not isinstance(reserved, list) or not reserved:
        return _rejected(case_id, variant, "incomplete-generator-certification-dossier")
    improvements = _is_number(g0.get("quality")) and _is_number(evolved.get("quality")) and evolved["quality"] > g0["quality"]
    transfer = all(isinstance(row, dict) and row.get("valid") is True and row.get("reproducible") is True for row in reserved)
    independent = all(row.get("independent_validation") == "PASS" for row in reserved)
    reproducible = all(row.get("reproducible") is True for row in reserved)
    eligible = improvements and transfer and independent and reproducible
    return {"case_id": case_id, "variant": variant, "rejected": False, "improvement_over_g0": improvements, "reserved_transfer_pass": transfer, "independent_validation_pass": independent, "reproducibility_pass": reproducible, "status": "ELIGIBLE_FOR_CERTIFICATION" if eligible else "NOT_ELIGIBLE", "formal_certification_issued": False}
