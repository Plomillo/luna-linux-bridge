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
