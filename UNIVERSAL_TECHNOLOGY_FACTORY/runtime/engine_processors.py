"""Deterministic, bounded processors for UF engines M01-M03.

These processors provide inspectable baseline transformations. They are not
LLM reasoning, general architecture synthesis, package resolution, or execution.
"""
from __future__ import annotations

import re
import unicodedata
from collections import defaultdict
from typing import Any

from runtime.engine_runtime import ENGINE_SPECS, EngineDispatchError

SUPPORTED_PROCESSORS = {"M01", "M02", "M03"}
_AMBIGUITY_MARKERS = re.compile(
    r"\b(asap|soon|later|appropriate|reasonable|fast|simple|"
    r"pronto|rápido|adecuado|razonable|simple|etc\.?|"
    r"lo antes posible|cuando se pueda)\b",
    re.IGNORECASE,
)


def _nonempty_text(value: Any, field: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise EngineDispatchError(f"{field} must be a non-empty string")
    return unicodedata.normalize("NFC", value).strip()


def _split_clauses(text: str) -> list[str]:
    clauses = [part.strip() for part in re.split(r"(?<=[.!?;])\s+|\n+", text) if part.strip()]
    return clauses or [text.strip()]


def _process_m01(payload: dict[str, Any]) -> dict[str, Any]:
    request = _nonempty_text(payload.get("request"), "request")
    normalized = re.sub(r"\s+", " ", request)
    clauses = _split_clauses(normalized)
    ambiguities = []
    for clause in clauses:
        markers = sorted({match.group(0).lower() for match in _AMBIGUITY_MARKERS.finditer(clause)})
        if markers:
            ambiguities.append({"text": clause, "markers": markers, "reason": "underspecified_qualifier"})
    assumptions = [
        "Text normalization is lexical and deterministic; no unstated intent is inferred.",
        "Ambiguity detection is heuristic and may produce false positives or false negatives.",
    ]
    return {
        "normalized_request": normalized,
        "ambiguities": ambiguities,
        "assumptions": assumptions,
    }


def _process_m02(payload: dict[str, Any]) -> dict[str, Any]:
    objective = _nonempty_text(payload.get("objective"), "objective")
    constraints = payload.get("constraints")
    if isinstance(constraints, str):
        constraints = [item.strip() for item in re.split(r"[\n;]+", constraints) if item.strip()]
    if not isinstance(constraints, list) or not constraints or any(not isinstance(item, str) or not item.strip() for item in constraints):
        raise EngineDispatchError("constraints must be a list of non-empty strings or a non-empty string")
    objective_steps = _split_clauses(objective)
    work_breakdown = [
        {"step": index, "objective_fragment": fragment, "status": "PLANNED"}
        for index, fragment in enumerate(objective_steps, start=1)
    ]
    normalized_constraints = [re.sub(r"\s+", " ", item).strip() for item in constraints]
    gates = [
        {
            "gate_id": f"G{index:03d}",
            "constraint": constraint,
            "verification_required": True,
            "status": "NOT_VERIFIED",
        }
        for index, constraint in enumerate(normalized_constraints, start=1)
    ]
    return {
        "architecture_outline": {
            "objective": re.sub(r"\s+", " ", objective),
            "layers": ["inputs", "processing", "outputs", "verification"],
            "design_status": "OUTLINE_ONLY",
        },
        "work_breakdown": {
            "steps": work_breakdown,
            "acceptance_gates": gates,
            "execution_authorized": False,
        },
    }


def _process_m03(payload: dict[str, Any]) -> dict[str, Any]:
    components = payload.get("components")
    if not isinstance(components, list) or not components:
        raise EngineDispatchError("components must be a non-empty array")
    by_id: dict[str, dict[str, Any]] = {}
    for index, raw in enumerate(components):
        if not isinstance(raw, dict):
            raise EngineDispatchError(f"components[{index}] must be an object")
        component_id = _nonempty_text(raw.get("id"), f"components[{index}].id")
        if component_id in by_id:
            raise EngineDispatchError(f"duplicate component id: {component_id}")
        deps = raw.get("depends_on", [])
        if not isinstance(deps, list) or any(not isinstance(dep, str) or not dep.strip() for dep in deps):
            raise EngineDispatchError(f"{component_id}.depends_on must be an array of non-empty IDs")
        normalized_deps = [dep.strip() for dep in deps]
        if len(set(normalized_deps)) != len(normalized_deps):
            raise EngineDispatchError(f"{component_id}.depends_on contains duplicates")
        provides = raw.get("provides", {})
        requires = raw.get("requires", {})
        if not isinstance(provides, dict) or not isinstance(requires, dict):
            raise EngineDispatchError(f"{component_id}.provides and requires must be objects")
        if any(not isinstance(key, str) or not key.strip() for key in [*provides, *requires]):
            raise EngineDispatchError(f"{component_id} capability names must be non-empty strings")
        by_id[component_id] = {
            **raw,
            "id": component_id,
            "depends_on": normalized_deps,
            "provides": provides,
            "requires": requires,
        }

    unknown = sorted({dep for item in by_id.values() for dep in item["depends_on"] if dep not in by_id})
    if unknown:
        raise EngineDispatchError(f"unknown dependencies: {', '.join(unknown)}")

    indegree = {key: len(item["depends_on"]) for key, item in by_id.items()}
    dependents: dict[str, list[str]] = defaultdict(list)
    for component_id, item in by_id.items():
        for dependency in item["depends_on"]:
            dependents[dependency].append(component_id)
    ready = sorted(key for key, degree in indegree.items() if degree == 0)
    ordered = []
    while ready:
        current = ready.pop(0)
        ordered.append(current)
        for dependent in sorted(dependents[current]):
            indegree[dependent] -= 1
            if indegree[dependent] == 0:
                ready.append(dependent)
                ready.sort()
    if len(ordered) != len(by_id):
        cyclic = sorted(key for key, degree in indegree.items() if degree > 0)
        raise EngineDispatchError(f"dependency cycle detected involving: {', '.join(cyclic)}")

    compatibility = []
    for component_id in sorted(by_id):
        item = by_id[component_id]
        for capability, required_value in sorted(item["requires"].items()):
            providers = [
                candidate["id"]
                for candidate in by_id.values()
                if capability in candidate["provides"]
            ]
            matching = [
                candidate["id"]
                for candidate in by_id.values()
                if candidate["provides"].get(capability) == required_value
            ]
            compatibility.append({
                "component_id": component_id,
                "capability": capability,
                "required": required_value,
                "provider_candidates": sorted(providers),
                "compatible_providers": sorted(matching),
                "status": "SATISFIED" if matching else "UNSATISFIED",
            })
    return {
        "dependency_inventory": {
            "component_ids": sorted(by_id),
            "topological_order": ordered,
            "component_count": len(by_id),
        },
        "compatibility_checks": compatibility,
    }


_PROCESSORS = {"M01": _process_m01, "M02": _process_m02, "M03": _process_m03}


def process_engine(engine_id: str, payload: Any) -> dict[str, Any]:
    """Run one supported deterministic processor; reject all other engines."""
    if not isinstance(engine_id, str) or engine_id not in SUPPORTED_PROCESSORS:
        raise EngineDispatchError(f"no functional processor implemented for {engine_id!r}")
    if not isinstance(payload, dict):
        raise EngineDispatchError("processor payload must be a JSON object")
    required = ENGINE_SPECS[engine_id]["inputs"]
    missing = [field for field in required if field not in payload]
    if missing:
        raise EngineDispatchError(f"{engine_id} missing required input fields: {', '.join(missing)}")
    return _PROCESSORS[engine_id](payload)
