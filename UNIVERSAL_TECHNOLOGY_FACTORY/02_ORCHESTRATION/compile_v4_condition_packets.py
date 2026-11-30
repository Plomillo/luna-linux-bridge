#!/usr/bin/env python3
"""Compile immutable, source-bound condition packets from V4 without executing gates."""
from __future__ import annotations
import argparse, hashlib, json, re
from pathlib import Path

CONDITIONS=[f"C{i:02d}" for i in range(5,27)]
HEADING=re.compile(r"(?m)^### (C\d{2}) — (.+)$")

def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()

def compile_packets(plan: Path, out: Path) -> dict:
    raw=plan.read_bytes()
    text=raw.decode("utf-8")
    matches=list(HEADING.finditer(text))
    by_id={m.group(1):m for m in matches}
    missing=[c for c in CONDITIONS if c not in by_id]
    if missing:
        raise ValueError("V4 condition sections missing: "+",".join(missing))
    if len(matches)!=22:
        raise ValueError(f"expected exactly 22 condition sections, found {len(matches)}")
    out.mkdir(parents=True,exist_ok=True)
    rows=[]
    for index,c in enumerate(CONDITIONS):
        m=by_id[c]
        next_starts=[x.start() for x in matches if x.start()>m.start()]
        end=min(next_starts) if next_starts else len(text)
        section=text[m.start():end].strip()+"\n"
        gate=re.search(r"(?m)^\*\*Gate:\*\* (.+)$",section)
        if not gate:
            raise ValueError(f"{c}: acceptance gate absent")
        predecessor=CONDITIONS[index-1] if index else None
        packet={
            "schema":"louksna.uf.condition-packet.v1",
            "condition":c,
            "title":m.group(2).strip(),
            "sequence_index":index+1,
            "predecessor":predecessor,
            "execution_gate":"PREDECESSOR_PASS_REQUIRED" if predecessor else "MISSION_ENTRY_GATE_REQUIRED",
            "late_execution_barrier":"C10_PASS_REQUIRED" if index>=6 else None,
            "source_plan":str(plan),
            "source_plan_sha256":sha(raw),
            "source_section_sha256":sha(section.encode("utf-8")),
            "source_section":section,
            "acceptance_gate":gate.group(1).strip(),
            "state":"COMPILED_NOT_EXECUTED",
            "certification":"NOT_GRANTED"
        }
        dest=out/f"{c}.json"
        if dest.exists():
            raise FileExistsError(f"refusing to overwrite {dest}")
        dest.write_text(json.dumps(packet,ensure_ascii=False,sort_keys=True,indent=2)+"\n",encoding="utf-8")
        rows.append({"condition":c,"path":str(dest),"sha256":sha(dest.read_bytes()),"predecessor":predecessor})
    manifest={"schema":"louksna.uf.condition-packet-manifest.v1","plan_sha256":sha(raw),"conditions":rows,"count":len(rows),"execution_started":False,"certification":"NOT_GRANTED"}
    manifest_path=out/"manifest.json"
    if manifest_path.exists():
        raise FileExistsError(f"refusing to overwrite {manifest_path}")
    manifest_path.write_text(json.dumps(manifest,ensure_ascii=False,sort_keys=True,indent=2)+"\n",encoding="utf-8")
    return manifest

def main():
    p=argparse.ArgumentParser()
    p.add_argument("--plan",required=True,type=Path)
    p.add_argument("--output-dir",required=True,type=Path)
    a=p.parse_args()
    result=compile_packets(a.plan,a.output_dir)
    print(json.dumps({"count":result["count"],"plan_sha256":result["plan_sha256"],"execution_started":False,"manifest":str(a.output_dir/"manifest.json")},sort_keys=True))
if __name__=="__main__": main()
