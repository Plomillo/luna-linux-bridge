"""Authorized, bounded F02 project verification pipeline (not a security sandbox)."""
from __future__ import annotations
import hashlib, json, os, shutil, subprocess, sys, tempfile, time, zipfile
from pathlib import Path

class PipelineError(ValueError): pass

def _hash(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()

def verify_python_workspace(workspace: Path, authorization: dict, timeout_seconds: int = 30) -> dict:
    """Compile, execute generated tests in isolated-mode Python, and produce a deterministic artifact.

    This is NOT OS sandboxing: generated code can still access host resources/network.
    Explicit authorization is required; caller must only use this on trusted workspaces.
    """
    root=workspace.expanduser().resolve()
    manifest_path=root/"project.manifest.json"
    if not root.is_dir() or not manifest_path.is_file(): raise PipelineError("workspace/manifest missing")
    manifest=json.loads(manifest_path.read_text(encoding="utf-8"))
    mission_id=manifest.get("project_id")
    if authorization != {"approved":True,"mission_id":mission_id,"operation":"VERIFY_PYTHON_PRODUCT","authorization_id":authorization.get("authorization_id")} or not isinstance(authorization.get("authorization_id"),str) or not authorization["authorization_id"].strip():
        raise PipelineError("authorization must explicitly bind mission, operation and non-empty authorization_id")
    if manifest.get("factory_adapter")!="python-software-v1": raise PipelineError("only python-software-v1 workspaces are supported")
    if manifest.get("execution_authorized") is not False: raise PipelineError("workspace manifest must remain execution-locked")
    src=root/"src"; tests=root/"tests"
    if not src.is_dir() or not tests.is_dir(): raise PipelineError("generated src/tests directories missing")
    pyfiles=sorted([p for p in list(src.rglob("*.py"))+list(tests.rglob("*.py")) if p.is_file()])
    if not pyfiles: raise PipelineError("no Python sources or tests")
    for p in pyfiles:
        if p.is_symlink() or root not in p.resolve().parents: raise PipelineError("symlink or path escape detected")
    compile_errors=[]
    for p in pyfiles:
        try: compile(p.read_text(encoding="utf-8"),str(p.relative_to(root)),"exec")
        except (SyntaxError,UnicodeError) as e: compile_errors.append({"file":str(p.relative_to(root)),"error":str(e)})
    if compile_errors: raise PipelineError(json.dumps(compile_errors))
    # Copy only source and tests to a clean staging directory, avoiding workspace-controlled config.
    with tempfile.TemporaryDirectory(prefix="uf-verify-") as tmp:
        stage=Path(tmp); shutil.copytree(src,stage/"src"); shutil.copytree(tests,stage/"tests")
        env={"PATH":os.environ.get("PATH",""),"PYTHONIOENCODING":"utf-8","PYTHONHASHSEED":"0","PYTHONNOUSERSITE":"1"}
        start=time.monotonic()
        cmd=[sys.executable,"-I","-m","unittest","discover","-s",str(stage/"tests"),"-p","test*.py","-v"]
        # -I excludes current path, explicitly add staged src via PYTHONPATH is ignored; run tests with staged src cwd and import path via unittest loader.
        cmd=[sys.executable,"-I","-c","import sys,unittest; sys.path.insert(0,sys.argv[1]); suite=unittest.defaultTestLoader.discover(sys.argv[2]); r=unittest.TextTestRunner(verbosity=2).run(suite); sys.exit(0 if r.wasSuccessful() else 1)",str(stage/"src"),str(stage/"tests")]
        try: proc=subprocess.run(cmd,cwd=str(stage),env=env,text=True,capture_output=True,timeout=max(1,min(int(timeout_seconds),120)),check=False)
        except subprocess.TimeoutExpired as e: raise PipelineError("test execution timed out") from e
        duration=round(time.monotonic()-start,3)
        if proc.returncode!=0: raise PipelineError("tests failed: "+(proc.stdout+proc.stderr)[-6000:])
        archive=root/"artifacts"/"python-product.zip"; archive.parent.mkdir(parents=True,exist_ok=True)
        files=sorted(p for p in src.rglob("*") if p.is_file())
        with zipfile.ZipFile(archive,"w",compression=zipfile.ZIP_DEFLATED,compresslevel=9) as z:
            for p in files:
                rel=p.relative_to(src).as_posix(); info=zipfile.ZipInfo(rel,(1980,1,1,0,0,0)); info.compress_type=zipfile.ZIP_DEFLATED; info.external_attr=0o100644<<16
                z.writestr(info,p.read_bytes())
        receipt={"schema_version":"1.0","mission_id":mission_id,"operation":"F02_PYTHON_COMPILE_TEST_PACKAGE","authorization_id":authorization["authorization_id"],"result":"PASS","compiled_files":[str(p.relative_to(root)) for p in pyfiles],"tests_executed":True,"test_command":"isolated-mode Python unittest discovery","duration_seconds":duration,"artifact":{"path":"artifacts/python-product.zip","size_bytes":archive.stat().st_size,"sha256":_hash(archive)},"limitations":["Execution is not OS sandboxed; only trusted generated code should be run.","Network and host resource access are not blocked.","No external dependencies are installed.","This does not certify product requirements or independent validation."]}
        receipt["receipt_sha256"]=hashlib.sha256(json.dumps(receipt,sort_keys=True,separators=(",",":")).encode()).hexdigest()
        evidence=root/"evidence"; evidence.mkdir(exist_ok=True); out=evidence/"python-pipeline-receipt.json"; out.write_text(json.dumps(receipt,indent=2)+"\n",encoding="utf-8")
        return receipt
