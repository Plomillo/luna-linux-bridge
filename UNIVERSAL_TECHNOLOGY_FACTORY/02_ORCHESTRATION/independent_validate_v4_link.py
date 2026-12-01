#!/usr/bin/env python3
"""Independent read-only validation of the persisted V4 mission binding."""
from __future__ import annotations
import argparse, hashlib, json
from pathlib import Path

CONDITIONS=[f"C{i:02d}" for i in range(5,27)]
PREREQUISITES=[f"C{i:02d}" for i in range(1,5)]
ZERO="0"*64

def canonical(v): return json.dumps(v,ensure_ascii=False,sort_keys=True,separators=(",",":")).encode()
def sha(b): return hashlib.sha256(b).hexdigest()
def fail(message): raise SystemExit("INDEPENDENT_VALIDATION_FAILED: "+message)

def main():
    p=argparse.ArgumentParser()
    p.add_argument("--repo-root",type=Path,default=Path.cwd())
    p.add_argument("--state-dir",required=True,type=Path)
    p.add_argument("--packet-dir",required=True,type=Path)
    p.add_argument("--source-report",required=True,type=Path)
    p.add_argument("--prerequisite-report",required=True,type=Path)
    p.add_argument("--preparation-dir",required=True,type=Path)
    p.add_argument("--plan",required=True,type=Path)
    p.add_argument("--output",required=True,type=Path)
    a=p.parse_args()
    root=a.repo_root
    journal=a.state_dir/"mission-events.jsonl"
    snapshot=a.state_dir/"mission-state.json"
    if not journal.is_file() or not snapshot.is_file(): fail("persistent state files absent")
    records=[]; prev=ZERO
    for i,line in enumerate(journal.read_text(encoding="utf-8").splitlines(),1):
        row=json.loads(line)
        body={k:row[k] for k in ("sequence","previous_hash","event")}
        if row["sequence"]!=i or row["previous_hash"]!=prev or row["event_hash"]!=sha(canonical(body)):
            fail(f"append-only journal hash-chain mismatch at {i}")
        prev=row["event_hash"]; records.append(row)
    state=json.loads(snapshot.read_text(encoding="utf-8"))
    if state.get("event_count")!=len(records) or state.get("journal_head")!=prev: fail("snapshot does not match journal head/count")
    plan_sha=sha(a.plan.read_bytes())
    if state.get("plan_sha256")!=plan_sha: fail("mission state is not bound to exact V4 plan bytes")
    manifest=json.loads((a.packet_dir/"manifest.json").read_text(encoding="utf-8"))
    if manifest.get("plan_sha256")!=plan_sha or manifest.get("count")!=22: fail("packet manifest mismatch")
    if [x.get("condition") for x in manifest["conditions"]]!=CONDITIONS: fail("condition order mismatch")
    packet_hashes=[]
    for index,c in enumerate(CONDITIONS):
        packet_path=a.packet_dir/f"{c}.json"
        raw=packet_path.read_bytes()
        packet=json.loads(raw)
        row=manifest["conditions"][index]
        if sha(raw)!=row["sha256"]: fail(f"{c} packet hash mismatch")
        if packet.get("condition")!=c or packet.get("sequence_index")!=index+1: fail(f"{c} packet identity/order mismatch")
        expected=CONDITIONS[index-1] if index else None
        if packet.get("predecessor")!=expected: fail(f"{c} predecessor mismatch")
        if packet.get("state")!="COMPILED_NOT_EXECUTED": fail(f"{c} was incorrectly promoted to executed")
        if packet.get("certification")!="NOT_GRANTED": fail(f"{c} packet carries unauthorized certification")
        packet_hashes.append(row["sha256"])
    source=json.loads(a.source_report.read_text(encoding="utf-8"))
    prerequisite=json.loads(a.prerequisite_report.read_text(encoding="utf-8"))
    if source.get("source_reconciliation")!="PASS" or source.get("c05_execution_eligible") is not False: fail("source reconciliation status or gate mismatch")
    if source["protocol"]["sha256"]!="81752b5d837b69a0e50fbb1ec3a6c4f8701cbcad0cbfdb1ebd16ab1efddf06a5": fail("protocol hash mismatch")
    if source["training_program"]["sha256"]!="f67c32d8984be78e73ba1acac050349baef9c1fb6adeb59fef15e53821b88daf": fail("training-program hash mismatch")
    if source["training_corpus"]["all_tracked_files_read_and_hashed"] is not True or source["training_corpus"]["tracked_files"]!=len(source["training_corpus"]["entries"]): fail("training corpus incomplete")
    for entry in source["training_corpus"]["entries"]:
        recorded=Path(entry["path"])
        relative=recorded.relative_to(root) if recorded.is_absolute() else recorded
        path=root/relative
        if not path.is_file() or path.stat().st_size!=entry["size_bytes"] or sha(path.read_bytes())!=entry["sha256"]:
            fail("training corpus file drift: "+entry["path"])
    preparation=json.loads((a.preparation_dir/"manifest.json").read_text(encoding="utf-8"))
    context=json.loads((a.preparation_dir/"execution-context.json").read_text(encoding="utf-8"))
    if preparation.get("plan_sha256")!=plan_sha or preparation.get("count")!=22 or preparation.get("m03_execution_count")!=22:
        fail("preparation DAG manifest is not bound to all 22 V4 conditions")
    if context.get("parent_mission_id")!="UF-C05-C26-V4-20261130" or context.get("execution_context_id")!="UF-PROJ-9026" or context.get("condition_execution_authorized") is not False:
        fail("preparation execution context is not bound or improperly authorized")
    for entry in preparation["conditions"]:
        condition=entry["condition"]
        raw=(a.preparation_dir/f"{condition}.json").read_bytes()
        receipt=json.loads(raw)
        if sha(raw)!=entry["sha256"] or receipt.get("m03_receipt_sha256") is None:
            fail(f"{condition} preparation receipt hash/identity mismatch")
        if receipt.get("parent_mission_id")!="UF-C05-C26-V4-20261130" or receipt.get("condition")!=condition:
            fail(f"{condition} preparation receipt mission binding mismatch")
        if receipt.get("preparation_status")!="PREPARED_AND_VALIDATED" or receipt.get("condition_execution")!="NOT_EXECUTED" or receipt.get("certification")!="NOT_GRANTED":
            fail(f"{condition} preparation receipt has invalid promotion state")
        if receipt.get("m14_result")!="PASS" or receipt.get("m18_event_count")!=3:
            fail(f"{condition} M14/M18 preparation gates failed")
        generation=state["conditions"][condition]["generation"]
        preparation_task=state["conditions"][condition]["tasks"].get(f"prepare-v4-dag-g{generation}")
        if not preparation_task or preparation_task.get("status")!="PASS" or preparation_task.get("evidence")!="sha256:"+entry["sha256"]:
            fail(f"{condition} persistent mission state does not bind its M03 preparation receipt")
        if receipt.get("m07_policy")!={"default":"DENY","allowed":4,"denied":4}:
            fail(f"{condition} M07 default-deny policy evidence mismatch")
    if prerequisite.get("result")!="PASS" or set(prerequisite.get("prerequisites",{}))!=set(PREREQUISITES): fail("authoritative C01-C04 checkpoint report missing/incomplete")
    if set(state["prerequisites"])!=set(PREREQUISITES): fail("prerequisite identity mismatch")
    prereq_statuses={k:v["status"] for k,v in state["prerequisites"].items()}
    if any(value!="PASS" for value in prereq_statuses.values()): fail("C01-C04 are not all PASS from authoritative checkpoint evidence")
    checkpoint_hashes=prerequisite.get("checkpoint_sha256",{})
    for condition in PREREQUISITES:
        if prerequisite["prerequisites"][condition].get("status")!="PASS": fail(condition+" checkpoint report is not PASS")
        if state["prerequisites"][condition].get("evidence")!="sha256:"+checkpoint_hashes.get(condition,""): fail(condition+" persisted prerequisite evidence does not match contract checkpoint bytes")
    prereqs_pass=True
    c05_status=state["conditions"]["C05"]["status"]
    if c05_status not in {"IN_PROGRESS","AWAITING_VALIDATION","PASS","BLOCKED","FAILED","REOPENED"}: fail("C05 state invalid after prerequisite PASS")
    resume_task=state["conditions"]["C05"]["tasks"].get("resume-existing-population-evidence")
    if not resume_task or resume_task.get("status") not in {"BLOCKED","PASS"}: fail("historical C05 evidence resume gate missing")
    if resume_task.get("status")=="BLOCKED" and any(
        t.get("mode")=="EXECUTE" and t.get("status") in {"RUNNING","PASS"}
        for t in state["conditions"]["C05"]["tasks"].values()
    ): fail("C05 execution started before prior evidence import was validated")
    for index,condition in enumerate(CONDITIONS[1:],start=1):
        previous=CONDITIONS[index-1]
        current=state["conditions"][condition]["status"]
        previous_status=state["conditions"][previous]["status"]
        if previous_status!="PASS" and current not in {"BLOCKED","REOPENED","FAILED"}:
            fail(f"{condition} opened before {previous} PASS")
        if current=="PASS":
            if previous_status!="PASS": fail(f"{condition} PASS without predecessor PASS")
            generation=state["conditions"][condition]["generation"]
            tasks=[t for t in state["conditions"][condition]["tasks"].values() if t["mode"]=="EXECUTE" and t["generation"]==generation]
            if not tasks or any(t["status"]!="PASS" for t in tasks): fail(f"{condition} PASS without current-generation execution tasks PASS")
    historical=state["conditions"]["C05"]["tasks"].get("historical-run-46523281622")
    historical_run=prerequisite.get("historical_c05_run",{})
    if not historical or historical.get("status")!="PASS": fail("successful partial historical C05 run not retained in mission journal")
    if historical_run.get("run_id")!=46523281622 or historical_run.get("conclusion")!="success":
        fail("historical C05 workflow conclusion is not bound to the recorded run")
    if historical_run.get("authentic_results")!=163 or historical_run.get("not_run")!=837 or historical_run.get("C05")!="NOT_PASSED":
        fail("historical C05 partial-result arithmetic or non-certification status mismatch")
    report={
      "schema":"louksna.uf.v4.link-independent-validation.v1",
      "result":"PASS",
      "scope":"V4 plan binding, 22 ordered condition packets, persistent hash-chained journal, full source inventory, fail-closed predecessor gate",
      "plan_sha256":plan_sha,
      "journal_event_count":len(records),
      "journal_head":prev,
      "condition_packet_count":22,
      "preparation_dag_count":preparation["m03_execution_count"],
      "preparation_dag_engines":"M03-M07-M18-M14",
      "preparation_status":"PASS",
      "preparation_dag_count":preparation["m03_execution_count"],
      "preparation_engines":"M03->M07+M18+M14",
      "preparation_status":"PASS",
      "condition_packet_sha256":packet_hashes,
      "source_corpus_file_count":source["training_corpus"]["tracked_files"],
      "source_reconciliation":"PASS",
      "C01_C04":"PASS_FROM_AUTHORITATIVE_CHECKPOINTS",
      "C05":c05_status,
      "C05_RESUME_IMPORT":resume_task["status"],
      "C06_C26":"BLOCKED_BY_SEQUENTIAL_DEPENDENCIES",
      "v4_queue_execution_started":any(t["mode"]=="EXECUTE" and t["status"] in {"RUNNING","PASS","FAILED"} for item in state["conditions"].values() for t in item["tasks"].values()),
      "historical_c05_execution":"RUN_46523281622_PARTIAL_NOT_PASSED",
      "certification":"NOT_GRANTED"
    }
    a.output.parent.mkdir(parents=True,exist_ok=True)
    if a.output.exists(): fail("refusing to overwrite independent validation report")
    a.output.write_text(json.dumps(report,ensure_ascii=False,sort_keys=True,indent=2)+"\n",encoding="utf-8")
    print(json.dumps({k:v for k,v in report.items() if k not in {"condition_packet_sha256"}},sort_keys=True))
if __name__=="__main__": main()
