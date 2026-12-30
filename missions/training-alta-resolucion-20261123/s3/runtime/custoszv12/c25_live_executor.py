#!/usr/bin/env python3
"""Build and independently verify the canonical Debian and shell installers."""
from __future__ import annotations
import base64,hashlib,json,os,re,shutil,subprocess,sys,tempfile,time,tarfile,io
from pathlib import Path
S3=Path(__file__).resolve().parents[2];REPO=S3.parents[2]
sys.path[:0]=[str(S3/'runtime'),str(S3/'runtime/custosz12'),str(S3/'runtime/louksna-agent'),'/opt/custosz/CUSTOSZV12.pyz']
import c06_c26_campaign_worker as w
from installer_builder import CanonicalPayloadBuilder
BRANCH=w.EXPECTED_BRANCH
INCLUDE=['payload_assets','installer']
REQUIRED=[
 'payload_assets/source/louksna-source-snapshot.tar.gz','payload_assets/source/SOURCE_REVISION.json','payload_assets/custosz/CUSTOSZV12.pyz',
 'payload_assets/gui/louksna-zona-directiva_0.3.0_amd64.deb',
 'payload_assets/voice/es_ES-sharvard-medium.onnx','payload_assets/voice/es_ES-sharvard-medium.onnx.json',
 'payload_assets/voice/ggml-tiny.bin','payload_assets/voice/ggml-silero-v5.1.2.bin','payload_assets/voice/whisper-cli',
 'payload_assets/voice/lib/libwhisper.so.1','payload_assets/voice/lib/libggml.so',
 'payload_assets/voice/lib/libggml-base.so','payload_assets/voice/lib/libggml-cpu.so',
 'installer/install-runtime.sh','installer/uninstall-runtime.sh','installer/louksna-custoszv12.service',
 'installer/custosz.env.example','installer/requirements-runtime.txt','installer/bootstrap-source.sh',
 'installer/source_revision.py']

def sha(path:Path)->str:return hashlib.sha256(path.read_bytes()).hexdigest()
def run(cmd,*,timeout=900,controller=None,cwd=None):
 p=subprocess.Popen(cmd,cwd=cwd,text=True,stdout=subprocess.PIPE,stderr=subprocess.PIPE)
 start=time.monotonic()
 while p.poll() is None:
  if controller:controller.heartbeat()
  if time.monotonic()-start>timeout:
   p.kill();out,err=p.communicate();raise TimeoutError(f"C25_COMMAND_TIMEOUT:{cmd[0]}:{err[-2000:]}")
  time.sleep(10)
 out,err=p.communicate()
 if p.returncode:raise RuntimeError(f"C25_COMMAND_FAILED:{cmd[0]}:{err[-4000:]}{out[-1000:]}")
 return out

class C25LeaseHeartbeat:
 def __init__(self,store,controller,task_id,plan_id,plan_sha):
  self.store=store;self.controller=controller;self.task_id=task_id;self.plan_id=plan_id;self.plan_sha=plan_sha;self.count=0
 def heartbeat(self):
  self.store.renew_lease(w.MISSION,self.controller.owner_id,self.controller.fencing_token,w.LEASE_SECONDS)
  self.count+=1
  w.heartbeat(self.store,self.controller,status='RUNNING',condition_id='C25',detail={
   'stage':'C25_CANONICAL_INSTALLER_BUILD','task_id':self.task_id,'plan_id':self.plan_id,
   'plan_sha256':self.plan_sha,'heartbeat_count':self.count,'worker_is_persistent':True})

def _contains_private_key_material(data:bytes,suffix:str='')->bool:
 candidates=[data]
 if suffix.lower()=='.json':
  try:
   parsed=json.loads(data)
   def walk(value):
    if isinstance(value,str):candidates.append(value.encode())
    elif isinstance(value,dict):
     for item in value.values():walk(item)
    elif isinstance(value,list):
     for item in value:walk(item)
   walk(parsed)
  except (ValueError,UnicodeDecodeError):
   pass
 pattern=re.compile(rb'-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----\s*([A-Za-z0-9+/=\r\n]+?)\s*-----END (?:RSA |EC |OPENSSH )?PRIVATE KEY-----',re.S)
 for candidate in candidates:
  for match in pattern.finditer(candidate):
   try:decoded=base64.b64decode(re.sub(rb'\s+',b'',match.group(1)),validate=True)
   except Exception:continue
   if len(decoded)>64:return True
 return False


def _lfs_pointer_metadata(raw:bytes):
    prefix=b"version https://git-lfs.github.com/spec/v1"
    if not raw.startswith(prefix): return None
    try:
        lines=raw.decode("ascii").splitlines()
        oid=next(x.split("sha256:",1)[1] for x in lines if x.startswith("oid sha256:"))
        size=int(next(x.split(None,1)[1] for x in lines if x.startswith("size ")))
    except Exception as exc: raise RuntimeError("C25_LFS_POINTER_INVALID") from exc
    if not re.fullmatch(r"[0-9a-f]{64}",oid) or size<=0: raise RuntimeError("C25_LFS_POINTER_INVALID")
    return {"oid":oid,"size":size}

def _sha256_path(path:Path)->str:
    h=hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda:f.read(1024*1024),b""): h.update(chunk)
    return h.hexdigest()

def _materialize_lfs_member(repo:Path,relative_path:str,pointer_data:bytes,temp_dir:Path,controller):
    meta=_lfs_pointer_metadata(pointer_data)
    if meta is None: raise RuntimeError("C25_LFS_MEMBER_NOT_A_POINTER")
    candidate=repo/relative_path
    if candidate.is_file() and candidate.stat().st_size==meta["size"] and _sha256_path(candidate)==meta["oid"]:
        return candidate
    if not shutil.which("git-lfs"): raise RuntimeError("C25_GIT_LFS_REQUIRED_FOR_SOURCE_SNAPSHOT:"+relative_path)
    temp_dir.mkdir(parents=True,exist_ok=True); target=temp_dir/(meta["oid"]+".bin")
    if not target.is_file() or target.stat().st_size!=meta["size"] or _sha256_path(target)!=meta["oid"]:
        with target.open("wb") as out:
            proc=subprocess.Popen(["git","-C",str(repo),"lfs","smudge"],stdin=subprocess.PIPE,stdout=out,stderr=subprocess.PIPE)
            proc.stdin.write(pointer_data); proc.stdin.close()
            while proc.poll() is None:
                if controller: controller.heartbeat()
                time.sleep(5)
            err=proc.stderr.read()
            if proc.returncode: raise RuntimeError("C25_GIT_LFS_SMUDGE_FAILED:"+err.decode("utf-8","replace")[-1500:])
    if target.stat().st_size!=meta["size"] or _sha256_path(target)!=meta["oid"]:
        raise RuntimeError("C25_LFS_OBJECT_HASH_OR_SIZE_MISMATCH:"+relative_path)
    return target


def _snapshot_archive_member_name(name:str):
    """Expose only the certified Luna product package, not its parent runtime."""
    source_root="source-snapshot/cajita-luna-runtime"
    normalized=name.rstrip("/")
    if normalized==source_root:
        return None
    prefix=source_root+"/"
    if normalized.startswith(prefix):
        relative=normalized[len(prefix):]
        if relative!="luna_core" and not relative.startswith("luna_core/"):
            raise RuntimeError("C25_UNEXPECTED_PRODUCT_RUNTIME_MEMBER:"+relative)
        return "source-snapshot/"+relative
    return name


def _verify_luna_core_snapshot(snapshot_root:Path):
    core=snapshot_root/"source-snapshot"/"luna_core"
    if (snapshot_root/"source-snapshot"/"cajita-luna-runtime").exists():
        raise RuntimeError("C25_PROHIBITED_PARENT_RUNTIME_INCLUDED")
    manifest_path=core/"manifest.json"
    if not manifest_path.is_file() or manifest_path.is_symlink():
        raise RuntimeError("C25_METAGENTE_LUNA_CORE_MANIFEST_MISSING")
    manifest=json.loads(manifest_path.read_text(encoding="utf-8"))
    if manifest.get("schema")!="louksna.luna-core-product-payload.v1":
        raise RuntimeError("C25_METAGENTE_LUNA_CORE_SCHEMA_INVALID")
    rows=manifest.get("files")
    if not isinstance(rows,list) or len(rows)!=316:
        raise RuntimeError("C25_METAGENTE_LUNA_CORE_FILE_COUNT_INVALID")
    canonical=json.dumps(rows,ensure_ascii=False,sort_keys=True,separators=(",",":")).encode()
    tree_sha=hashlib.sha256(canonical).hexdigest()
    if tree_sha!=manifest.get("package_tree_sha256"):
        raise RuntimeError("C25_METAGENTE_LUNA_CORE_TREE_DIGEST_MISMATCH")
    checked=0
    for row in rows:
        rel=Path(row["path"])
        if rel.is_absolute() or ".." in rel.parts:
            raise RuntimeError("C25_METAGENTE_LUNA_CORE_PATH_INVALID:"+str(rel))
        path=core/rel
        if path.is_symlink() or not path.is_file():
            raise RuntimeError("C25_METAGENTE_LUNA_CORE_FILE_MISSING:"+str(rel))
        data=path.read_bytes()
        if len(data)!=row["bytes"] or hashlib.sha256(data).hexdigest()!=row["sha256"]:
            raise RuntimeError("C25_METAGENTE_LUNA_CORE_FILE_HASH_MISMATCH:"+str(rel))
        checked+=1
    return {
        "manifest_sha256":hashlib.sha256(manifest_path.read_bytes()).hexdigest(),
        "package_tree_sha256":tree_sha,
        "file_count":checked,
        "total_bytes":sum(int(x["bytes"]) for x in rows)
    }

def create_source_snapshot(repo:Path,archive:Path,branch:str,head:str,controller):
 archive.parent.mkdir(parents=True,exist_ok=True)
 paths=['missions/training-alta-resolucion-20261123/s3/runtime',
        'missions/training-alta-resolucion-20261123/s3/src','missions/training-alta-resolucion-20261123/s3/gui/src-tauri/icons',
        '.github/workflows/c19-remote-reasoning.yml','cajita-luna-runtime/luna_core']
 with tempfile.TemporaryDirectory(prefix='c25-source-snapshot-',dir='/var/lib/custosz/tmp') as td:
  raw=Path(td)/'source.tar';gz=Path(td)/'source.tar.gz'
  with raw.open('wb') as out:
   p=subprocess.Popen(['git','-C',str(repo),'archive','--format=tar',f'--prefix=source-snapshot/',head,*paths],stdout=out,stderr=subprocess.PIPE,text=True)
   while p.poll() is None:
    controller.heartbeat();time.sleep(5)
   err=p.stderr.read()
   if p.returncode:raise RuntimeError('C25_GIT_ARCHIVE_FAILED:'+err[-2000:])
  import gzip
  filtered=Path(td)/'source.filtered.tar'; lfs_tmp=Path(td)/'lfs'; lfs_tmp.mkdir()
  lfs_objects=[]
  with tarfile.open(raw,'r:') as source_tar,tarfile.open(filtered,'w') as filtered_tar:
   for member in source_tar:
    source_member_name=member.name
    archive_member_name=_snapshot_archive_member_name(source_member_name)
    if archive_member_name is None: continue
    member.name=archive_member_name
    if member.isfile():
     stream=source_tar.extractfile(member)
     if member.size<=1024:
      raw_member=stream.read(); meta=_lfs_pointer_metadata(raw_member)
      if meta:
       relative=source_member_name.removeprefix('source-snapshot/')
       actual=_materialize_lfs_member(repo,relative,raw_member,lfs_tmp,controller)
       member.size=meta['size']
       with actual.open('rb') as actual_stream: filtered_tar.addfile(member,actual_stream)
       lfs_objects.append({'path':relative,'oid':meta['oid'],'size':meta['size'],'sha256':_sha256_path(actual),'verified':True})
      else: filtered_tar.addfile(member,io.BytesIO(raw_member))
     else: filtered_tar.addfile(member,stream)
    else: filtered_tar.addfile(member,None)
  lfs_objects.sort(key=lambda x:x['path'])
  with filtered.open('rb') as src,gz.open('wb') as dst:
   with gzip.GzipFile(fileobj=dst,mode='wb',mtime=0,filename='') as z:
    shutil.copyfileobj(src,z)
  shutil.copy2(gz,archive)
  # Scan the exact source snapshot; public keys are allowed, private key material is not.
  scan=Path(td)/'unpacked';scan.mkdir()
  with tarfile.open(archive,'r:gz') as tf:tf.extractall(scan,filter='data')
  core_info=_verify_luna_core_snapshot(scan)
  private=[]
  for f in scan.rglob('*'):
   if f.is_file() and f.stat().st_size<5_000_000:
    try:data=f.read_bytes()
    except OSError:continue
    if _contains_private_key_material(data,f.suffix):private.append(str(f.relative_to(scan)))
  if private:raise RuntimeError('C25_SOURCE_SNAPSHOT_PRIVATE_KEY_MATERIAL:'+','.join(private[:10]))
  included_paths=paths[:-1]+['luna_core']
  path_mappings=[{'git_path':'cajita-luna-runtime/luna_core','snapshot_path':'luna_core','scope':'METAGENTE_LUNA_PRODUCT_ONLY'}]
  revision={'branch':branch,'source_commit':head,'included_paths':included_paths,
   'source_path_mappings':path_mappings,'product_core_manifest_sha256':core_info['manifest_sha256'],
   'product_core_tree_sha256':core_info['package_tree_sha256'],'product_core_file_count':core_info['file_count'],
   'excluded_paths':['missions/training-alta-resolucion-20261123/s3/reports','LEEME.txt','Louksna.md','cajita-luna-runtime parent runtime'],
   'private_key_material_found':False,'lfs_objects':lfs_objects}
  (archive.parent/'SOURCE_REVISION.json').write_text(json.dumps(revision,sort_keys=True,indent=2)+'\n')
 return {'path':str(archive),'sha256':sha(archive),'size_bytes':archive.stat().st_size,'branch':branch,'commit':head,
  'included_paths':included_paths,'source_path_mappings':path_mappings,'product_core':core_info,
  'lfs_objects':lfs_objects,'private_key_scan':'PASS'}
def verify_manifest(dist:Path,receipt):
 manifest=json.loads((dist/'CANONICAL_PAYLOAD_MANIFEST.json').read_text())
 if manifest.get('source_commit')!=receipt.source_revision:raise RuntimeError('C25_MANIFEST_SOURCE_COMMIT_MISMATCH')
 if manifest.get('payload_archive_sha256')!=receipt.payload_sha256:raise RuntimeError('C25_MANIFEST_PAYLOAD_HASH_MISMATCH')
 if manifest.get('manifest_sha256')!=receipt.manifest_sha256:raise RuntimeError('C25_MANIFEST_SELF_HASH_MISMATCH')
 stage=dist/'canonical-stage';checked=0
 for row in manifest['files']:
  path=stage/row['path']
  if not path.is_file() or sha(path)!=row['sha256']:raise RuntimeError('C25_MANIFEST_FILE_HASH_MISMATCH:'+row['path'])
  checked+=1
 with tarfile.open(dist/'payload.tar.gz','r:gz') as tar:
  names=set(tar.getnames())
  if 'CANONICAL_PAYLOAD_MANIFEST.json' not in names:raise RuntimeError('C25_ARCHIVE_MANIFEST_MISSING')
 return {'manifest_sha256':sha(dist/'CANONICAL_PAYLOAD_MANIFEST.json'),'payload_sha256':sha(dist/'payload.tar.gz'),'files_verified':checked,'file_count':manifest['file_count'],'source_commit':manifest['source_commit']}

def main():
 w.load_app_environment();branch,head=w.assert_branch()
 if branch!=BRANCH:raise RuntimeError('C25_WRONG_BRANCH')
 loaded=w.load();contract_sha=loaded[2];program_sha=loaded[4]
 store,controller=w.open_controller(loaded[5],program_sha)
 task_id=os.environ['CUSTOSZ_TASK_ID'];plan_id=os.environ['CUSTOSZ_PLAN_ID'];plan_sha=os.environ['CUSTOSZ_PLAN_SHA256']
 with store._connect() as db:
  row=db.execute('SELECT state,plan_id,plan_sha256 FROM v12_tasks WHERE campaign_id=? AND task_id=?',(w.CAMPAIGN,task_id)).fetchone()
  if not row or row['state']!='ACTIVE' or row['plan_id']!=plan_id or row['plan_sha256']!=plan_sha:raise RuntimeError('C25_ACTIVE_TASK_BINDING_MISMATCH')
 lease_heartbeat=C25LeaseHeartbeat(store,controller,task_id,plan_id,plan_sha)
 lease_heartbeat.heartbeat()
 tmp_root=Path('/var/lib/custosz/tmp');tmp_root.mkdir(parents=True,exist_ok=True);tempfile.tempdir=str(tmp_root);os.environ['LOUKSNA_BUILD_TMPDIR']=str(tmp_root)
 build_root=tmp_root/f'c25-build-{task_id}'
 shutil.rmtree(build_root,ignore_errors=True)
 # CUSTOSZ runs under a distinct service identity; allow only the exact
 # protected source worktree and the newly-created private build clone.
 run(['git','config','--global','--add','safe.directory',str(REPO)],timeout=30,controller=lease_heartbeat)
 gitdir=run(['git','rev-parse','--git-dir'],cwd=REPO,timeout=30,controller=lease_heartbeat).strip()
 gitdir_path=Path(gitdir)
 if not gitdir_path.is_absolute():gitdir_path=(REPO/gitdir_path).resolve()
 run(['git','config','--global','--add','safe.directory',str(gitdir_path)],timeout=30,controller=lease_heartbeat)
 run(['git','clone','--shared','--no-checkout',str(REPO),str(build_root)],timeout=300,controller=lease_heartbeat)
 run(['git','config','--global','--add','safe.directory',str(build_root)],timeout=30,controller=lease_heartbeat)
 # Do not checkout the complete repository: it would invoke Git LFS smudge for
 # large, out-of-scope objects. The exact source snapshot is created below by
 # git archive from the pinned commit, then only in-scope LFS members are hydrated.
 build_artifact_ignore=shutil.ignore_patterns('__pycache__','*.pyc')
 shutil.copytree(S3/'payload_assets',build_root/'payload_assets',dirs_exist_ok=True,symlinks=True,ignore=build_artifact_ignore)
 shutil.copytree(S3/'installer',build_root/'installer',dirs_exist_ok=True,symlinks=True,ignore=build_artifact_ignore)
 bundle=build_root/'payload_assets/source/louksna-source-snapshot.tar.gz'
 bundle_info=create_source_snapshot(REPO,bundle,branch,head,lease_heartbeat)
 out=Path('/var/lib/custosz/reports/dist');shutil.rmtree(out,ignore_errors=True)
 builder=CanonicalPayloadBuilder(build_root,out,required_assets=REQUIRED,epoch=0,version='0.3.0',architecture='amd64')
 receipt=builder.build(INCLUDE)
 lease_heartbeat.heartbeat()
 manifest_info=verify_manifest(out,receipt)
 subprocess.run(['dpkg-deb','--info',str(out/'LOUKSNA.deb')],check=True,capture_output=True)
 subprocess.run(['sh','-n',str(out/'LOUKSNA.sh')],check=True,capture_output=True)
 subprocess.run(['tar','-tzf',str(out/'payload.tar.gz')],check=True,capture_output=True)
 with tempfile.TemporaryDirectory(prefix='c25-repro-',dir=str(tmp_root)) as td:
  second=CanonicalPayloadBuilder(build_root,Path(td)/'dist',required_assets=REQUIRED,epoch=0,version='0.3.0',architecture='amd64').build(INCLUDE)
  lease_heartbeat.heartbeat()
  parity={k:getattr(receipt,k)==getattr(second,k) for k in ('source_revision','payload_sha256','manifest_sha256','deb_sha256','shell_sha256','file_count')}
  if not all(parity.values()):raise RuntimeError('C25_REPRODUCIBLE_BUILD_PARITY_FAILED:'+json.dumps(parity,sort_keys=True))
 files=['runtime/louksna-agent/installer_builder.py','runtime/custoszv12/c25_live_executor.py','runtime/custoszv12/c26_live_executor.py','runtime/custoszv12/kitty/observer.py','runtime/custoszv12/kitty/custoszv12-c26.session','tests/test_c26_release_validator.py','installer/install-runtime.sh','installer/uninstall-runtime.sh','installer/louksna-custoszv12.service','installer/requirements-runtime.txt','installer/custosz.env.example','installer/source_revision.py']
 source_hashes={x:sha(S3/x) for x in files}
 report={
  'condition_id':'C25','status':'PASS','task_id':task_id,'plan_id':plan_id,'plan_sha256':plan_sha,
  'branch':branch,'source_commit':head,'contract_sha256':contract_sha,'program_sha256':program_sha,
  'source_sha256':source_hashes,'source_snapshot':bundle_info,'manifest':manifest_info,
  'installer_artifacts':{'deb_path':str(out/'LOUKSNA.deb'),'deb_sha256':receipt.deb_sha256,
    'shell_path':str(out/'LOUKSNA.sh'),'shell_sha256':receipt.shell_sha256,
    'payload_archive_sha256':receipt.payload_sha256,'manifest_sha256':receipt.manifest_sha256,
    'file_count':receipt.file_count},
  'deb_installer_build_pass':True,'shell_installer_build_pass':True,
  'canonical_payload_hash_parity':True,'manifest_file_hashes_verified':True,
  'reproducible_build_pass':True,
  'deb_build_verified':True,'shell_build_verified':True,
  'canonical_payload_sha256_matches':True,'manifest_file_hashes_all_match':True,
  'reproducible_second_build_matches':True,
  'reproducibility_comparison':parity,
  'claims':{'DEB_INSTALLER':True,'SHELL_INSTALLER':True,'SINGLE_CANONICAL_PAYLOAD':True,'DETERMINISTIC_BUILD':True},
  'operations':{'installer_builder':'CanonicalPayloadBuilder','source_snapshot':'filtered git archive with exact branch and commit; reports and prohibited docs excluded','install_runtime':'shared idempotent installer entrypoint','private_keys_in_payload':False,'private_key_scan':'PASS'},
  'evidence':{'dist':str(out),'payload_archive_sha256':receipt.payload_sha256,'manifest_file_hashes_verified':manifest_info['files_verified'],'timestamp':w.utc()}}
 out_report=w.OUT/'C25_INSTALLER_PARITY_VALIDATION.json';w.atomic_json(out_report,report)
 print(json.dumps({'status':'PASS','condition_id':'C25','task_id':task_id,'report':str(out_report),'deb_sha256':receipt.deb_sha256,'shell_sha256':receipt.shell_sha256,'payload_sha256':receipt.payload_sha256,'source_bundle_sha256':bundle_info['sha256']},sort_keys=True))
if __name__=='__main__':
 try:main()
 except Exception as exc:
  print(json.dumps({'status':'FAIL','condition_id':'C25','error':f'{type(exc).__name__}:{exc}'},sort_keys=True));raise
