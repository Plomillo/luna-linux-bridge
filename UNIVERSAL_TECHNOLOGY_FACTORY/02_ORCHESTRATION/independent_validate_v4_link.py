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
    if state["prerequisites"]!={k:{"status":"IN_PROGRESS","evidence":v["evidence"]} for k,v in state["prerequisites"].items()}: fail("unexpected C01-C04 prerequisite state")
    if set(state["prerequisites"])!=set(PREREQUISITES): fail("prerequisite identity mismatch")
    if state["conditions"]["C05"]["status"]!="BLOCKED": fail("C05 gate is not closed while C01-C04 are IN_PROGRESS")
    if any(state["conditions"][c]["status"]!="BLOCKED" for c in CONDITIONS[1:]): fail("a downstream condition is not blocked by its predecessor")
    if any(state["conditions"][c]["status"]=="PASS" for c in CONDITIONS): fail("condition PASS was fabricated")
    report={
      "schema":"louksna.uf.v4.link-independent-validation.v1",
      "result":"PASS",
      "scope":"V4 plan binding, 22 ordered condition packets, persistent hash-chained journal, full source inventory, fail-closed predecessor gate",
      "plan_sha256":plan_sha,
      "journal_event_count":len(records),
      "journal_head":prev,
      "condition_packet_count":22,
      "condition_packet_sha256":packet_hashes,
      "source_corpus_file_count":source["training_corpus"]["tracked_files"],
      "source_reconciliation":"PASS",
      "C01_C04":"IN_PROGRESS_NOT_PASS",
      "C05":"BLOCKED_FAIL_CLOSED",
      "C06_C26":"BLOCKED_BY_SEQUENTIAL_DEPENDENCIES",
      "execution_started":False,
      "certification":"NOT_GRANTED"
    }
    a.output.parent.mkdir(parents=True,exist_ok=True)
    if a.output.exists(): fail("refusing to overwrite independent validation report")
    a.output.write_text(json.dumps(report,ensure_ascii=False,sort_keys=True,indent=2)+"\n",encoding="utf-8")
    print(json.dumps({k:v for k,v in report.items() if k not in {"condition_packet_sha256"}},sort_keys=True))
if __name__=="__main__": main()
