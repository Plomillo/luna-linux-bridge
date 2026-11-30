#!/usr/bin/env python3
"""Initialize the persistent V4 queue from verified plan packets and prior evidence."""
import argparse, hashlib, json, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
from mission_controller import MissionController, CONDITIONS

def main():
    p=argparse.ArgumentParser()
    p.add_argument("--plan",required=True,type=Path)
    p.add_argument("--packet-manifest",required=True,type=Path)
    p.add_argument("--state-dir",required=True,type=Path)
    p.add_argument("--source-reconciliation",required=True,type=Path)
    p.add_argument("--preparation-manifest",required=True,type=Path)
    a=p.parse_args()
    plan_raw=a.plan.read_bytes()
    plan_sha=hashlib.sha256(plan_raw).hexdigest()
    manifest=json.loads(a.packet_manifest.read_text(encoding="utf-8"))
    if manifest["plan_sha256"] != plan_sha or manifest["count"] != 22:
        raise SystemExit("V4 packet manifest does not bind to the exact V4 plan")
    source=json.loads(a.source_reconciliation.read_text(encoding="utf-8"))
    preparation=json.loads(a.preparation_manifest.read_text(encoding="utf-8"))
    if preparation.get("plan_sha256") != plan_sha or preparation.get("count") != 22 or preparation.get("m03_execution_count") != 22:
        raise SystemExit("M03 preparation manifest is not bound to the exact 22-condition V4 plan")
    if source.get("source_reconciliation") != "PASS" or source.get("c05_execution_eligible") is not False:
        raise SystemExit("source reconciliation missing or incorrectly opens C05 gate")
    m=MissionController(a.state_dir)
    state=m.initialize(str(a.plan),plan_sha)
    state=m.recover_interrupted()
    # Existing forensic reconciliation is evidence of IN_PROGRESS, not PASS, for C01-C04.
    source_ref=str(a.source_reconciliation)
    current=m.status()
    for i in range(1,5):
        condition=f"C{i:02d}"
        if current["prerequisites"][condition]["status"] == "NOT_VERIFIED":
            m.record_prerequisite(condition,"IN_PROGRESS",source_ref)
    prep_by_condition={row["condition"]:row for row in preparation["conditions"]}
    if set(prep_by_condition) != set(CONDITIONS):
        raise SystemExit("M03 preparation manifest does not cover C05-C26 exactly")
    for row in manifest["conditions"]:
        condition=row["condition"]
        task="compile-v4-condition-packet"
        m.register_task(condition,task,"PREFLIGHT",idempotent=True)
        if m.status()["conditions"][condition]["tasks"][task]["status"] == "PENDING":
            m.set_task_status(condition,task,"PASS","sha256:"+row["sha256"])
        generation=m.status()["conditions"][condition]["generation"]
        preparation_task=f"prepare-v4-dag-g{generation}"
        m.register_task(condition,preparation_task,"PREPARE",depends_on=[task],idempotent=True)
        prep_row=prep_by_condition[condition]
        if prep_row.get("preparation_status") != "PREPARED_AND_VALIDATED":
            raise SystemExit(f"{condition} M03 preparation DAG did not validate")
        if m.status()["conditions"][condition]["tasks"][preparation_task]["status"] == "PENDING":
            m.set_task_status(condition,preparation_task,"PASS","sha256:"+prep_row["sha256"])
        execute_task="execute-condition" if generation == 0 else f"execute-condition-g{generation}"
        m.register_task(condition,execute_task,"EXECUTE",depends_on=[task],idempotent=False)
    # Record the real prior attempt as failed evidence; it is never overwritten or promoted.
    m.register_task("C05","historical-run-46523281622","PREFLIGHT",idempotent=True)
    if m.status()["conditions"]["C05"]["tasks"]["historical-run-46523281622"]["status"] == "PENDING":
        m.set_task_status("C05","historical-run-46523281622","FAILED","https://github.com/Plomillo/luna-linux-bridge/actions/runs/46523281622")
    current=m.status()
    if current["conditions"]["C05"]["status"] not in {"PASS","IN_PROGRESS"}:
        if all(current["prerequisites"][f"C{i:02d}"]["status"] == "PASS" for i in range(1,5)):
            m.set_condition_status("C05","IN_PROGRESS","C01-C04 prerequisite evidence PASS")
        elif current["conditions"]["C05"]["status"] != "BLOCKED":
            m.set_condition_status("C05","BLOCKED","C01-C04 prerequisite evidence not PASS")
    for index,condition in enumerate(CONDITIONS[1:], start=1):
        current=m.status()
        previous=CONDITIONS[index-1]
        if current["conditions"][condition]["status"] == "PASS":
            continue
        if current["conditions"][condition]["status"] in {"NOT_STARTED","IN_PROGRESS"} and current["conditions"][previous]["status"] != "PASS":
            m.set_condition_status(condition,"BLOCKED","sequential predecessor gate; execution not started")
        elif current["conditions"][condition]["status"] in {"BLOCKED","REOPENED"} and current["conditions"][previous]["status"] == "PASS":
            m.set_condition_status(condition,"IN_PROGRESS",f"{previous} PASS; next sequential condition enabled")
    state=m.status()
    print(json.dumps({
        "mission_id":state["mission_id"],"plan_sha256":state["plan_sha256"],
        "packet_count":manifest["count"],"prerequisites":state["prerequisites"],
        "c05_status":state["conditions"]["C05"]["status"],
        "c06_c26":"BLOCKED_BY_SEQUENTIAL_DEPENDENCIES",
        "schedulable":m.schedulable(),"journal_head":state["journal_head"],
        "event_count":state["event_count"]
    },sort_keys=True))
if __name__=="__main__": main()
