#!/usr/bin/env python3
"""Read and hash all V4-mandated sources; reconcile C01-C04 without rerunning them."""
from __future__ import annotations
import argparse, hashlib, json, subprocess
from pathlib import Path

EXPECTED_PROTOCOL="81752b5d837b69a0e50fbb1ec3a6c4f8701cbcad0cbfdb1ebd16ab1efddf06a5"
EXPECTED_PROGRAM="f67c32d8984be78e73ba1acac050349baef9c1fb6adeb59fef15e53821b88daf"
REPORT="missions/training-alta-resolucion-20261123/s3/reports/FORENSIC_RECONCILIATION_26_CONDITIONS_20261127.md"

def hash_file(path: Path) -> dict:
    h=hashlib.sha256(); size=0; lines=0; utf8=True; tail=b""
    with path.open("rb") as f:
        while True:
            chunk=f.read(1024*1024)
            if not chunk: break
            size+=len(chunk); h.update(chunk)
            if utf8:
                try:
                    data=tail+chunk
                    data.decode("utf-8")
                    lines+=data.count(b"\n")
                    tail=b""
                except UnicodeDecodeError as exc:
                    # Only binary detection: still hash/read the complete payload.
                    if exc.reason != "unexpected end of data":
                        utf8=False
                    else:
                        valid=data[:exc.start].decode("utf-8")
                        lines+=valid.count("\n")
                        tail=data[exc.start:]
    return {"path":str(path.relative_to(Path.cwd())),"size_bytes":size,"sha256":h.hexdigest(),"utf8_text":utf8,"newline_count":lines if utf8 else None}

def main():
    p=argparse.ArgumentParser()
    p.add_argument("--output",required=True,type=Path)
    a=p.parse_args()
    root=Path.cwd()
    protocol=root/"mission/authority/PROTODEFINITIVO.txt"
    program=root/"PROGRAMA_DE_ENTRENAMIENTO_DE_ALTA_RESOLUCION.txt"
    report=root/REPORT
    for required in (protocol,program,report):
        if not required.is_file(): raise SystemExit(f"required V4 source missing: {required}")
    protocol_meta=hash_file(protocol); program_meta=hash_file(program)
    if protocol_meta["sha256"] != EXPECTED_PROTOCOL: raise SystemExit("PROTODEFINITIVO SHA-256 mismatch")
    if program_meta["sha256"] != EXPECTED_PROGRAM: raise SystemExit("training program SHA-256 mismatch")
    tracked=subprocess.check_output(["git","ls-files","-z","missions/training-alta-resolucion-20261123"]).split(b"\0")
    paths=[root/x.decode("utf-8") for x in tracked if x]
    entries=[hash_file(path) for path in paths]
    if not entries: raise SystemExit("training corpus inventory is empty")
    table=report.read_text(encoding="utf-8")
    statuses={}
    for number in range(1,5):
        condition=f"C{number:02d}"
        row=next((line for line in table.splitlines() if line.startswith("| "+condition+" |")),None)
        if row is None: raise SystemExit(f"prior forensic reconciliation has no row for {condition}")
        statuses[condition]=row.split("|")[3].strip()
    expected={"C01":"IN_PROGRESS","C02":"IN_PROGRESS","C03":"IN_PROGRESS","C04":"IN_PROGRESS"}
    if statuses != expected:
        raise SystemExit(f"C01-C04 status changed from the cited reconciliation; re-adjudication required: {statuses}")
    payload={
      "schema":"louksna.uf.v4.source-reconciliation.v1",
      "protocol":protocol_meta,"training_program":program_meta,
      "training_corpus":{"root":"missions/training-alta-resolucion-20261123","tracked_files":len(entries),
                         "all_tracked_files_read_and_hashed":True,"entries":entries},
      "prior_condition_reconciliation":{"path":REPORT,"condition_statuses":statuses,
                                        "reexecuted":False,"source_report_sha256":hashlib.sha256(report.read_bytes()).hexdigest()},
      "source_reconciliation":"PASS",
      "c01_c04_acceptance":"IN_PROGRESS_NOT_PASS",
      "c05_execution_eligible":False,
      "reason":"C01-C04 are reconciled without rerun but remain IN_PROGRESS; the sequential contract gate remains closed.",
      "certification":"NOT_GRANTED"
    }
    a.output.parent.mkdir(parents=True,exist_ok=True)
    if a.output.exists(): raise SystemExit(f"refusing to overwrite {a.output}")
    a.output.write_text(json.dumps(payload,ensure_ascii=False,sort_keys=True,indent=2)+"\n",encoding="utf-8")
    print(json.dumps({"corpus_files_read":len(entries),"protocol_sha256":protocol_meta["sha256"],
      "program_sha256":program_meta["sha256"],"c01_c04":statuses,"source_reconciliation":"PASS",
      "c05_execution_eligible":False},sort_keys=True))
if __name__=="__main__": main()
