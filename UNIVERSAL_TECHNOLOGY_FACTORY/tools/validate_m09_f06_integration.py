#!/usr/bin/env python3
"""M09/F06 end-to-end data acceptance with M24 mapping and M16 packaging."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
import tempfile
from pathlib import Path

UF_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(UF_ROOT))
from runtime.data_pipeline import DataPipelineError, ingest_and_validate_dataset
from runtime.engine_execution import EngineExecutionError, execute_engine


def auth(engine: str, mission: str = "UF-PROJ-9009") -> dict:
    return {"approved": True, "mission_id": mission, "engine_ids": [engine],
            "authorization_id": f"CI-M09-{engine}-ACCEPTANCE"}


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--evidence-out", type=Path, required=True)
    args = parser.parse_args()
    checks: list[dict] = []

    with tempfile.TemporaryDirectory(prefix="uf-m09-f06-") as temporary:
        workspace = Path(temporary) / "workspace"
        (workspace / "schemas").mkdir(parents=True)
        (workspace / "evidence").mkdir()
        (workspace / "artifacts").mkdir()
        mission = "UF-PROJ-9009"
        (workspace / "project.manifest.json").write_text(json.dumps({
            "project_id": mission, "factory_adapter": "data-knowledge-v1",
            "execution_authorized": False,
        }), encoding="utf-8")
        schema = {
            "type": "object", "required": ["record_id", "name", "score"],
            "properties": {
                "record_id": {"type": "integer", "minimum": 1, "maximum": 999999},
                "name": {"type": "string", "minLength": 1, "maxLength": 80},
                "score": {"type": "number", "minimum": 0, "maximum": 100},
            }, "additionalProperties": False,
        }
        (workspace / "schemas" / "record.schema.json").write_text(
            json.dumps(schema, sort_keys=True), encoding="utf-8")
        source = Path(temporary) / "valid.json"
        records = [
            {"record_id": 1, "name": "Ada", "score": 100},
            {"record_id": 2, "name": "Grace", "score": 0},
            {"record_id": 3, "name": "Linus", "score": 72.5},
        ]
        source.write_text(json.dumps(records), encoding="utf-8")
        accepted = ingest_and_validate_dataset(workspace, source, {
            "approved": True, "mission_id": mission, "operation": "INGEST_DATASET",
            "engine_ids": ["M09"], "authorization_id": "CI-M09-F06-VALID",
        })
        artifact = workspace / "artifacts" / "records.json"
        assert accepted["result"] == "PASS" and accepted["dataset_published"] is True
        assert artifact.is_file() and digest(artifact) == accepted["artifact"]["sha256"]
        checks.append({"case": "F06_VALID_DATASET_PUBLISHED_ATOMICALLY", "status": "PASS",
                       "record_count": 3, "artifact_sha256": digest(artifact)})

        previous_digest = digest(artifact)
        invalid_source = Path(temporary) / "invalid.json"
        invalid_source.write_text(json.dumps([
            {"record_id": 0, "name": "", "score": 101},
            {"record_id": 4, "name": "valid", "score": 50, "unexpected": True},
        ]), encoding="utf-8")
        rejected = ingest_and_validate_dataset(workspace, invalid_source, {
            "approved": True, "mission_id": mission, "operation": "INGEST_DATASET",
            "engine_ids": ["M09"], "authorization_id": "CI-M09-F06-INVALID",
        })
        assert rejected["result"] == "FAIL" and rejected["dataset_published"] is False
        assert digest(artifact) == previous_digest
        checks.append({"case": "F06_INVALID_DATASET_REJECTED_WITHOUT_OVERWRITE", "status": "PASS",
                       "invalid_records": rejected["invalid_records"]})

        duplicate = Path(temporary) / "duplicate.json"
        duplicate.write_text('[{"record_id":1,"record_id":2,"name":"x","score":1}]', encoding="utf-8")
        try:
            ingest_and_validate_dataset(workspace, duplicate, {
                "approved": True, "mission_id": mission, "operation": "INGEST_DATASET",
                "engine_ids": ["M09"], "authorization_id": "CI-M09-DUPLICATE",
            })
            raise AssertionError("duplicate JSON key was accepted")
        except DataPipelineError:
            checks.append({"case": "F06_DUPLICATE_JSON_KEY_REJECTED", "status": "PASS"})

        try:
            ingest_and_validate_dataset(workspace, source, {
                "approved": True, "mission_id": mission, "operation": "INGEST_DATASET",
                "engine_ids": ["M09"], "authorization_id": "WRONG-SCOPE",
            } | {"operation": "UNAUTHORIZED"})
            raise AssertionError("wrong operation authorization was accepted")
        except DataPipelineError:
            checks.append({"case": "F06_WRONG_OPERATION_DENIED", "status": "PASS"})

    # Materialize a real M24 -> M09 -> M16 dependency chain on the accepted records.
    source_rows = [{"id": 10, "label": "Ada", "value": 91.5},
                   {"id": 11, "label": "Grace", "value": 88.0}]
    mapped = execute_engine("M24", mission, {
        "records": source_rows, "field_mappings": {
            "id": "record_id", "label": "name", "value": "score"}},
        auth("M24", mission))["result"]
    assert mapped["result"] == "PASS" and mapped["mapped_count"] == 2
    checks.append({"case": "M24_FIELD_MAPPING_EXECUTED", "status": "PASS",
                   "mapped_count": mapped["mapped_count"]})
    validated = execute_engine("M09", mission, {
        "schema": {"type": "object", "required": ["record_id", "name", "score"],
                   "properties": {"record_id": {"type": "integer"},
                                  "name": {"type": "string", "minLength": 1},
                                  "score": {"type": "number", "minimum": 0, "maximum": 100}},
                   "additionalProperties": False},
        "records": mapped["mapped_records"]}, auth("M09", mission))["result"]
    assert validated["result"] == "PASS" and validated["valid"] == 2
    checks.append({"case": "M24_TO_M09_CONTRACT_HANDOFF", "status": "PASS",
                   "valid_records": validated["valid"]})
    package = execute_engine("M16", mission, {
        "files": [{"path": "records.json", "content_base64":
                   __import__("base64").b64encode(json.dumps(mapped["mapped_records"], sort_keys=True).encode()).decode()},
                  {"path": "validation.json", "content_base64":
                   __import__("base64").b64encode(json.dumps(validated, sort_keys=True).encode()).decode()}]},
        auth("M16", mission))["result"]
    assert package["file_count"] == 2 and package["reproducible_metadata"] is True
    checks.append({"case": "M09_TO_M16_DETERMINISTIC_PACKAGE_HANDOFF", "status": "PASS",
                   "package_sha256": package["package_sha256"], "file_count": 2})

    report = {
        "schema_version": "1.0", "validator": "UF-M09-F06-INTEGRATION-ACCEPTANCE-V1",
        "result": "PASS" if all(x["status"] == "PASS" for x in checks) else "FAIL",
        "mission_id": mission, "engines": ["M09", "M24", "M16"],
        "cases": checks, "case_count": len(checks),
        "execution_environment": {"python": sys.version.split()[0], "workspace": "temporary-isolated-directory"},
        "limitations": [
            "Acceptance covers bounded JSON ingestion and the M24-M09-M16 handoff, not every data format.",
            "Schema validity does not establish semantic correctness, provenance, privacy or representativeness.",
            "This CI witness is not an independent external attestation or product certification."
        ],
        "certification_status": "NOT_CERTIFIED", "independent_validation": "NOT_PERFORMED",
    }
    canonical = json.dumps(report, sort_keys=True, ensure_ascii=False, separators=(",", ":"), allow_nan=False)
    report["evidence_sha256"] = hashlib.sha256(canonical.encode()).hexdigest()
    args.evidence_out.parent.mkdir(parents=True, exist_ok=True)
    args.evidence_out.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(json.dumps({"result": report["result"], "cases": len(checks),
                      "evidence_sha256": report["evidence_sha256"]}, sort_keys=True))
    return 0 if report["result"] == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
