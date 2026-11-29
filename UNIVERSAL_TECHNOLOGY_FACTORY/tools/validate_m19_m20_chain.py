#!/usr/bin/env python3
"""Live M03-orchestrated M19 -> M20 quantization/compression acceptance."""
from __future__ import annotations

import argparse
import base64
import hashlib
import json
import sys
from pathlib import Path

UF_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(UF_ROOT))
from runtime.engine_execution import EngineExecutionError, execute_engine


MISSION = "UF-PROJ-9020"
AUTH = {
    "approved": True,
    "mission_id": MISSION,
    "engine_ids": ["M03", "M19", "M20"],
    "authorization_id": "UF-M19-M20-CI-ACCEPTANCE-9020",
}


def graph(*, max_abs_error: float = 0.01, source_path: str = "/result/quantized_json_base64") -> list[dict]:
    return [
        {
            "id": "quantize",
            "depends_on": [],
            "engine_id": "M19",
            "provides": {"quantized-model": "1"},
            "payload": {"values": [0.0, 0.5, -0.5, 1.0], "max_abs_error": max_abs_error},
        },
        {
            "id": "compress",
            "depends_on": ["quantize"],
            "engine_id": "M20",
            "requires": {"quantized-model": "1"},
            "payload": {"content_base64": "", "compression_level": 9},
            "input_bindings": [{
                "from_component": "quantize",
                "source_path": source_path,
                "target_path": "/content_base64",
            }],
        },
    ]


def run_graph(components: list[dict], authorization: dict = AUTH) -> dict:
    return execute_engine("M03", MISSION, {
        "operation": "EXECUTE_COMPONENT_GRAPH",
        "components": components,
    }, authorization)["result"]


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--evidence-out", type=Path, required=True)
    args = parser.parse_args()
    checks: list[dict] = []

    first = run_graph(graph())
    assert first["result"] == "PASS" and first["execution_performed"] is True
    assert first["execution_order"] == [
        {"component_id": "quantize", "engine_id": "M19",
         "receipt_sha256": first["component_receipts"]["quantize"]["receipt_sha256"],
         "result_sha256": first["execution_order"][0]["result_sha256"],
         "functional_status": "PASS"},
        {"component_id": "compress", "engine_id": "M20",
         "receipt_sha256": first["component_receipts"]["compress"]["receipt_sha256"],
         "result_sha256": first["execution_order"][1]["result_sha256"],
         "functional_status": "PASS"},
    ]
    quantized = first["component_receipts"]["quantize"]["result"]
    compressed = first["component_receipts"]["compress"]["result"]
    raw = base64.b64decode(quantized["quantized_json_base64"], validate=True)
    restored = __import__("zlib").decompress(base64.b64decode(compressed["compressed_base64"], validate=True))
    assert raw == restored
    assert hashlib.sha256(raw).hexdigest() == quantized["quantized_json_sha256"]
    assert compressed["round_trip_integrity"] is True
    checks.append({
        "case": "M03_EXECUTED_M19_TO_M20_TYPED_HANDOFF",
        "status": "PASS",
        "execution_order": [item["engine_id"] for item in first["execution_order"]],
        "quantized_payload_sha256": quantized["quantized_json_sha256"],
        "compressed_source_sha256": compressed["source_sha256"],
        "round_trip_integrity": compressed["round_trip_integrity"],
    })

    second = run_graph(graph())
    second_compressed = second["component_receipts"]["compress"]["result"]
    first_zip = base64.b64decode(compressed["compressed_base64"], validate=True)
    second_zip = base64.b64decode(second_compressed["compressed_base64"], validate=True)
    assert first_zip == second_zip
    checks.append({
        "case": "M19_M20_REPEAT_EXECUTION_DETERMINISTIC",
        "status": "PASS",
        "compressed_sha256": hashlib.sha256(first_zip).hexdigest(),
    })

    blocked = run_graph(graph(source_path="/result/quantized_values"))
    assert blocked["resolution_status"] == "BLOCKED"
    assert blocked["execution_performed"] is False
    checks.append({
        "case": "M03_WRONG_FIELD_BINDING_REJECTED_BEFORE_EXECUTION",
        "status": "PASS",
        "unresolved_capabilities": blocked.get("unresolved_capabilities", []),
    })

    boundary = run_graph(graph(max_abs_error=0.0))
    assert boundary["result"] == "FAIL"
    assert boundary["failed_component"] == "quantize"
    assert boundary["downstream_execution_aborted"] is True
    assert "compress" not in boundary["component_receipts"]
    checks.append({
        "case": "M19_ZERO_ERROR_BOUNDARY_FAILS_AND_ABORTS_M20",
        "status": "PASS",
        "failed_component": boundary["failed_component"],
        "downstream_execution_aborted": boundary["downstream_execution_aborted"],
    })

    try:
        run_graph(graph(), {
            **AUTH,
            "engine_ids": ["M03", "M19"],
            "authorization_id": "UF-M19-M20-OMITTED-ENGINE-9020",
        })
        raise AssertionError("M03 executed a graph with an unauthorized M20 component")
    except EngineExecutionError:
        checks.append({"case": "M03_UNAUTHORIZED_DOWNSTREAM_ENGINE_DENIED", "status": "PASS"})

    report = {
        "schema_version": "1.0",
        "validator": "UF-M03-M19-M20-CROSS-ENGINE-ACCEPTANCE-V1",
        "result": "PASS" if all(item["status"] == "PASS" for item in checks) else "FAIL",
        "mission_id": MISSION,
        "engines": ["M03", "M19", "M20"],
        "cases": checks,
        "case_count": len(checks),
        "execution_environment": {"python": sys.version.split()[0], "mode": "bounded-in-process-no-subprocess"},
        "limitations": [
            "The chain validates deterministic symmetric int8 quantization followed by zlib compression only.",
            "The numeric payload is synthetic and does not establish production model quality.",
            "This workflow evidence is not independent external attestation or product certification.",
        ],
        "certification_status": "NOT_CERTIFIED",
        "independent_validation": "NOT_PERFORMED",
    }
    canonical = json.dumps(report, sort_keys=True, ensure_ascii=False, separators=(",", ":"), allow_nan=False)
    report["evidence_sha256"] = hashlib.sha256(canonical.encode("utf-8")).hexdigest()
    args.evidence_out.parent.mkdir(parents=True, exist_ok=True)
    args.evidence_out.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(json.dumps({"result": report["result"], "case_count": len(checks),
                      "evidence_sha256": report["evidence_sha256"]}, sort_keys=True))
    return 0 if report["result"] == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
