#!/usr/bin/env python3
"""Deterministic V12 builder embedding the exact certified V11 ZIPAPP byte-for-byte."""
from __future__ import annotations
import argparse, hashlib, json, os, re, shutil, subprocess, zipfile
from datetime import datetime, timezone
from pathlib import Path, PurePosixPath

ROOT=Path(__file__).resolve().parent
V11_COMMIT="f431b0a8ba25bd62771e45f066134b7c01daf287"
V11_SHA256="675cf73f5ab2feed0dc19c2cc2581cb8e769400b74e4eb4b93b3b4f08b2f8057"
V11_SIZE=1047830
TRUSTED_WORKFLOW_SHA="ca36a347fe1bfa1557c56a0c24829c691537bcde"
MIN_EPOCH=315532800

def sha(b:bytes)->str: return hashlib.sha256(b).hexdigest()
def file_sha(p:Path)->str: return sha(p.read_bytes())

def source_identity():
    commit=os.environ.get("CUSTOSZV12_SOURCE_COMMIT") or os.environ.get("GITHUB_SHA")
    if not commit or not re.fullmatch(r"[0-9a-f]{40}",commit): raise SystemExit("V12_SOURCE_COMMIT_INVALID")
    try:
        epoch=int(subprocess.run(["git","show","-s","--format=%ct",commit],cwd=ROOT,capture_output=True,text=True,timeout=15,check=True).stdout.strip())
    except Exception as exc: raise SystemExit("V12_SOURCE_COMMIT_TIMESTAMP_UNRESOLVED") from exc
    return commit,max(MIN_EPOCH,epoch)

def verify_parent(package:Path,certificate:Path,g24:Path):
    raw=package.read_bytes()
    if len(raw)!=V11_SIZE or sha(raw)!=V11_SHA256: raise SystemExit("V11_PARENT_PACKAGE_IDENTITY_MISMATCH")
    cert_bytes=certificate.read_bytes(); cert=json.loads(cert_bytes)
    required={
      "schema":"CUSTOSZV11_G24_SOFTWARE_SCOPE_CERTIFICATE/1.0",
      "candidate_commit_sha":V11_COMMIT,"candidate_package_sha256":V11_SHA256,
      "candidate_package_size_bytes":V11_SIZE,
      "decision":"CERTIFIED_FOR_DECLARED_STANDALONE_SOFTWARE_SCOPE",
      "certification":"CERTIFIED_FOR_DECLARED_SCOPE","package_scope_certified":True,
      "operational_authorization":"NOT_GRANTED","canonical_promotion":"NOT_AUTHORIZED",
      "production_dispatches_performed":False,"failures":[]
    }
    for k,v in required.items():
        if cert.get(k)!=v: raise SystemExit("V11_CERTIFICATE_FIELD_MISMATCH:"+k)
    attest=json.loads(g24.read_text(encoding="utf-8"))
    if not isinstance(attest,list) or len(attest)!=1: raise SystemExit("V11_G24_ATTESTATION_SHAPE_INVALID")
    result=attest[0].get("verificationResult",{})
    identity=result.get("verifiedIdentity",{}).get("subjectAlternativeName",{}).get("regexp","")
    statement=result.get("statement",{})
    subjects=statement.get("subject",[])
    if TRUSTED_WORKFLOW_SHA not in identity and TRUSTED_WORKFLOW_SHA not in json.dumps(result):
        raise SystemExit("V11_G24_TRUSTED_WORKFLOW_IDENTITY_MISMATCH")
    if not subjects or subjects[0].get("digest",{}).get("sha256")!=sha(cert_bytes):
        raise SystemExit("V11_G24_CERTIFICATE_SUBJECT_DIGEST_MISMATCH")
    if not result.get("verifiedTimestamps"): raise SystemExit("V11_G24_REKOR_TIMESTAMP_MISSING")
    return raw,cert_bytes,attest,cert

def write_deterministic_zip(stage:Path,output:Path,epoch:int):
    dt=datetime.fromtimestamp(min(max(epoch,MIN_EPOCH),4354819198),timezone.utc)
    if dt.year>2107: dt=dt.replace(year=2107,month=12,day=31,hour=23,minute=59,second=58)
    stamp=(dt.year,dt.month,dt.day,dt.hour,dt.minute,dt.second-dt.second%2)
    output.parent.mkdir(parents=True,exist_ok=True)
    with output.open("wb") as raw:
        raw.write(b"#!/usr/bin/env python3\n")
        with zipfile.ZipFile(raw,"w",compression=zipfile.ZIP_DEFLATED,compresslevel=9) as z:
            for p in sorted(x for x in stage.rglob("*") if x.is_file()):
                if p.is_symlink(): raise SystemExit("V12_SYMLINK_FORBIDDEN")
                name=p.relative_to(stage).as_posix(); rel=PurePosixPath(name)
                if rel.is_absolute() or ".." in rel.parts: raise SystemExit("V12_UNSAFE_ARCHIVE_MEMBER")
                info=zipfile.ZipInfo(name,date_time=stamp); info.compress_type=zipfile.ZIP_DEFLATED
                info.create_system=3; info.external_attr=0o100644<<16; info.flag_bits|=0x800
                z.writestr(info,p.read_bytes(),compress_type=zipfile.ZIP_DEFLATED,compresslevel=9)

def main():
    ap=argparse.ArgumentParser()
    ap.add_argument("--v11-package",type=Path,required=True)
    ap.add_argument("--v11-certificate",type=Path,required=True)
    ap.add_argument("--v11-g24-verification",type=Path,required=True)
    ap.add_argument("--output",type=Path,default=ROOT/"dist"/"CUSTOSZV12.pyz")
    args=ap.parse_args()
    parent,cert_bytes,g24,cert=verify_parent(args.v11_package.resolve(strict=True),args.v11_certificate.resolve(strict=True),args.v11_g24_verification.resolve(strict=True))
    contract=ROOT/"custoszv12"/"contracts"/"PROTODEFINITIVO.txt"
    program=ROOT/"custoszv12"/"contracts"/"PROGRAMA_DE_ENTRENAMIENTO_DE_ALTA_RESOLUCION.txt"
    systemd_unit=ROOT/"packaging"/"systemd"/"custoszv12-recovery.service"
    for p in (contract,program,systemd_unit,ROOT/"custoszv11",ROOT/"custoszv12"):
        if not p.exists(): raise SystemExit("V12_REQUIRED_SOURCE_MISSING:"+str(p))
    contract_text=contract.read_text(encoding="utf-8")
    program_text=program.read_text(encoding="utf-8")
    from custoszv12.campaign_runtime import ConditionRegistry
    registry=ConditionRegistry.from_contract(contract_text,file_sha(contract),training_program_text=program_text,training_program_sha256=file_sha(program))
    case_ids=set(re.findall(r"MGL5-INF-\d{4}",program_text))
    expected={f"MGL5-INF-{i:04d}" for i in range(1,1001)}
    if case_ids!=expected: raise SystemExit(f"TRAINING_CORPUS_POPULATION_MISMATCH:{len(case_ids)}")
    try:
        subprocess.run(["git","diff","--exit-code",V11_COMMIT,"--","custoszv11"],cwd=ROOT,check=True,timeout=30)
    except Exception as exc: raise SystemExit("V11_SOURCE_BASELINE_MUTATED") from exc
    commit,epoch=source_identity()
    stage=ROOT/"build"/"custoszv12-stage"
    if stage.exists(): shutil.rmtree(stage)
    stage.mkdir(parents=True)
    shutil.copytree(ROOT/"custoszv11",stage/"custoszv11",ignore=shutil.ignore_patterns("__pycache__","*.pyc"))
    shutil.copytree(ROOT/"custoszv12",stage/"custoszv12",ignore=shutil.ignore_patterns("__pycache__","*.pyc"))
    data=stage/"custoszv12"/"data"; data.mkdir(parents=True,exist_ok=True)
    (data/"CUSTOSZV11-CERTIFIED.pyz").write_bytes(parent)
    (data/"CUSTOSZV11_CERTIFICATE.json").write_bytes(cert_bytes)
    (data/"CUSTOSZV11_G24_ATTESTATION_VERIFICATION.json").write_text(json.dumps(g24,sort_keys=True,separators=(",",":"))+"\n",encoding="utf-8")
    (data/"custoszv12-recovery.service").write_bytes(systemd_unit.read_bytes())
    manifest={
      "schema":"CUSTOSZV12_BUILD_MANIFEST/1.0","artifact_id":"CUSTOSZV12","artifact_filename":"CUSTOSZV12.pyz",
      "artifact_status":"PROPOSED_UNCERTIFIED_SUCCESSOR","source_commit":commit,
      "parent":{"artifact_id":"CUSTOSZV11","source_commit":V11_COMMIT,"package_sha256":V11_SHA256,"package_size_bytes":V11_SIZE,
        "embedded_byte_exact":True,"certificate_sha256":sha(cert_bytes),"g24_verification_sha256":sha((json.dumps(g24,sort_keys=True,separators=(",",":"))+"\n").encode("utf-8"))},
      "contract":{"path":"custoszv12/contracts/PROTODEFINITIVO.txt","sha256":file_sha(contract),"git_blob_sha":"c40ca28ef8e515b25c8d8c6b035d4e0a8eebe2bf"},
      "training_program":{"path":"custoszv12/contracts/PROGRAMA_DE_ENTRENAMIENTO_DE_ALTA_RESOLUCION.txt","sha256":file_sha(program),"git_blob_sha":"c259b6bca37fdfc9711ffda07b3e388e3b9774ff","case_count":len(registry.training_cases),"theoretical_case_count":len(registry.theoretical_cases)},
      "condition_count":len(registry.items),"theoretical_case_count":len(registry.theoretical_cases),
      "systemd_unit":{"path":"custoszv12/data/custoszv12-recovery.service","sha256":file_sha(systemd_unit)},
      "components":["CampaignController","ConditionRegistry","AttemptRegistry","CheckpointSchema","RecoverySupervisor","BoundedMissionScheduler","FailureRegistry","AcceptanceGate","IndependentValidationAdapter","StartupService"],
      "controls":{"v11_source_mutation":False,"v11_package_byte_mutation":False,"v11_certificate_propagation":False,
        "production_dispatches_performed":False,"operational_authorization":"NOT_GRANTED","canonical_promotion":"NOT_AUTHORIZED"}
    }
    (data/"build_manifest.json").write_text(json.dumps(manifest,sort_keys=True,indent=2)+"\n",encoding="utf-8")
    (stage/"__main__.py").write_text("from custoszv12.cli import main\nraise SystemExit(main())\n",encoding="utf-8")
    write_deterministic_zip(stage,args.output.resolve(),epoch)
    args.output.resolve().chmod(0o755)
    with zipfile.ZipFile(args.output) as z:
        if z.testzip() is not None: raise SystemExit("V12_ARCHIVE_CRC_FAILURE")
        embedded=z.read("custoszv12/data/CUSTOSZV11-CERTIFIED.pyz")
        if len(embedded)!=V11_SIZE or sha(embedded)!=V11_SHA256: raise SystemExit("V11_PARENT_NOT_BYTE_EXACT_IN_V12")
        embedded_unit=z.read("custoszv12/data/custoszv12-recovery.service")
        if sha(embedded_unit)!=file_sha(systemd_unit): raise SystemExit("V12_SYSTEMD_UNIT_NOT_EXACT_IN_ARTIFACT")
    report={"status":"PASS","artifact":"CUSTOSZV12.pyz","source_commit":commit,"size_bytes":args.output.stat().st_size,
      "artifact_sha256":file_sha(args.output),"parent_v11_sha256":V11_SHA256,"parent_v11_byte_exact":True,
      "condition_count":len(registry.items),"training_case_count":len(registry.training_cases),"theoretical_case_count":len(registry.theoretical_cases)}
    report_path=args.output.parent/"CUSTOSZV12-build-report.json"
    report_path.write_text(json.dumps(report,sort_keys=True,indent=2)+"\n",encoding="utf-8")
    print(json.dumps(report,sort_keys=True,indent=2))

if __name__=="__main__": main()
