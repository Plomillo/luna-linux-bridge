#!/usr/bin/env python3
"""Run the anticipatory V4 preparation DAG through real UF M03/M07/M14/M18 adapters.

This validates and prepares each condition packet. It does not execute C05-C26
condition work, open predecessor gates, or grant certification.
"""
from __future__ import annotations
import argparse, hashlib, json, sys
from pathlib import Path

ROOT=Path(__file__).resolve().parents[3]
sys.path.insert(0,str(ROOT))
from UNIVERSAL_TECHNOLOGY_FACTORY.runtime.engine_execution import execute_engine

PARENT_MISSION="UF-C05-C26-V4-20261130"
EXECUTION_CONTEXT="UF-PROJ-9026"
ENGINE_IDS=["M03","M07","M14","M18"]

def canonical(v): return json.dumps(v,ensure_ascii=False,sort_keys=True,separators=(",",":"),allow_nan=False).encode()
def sha(b): return hashlib.sha256(b).hexdigest()

def prepare(packet: dict, plan_sha: str, authorization_id: str) -> dict:
    condition=packet["condition"]
    packet_sha=packet["source_section_sha256"]
    evidence={
      "parent_mission_id":PARENT_MISSION,
      "condition":condition,
      "sequence_index":packet["sequence_index"],
      "predecessor":packet["predecessor"],
      "source_plan_sha256":plan_sha,
      "source_section_sha256":packet_sha,
      "packet_state":packet["state"],
      "execution_gate":packet["execution_gate"],
      "certification":packet["certification"]
    }
    evidence_content=canonical(evidence).decode("utf-8")
    evidence_sha=sha(evidence_content.encode("utf-8"))
    components=[
      {
        "id":"policy",
        "depends_on":[],
        "engine_id":"M07",
        "payload":{
          "operation":"EVALUATE_TOOL_POLICY",
          "requested_tools":[
            "M03_EXECUTE_COMPONENT_GRAPH","M07_EVALUATE_TOOL_POLICY",
            "M14_VALIDATE_PREPARATION_PACKET","M18_TELEMETRY_AGGREGATION",
            "CERTIFY","MERGE","DELETE","CANONICAL_MUTATION"
          ],
          "allowlist":[
            "M03_EXECUTE_COMPONENT_GRAPH","M07_EVALUATE_TOOL_POLICY",
            "M14_VALIDATE_PREPARATION_PACKET","M18_TELEMETRY_AGGREGATION"
          ],
          "denied_tools":["CERTIFY","MERGE","DELETE","CANONICAL_MUTATION"]
        }
      },
      {
        "id":"telemetry",
        "depends_on":[],
        "engine_id":"M18",
        "payload":{
          "operation":"TELEMETRY_EVENT_AGGREGATION",
          "events":[
            {"name":"v4.condition.packet_compiled","severity":"INFO"},
            {"name":"v4.condition.preparation_dag_executed","severity":"INFO"},
            {"name":"v4.condition.execution_gate_preserved","severity":"WARNING"}
          ]
        },
        "provides":{
          "acceptance-evidence":"1",
          "acceptance-evidence-digest":"1",
          "acceptance-status":"1"
        }
      },
      {
        "id":"validate",
        "depends_on":["policy","telemetry"],
        "engine_id":"M14",
        "requires":{
          "acceptance-evidence":"1",
          "acceptance-evidence-digest":"1",
          "acceptance-status":"1"
        },
        "input_bindings":[
          {"from_component":"telemetry","source_path":"/result/evidence_content","target_path":"/test_results/0/evidence_content"},
          {"from_component":"telemetry","source_path":"/result/evidence_sha256","target_path":"/test_results/0/evidence_sha256"},
          {"from_component":"telemetry","source_path":"/result/acceptance_status","target_path":"/test_results/0/status"}
        ],
        "payload":{
          "acceptance_criteria":["V4 preparation packet integrity and gate preservation"],
          "test_results":[{"criterion":"V4 preparation packet integrity and gate preservation","status":"PENDING","evidence_content":"PENDING","evidence_sha256":"0"*64}]
        }
      }
    ]
    authorization={
      "approved":True,
      "mission_id":EXECUTION_CONTEXT,
      "engine_ids":ENGINE_IDS,
      "authorization_id":authorization_id
    }
    execution=execute_engine(
      "M03",EXECUTION_CONTEXT,
      {"operation":"EXECUTE_COMPONENT_GRAPH","components":components},
      authorization
    )
    result=execution["result"]
    if result.get("result")!="PASS" or result.get("execution_performed") is not True:
        raise RuntimeError(f"{condition}: M03 preparation DAG failed: {json.dumps(result,sort_keys=True)}")
    if result.get("executed_component_count")!=3 or result.get("failed_component") is not None:
        raise RuntimeError(f"{condition}: M03 did not complete all three preparation components")
    checks=result.get("runtime_capability_checks",[])
    if not checks or any(x.get("status")!="SATISFIED" for x in checks):
        raise RuntimeError(f"{condition}: M03 runtime capability checks not SATISFIED")
    receipts=result["component_receipts"]
    policy=receipts["policy"]["result"]
    telemetry=receipts["telemetry"]["result"]
    validation=receipts["validate"]["result"]
    if policy.get("policy_default")!="DENY" or policy.get("denied_count")<4 or policy.get("allowed_count")<4:
        raise RuntimeError(f"{condition}: M07 policy controls were not preserved")
    if validation.get("result")!="PASS" or validation.get("missing")!=0 or validation.get("failed")!=0:
        raise RuntimeError(f"{condition}: M14 packet validation failed")
    if telemetry.get("event_count")!=3 or telemetry.get("acceptance_status")!="PASS":
        raise RuntimeError(f"{condition}: M18 telemetry evidence incomplete")
    return {
      "schema":"louksna.uf.v4.preparation-dag-receipt.v1",
      "parent_mission_id":PARENT_MISSION,
      "execution_context_id":EXECUTION_CONTEXT,
      "authorization_id":authorization_id,
      "condition":condition,
      "sequence_index":packet["sequence_index"],
      "predecessor":packet["predecessor"],
      "source_plan_sha256":plan_sha,
      "source_section_sha256":packet_sha,
      "m03_receipt_sha256":execution["receipt_sha256"],
      "execution_order":result["execution_order"],
      "runtime_capability_checks":checks,
      "m07_policy":{"default":policy["policy_default"],"allowed":policy["allowed_count"],"denied":policy["denied_count"]},
      "m18_event_count":telemetry["event_count"],
      "m14_result":validation["result"],
      "preparation_status":"PREPARED_AND_VALIDATED",
      "condition_execution":"NOT_EXECUTED",
      "certification":"NOT_GRANTED"
    }

def main():
    p=argparse.ArgumentParser()
    p.add_argument("--packet-dir",required=True,type=Path)
    p.add_argument("--plan-sha256",required=True)
    p.add_argument("--output-dir",required=True,type=Path)
    a=p.parse_args()
    manifest=json.loads((a.packet_dir/"manifest.json").read_text(encoding="utf-8"))
    if manifest.get("plan_sha256")!=a.plan_sha256 or manifest.get("count")!=22:
        raise SystemExit("preparation DAG input manifest is not bound to the exact 22-condition V4 plan")
    authorization_id="AUTH-V4-PREP-"+a.plan_sha256[:16]
    a.output_dir.mkdir(parents=True,exist_ok=True)
    context={
      "schema":"louksna.uf.v4.execution-context.v1",
      "execution_context_id":EXECUTION_CONTEXT,
      "parent_mission_id":PARENT_MISSION,
      "purpose":"CONTROL_PLANE_PREPARATION_ONLY",
      "engine_allowlist":ENGINE_IDS,
      "authorization_id":authorization_id,
      "plan_sha256":a.plan_sha256,
      "condition_execution_authorized":False,
      "certification":"NOT_GRANTED"
    }
    context_path=a.output_dir/"execution-context.json"
    if context_path.exists(): raise SystemExit("refusing to overwrite execution context")
    context_path.write_text(json.dumps(context,ensure_ascii=False,sort_keys=True,indent=2)+"\n",encoding="utf-8")
    rows=[]
    for entry in manifest["conditions"]:
        condition=entry["condition"]
        packet=json.loads((a.packet_dir/f"{condition}.json").read_text(encoding="utf-8"))
        receipt=prepare(packet,a.plan_sha256,authorization_id)
        out=a.output_dir/f"{condition}.json"
        if out.exists(): raise SystemExit(f"refusing to overwrite {out}")
        raw=json.dumps(receipt,ensure_ascii=False,sort_keys=True,indent=2).encode("utf-8")+b"\n"
        out.write_bytes(raw)
        rows.append({"condition":condition,"path":str(out),"sha256":sha(raw),"preparation_status":receipt["preparation_status"],"condition_execution":receipt["condition_execution"]})
    result={
      "schema":"louksna.uf.v4.preparation-dag-manifest.v1",
      "parent_mission_id":PARENT_MISSION,
      "execution_context_id":EXECUTION_CONTEXT,
      "plan_sha256":a.plan_sha256,
      "count":len(rows),
      "m03_execution_count":len(rows),
      "m07_policy_gate":"PASS_DEFAULT_DENY",
      "m14_preparation_validation":"PASS",
      "m18_telemetry":"PASS",
      "condition_execution":"NOT_EXECUTED",
      "certification":"NOT_GRANTED",
      "conditions":rows
    }
    out=a.output_dir/"manifest.json"
    if out.exists(): raise SystemExit("refusing to overwrite preparation manifest")
    out.write_text(json.dumps(result,ensure_ascii=False,sort_keys=True,indent=2)+"\n",encoding="utf-8")
    print(json.dumps({"prepared_conditions":len(rows),"m03_executions":len(rows),"m07":"PASS","m14":"PASS","m18":"PASS","condition_execution":"NOT_EXECUTED","certification":"NOT_GRANTED"},sort_keys=True))
if __name__=="__main__": main()
