#!/usr/bin/env python3
"""Live M03-orchestrated M01 semantic classification -> M02 plan construction."""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path

UF_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(UF_ROOT))
from runtime.engine_execution import EngineExecutionError, execute_engine


MISSION = "UF-PROJ-9060"
AUTH = {
    "approved": True,
    "mission_id": MISSION,
    "engine_ids": ["M03", "M01", "M02"],
    "authorization_id": "UF-M01-M02-CI-ACCEPTANCE-9060",
}


def canonical_hash(value: dict) -> str:
    encoded = json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(",", ":"), allow_nan=False)
    return hashlib.sha256(encoded.encode("utf-8")).hexdigest()


def semantic_payload(*, exact_boundary: bool = False, ambiguous_intent: bool = False) -> dict:
    encoder = {
        "model_id": "uf-test-semantic-encoder",
        "revision": "a" * 40,
        "artifact_sha256": "b" * 64,
        "dimension": 2,
        "normalization": "L2_UNIT",
    }
    encoder_sha = canonical_hash(encoder)
    if exact_boundary:
        aligned, competitor = [0.8, 0.6], [0.6, 0.8]
        request_vector = [1.0, 0.0]
        thresholds = {"min_similarity": 0.8, "min_margin": 0.2}
    else:
        aligned, competitor = [1.0, 0.0], [0.0, 1.0]
        request_vector = aligned
        thresholds = {"min_similarity": 0.5, "min_margin": 0.2}
    intent_competitor = aligned if ambiguous_intent else competitor
    prototypes = []
    for kind, labels, vectors in (
        ("intent", ["CREATE", "VALIDATE"], [aligned, intent_competitor]),
        ("family", ["F02", "F03"], [aligned, competitor]),
    ):
        for label, vector in zip(labels, vectors):
            source = f"fixture:{kind}:{label}"
            prototypes.append({
                "prototype_id": f"{kind}-{label.lower()}",
                "kind": kind,
                "label": label,
                "embedding": vector,
                "encoder_sha256": encoder_sha,
                "source_count": 1,
                "source_sha256": hashlib.sha256(source.encode("utf-8")).hexdigest(),
            })
    return {
        "operation": "CLASSIFY_EMBEDDING",
        "encoder": encoder,
        "request": {
            "text": "Build a Python software package",
            "embedding": request_vector,
            "encoder_sha256": encoder_sha,
        },
        "prototypes": prototypes,
        "decision_thresholds": thresholds,
    }


def graph(*, exact_boundary: bool = False, ambiguous_intent: bool = False,
          objective_path: str = "/result/planning_objective") -> list[dict]:
    return [
        {
            "id": "classify-request",
            "depends_on": [],
            "engine_id": "M01",
            "provides": {
                "classified-planning-objective": "1",
                "classified-planning-deliverable": "1",
            },
            "payload": semantic_payload(exact_boundary=exact_boundary, ambiguous_intent=ambiguous_intent),
        },
        {
            "id": "build-plan",
            "depends_on": ["classify-request"],
            "engine_id": "M02",
            "requires": {
                "classified-planning-objective": "1",
                "classified-planning-deliverable": "1",
            },
            "payload": {
                "objective": None,
                "constraints": ["Execution requires explicit mission-scoped authorization"],
                "deliverables": [None],
                "acceptance_criteria": ["The selected product family is recorded in the plan"],
                "verification_methods": ["Verify the canonical plan SHA-256"],
            },
            "input_bindings": [
                {
                    "from_component": "classify-request",
                    "source_path": objective_path,
                    "target_path": "/objective",
                },
                {
                    "from_component": "classify-request",
                    "source_path": "/result/planning_deliverable",
                    "target_path": "/deliverables/0",
                },
            ],
        },
    ]


def run_graph(components: list[dict], authorization: dict = AUTH) -> dict:
    return execute_engine(
        "M03", MISSION,
        {"operation": "EXECUTE_COMPONENT_GRAPH", "components": components},
        authorization,
    )["result"]


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--evidence-out", type=Path, required=True)
    args = parser.parse_args()
    cases: list[dict] = []

    first = run_graph(graph())
    assert first["result"] == "PASS" and first["execution_performed"] is True
    assert [item["engine_id"] for item in first["execution_order"]] == ["M01", "M02"]
    classification = first["component_receipts"]["classify-request"]["result"]
    plan = first["component_receipts"]["build-plan"]["result"]
    assert classification["classification_status"] == "CLASSIFIED"
    assert classification["intent"]["selected_category"] == "CREATE"
    assert classification["family"]["selected_category"] == "F02"
    assert plan["architecture_outline"]["objective"] == "CREATE: Build a Python software package"
    assert plan["delivery_plan"]["deliverables"][0]["description"] == "F02 product-family deliverable"
    assert plan["plan_sha256"] == hashlib.sha256(
        json.dumps({key: value for key, value in plan.items() if key != "plan_sha256"},
                   sort_keys=True, ensure_ascii=False, separators=(",", ":"), allow_nan=False).encode("utf-8")
    ).hexdigest()
    cases.append({
        "case": "M03_EXECUTED_M01_CLASSIFICATION_TO_M02_PLAN",
        "status": "PASS",
        "selected_intent": classification["intent"]["selected_category"],
        "selected_family": classification["family"]["selected_category"],
        "plan_sha256": plan["plan_sha256"],
    })

    repeated = run_graph(graph())
    repeated_plan = repeated["component_receipts"]["build-plan"]["result"]
    assert repeated_plan["plan_sha256"] == plan["plan_sha256"]
    cases.append({
        "case": "M01_M02_REPEAT_EXECUTION_DETERMINISTIC",
        "status": "PASS",
        "plan_sha256": repeated_plan["plan_sha256"],
    })

    boundary = run_graph(graph(exact_boundary=True))
    boundary_classification = boundary["component_receipts"]["classify-request"]["result"]
    assert boundary["result"] == "PASS"
    assert boundary_classification["intent"]["top_similarity"] == 0.8
    assert abs(boundary_classification["intent"]["margin"] - 0.2) < 1e-12
    cases.append({
        "case": "M01_EXACT_SIMILARITY_AND_MARGIN_THRESHOLDS_ACCEPTED",
        "status": "PASS",
        "min_similarity": 0.8,
        "min_margin": 0.2,
    })

    ambiguous = run_graph(graph(ambiguous_intent=True))
    assert ambiguous["result"] == "FAIL"
    assert ambiguous["failed_component"] == "build-plan"
    assert ambiguous["downstream_execution_aborted"] is False
    assert ambiguous["component_receipts"]["classify-request"]["result"]["classification_status"] == "AMBIGUOUS"
    assert ambiguous["component_receipts"]["build-plan"]["result"]["error_type"] == "ENGINE_EXECUTION_REJECTED"
    cases.append({
        "case": "M01_AMBIGUOUS_CLASSIFICATION_DENIES_M02_PLAN",
        "status": "PASS",
        "classification_status": "AMBIGUOUS",
        "failure_receipt": ambiguous["component_receipts"]["build-plan"]["receipt_sha256"],
    })

    wrong_pointer = run_graph(graph(objective_path="/result/normalized_request"))
    assert wrong_pointer["resolution_status"] == "BLOCKED"
    assert wrong_pointer["execution_performed"] is False
    cases.append({
        "case": "M03_WRONG_CLASSIFICATION_FIELD_BLOCKED_BEFORE_EXECUTION",
        "status": "PASS",
        "unresolved_capabilities": wrong_pointer.get("unresolved_capabilities", []),
    })

    try:
        run_graph(graph(), {
            **AUTH,
            "engine_ids": ["M03", "M01"],
            "authorization_id": "UF-M01-M02-OMITTED-ENGINE-9060",
        })
        raise AssertionError("M03 executed an unauthorized M02 component")
    except EngineExecutionError:
        cases.append({"case": "M03_UNAUTHORIZED_M02_DENIED", "status": "PASS"})

    report = {
        "schema_version": "1.0",
        "validator": "UF-M03-M01-M02-CROSS-ENGINE-ACCEPTANCE-V1",
        "result": "PASS" if all(case["status"] == "PASS" for case in cases) else "FAIL",
        "mission_id": MISSION,
        "engines": ["M03", "M01", "M02"],
        "cases": cases,
        "case_count": len(cases),
        "coverage_dimensions": ["positive", "negative", "boundary", "integration", "regression"],
        "execution_environment": {
            "python": sys.version.split()[0],
            "mode": "bounded-in-process-no-subprocess",
            "semantic_fixture": "synthetic-two-dimensional-prototypes",
        },
        "limitations": [
            "The embeddings and prototype provenance are synthetic test fixtures, not an attested production encoder.",
            "M01 classification is bounded semantic vector matching and does not prove general language understanding.",
            "M02 produces a deterministic draft plan; it does not authorize plan execution.",
            "This workflow evidence is not independent external attestation or product certification.",
        ],
        "certification_status": "NOT_CERTIFIED",
        "independent_validation": "NOT_PERFORMED",
    }
    canonical = json.dumps(report, sort_keys=True, ensure_ascii=False, separators=(",", ":"), allow_nan=False)
    report["evidence_sha256"] = hashlib.sha256(canonical.encode("utf-8")).hexdigest()
    args.evidence_out.parent.mkdir(parents=True, exist_ok=True)
    args.evidence_out.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(json.dumps({
        "result": report["result"],
        "case_count": len(cases),
        "evidence_sha256": report["evidence_sha256"],
    }, sort_keys=True))
    return 0 if report["result"] == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
