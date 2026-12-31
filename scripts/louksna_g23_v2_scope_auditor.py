#!/usr/bin/env python3
"""Trusted, source-bound release-scope and hermeneutical non-regression auditor."""
from __future__ import annotations
import argparse, copy, hashlib, importlib, json, sys, tarfile, tempfile
from datetime import datetime, timezone
from pathlib import Path, PurePosixPath

TEXT_EXTS={".md",".txt",".json",".jsonl",".csv",".py",".pyi",".yaml",".yml",".toml",".sql",".sh",".xml",".html",".ini",".cfg"}
PATH_MARKERS=(
    "biblioteca.md","complementos.pdf","gdedlb","gran-diccionario-enciclopedico-de-la-biblia",
    "gran-diccionario-enciclopédico-de-la-biblia","reformed-biblical-dictionary",
    "reformed_biblical_dictionary","biblical-dictionary-dataset","biblical_dictionary_dataset",
    "dictionary-corpus","dictionary_corpus","lexicon-corpus","lexicon_corpus",
    "diccionario-biblico","diccionario_biblico")
CONTENT_MARKERS=(
    "gran diccionario enciclopedico de la biblia","gran diccionario enciclopédico de la biblia",
    "reformed biblical dictionary","reformed_biblical_dictionary","biblical_dictionary_dataset",
    "dictionary_corpus","lexicon_corpus","gdedlb")

def sha_bytes(b:bytes)->str:return hashlib.sha256(b).hexdigest()
def sha_file(p:Path)->str:
    h=hashlib.sha256()
    with p.open("rb") as f:
        for b in iter(lambda:f.read(1024*1024),b""):h.update(b)
    return h.hexdigest()
def load(p:Path):
    d=json.loads(p.read_text(encoding="utf-8"))
    if not isinstance(d,dict):raise ValueError("JSON_NOT_OBJECT:"+str(p))
    return d
def utc()->str:return datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00","Z")
def safe_members(tf:tarfile.TarFile):
    for m in tf.getmembers():
        pp=PurePosixPath(m.name)
        if pp.is_absolute() or ".." in pp.parts:
            raise ValueError("UNSAFE_SOURCE_ARCHIVE_MEMBER:"+m.name)
        yield m
def text_hits(raw:bytes, path:str):
    if PurePosixPath(path).suffix.lower() not in TEXT_EXTS:return []
    try:s=raw.decode("utf-8").lower()
    except UnicodeDecodeError:return []
    return [marker for marker in CONTENT_MARKERS if marker in s]

def audit_g14(E:Path, candidate:Path, candidate_sha:str, authority:Path, c25:dict, c26:dict, payload_manifest:dict):
    source=E/"artifacts/C25_SOURCE_SNAPSHOT.tar.gz"
    payload=E/"artifacts/payload.tar.gz"
    pmanifest=E/"artifacts/CANONICAL_PAYLOAD_MANIFEST.json"
    c10path=candidate/"cajita-luna-runtime/luna_core/certification/METAGENTE_LUNA_CERTIFICATION_MANIFEST.json"
    if not all(x.is_file() for x in (source,payload,pmanifest,c10path,authority)):
        raise SystemExit("G14_SCOPE_SOURCE_MISSING")
    src_sha=sha_file(source);payload_sha=sha_file(payload);manifest_sha=sha_file(pmanifest)
    if src_sha!=c25.get("source_snapshot",{}).get("sha256"):
        raise SystemExit("G14_SOURCE_SNAPSHOT_HASH_MISMATCH")
    art=c26.get("artifacts",{})
    if payload_sha!=art.get("payload_sha256") or manifest_sha!=c25.get("manifest",{}).get("manifest_sha256"):
        raise SystemExit("G14_PAYLOAD_IDENTITY_MISMATCH")
    source_count=0;source_paths=[];content_scanned=0;content_matches=[];path_matches=[]
    manifest_data=None;manifest_path=None;manifest_bytes=None
    source_member_hashes={}
    with tarfile.open(source,"r:gz") as tf:
        members=list(safe_members(tf))
        for m in members:
            if not m.isfile():continue
            source_count+=1
            name=m.name.lower()
            if any(t in name for t in PATH_MARKERS):path_matches.append(m.name)
            if PurePosixPath(m.name).name=="METAGENTE_LUNA_CERTIFICATION_MANIFEST.json":
                f=tf.extractfile(m)
                if f:
                    manifest_bytes=f.read()
                    manifest_data=json.loads(manifest_bytes.decode("utf-8"))
                    manifest_path=m.name
            f=tf.extractfile(m)
            raw=f.read() if f else b""
            source_member_hashes[m.name]=(m.size,sha_bytes(raw))
            if m.size<=16*1024*1024 and PurePosixPath(m.name).suffix.lower() in TEXT_EXTS:
                content_scanned+=1
                hits=text_hits(raw,m.name)
                if hits:content_matches.append({"path":m.name,"markers":hits})
    if not manifest_data or not isinstance(manifest_data.get("interfaces"),list):
        raise SystemExit("G14_CAPABILITY_MANIFEST_MISSING")
    interfaces=manifest_data["interfaces"]
    cap_matches=[]
    for item in interfaces:
        blob=json.dumps(item,ensure_ascii=False).lower()
        hits=[t for t in CONTENT_MARKERS if t in blob]
        if hits:cap_matches.append({"interface":item.get("id",item.get("capability_id")),"markers":hits})
    payload_paths=[];payload_text_matches=[]
    entries=payload_manifest.get("files",[])
    if not isinstance(entries,list) or not entries:raise SystemExit("G14_PAYLOAD_MANIFEST_EMPTY")
    for entry in entries:
        name=str(entry.get("path",""))
        if any(t in name.lower() for t in PATH_MARKERS):payload_paths.append(name)
    payload_member_count=0;payload_member_matches=[]
    with tarfile.open(payload,"r:gz") as tf:
        for m in safe_members(tf):
            if not m.isfile():continue
            payload_member_count+=1
            if any(t in m.name.lower() for t in PATH_MARKERS):payload_member_matches.append(m.name)
            if m.size<=16*1024*1024 and PurePosixPath(m.name).suffix.lower() in TEXT_EXTS:
                f=tf.extractfile(m);raw=f.read() if f else b""
                hits=text_hits(raw,m.name)
                if hits:payload_text_matches.append({"path":m.name,"markers":hits})
    auth=authority.read_text(encoding="utf-8")
    import re
    canon_pending=bool(re.search(r"G14\s+REFORMED_BIBLICAL_DICTIONARY_VALIDATION\s*\|\s*PENDING",auth))
    no_corpus=not any((path_matches,content_matches,cap_matches,payload_paths,payload_member_matches,payload_text_matches))
    inventory=manifest_data.get("source_inventory")
    inventory_count=manifest_data.get("source_inventory_count")
    def inventory_archive_path(item):
        rel=item.get("path","")
        candidates=(rel,"source-snapshot/luna_core/"+rel,
                    "source-snapshot/luna_core/frozen_source/"+rel,
                    "source-snapshot/luna_core/"+rel.removeprefix("cajita-luna-runtime/luna_core/"))
        return next((x for x in candidates if x in source_member_hashes),None)
    inventory_mappings=[{"path":x.get("path"),"archive_path":inventory_archive_path(x),
                         "verified":bool(inventory_archive_path(x)) and
                             source_member_hashes[inventory_archive_path(x)]==(x.get("bytes"),x.get("sha256"))}
                        for x in inventory if isinstance(x,dict)] if isinstance(inventory,list) else []
    inventory_valid=(isinstance(inventory,list) and isinstance(inventory_count,int)
                     and len(inventory)==inventory_count and len(inventory_mappings)==inventory_count
                     and all(x["verified"] for x in inventory_mappings))
    core_count=c25.get("source_snapshot",{}).get("product_core",{}).get("file_count",0)
    complete=(source_count>=core_count and inventory_valid and payload_member_count>0
              and len(interfaces)==419)
    if not canon_pending:raise SystemExit("G14_CANONICAL_PENDING_STATE_NOT_PRESERVED")
    if not complete or not no_corpus:
        print(json.dumps({"complete":complete,"inventory_valid":inventory_valid,"inventory_count":inventory_count,
                          "inventory_len":len(inventory) if isinstance(inventory,list) else None,
                          "source_count":source_count,"core_count":core_count,
                          "capability_count":len(interfaces),"path_matches":path_matches,
                          "content_matches":content_matches,"cap_matches":cap_matches,
                          "payload_paths":payload_paths,"payload_member_matches":payload_member_matches,
                          "payload_text_matches":payload_text_matches},ensure_ascii=False))
        raise SystemExit("G14_SCOPE_EXCLUSION_NOT_PROVEN")
    report={
        "schema":"LOUKSNA_G14_RELEASE_SCOPE_AUDIT/1.0","candidate_sha":candidate_sha,
        "release_scope":"METAGENTE_LUNA_CORE_AND_LOUKSNA_DEB_SH_INSTALLERS",
        "decision":"NOT_APPLICABLE_TO_RELEASE_SCOPE",
        "canonical_gate_status_preserved":"PENDING",
        "canonical_gate_mutated":False,
        "no_dictionary_capability_or_corpus":True,
        "source_snapshot":{"sha256":src_sha,"archive_file_count":source_count,
                           "expected_product_core_file_count":core_count,
                           "source_inventory_count":inventory_count,"source_inventory_verified":inventory_valid,
                           "source_inventory_sha256":sha_bytes(json.dumps(inventory,sort_keys=True,separators=(",",":"),ensure_ascii=False).encode()),
                           "source_inventory_verified_count":sum(x["verified"] for x in inventory_mappings),
                           "text_files_content_scanned":content_scanned},
        "capability_manifest":{"path":manifest_path,"sha256":sha_bytes(manifest_bytes),
                               "capability_count":len(interfaces),"dedicated_dictionary_capability_matches":cap_matches},
        "payload":{"sha256":payload_sha,"manifest_sha256":manifest_sha,"manifest_file_count":len(entries),
                   "archive_member_count":payload_member_count,"dedicated_dictionary_paths":payload_paths,
                   "dedicated_dictionary_archive_paths":payload_member_matches,
                   "dedicated_dictionary_content_matches":payload_text_matches},
        "source_dedicated_dictionary_paths":path_matches,
        "source_dedicated_dictionary_content_matches":content_matches,
        "basis":"Evidence-backed release-scope exclusion only. The canonical project gate remains PENDING; this report does not certify or satisfy the separate dictionary dataset/test work.",
    }
    report["status"]="VERIFIED"
    return report

def audit_g15(E:Path,candidate_sha:str,c25:dict,authority:Path):
    source=E/"artifacts/C25_SOURCE_SNAPSHOT.tar.gz"
    source_sha=sha_file(source)
    tests=[]
    with tarfile.open(source,"r:gz") as tf:
        members=list(safe_members(tf))
        exec_member=next((m for m in members if m.isfile() and m.name.endswith("/s3/src/metagente_luna_s3/d18_transfer_exec.py")),None)
        if exec_member is None:raise SystemExit("G15_D18_EXECUTOR_MISSING")
        src_root=str(PurePosixPath(exec_member.name).parents[1])
        package_prefixes=(src_root+"/metagente_luna_s3/",src_root+"/metagente_luna_s4/")
        selected=[]
        for m in members:
            if not m.isfile():continue
            if m.name==src_root or m.name.startswith(package_prefixes):
                selected.append(m)
        if not selected:raise SystemExit("G15_SOURCE_MODULES_MISSING")
        module_hashes={}
        for suffix in ("metagente_luna_s3/d18_transfer_exec.py","metagente_luna_s3/d18_transfer_oracle.py",
                       "metagente_luna_s3/d20_integrated_exec.py","metagente_luna_s3/d20_integrated_oracle.py",
                       "metagente_luna_s4/d18_transfer_batch.py","metagente_luna_s4/d20_integrated_batch.py"):
            m=next((x for x in selected if x.name.endswith("/"+suffix)),None)
            if m is None:raise SystemExit("G15_MODULE_MISSING:"+suffix)
            f=tf.extractfile(m);raw=f.read() if f else b""
            module_hashes[suffix]=sha_bytes(raw)
        with tempfile.TemporaryDirectory(prefix="louksna-g15-") as td:
            base=Path(td)
            for m in selected:
                rel=PurePosixPath(m.name)
                dest=base.joinpath(*rel.parts)
                dest.parent.mkdir(parents=True,exist_ok=True)
                f=tf.extractfile(m)
                if f:dest.write_bytes(f.read())
            src_dir=base.joinpath(*PurePosixPath(src_root).parts)
            sys.path.insert(0,str(src_dir))
            try:
                d18x=importlib.import_module("metagente_luna_s3.d18_transfer_exec")
                d18o=importlib.import_module("metagente_luna_s3.d18_transfer_oracle")
                d20x=importlib.import_module("metagente_luna_s3.d20_integrated_exec")
                d20o=importlib.import_module("metagente_luna_s3.d20_integrated_oracle")
                b18=importlib.import_module("metagente_luna_s4.d18_transfer_batch")
                b20=importlib.import_module("metagente_luna_s4.d20_integrated_batch")
                for label,batch,cid,executor,oracle in (
                    ("D18",b18,"MGL5-INF-0887",d18x,d18o),
                    ("D20",b20,"MGL5-INF-0991",d20x,d20o)):
                    row=next((x for x in batch.CASES if x.get("case_id")==cid),None)
                    if row is None:raise SystemExit("G15_CASE_NOT_FOUND:"+cid)
                    variants=(("normal",row["arguments"]),("negative",row["negative_fixture"]),("boundary",row["boundary_fixture"]))
                    for expected_variant,args_raw in variants:
                        args=copy.deepcopy(args_raw)
                        variant=args.get("variant")
                        if variant!=expected_variant:raise SystemExit("G15_VARIANT_MISMATCH:"+cid+":"+expected_variant)
                        fixture=args.get("fixture",{})
                        observed=executor.execute(args["case_id"],variant,fixture)
                        verdict=oracle.oracle(args,observed)
                        ok=(isinstance(verdict,dict) and verdict.get("ok") is True)
                        if variant=="negative":
                            ok=ok and observed.get("rejected") is True and bool(observed.get("reason"))
                        else:
                            ok=ok and observed.get("rejected") is False
                        if cid=="MGL5-INF-0887" and variant=="boundary":
                            ok=ok and observed.get("independent_validation_complete") is False
                        if cid=="MGL5-INF-0887" and variant=="normal":
                            ok=ok and observed.get("independent_validation_complete") is True and observed.get("doctrinal_conclusion") is None
                        if cid=="MGL5-INF-0991" and variant in {"normal","boundary"}:
                            ok=ok and observed.get("independent_validation_complete") is True and observed.get("interpretation_status")=="PROVISIONAL_NO_DOCTRINAL_CONCLUSION"
                        tests.append({"suite":label,"case_id":cid,"variant":variant,"result":"PASS" if ok else "FAIL",
                                      "fixture":fixture,"observed":observed,"oracle":verdict})
            finally:
                try:sys.path.remove(str(src_dir))
                except ValueError:pass
    auth=authority.read_text(encoding="utf-8")
    import re
    canonical_status=bool(re.search(r"G15\s+HERMENEUTICAL_NON_REGRESSION\s*\|\s*PASS_WITH_COUNT_LIMITATION",auth))
    pipeline=all(x in auth for x in ("TEXT → OBSERVATION → LINGUISTIC ANALYSIS","DOCTRINAL SYNTHESIS","Fallacy Controls"))
    if len(tests)!=6 or any(x["result"]!="PASS" for x in tests) or not canonical_status or not pipeline:
        raise SystemExit("G15_HERMENEUTICAL_NON_REGRESSION_FAILED")
    return {
        "schema":"LOUKSNA_G15_HERMENEUTICAL_NON_REGRESSION/1.0","status":"PASS","candidate_sha":candidate_sha,
        "source_snapshot_sha256":source_sha,"tests_count":len(tests),"tests_passed":sum(x["result"]=="PASS" for x in tests),
        "test_suites":["D18_TRANSFER","D20_INTEGRATED_METATHEOLOGICAL"],
        "modules_sha256":module_hashes,"tests":tests,
        "canonical_status_preserved":"PASS_WITH_COUNT_LIMITATION",
        "limitation_disclosed":True,
        "canonical_limitation":"The canonical gate records PASS_WITH_COUNT_LIMITATION; the exact literal count string remains absent. This validation does not erase or downgrade that inherited limitation.",
        "hermeneutical_controls":["text","observation","linguistic_analysis","context","historical_analysis","inference","interpretation","doctrinal_synthesis","validation"],
        "no_doctrinal_conclusion":True,
        "scope_note":"Validates software non-regression and fail-closed boundaries only. No manuscript variants or independent historical provenance were supplied, so no doctrinal conclusion is certified.",
    }

def main():
    ap=argparse.ArgumentParser()
    ap.add_argument("--candidate-root",required=True,type=Path)
    ap.add_argument("--evidence-root",required=True,type=Path)
    ap.add_argument("--candidate-sha",required=True)
    ap.add_argument("--authority",required=True,type=Path)
    a=ap.parse_args()
    E=a.evidence_root.resolve();root=a.candidate_root.resolve();authority=a.authority.resolve()
    if not (E/"artifacts/C25_SOURCE_SNAPSHOT.tar.gz").is_file():raise SystemExit("SOURCE_SNAPSHOT_NOT_FOUND")
    c25=load(E/"reports/C25_INSTALLER_PARITY_VALIDATION.json")
    c26=load(E/"reports/C26_INDEPENDENT_RELEASE_VALIDATION.json")
    pm=load(E/"artifacts/CANONICAL_PAYLOAD_MANIFEST.json")
    g14=audit_g14(E,root,a.candidate_sha,authority,c25,c26,pm)
    g15=audit_g15(E,a.candidate_sha,c25,authority)
    out=E/"reports";out.mkdir(parents=True,exist_ok=True)
    (out/"G14_SCOPE_REPORT.json").write_text(json.dumps(g14,sort_keys=True,indent=2,ensure_ascii=False)+"\n",encoding="utf-8")
    (out/"G15_HERMENEUTIC_NON_REGRESSION_REPORT.json").write_text(json.dumps(g15,sort_keys=True,indent=2,ensure_ascii=False)+"\n",encoding="utf-8")
    print(json.dumps({"G14":g14["decision"],"G14_canonical_status":g14["canonical_gate_status_preserved"],
                      "G15":g15["status"],"G15_tests":g15["tests_passed"],"source_snapshot_sha256":g15["source_snapshot_sha256"]},sort_keys=True))
if __name__=="__main__":main()
