"""Deterministic, bounded processors for UF engines M01-M03.

These processors provide inspectable baseline transformations. They are not
LLM reasoning, general architecture synthesis, package resolution, or execution.
"""
from __future__ import annotations

import json
import hashlib
import re
import unicodedata
from collections import defaultdict
from typing import Any

from .engine_runtime import ENGINE_SPECS, EngineDispatchError

SUPPORTED_PROCESSORS = set(ENGINE_SPECS)
_AMBIGUITY_MARKERS = re.compile(
    r"\b(asap|soon|later|appropriate|reasonable|fast|simple|"
    r"pronto|rápido|adecuado|razonable|simple|etc\.?|"
    r"lo antes posible|cuando se pueda)\b",
    re.IGNORECASE,
)


def _nonempty_text(value: Any, field: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise EngineDispatchError(f"{field} must be a non-empty string")
    normalized = unicodedata.normalize("NFC", value).strip()
    if len(normalized) > 16384:
        raise EngineDispatchError(f"{field} exceeds 16384 characters")
    return normalized


def _split_clauses(text: str) -> list[str]:
    clauses = [part.strip() for part in re.split(r"(?<=[.!?;])\s+|\n+", text) if part.strip()]
    return clauses or [text.strip()]


_INTENT_LEXICON = {
    "CREATE": re.compile(r"\b(?:build|create|make|manufacture|generate|construct|develop|crear|construir|fabricar|desarrollar)\b", re.IGNORECASE),
    "VALIDATE": re.compile(r"\b(?:validate|verify|test|audit|check|comprobar|validar|verificar|probar|auditar)\b", re.IGNORECASE),
    "TRANSFORM": re.compile(r"\b(?:transform|convert|normalize|resize|flip|rotate|convertir|transformar|normalizar)\b", re.IGNORECASE),
    "INTEGRATE": re.compile(r"\b(?:integrate|connect|combine|merge|integrar|conectar|combinar)\b", re.IGNORECASE),
    "DIAGNOSE": re.compile(r"\b(?:diagnose|debug|troubleshoot|repair|fix|diagnosticar|depurar|reparar|corregir)\b", re.IGNORECASE),
    "TRAIN": re.compile(r"\b(?:train|fine[- ]?tune|fit|entrenar|ajustar)\b", re.IGNORECASE),
    "ANALYZE": re.compile(r"\b(?:analyze|analyse|inspect|profile|review|analyze|analizar|inspeccionar|perfilar|revisar)\b", re.IGNORECASE),
    "DEPLOY": re.compile(r"\b(?:deploy|provision|release|desplegar|aprovisionar|publicar)\b", re.IGNORECASE),
}
_FAMILY_LEXICON = {
    "F01": re.compile(r"\b(?:linux|kernel|initramfs|operating system|sistema operativo|arranque)\b", re.IGNORECASE),
    "F02": re.compile(r"\b(?:python|software|application|app|cli|program|programa|aplicación)\b", re.IGNORECASE),
    "F03": re.compile(r"\b(?:machine learning|neural network|classifier|regression|modelo de ia|modelo|classifier|clasificador|regresión)\b", re.IGNORECASE),
    "F04": re.compile(r"\b(?:agent|agents|agente|agentes|tool calling|herramientas autónomas)\b", re.IGNORECASE),
    "F05": re.compile(r"\b(?:chatbot|chat bot|dialogue system|conversational agent|asistente conversacional)\b", re.IGNORECASE),
    "F06": re.compile(r"\b(?:dataset|database|data ingestion|knowledge base|conjunto de datos|base de datos|ingesta)\b", re.IGNORECASE),
    "F07": re.compile(r"\b(?:compiler|programming language|grammar|tokenizer|compilador|lenguaje de programación|gramática)\b", re.IGNORECASE),
    "F08": re.compile(r"\b(?:docker|container|kubernetes|infrastructure|infraestructura|contenedor)\b", re.IGNORECASE),
    "F09": re.compile(r"\b(?:security scan|vulnerability|threat model|sast|ciberseguridad|vulnerabilidad|modelo de amenazas)\b", re.IGNORECASE),
    "F10": re.compile(r"\b(?:document|report|pdf|docx|documento|informe)\b", re.IGNORECASE),
    "F11": re.compile(r"\b(?:automation|workflow|event trigger|automatización|flujo de trabajo|disparador)\b", re.IGNORECASE),
    "F12": re.compile(r"\b(?:integration|api|connector|component integration|integración|conector)\b", re.IGNORECASE),
    "F13": re.compile(r"\b(?:hardware|bill of materials|bom|circuit|electronic board|placa electrónica|lista de materiales)\b", re.IGNORECASE),
    "F14": re.compile(r"\b(?:image|audio|video|multimedia|imagen|sonido|vídeo|video)\b", re.IGNORECASE),
}
_NEGATION_PREFIX = re.compile(r"(?:\bno\s+(?:quiero|necesito|debo|debería)|\bno|\bnot|\bdon't|\bdo not|\bnever|\bsin)\s+$", re.IGNORECASE)


def _lexical_candidates(text: str, lexicon: dict[str, re.Pattern[str]]) -> list[dict[str, Any]]:
    candidates = []
    for category, pattern in lexicon.items():
        evidence = []
        for match in pattern.finditer(text):
            prefix = text[max(0, match.start() - 24):match.start()]
            if _NEGATION_PREFIX.search(prefix):
                continue
            term = match.group(0).casefold()
            if term not in evidence:
                evidence.append(term)
        if evidence:
            candidates.append({"category": category, "evidence_terms": evidence})
    return candidates


def _process_m01(payload: dict[str, Any]) -> dict[str, Any]:
    request = _nonempty_text(payload.get("request"), "request")
    normalized = re.sub(r"\s+", " ", request)
    clauses = _split_clauses(normalized)
    ambiguities = []
    for clause in clauses:
        markers = sorted({match.group(0).lower() for match in _AMBIGUITY_MARKERS.finditer(clause)})
        if markers:
            ambiguities.append({"text": clause, "markers": markers, "reason": "underspecified_qualifier"})

    # Lexical signals are retained only for explicit negation; category
    # selection is performed by the multilingual embedding model.
    lexical_intents = _lexical_candidates(normalized, _INTENT_LEXICON)
    from .semantic_classifier import SemanticClassifierError, classify_request
    try:
        semantic = classify_request(normalized)
    except SemanticClassifierError as exc:
        raise EngineDispatchError(f"M01 semantic classification unavailable: {exc}") from exc

    negated_action = (
        not lexical_intents
        and bool(re.search(r"\b(?:no|not|never|don't|do not|sin)\b", normalized, re.IGNORECASE))
        and bool(re.search(
            r"\b(?:build|create|make|manufacture|generate|construct|develop|crear|construir|fabricar|desarrollar)\b",
            normalized,
            re.IGNORECASE,
        ))
    )
    classification_status = semantic["classification_status"]
    if negated_action:
        classification_status = "NEGATED"
        semantic["intent_candidates"] = []
    elif ambiguities:
        classification_status = "AMBIGUOUS"

    return {
        "normalized_request": normalized,
        "ambiguities": ambiguities,
        "intent_candidates": semantic["intent_candidates"],
        "family_candidates": semantic["family_candidates"],
        "clause_evidence": semantic["clause_evidence"],
        "classification_status": classification_status,
        "classification_method": semantic["classification_method"],
        "semantic_model": semantic["semantic_model"],
        "thresholds": semantic["thresholds"],
        "assumptions": [
            "Intent and product-family selection use a local TF-IDF/LSA distributional model and supervised bilingual corpus prototypes.",
            "The latent model is deterministically derived from TRAIN records; corpus and configuration SHA-256 identify the generated semantic artifact.",
            "Held-out validation is performed against records excluded from the prototype set; validation metrics are exposed.",
            "Lexical checks are limited to explicit negation and underspecified qualifiers; they do not select semantic categories.",
            "A missing, malformed, low-quality or incompatible corpus/factorization blocks classification; no lexical category fallback is permitted.",
            "Internal held-out validation is not independent attestation; semantic classification is not execution authorization or product certification.",
        ],
    }


def _process_m02(payload: dict[str, Any]) -> dict[str, Any]:
    objective = _nonempty_text(payload.get("objective"), "objective")
    constraints = payload.get("constraints")
    if isinstance(constraints, str):
        constraints = [item.strip() for item in re.split(r"[\n;]+", constraints) if item.strip()]
    if not isinstance(constraints, list) or not constraints or any(not isinstance(item, str) or not item.strip() for item in constraints):
        raise EngineDispatchError("constraints must be a list of non-empty strings or a non-empty string")

    def normalize_items(field: str, required: bool = False) -> list[str]:
        raw = payload.get(field, [])
        if isinstance(raw, str):
            raw = [item.strip() for item in re.split(r"[\n;]+", raw) if item.strip()]
        if not isinstance(raw, list) or (required and not raw) or len(raw) > 128:
            raise EngineDispatchError(f"{field} must be a list of at most 128 non-empty strings")
        normalized = []
        for index, item in enumerate(raw):
            if not isinstance(item, str) or not item.strip() or len(item) > 2048:
                raise EngineDispatchError(f"{field}[{index}] must be a non-empty string of at most 2048 characters")
            normalized.append(re.sub(r"\s+", " ", item).strip())
        if len(set(normalized)) != len(normalized):
            raise EngineDispatchError(f"{field} contains duplicate items after normalization")
        return normalized

    deliverables = normalize_items("deliverables")
    criteria = normalize_items("acceptance_criteria")
    dependencies = normalize_items("dependencies")
    risks = normalize_items("risks")
    milestones = normalize_items("milestones")
    verification_methods = normalize_items("verification_methods")
    if verification_methods and len(verification_methods) not in {1, len(criteria)}:
        raise EngineDispatchError("verification_methods must contain one shared method or one method per acceptance criterion")

    objective_steps = _split_clauses(objective)
    work_breakdown = [
        {
            "step_id": f"STEP-{index:03d}",
            "step": index,
            "objective_fragment": fragment,
            "status": "PLANNED",
            "execution_authorized": False,
        }
        for index, fragment in enumerate(objective_steps, start=1)
    ]
    normalized_constraints = [re.sub(r"\s+", " ", item).strip() for item in constraints]
    gates = [
        {
            "gate_id": f"G{index:03d}",
            "constraint": constraint,
            "verification_required": True,
            "verification_method": "UNSPECIFIED",
            "status": "NOT_VERIFIED",
        }
        for index, constraint in enumerate(normalized_constraints, start=1)
    ]
    criterion_records = [
        {
            "criterion_id": f"AC-{index:03d}",
            "statement": criterion,
            "verification_method": (
                verification_methods[0] if len(verification_methods) == 1
                else verification_methods[index - 1] if verification_methods
                else "UNSPECIFIED"
            ),
            "evidence_required": True,
            "status": "NOT_VERIFIED",
        }
        for index, criterion in enumerate(criteria, start=1)
    ]
    plan_completeness = {
        "objective_decomposed": bool(work_breakdown),
        "constraints_registered": bool(gates),
        "deliverables_defined": bool(deliverables),
        "acceptance_criteria_defined": bool(criterion_records),
        "verification_methods_defined": bool(verification_methods),
        "risks_recorded": bool(risks),
        "dependencies_recorded": bool(dependencies),
        "milestones_defined": bool(milestones),
    }
    missing_plan_elements = [key for key, present in plan_completeness.items() if not present]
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
        "delivery_plan": {
            "deliverables": [{"deliverable_id": f"DEL-{i:03d}", "description": value} for i, value in enumerate(deliverables, 1)],
            "acceptance_criteria": criterion_records,
            "dependencies": dependencies,
            "risks": risks,
            "milestones": milestones,
            "plan_completeness": plan_completeness,
            "missing_plan_elements": missing_plan_elements,
            "plan_status": "COMPLETE_DRAFT" if not missing_plan_elements else "INCOMPLETE_DRAFT",
            "execution_authorized": False,
        },
        "assumptions": [
            "Objective decomposition is deterministic clause splitting, not semantic task inference.",
            "Acceptance criteria and constraints remain unverified until independent evidence is supplied.",
            "Missing plan elements are reported explicitly; no missing value is inferred or silently supplied.",
        ],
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

    dependency_ancestors: dict[str, set[str]] = {}
    for component_id in by_id:
        ancestors: set[str] = set()
        pending = list(by_id[component_id]["depends_on"])
        while pending:
            dependency = pending.pop()
            if dependency in ancestors:
                continue
            ancestors.add(dependency)
            pending.extend(by_id[dependency]["depends_on"])
        dependency_ancestors[component_id] = ancestors

    compatibility = []
    for component_id in sorted(by_id):
        item = by_id[component_id]
        for capability, required_value in sorted(item["requires"].items()):
            ancestors = dependency_ancestors[component_id]
            providers = sorted(
                provider_id for provider_id in ancestors
                if capability in by_id[provider_id]["provides"]
            )
            matching = sorted(
                provider_id for provider_id in providers
                if by_id[provider_id]["provides"].get(capability) == required_value
            )
            unrelated = sorted(
                provider_id for provider_id, candidate in by_id.items()
                if provider_id not in ancestors and provider_id != component_id
                and capability in candidate["provides"]
            )
            status = "SATISFIED" if len(matching) == 1 else "AMBIGUOUS" if len(matching) > 1 else "UNSATISFIED"
            compatibility.append({
                "component_id": component_id,
                "capability": capability,
                "required": required_value,
                "provider_candidates": providers,
                "compatible_providers": matching,
                "unrelated_provider_candidates": unrelated,
                "status": status,
            })
    return {
        "dependency_inventory": {
            "component_ids": sorted(by_id),
            "topological_order": ordered,
            "component_count": len(by_id),
        },
        "compatibility_checks": compatibility,
    }


def _record(payload: dict[str, Any], field: str) -> Any:
    value = payload.get(field)
    if isinstance(value, str) and value.strip():
        return {"description": unicodedata.normalize("NFC", value.strip())}
    if not isinstance(value, (dict, list)) or not value:
        raise EngineDispatchError(f"{field} must be a non-empty object, array or string")
    if isinstance(value, list) and len(value) > 4096:
        raise EngineDispatchError(f"{field} exceeds 4096 entries")
    try:
        import json
        json.dumps(value, allow_nan=False)
    except (TypeError, ValueError):
        raise EngineDispatchError(f"{field} must contain JSON-compatible values") from None
    return value


def _items(payload: dict[str, Any], field: str) -> list[Any]:
    value = payload.get(field)
    if isinstance(value, str) and value.strip():
        value = [value.strip()]
    if not isinstance(value, list) or not value:
        raise EngineDispatchError(f"{field} must be a non-empty array or string")
    if len(value) > 4096:
        raise EngineDispatchError(f"{field} exceeds 4096 entries")
    if any(not isinstance(item, (str, dict)) or (isinstance(item, str) and not item.strip()) or (isinstance(item, dict) and not item) for item in value):
        raise EngineDispatchError(f"{field} entries must be non-empty strings or objects")
    try:
        import json
        json.dumps(value, allow_nan=False)
    except (TypeError, ValueError):
        raise EngineDispatchError(f"{field} must contain JSON-compatible values") from None
    return value


def _process_m04(payload):
    requirements = _record(payload, "software_requirements")
    if isinstance(requirements, dict):
        entries = [{"key": key, "value": requirements[key]} for key in sorted(requirements)]
    elif isinstance(requirements, list):
        entries = [{"key": f"item-{index:03d}", "value": value} for index, value in enumerate(requirements, 1)]
    else:
        entries = [{"key": "description", "value": requirements["description"]}]
    traceability = [
        {
            "requirement_id": f"SWR-{index:03d}",
            "source_key": entry["key"],
            "statement": entry["value"],
            "verification": "TEST_REQUIRED",
            "status": "NOT_VERIFIED",
        }
        for index, entry in enumerate(entries, 1)
    ]
    return {
        "software_build_spec": {
            "requirements": requirements,
            "requirement_count": len(entries),
            "stages": ["requirements", "design", "implementation", "build", "verification"],
            "build_authorized": False,
        },
        "test_spec": {
            "levels": ["unit", "integration", "acceptance"],
            "requirements_traceability": traceability,
            "coverage_status": "NOT_VERIFIED",
            "tests_executed": False,
        },
    }


def _process_m05(payload):
    targets = _items(payload, "platform_targets")
    return {
        "os_build_spec": {"platform_targets": targets, "platform_target_records": [{"target_id": f"PLAT-{index:03d}", "target": target, "status": "NOT_VALIDATED"} for index, target in enumerate(targets, 1)], "stages": ["boot-chain", "kernel", "userspace", "filesystem", "image"], "build_authorized": False},
        "image_validation_spec": {"checks": ["architecture", "bootability", "filesystem-integrity", "manifest-integrity"], "status": "NOT_RUN"},
    }


def _process_m06(payload):
    requirements = _record(payload, "model_requirements")
    return {
        "model_build_spec": {"requirements": requirements, "stages": ["architecture", "tokenizer", "data-policy", "training-or-adaptation", "evaluation"], "training_authorized": False},
        "artifact_spec": {"required_artifacts": ["model-config", "weights", "tokenizer", "model-card", "evaluation-report"], "status": "SPECIFIED_NOT_BUILT"},
    }


def _process_m07(payload):
    requirements = _record(payload, "agent_requirements")
    return {
        "agent_spec": {"requirements": requirements, "lifecycle": ["interpret", "plan", "authorize", "act", "verify"], "autonomy_enabled": False},
        "tool_policy": {"default": "DENY", "allowlist_required": True, "human_approval_for_external_side_effects": True},
    }


def _process_m08(payload):
    objective = _nonempty_text(payload.get("training_objective"), "training_objective")
    criteria = _items(payload, "evaluation_criteria")
    return {
        "training_plan": {"objective": objective, "stages": ["dataset-audit", "baseline", "training", "checkpoint", "evaluation"], "training_executed": False},
        "evaluation_plan": {"criteria": criteria, "criterion_records": [{"criterion_id": f"EVAL-{index:03d}", "criterion": criterion, "status": "NOT_EVALUATED"} for index, criterion in enumerate(criteria, 1)], "holdout_required": True, "result": "NOT_EVALUATED"},
    }


def _process_m09(payload):
    requirements = _record(payload, "data_requirements")
    return {
        "data_model": {"requirements": requirements, "schema_status": "DRAFT"},
        "quality_rules": ["schema-conformance", "nullability", "uniqueness", "referential-integrity", "provenance", "sensitive-data-policy"],
    }


def _process_m10(payload):
    target = _nonempty_text(payload.get("language_or_target"), "language_or_target")
    inputs = _record(payload, "build_inputs")
    return {
        "toolchain_plan": {"target": target, "build_inputs": inputs, "stages": ["discover-toolchain", "configure", "compile-or-interpret", "link", "verify"], "execution_authorized": False},
        "execution_constraints": {"network": "DENY_BY_DEFAULT", "resource_limits_required": True, "commands_executed": False},
    }


def _process_m11(payload):
    components = _items(payload, "components")
    constraints = _record(payload, "integration_constraints")
    component_ids = []
    component_records = {}
    for index, item in enumerate(components, 1):
        component_id = item.get("id", f"component-{index:03d}") if isinstance(item, dict) else f"component-{index:03d}"
        if not isinstance(component_id, str) or not component_id.strip():
            raise EngineDispatchError(f"components[{index - 1}].id must be a non-empty string")
        component_id = component_id.strip()
        component_ids.append(component_id)
        component_records[component_id] = item if isinstance(item, dict) else {"id": component_id}
    if len(set(component_ids)) != len(component_ids):
        raise EngineDispatchError("components contains duplicate IDs")
    edges = []
    for component_id in sorted(component_ids):
        dependencies = component_records[component_id].get("depends_on", [])
        if not isinstance(dependencies, list) or any(not isinstance(value, str) or not value.strip() for value in dependencies):
            raise EngineDispatchError(f"components[{component_id}].depends_on must be an array of non-empty IDs")
        normalized = [value.strip() for value in dependencies]
        if len(normalized) != len(set(normalized)):
            raise EngineDispatchError(f"components[{component_id}].depends_on contains duplicates")
        for dependency in normalized:
            if dependency not in component_records:
                raise EngineDispatchError(f"components[{component_id}] references unknown dependency {dependency}")
            edges.append({"from": dependency, "to": component_id, "status": "DECLARED_NOT_VERIFIED"})
    adjacency = {component_id: [] for component_id in component_ids}
    for edge in edges:
        adjacency[edge["from"]].append(edge["to"])
    visiting, visited = set(), set()
    def visit(component_id):
        if component_id in visiting:
            raise EngineDispatchError("integration graph contains a dependency cycle")
        if component_id in visited:
            return
        visiting.add(component_id)
        for child in adjacency[component_id]:
            visit(child)
        visiting.remove(component_id)
        visited.add(component_id)
    for component_id in sorted(component_ids):
        visit(component_id)
    return {
        "integration_graph": {"components": component_ids, "edges": edges, "constraints": constraints, "graph_status": "DECLARED_NOT_VERIFIED"},
        "interface_checks": [{"component_id": item, "checks": ["input-schema", "output-schema", "version-contract", "error-contract"], "status": "NOT_RUN"} for item in component_ids],
    }


def _process_m12(payload):
    failure = _nonempty_text(payload.get("observed_failure"), "observed_failure")
    context = _record(payload, "reproduction_context")
    return {
        "diagnostic_plan": {"observed_failure": failure, "reproduction_context": context, "steps": ["preserve-evidence", "reproduce", "localize", "form-hypotheses", "test-hypotheses"], "root_cause": "UNCONFIRMED"},
        "repair_candidates": [],
    }


def _process_m13(payload):
    baseline = _record(payload, "baseline_metrics")
    target = _record(payload, "optimization_target")
    return {
        "optimization_plan": {"baseline_metrics": baseline, "target": target, "steps": ["baseline-reproduction", "bottleneck-identification", "candidate-change", "benchmark", "compare"], "optimization_executed": False},
        "regression_guards": {"baseline_snapshot_required": True, "functional_tests_required": True, "performance_regression_budget": "MUST_BE_DECLARED", "rollback_required": True},
    }


def _process_m14(payload):
    criteria = _items(payload, "acceptance_criteria")
    subject = _record(payload, "test_subject")
    return {
        "verification_matrix": [
            {"criterion_id": f"AC-{index:03d}", "criterion": criterion, "evidence_required": True, "evidence_refs": [], "status": "NOT_VERIFIED"}
            for index, criterion in enumerate(criteria, 1)
        ],
        "test_plan": {"subject": subject, "levels": ["static", "unit", "integration", "system", "acceptance"], "tests_executed": False},
    }


def _process_m15(payload):
    assets = _items(payload, "assets")
    boundaries = _items(payload, "trust_boundaries")
    threats = [{"threat_id": f"THR-{index:03d}", "asset": asset, "trust_boundaries": boundaries, "analysis_status": "NOT_ASSESSED"} for index, asset in enumerate(assets, 1)]
    return {
        "threat_register": threats,
        "supply_chain_controls": ["source-provenance", "dependency-pinning", "artifact-hashing", "signature-verification", "build-provenance", "secret-scanning"],
    }


def _process_m16(payload):
    artifacts = _items(payload, "release_artifacts")
    platforms = _items(payload, "target_platforms")
    return {
        "package_plan": {"artifacts": artifacts, "platforms": platforms, "reproducible_build_required": True, "package_created": False},
        "distribution_checks": ["artifact-integrity", "signature", "platform-compatibility", "license-inventory", "release-manifest"],
    }


def _process_m17(payload):
    claims = _items(payload, "claims")
    scope = _record(payload, "evidence_scope")
    return {
        "evidence_matrix": [
            {"claim_id": f"CLM-{index:03d}", "claim": claim, "scope": scope, "evidence": [], "status": "EVIDENCE_REQUIRED"}
            for index, claim in enumerate(claims, 1)
        ],
        "certification_gates": ["source-evidence", "validation", "independent-validation", "certification", "non-regression", "rollback"],
    }


def _process_m18(payload):
    objectives = _record(payload, "service_objectives")
    context = _record(payload, "operational_context")
    return {
        "observability_plan": {"service_objectives": objectives, "context": context, "signals": ["logs", "metrics", "traces", "events"], "alert_thresholds": "MUST_BE_DECLARED"},
        "maintenance_plan": {"controls": ["patching", "backup", "restore-test", "capacity-review", "incident-review"], "maintenance_authorized": False},
    }


def _process_m19(payload):
    tensor = _record(payload, "model_or_tensor_spec")
    thresholds = _record(payload, "quality_thresholds")
    return {
        "quantization_plan": {"model_or_tensor_spec": tensor, "methods": ["baseline-measurement", "precision-selection", "calibration", "quantize", "benchmark"], "quantization_executed": False},
        "quality_gates": {"thresholds": thresholds, "accuracy_validation": "NOT_RUN", "performance_validation": "NOT_RUN"},
    }


def _process_m20(payload):
    artifact = _record(payload, "artifact_spec")
    constraints = _record(payload, "compression_constraints")
    return {
        "compression_plan": {"artifact_spec": artifact, "constraints": constraints, "steps": ["baseline-size", "select-method", "compress", "decompress-test", "benchmark"], "compression_executed": False},
        "integrity_checks": ["source-hash", "output-hash", "round-trip-integrity", "format-conformance"],
    }


def _process_m21(payload):
    inventory = _items(payload, "component_inventory")
    retention = _record(payload, "retention_constraints")
    return {
        "pruning_plan": {"component_inventory": inventory, "retention_constraints": retention, "steps": ["dependency-analysis", "redundancy-analysis", "candidate-removal", "regression-test"], "pruning_executed": False},
        "behavioral_guards": ["public-interface-preservation", "required-feature-preservation", "dependency-integrity", "rollback-point"],
    }


def _process_m22(payload):
    requirements = _record(payload, "language_requirements")
    return {
        "language_design": {"requirements": requirements, "sections": ["lexical-structure", "syntax", "semantics", "type-system", "error-model"], "design_status": "OUTLINE_ONLY"},
        "grammar_requirements": ["formal-grammar", "ambiguity-analysis", "conformance-corpus", "versioning-policy"],
    }


def _process_m23(payload):
    language = _record(payload, "language_spec")
    target = _record(payload, "target_architecture")
    return {
        "compiler_architecture": {"language_spec": language, "target_architecture": target, "stages": ["lexer", "parser", "semantic-analysis", "intermediate-representation", "optimization", "code-generation"], "compiler_built": False},
        "conformance_plan": ["positive-corpus", "negative-corpus", "diagnostic-tests", "cross-target-tests"],
    }


def _process_m24(payload):
    sources = _items(payload, "source_ecosystems")
    targets = _items(payload, "target_ecosystems")
    if len(sources) * len(targets) > 4096:
        raise EngineDispatchError("ecosystem interoperability matrix exceeds 4096 pairs")
    matrix = [{"source": source, "target": target, "adapter_status": "NOT_IMPLEMENTED"} for source in sources for target in targets]
    return {
        "interop_matrix": matrix,
        "boundary_contracts": ["encoding", "type-mapping", "error-mapping", "lifecycle", "resource-ownership", "version-compatibility"],
    }


def _process_m25(payload):
    brief = _nonempty_text(payload.get("image_brief"), "image_brief")
    constraints = _record(payload, "image_constraints")
    return {
        "image_pipeline_spec": {"brief": brief, "constraints": constraints, "stages": ["input-validation", "composition", "generation-or-edit", "quality-review", "export"], "image_created": False},
        "visual_acceptance": ["dimensions", "format", "color-profile", "composition", "content-policy", "artifact-integrity"],
    }


def _process_m26(payload):
    brief = _nonempty_text(payload.get("audio_brief"), "audio_brief")
    constraints = _record(payload, "audio_constraints")
    return {
        "audio_pipeline_spec": {"brief": brief, "constraints": constraints, "stages": ["input-validation", "signal-processing", "mix-or-synthesis", "quality-review", "export"], "audio_created": False},
        "audio_acceptance": ["sample-rate", "bit-depth", "channel-layout", "duration", "clipping", "artifact-integrity"],
    }


def _process_m27(payload):
    brief = _nonempty_text(payload.get("video_brief"), "video_brief")
    constraints = _record(payload, "video_constraints")
    return {
        "video_pipeline_spec": {"brief": brief, "constraints": constraints, "stages": ["input-validation", "storyboard", "timeline", "render", "quality-review", "export"], "video_rendered": False},
        "render_acceptance": ["resolution", "frame-rate", "codec", "audio-sync", "duration", "artifact-integrity"],
    }


_PROCESSORS = {
    "M01": _process_m01, "M02": _process_m02, "M03": _process_m03,
    "M04": _process_m04, "M05": _process_m05, "M06": _process_m06,
    "M07": _process_m07, "M08": _process_m08, "M09": _process_m09,
    "M10": _process_m10, "M11": _process_m11, "M12": _process_m12,
    "M13": _process_m13, "M14": _process_m14, "M15": _process_m15,
    "M16": _process_m16, "M17": _process_m17, "M18": _process_m18,
    "M19": _process_m19, "M20": _process_m20, "M21": _process_m21,
    "M22": _process_m22, "M23": _process_m23, "M24": _process_m24,
    "M25": _process_m25, "M26": _process_m26, "M27": _process_m27,
}


def process_engine(engine_id: str, payload: Any) -> dict[str, Any]:
    """Run one bounded deterministic specification processor; reject invalid inputs."""
    if not isinstance(engine_id, str) or engine_id not in _PROCESSORS:
        raise EngineDispatchError(f"unknown or unsupported processor {engine_id!r}")
    if not isinstance(payload, dict):
        raise EngineDispatchError("processor payload must be a JSON object")
    try:
        encoded_payload = json.dumps(payload, ensure_ascii=False, allow_nan=False, separators=(",", ":"))
    except (TypeError, ValueError):
        raise EngineDispatchError("processor payload must contain JSON-compatible values") from None
    if len(encoded_payload.encode("utf-8")) > 2_000_000:
        raise EngineDispatchError("processor payload exceeds the 2 MB safety limit")
    required = ENGINE_SPECS[engine_id]["inputs"]
    missing = [field for field in required if field not in payload]
    if missing:
        raise EngineDispatchError(f"{engine_id} missing required input fields: {', '.join(missing)}")
    result = _PROCESSORS[engine_id](payload)
    expected_outputs = ENGINE_SPECS[engine_id]["outputs"]
    processor_outputs = [field for field in expected_outputs if field != "work_order"]
    if not isinstance(result, dict) or set(result) != set(processor_outputs):
        raise EngineDispatchError(f"{engine_id} processor violated its declared output contract")
    if engine_id not in {"M01", "M02", "M03"}:
        canonical_input = json.dumps(payload, ensure_ascii=False, allow_nan=False, sort_keys=True, separators=(",", ":"))
        input_hash = hashlib.sha256(canonical_input.encode("utf-8")).hexdigest()
        stage_records = []
        def collect_stages(value, path="$"):
            if isinstance(value, dict):
                stages = value.get("stages")
                if isinstance(stages, list):
                    for index, stage in enumerate(stages, 1):
                        if isinstance(stage, str) and stage.strip():
                            stage_records.append({
                                "stage_id": f"STG-{len(stage_records) + 1:03d}",
                                "source_path": path + ".stages",
                                "sequence": index,
                                "stage": stage,
                                "status": "NOT_STARTED",
                                "execution_authorized": False,
                            })
                for key, child in value.items():
                    collect_stages(child, path + "." + key)
            elif isinstance(value, list):
                for index, child in enumerate(value):
                    collect_stages(child, path + f"[{index}]")
        collect_stages(result)
        result["work_order"] = {
            "work_order_id": hashlib.sha256((engine_id + ":" + input_hash).encode("ascii")).hexdigest()[:24],
            "engine_id": engine_id,
            "engine_name": ENGINE_SPECS[engine_id]["name"],
            "input_sha256": input_hash,
            "input_fields": sorted(payload),
            "declared_outputs": list(expected_outputs),
            "stage_records": stage_records,
            "status": "SPECIFICATION_ONLY",
            "execution_authorized": False,
            "acceptance_status": "NOT_VERIFIED",
        }
    return result
