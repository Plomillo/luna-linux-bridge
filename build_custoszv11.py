#!/usr/bin/env python3
"""Deterministic additive V11 ZIPAPP builder; embeds the exact certified V10 package."""
from __future__ import annotations
import argparse, hashlib, json, os, shutil, subprocess, zipfile
from datetime import datetime, timezone
from pathlib import Path, PurePosixPath

ROOT = Path(__file__).resolve().parent
V10_SHA256 = "6c5f199d5bc539fcd116059602021aed6a88873365a9b5525b2dc28a54d518a3"
V10_SIZE = 518300
V10_COMMIT = "da31a965349474787cd09f0f1f842fc8a6921056"
V10_CERT_RUN = 51902338314
MIN_EPOCH = 315532800

def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()

def file_sha(path: Path) -> str:
    h=hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda:f.read(1024*1024),b""): h.update(chunk)
    return h.hexdigest()

def identity():
    commit=os.environ.get("CUSTOSZV11_SOURCE_COMMIT") or os.environ.get("GITHUB_SHA")
    if not commit or len(commit)!=40 or any(c not in "0123456789abcdef" for c in commit):
        raise SystemExit("V11_SOURCE_COMMIT_INVALID")
    try:
        epoch=int(subprocess.run(["git","show","-s","--format=%ct",commit],cwd=ROOT,
                                 capture_output=True,text=True,timeout=10,check=True).stdout.strip())
    except Exception as exc:
        raise SystemExit("V11_SOURCE_COMMIT_TIMESTAMP_UNRESOLVED") from exc
    return commit,max(MIN_EPOCH,epoch)

def write_zip(stage: Path, output: Path, epoch: int):
    dt=datetime.fromtimestamp(min(max(epoch,MIN_EPOCH),4354819198),timezone.utc)
    if dt.year>2107: dt=dt.replace(year=2107,month=12,day=31,hour=23,minute=59,second=58)
    stamp=(dt.year,dt.month,dt.day,dt.hour,dt.minute,dt.second-dt.second%2)
    output.parent.mkdir(parents=True,exist_ok=True)
    with output.open("wb") as raw:
        raw.write(b"#!/usr/bin/env python3\n")
        with zipfile.ZipFile(raw,"w",compression=zipfile.ZIP_DEFLATED,compresslevel=9) as z:
            for path in sorted(p for p in stage.rglob("*") if p.is_file()):
                if path.is_symlink(): raise SystemExit("V11_SYMLINK_FORBIDDEN")
                name=path.relative_to(stage).as_posix()
                rel=PurePosixPath(name)
                if rel.is_absolute() or ".." in rel.parts: raise SystemExit("V11_UNSAFE_MEMBER")
                info=zipfile.ZipInfo(name,date_time=stamp)
                info.compress_type=zipfile.ZIP_DEFLATED
                info.create_system=3
                info.external_attr=0o100644<<16
                info.flag_bits|=0x800
                z.writestr(info,path.read_bytes(),compress_type=zipfile.ZIP_DEFLATED,compresslevel=9)

def main():
    ap=argparse.ArgumentParser()
    ap.add_argument("--v10-package",type=Path,required=True)
    ap.add_argument("--v10-certificate",type=Path,required=True)
    ap.add_argument("--output",type=Path,default=ROOT/"dist"/"CUSTOSZV11.pyz")
    args=ap.parse_args()
    v10=args.v10_package.resolve(strict=True)
    cert=json.loads(args.v10_certificate.read_text(encoding="utf-8"))
    if v10.stat().st_size!=V10_SIZE or file_sha(v10)!=V10_SHA256:
        raise SystemExit("CERTIFIED_V10_PARENT_IDENTITY_MISMATCH")
    required={
        "schema":"CUSTOSZV10_G24_SOFTWARE_SCOPE_CERTIFICATE/1.0",
        "candidate_commit_sha":V10_COMMIT,"candidate_package_sha256":V10_SHA256,
        "candidate_package_size_bytes":V10_SIZE,"decision":"CERTIFIED_FOR_DECLARED_STANDALONE_SOFTWARE_SCOPE",
        "certification":"CERTIFIED_FOR_DECLARED_SCOPE","package_scope_certified":True,
        "operational_authorization":"NOT_GRANTED","canonical_promotion":"NOT_AUTHORIZED",
        "activation_authorized":False,"failures":[]
    }
    for k,v in required.items():
        if cert.get(k)!=v: raise SystemExit("V10_CERTIFICATE_FIELD_MISMATCH:"+k)
    try:
        with zipfile.ZipFile(v10) as z:
            if z.testzip() is not None: raise SystemExit("V10_PARENT_ZIP_CRC_FAILURE")
            names=z.namelist()
            if len(names)!=len(set(names)): raise SystemExit("V10_DUPLICATE_ARCHIVE_MEMBER")
            for n in names:
                rel=PurePosixPath(n)
                if rel.is_absolute() or ".." in rel.parts: raise SystemExit("V10_UNSAFE_PARENT_MEMBER")
                if n.endswith("/"): continue
                mode=(z.getinfo(n).external_attr>>16)&0o170000
                if mode==0o120000: raise SystemExit("V10_SYMLINK_MEMBER_FORBIDDEN")
    except (OSError,zipfile.BadZipFile) as exc:
        raise SystemExit("V10_PARENT_ARCHIVE_INVALID") from exc
    commit,epoch=identity()
    stage=ROOT/"build"/"custoszv11-stage"
    if stage.exists(): shutil.rmtree(stage)
    stage.mkdir(parents=True)
    with zipfile.ZipFile(v10) as z:
        for name in z.namelist():
            if name=="__main__.py" or name.endswith("/"): continue
            target=stage.joinpath(*PurePosixPath(name).parts)
            target.parent.mkdir(parents=True,exist_ok=True)
            target.write_bytes(z.read(name))
    shutil.copytree(ROOT/"custoszv11",stage/"custoszv11")
    data=stage/"custoszv11"/"data"
    data.mkdir(parents=True,exist_ok=True)
    shutil.copyfile(v10,data/"CUSTOSZV10-CERTIFIED.pyz")
    scope=ROOT/"custoszv11"/"data"/"certification_scope.json"
    formal=ROOT/"formal"/"crfu"/"CUSTOSZV11Durability.agda"
    if not scope.is_file() or not formal.is_file(): raise SystemExit("V11_SCOPE_OR_FORMAL_SOURCE_MISSING")
    manifest={
        "schema":"CUSTOSZV11_BUILD_MANIFEST/1.0","artifact_id":"CUSTOSZV11",
        "artifact_filename":"CUSTOSZV11.pyz","artifact_status":"PROPOSED_UNCERTIFIED_SUCCESSOR",
        "source_commit":commit,
        "parent":{"artifact_id":"CUSTOSZV10","filename":"CUSTOSZV10-CERTIFIED.pyz",
                  "sha256":V10_SHA256,"size_bytes":V10_SIZE,"source_commit":V10_COMMIT,
                  "certificate_run_id":V10_CERT_RUN,"embedded_byte_exact":True},
        "scope":{"path":"custoszv11/data/certification_scope.json","sha256":file_sha(scope),
                 "size_bytes":scope.stat().st_size,"embedded_byte_exact":True},
        "formal_source":{"path":"formal/crfu/CUSTOSZV11Durability.agda",
                         "sha256":file_sha(formal),"size_bytes":formal.stat().st_size,
                         "embedded_in_runtime":False},
        "native_capabilities":{"transactional_outbox":True,"monotonic_fencing_leases":True,
          "atomic_projection_rebuild":True,"monotonic_digest_checkpoints":True,
          "idempotent_effect_adoption":True,"verified_backup_restore":True,
          "fenced_v10_github_runtime_integration":True,
          "lease_renewal_on_activity":True,"single_mission_scoped_runtime":True,
          "v10_queue_outbox_atomic":True,"v10_action_result_fenced":True,
          "v10_evidence_journal_outbox_replay":True,
          "mission_bound_artifact_recovery":True},
        "governance":{"doctrine":"EXTEND_DO_NOT_REPLACE","v10_certification_propagation":False,
          "certification":"NOT_GRANTED","operational_authorization":"NOT_GRANTED",
          "canonical_promotion":"NOT_AUTHORIZED","c05_modification":False},
        "build":{"deterministic_zip":True,"source_date_epoch":epoch}
    }
    (data/"build_manifest.json").write_text(json.dumps(manifest,sort_keys=True,indent=2)+"\n",encoding="utf-8")
    (stage/"__main__.py").write_text("from custoszv11.cli import main\nraise SystemExit(main())\n",encoding="utf-8")
    write_zip(stage,args.output,epoch)
    with zipfile.ZipFile(args.output) as built, zipfile.ZipFile(v10) as parent:
        if built.testzip() is not None: raise SystemExit("V11_ZIP_CRC_FAILURE")
        if built.read("custoszv11/data/CUSTOSZV10-CERTIFIED.pyz")!=v10.read_bytes():
            raise SystemExit("V10_PARENT_NOT_BYTE_EXACT")
        for name in parent.namelist():
            if name=="__main__.py" or name.endswith("/"): continue
            if built.read(name)!=parent.read(name): raise SystemExit("V10_MEMBER_MUTATED:"+name)
        embedded=json.loads(built.read("custoszv11/data/build_manifest.json"))
        if embedded["governance"]["certification"]!="NOT_GRANTED":
            raise SystemExit("FALSE_V11_CERTIFICATION")
    report={"schema":"CUSTOSZV11_BUILD_REPORT/1.0","status":"PASS_BUILD_ONLY_NOT_CERTIFIED",
      "source_commit":commit,"package_sha256":file_sha(args.output),"package_size_bytes":args.output.stat().st_size,
      "parent_v10_sha256":V10_SHA256,"parent_v10_size_bytes":V10_SIZE,
      "parent_v10_byte_exact":True,"zip_crc":"PASS","formal_toolchain":"NOT_EXECUTED_BY_BUILDER",
      "G22":"NOT_GRANTED","G23":"NOT_GRANTED","G24":"NOT_GRANTED",
      "certification":"NOT_GRANTED","operational_authorization":"NOT_GRANTED","canonical_promotion":"NOT_AUTHORIZED"}
    evidence=ROOT/"evidence"
    evidence.mkdir(parents=True,exist_ok=True)
    (evidence/"custoszv11-build-report.json").write_text(json.dumps(report,sort_keys=True,indent=2)+"\n",encoding="utf-8")
    print(json.dumps(report,sort_keys=True,indent=2))
    return 0

if __name__=="__main__":
    raise SystemExit(main())
