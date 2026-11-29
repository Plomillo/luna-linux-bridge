"""UF engine dispatch layer.

This module implements versioned, fail-closed planning adapters for M01-M27.
It creates auditable engine work orders; it does not execute arbitrary tools,
build products, or certify results.
"""
from __future__ import annotations

import hashlib
import json
import re
from datetime import datetime, timezone
from typing import Any

BOUNDED_EXECUTION_ENGINES = {f"M{i:02d}" for i in range(1, 28)}
SEMANTIC_INFERENCE_ENGINES = {"M01"}


ENGINE_SPECS: dict[str, dict[str, Any]] = {
    "M01": {"name": "Semantic interpretation", "responsibility": "Understand requests, terminology and context", "inputs": ["request"], "outputs": ["normalized_request", "ambiguities", "intent_candidates", "family_candidates", "classification_status", "classification_method", "clause_evidence", "semantic_model", "thresholds", "assumptions"]},
    "M02": {"name": "Architecture and planning", "responsibility": "Design a solution and decompose work into traceable delivery plans and explicit completeness gates", "inputs": ["objective", "constraints"], "optional_inputs": ["deliverables", "acceptance_criteria", "verification_methods", "dependencies", "risks", "milestones"], "outputs": ["architecture_outline", "work_breakdown", "delivery_plan", "assumptions"]},
    "M03": {"name": "Dependency management", "responsibility": "Validate component DAGs and resolve versioned capabilities only against registered runtime adapters and declared dependency ancestry", "inputs": ["components"], "outputs": ["dependency_inventory", "compatibility_checks"]},
    "M04": {"name": "Software manufacturing", "responsibility": "Specify software implementation work", "inputs": ["software_requirements"], "outputs": ["software_build_spec", "test_spec", "work_order"]},
    "M05": {"name": "Operating-system manufacturing", "responsibility": "Specify OS and distribution construction", "inputs": ["platform_targets"], "outputs": ["os_build_spec", "image_validation_spec", "work_order"]},
    "M06": {"name": "AI manufacturing", "responsibility": "Specify models, weights and tokenizers", "inputs": ["model_requirements"], "outputs": ["model_build_spec", "artifact_spec", "work_order"]},
    "M07": {"name": "Agent manufacturing", "responsibility": "Specify agent behavior, tools and policies", "inputs": ["agent_requirements"], "outputs": ["agent_spec", "tool_policy", "work_order"]},
    "M08": {"name": "Training and evaluation", "responsibility": "Specify training, adaptation and evaluation", "inputs": ["training_objective", "evaluation_criteria"], "outputs": ["training_plan", "evaluation_plan", "work_order"]},
    "M09": {"name": "Data and knowledge", "responsibility": "Specify data and knowledge structures", "inputs": ["data_requirements"], "outputs": ["data_model", "quality_rules", "work_order"]},
    "M10": {"name": "Compilation and execution", "responsibility": "Specify compiler, interpreter and runtime stages", "inputs": ["language_or_target", "build_inputs"], "outputs": ["toolchain_plan", "execution_constraints", "work_order"]},
    "M11": {"name": "Integration and internalization", "responsibility": "Specify component integration and acceptance", "inputs": ["components", "integration_constraints"], "outputs": ["integration_graph", "interface_checks", "work_order"]},
    "M12": {"name": "Diagnosis and repair", "responsibility": "Structure defect diagnosis and repair work", "inputs": ["observed_failure", "reproduction_context"], "outputs": ["diagnostic_plan", "repair_candidates", "work_order"]},
    "M13": {"name": "Optimization and refinement", "responsibility": "Specify measurable optimization work", "inputs": ["baseline_metrics", "optimization_target"], "outputs": ["optimization_plan", "regression_guards", "work_order"]},
    "M14": {"name": "Testing and validation", "responsibility": "Specify verification against acceptance criteria", "inputs": ["acceptance_criteria", "test_subject"], "outputs": ["verification_matrix", "test_plan", "work_order"]},
    "M15": {"name": "Security and supply chain", "responsibility": "Specify threat, provenance and supply-chain controls", "inputs": ["assets", "trust_boundaries"], "outputs": ["threat_register", "supply_chain_controls", "work_order"]},
    "M16": {"name": "Packaging and distribution", "responsibility": "Specify reproducible packaging and delivery", "inputs": ["release_artifacts", "target_platforms"], "outputs": ["package_plan", "distribution_checks", "work_order"]},
    "M17": {"name": "Evidence and certification", "responsibility": "Define evidence requirements and certification gates", "inputs": ["claims", "evidence_scope"], "outputs": ["evidence_matrix", "certification_gates", "work_order"]},
    "M18": {"name": "Observability and maintenance", "responsibility": "Specify telemetry, maintenance and lifecycle controls", "inputs": ["service_objectives", "operational_context"], "outputs": ["observability_plan", "maintenance_plan", "work_order"]},
    "M19": {"name": "Quantization", "responsibility": "Specify numerical precision reduction", "inputs": ["model_or_tensor_spec", "quality_thresholds"], "outputs": ["quantization_plan", "quality_gates", "work_order"]},
    "M20": {"name": "Compression", "responsibility": "Specify lossless or lossy compression", "inputs": ["artifact_spec", "compression_constraints"], "outputs": ["compression_plan", "integrity_checks", "work_order"]},
    "M21": {"name": "Pruning and thinning", "responsibility": "Specify removal of redundant components", "inputs": ["component_inventory", "retention_constraints"], "outputs": ["pruning_plan", "behavioral_guards", "work_order"]},
    "M22": {"name": "Language engineering", "responsibility": "Specify language syntax and semantics", "inputs": ["language_requirements"], "outputs": ["language_design", "grammar_requirements", "work_order"]},
    "M23": {"name": "Compiler engineering", "responsibility": "Specify compiler front-end and back-end work", "inputs": ["language_spec", "target_architecture"], "outputs": ["compiler_architecture", "conformance_plan", "work_order"]},
    "M24": {"name": "Polyglot interoperability", "responsibility": "Specify cross-language and ecosystem boundaries", "inputs": ["source_ecosystems", "target_ecosystems"], "outputs": ["interop_matrix", "boundary_contracts", "work_order"]},
    "M25": {"name": "Image engineering", "responsibility": "Specify image creation and transformation", "inputs": ["image_brief", "image_constraints"], "outputs": ["image_pipeline_spec", "visual_acceptance", "work_order"]},
    "M26": {"name": "Audio engineering", "responsibility": "Specify audio creation and processing", "inputs": ["audio_brief", "audio_constraints"], "outputs": ["audio_pipeline_spec", "audio_acceptance", "work_order"]},
    "M27": {"name": "Video engineering", "responsibility": "Specify video creation and rendering", "inputs": ["video_brief", "video_constraints"], "outputs": ["video_pipeline_spec", "render_acceptance", "work_order"]},
}


class EngineDispatchError(ValueError):
    """Raised when an engine dispatch request is incomplete or unsafe."""


def _canonical_hash(value: Any) -> str:
    encoded = json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256(encoded.encode("utf-8")).hexdigest()


def list_engines() -> list[dict[str, Any]]:
    """Return registry contracts and truthful per-engine implementation states."""
    return [
        {
            "engine_id": engine_id,
            **spec,
            "adapter_status": "LIMITED_DETERMINISTIC_PROCESSOR_IMPLEMENTED",
            "execution_status": (
                "BOUNDED_SEMANTIC_INFERENCE_AVAILABLE"
                if engine_id in SEMANTIC_INFERENCE_ENGINES else
                "BOUNDED_IN_PROCESS_EXECUTION_AVAILABLE"
                if engine_id in BOUNDED_EXECUTION_ENGINES else "SPECIFICATION_PROCESSING_ONLY"
            ),
            "certification_status": "NOT_CERTIFIED",
        }
        for engine_id, spec in sorted(ENGINE_SPECS.items())
    ]


def dispatch_engine(engine_id: str, context: Any) -> dict[str, Any]:
    """Create a deterministic, hash-bound work order for one engine."""
    if not isinstance(engine_id, str) or engine_id not in ENGINE_SPECS:
        raise EngineDispatchError(f"unknown engine identifier: {engine_id!r}")
    if not isinstance(context, dict):
        raise EngineDispatchError("engine context must be a JSON object")
    mission_id = context.get("mission_id")
    if not isinstance(mission_id, str) or not re.fullmatch(r"UF-PROJ-[0-9]{4,}", mission_id):
        raise EngineDispatchError("mission_id must follow UF-PROJ-NNNN")
    payload = context.get("payload")
    if not isinstance(payload, dict):
        raise EngineDispatchError("payload must be a JSON object")
    spec = ENGINE_SPECS[engine_id]
    missing = [field for field in spec["inputs"] if field not in payload]
    if missing:
        raise EngineDispatchError(f"{engine_id} missing required input fields: {', '.join(missing)}")
    for field in spec["inputs"]:
        value = payload[field]
        if value is None or value == "" or value == [] or value == {}:
            raise EngineDispatchError(f"{engine_id} input {field!r} must not be empty")
    body = {
        "schema_version": "1.0",
        "mission_id": mission_id,
        "engine_id": engine_id,
        "engine_name": spec["name"],
        "responsibility": spec["responsibility"],
        "input_fields": spec["inputs"],
        "output_fields": spec["outputs"],
        "input_sha256": _canonical_hash({field: payload[field] for field in spec["inputs"]}),
        "dispatch_mode": "WORK_ORDER_ONLY",
        "execution_authorized": False,
        "certification_status": "NOT_CERTIFIED",
        "created_at": datetime.now(timezone.utc).isoformat(),
    }
    hashable_body = dict(body)
    hashable_body.pop("created_at")
    body["work_order_sha256"] = _canonical_hash(hashable_body)
    return body


def dispatch_engines(engine_ids: Any, context: Any) -> dict[str, Any]:
    """Validate and dispatch a unique set of engine IDs as one auditable batch."""
    if not isinstance(engine_ids, list) or not engine_ids:
        raise EngineDispatchError("engine_ids must be a non-empty array")
    if any(not isinstance(item, str) or item not in ENGINE_SPECS for item in engine_ids):
        raise EngineDispatchError("engine_ids contains unknown identifiers")
    if len(set(engine_ids)) != len(engine_ids):
        raise EngineDispatchError("engine_ids contains duplicates")
    orders = [dispatch_engine(engine_id, context) for engine_id in sorted(engine_ids)]
    batch = {
        "schema_version": "1.0",
        "mission_id": context["mission_id"],
        "dispatch_count": len(orders),
        "dispatch_mode": "WORK_ORDER_ONLY",
        "execution_authorized": False,
        "certification_status": "NOT_CERTIFIED",
        "work_orders": orders,
    }
    batch["batch_sha256"] = _canonical_hash(batch)
    return batch
