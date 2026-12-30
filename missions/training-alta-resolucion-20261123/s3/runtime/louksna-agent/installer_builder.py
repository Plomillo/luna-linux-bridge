"""Deterministic .deb and self-contained .sh builders from one verified payload archive."""
from __future__ import annotations
import hashlib,json,os,pathlib,shutil,stat,subprocess,tarfile,tempfile
from dataclasses import dataclass
from typing import Iterable
EXCLUDED_PARTS={".git","node_modules","__pycache__",".pytest_cache",".mypy_cache",".ruff_cache"}
FORBIDDEN_NAMES={".env",".env.local",".env.production","github-app-private-key.pem","github-app-webhook.secret"}
@dataclass(frozen=True)
class BuildReceipt:
 payload_sha256:str;manifest_sha256:str;deb_sha256:str;shell_sha256:str;source_revision:str;file_count:int;payload_bytes:int
 def as_dict(self):return self.__dict__.copy()
class CanonicalPayloadBuilder:
 def __init__(self,repo_root,output_dir,*,required_assets:Iterable[str],epoch:int=0,version="0.3.0",architecture="amd64"):
  self.root=pathlib.Path(repo_root).resolve();self.out=pathlib.Path(output_dir).resolve()
  self.required=tuple(required_assets);self.epoch=epoch;self.version=version;self.arch=architecture
  if architecture not in {"amd64","arm64"} or epoch<0:raise ValueError("CANONICAL_BUILD_METADATA_INVALID")
 def _inventory(self,include):
  rows=[]
  for rel in include:
   p=self.root/rel
   if not p.exists():raise FileNotFoundError("CANONICAL_PAYLOAD_REQUIRED_ASSET_MISSING:"+rel)
   candidates=[p] if p.is_file() else sorted(x for x in p.rglob("*") if x.is_file())
   for f in candidates:
    if f.is_symlink():raise ValueError("CANONICAL_PAYLOAD_SYMLINK_FORBIDDEN")
    if any(x in EXCLUDED_PARTS for x in f.parts) or f.name in FORBIDDEN_NAMES or f.suffix in {".p8",".key",".ppk"}:
     raise PermissionError("CANONICAL_PAYLOAD_SECRET_OR_BUILD_ARTIFACT_EXCLUDED:"+f.name)
    if f.suffix==".pem" and b"PRIVATE KEY" in f.read_bytes()[:2048]:
     raise PermissionError("CANONICAL_PAYLOAD_PRIVATE_KEY_FORBIDDEN:"+f.name)
    if f.stat().st_size>2_000_000_000:raise ValueError("CANONICAL_PAYLOAD_FILE_TOO_LARGE")
    rows.append((f,f.relative_to(self.root).as_posix()))
  unique={x[1]:x[0] for x in rows}
  return [(unique[k],k) for k in sorted(unique)]
 def _git(self,*args):return subprocess.check_output(["git","-C",str(self.root),*args],text=True).strip()
 @staticmethod
 def _sha(path):return hashlib.sha256(pathlib.Path(path).read_bytes()).hexdigest()
 def build(self,include:Iterable[str])->BuildReceipt:
  self.out.mkdir(parents=True,exist_ok=True);rows=self._inventory(include)
  if not rows:raise RuntimeError("CANONICAL_PAYLOAD_EMPTY")
  present={rel for _,rel in rows};missing=sorted(set(self.required)-present)
  if missing:raise FileNotFoundError("CANONICAL_PAYLOAD_REQUIRED_ASSET_NOT_INCLUDED:"+",".join(missing))
  branch=self._git("branch","--show-current");commit=self._git("rev-parse","HEAD")
  if branch!="work/c05-v4-d15-control-repair-20261202":raise RuntimeError("CANONICAL_PAYLOAD_BRANCH_MISMATCH")
  files=[{"path":rel,"size":p.stat().st_size,"sha256":self._sha(p),"mode":0o755 if p.stat().st_mode&0o111 else 0o644} for p,rel in rows]
  manifest={"schema":"louksna.canonical-payload.v1","version":self.version,"architecture":self.arch,"source_branch":branch,
    "source_commit":commit,"source_date_epoch":self.epoch,"file_count":len(files),"required_assets":sorted(self.required),"files":files}
  raw=json.dumps(manifest,sort_keys=True,separators=(",",":"),ensure_ascii=False).encode()
  stage=self.out/"canonical-stage"
  if stage.exists():shutil.rmtree(stage)
  stage.mkdir(mode=0o755)
  for p,rel in rows:
   dest=stage/rel;dest.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(p,dest);os.chmod(dest,0o755 if p.stat().st_mode&0o111 else 0o644)
  (stage/"CANONICAL_PAYLOAD_MANIFEST.json").write_bytes(raw)
  with (self.out/"payload.tar.gz").open("wb") as rawfile:
   import gzip
   with gzip.GzipFile(filename="",mode="wb",fileobj=rawfile,mtime=0,compresslevel=9) as gz:
    with tarfile.open(fileobj=gz,mode="w|") as tar:
     for item in sorted(stage.rglob("*")):
      arc=item.relative_to(stage).as_posix();info=tar.gettarinfo(str(item),arcname=arc)
      info.uid=0;info.gid=0;info.uname="root";info.gname="root";info.mtime=self.epoch
      if item.is_dir():info.mode=0o755;tar.addfile(info)
      else:
       info.mode=0o755 if item.stat().st_mode&0o111 else 0o644
       with item.open("rb") as f:tar.addfile(info,f)
  payload=self.out/"payload.tar.gz";payload_sha=self._sha(payload)
  manifest_full={**manifest,"payload_archive_sha256":payload_sha,"manifest_sha256":hashlib.sha256(raw).hexdigest()}
  (self.out/"CANONICAL_PAYLOAD_MANIFEST.json").write_text(json.dumps(manifest_full,sort_keys=True,indent=2)+"\n")
  self._build_deb(payload,payload_sha);self._build_shell(payload,payload_sha)
  return BuildReceipt(payload_sha,hashlib.sha256(raw).hexdigest(),self._sha(self.out/"LOUKSNA.deb"),self._sha(self.out/"LOUKSNA.sh"),commit,len(rows),payload.stat().st_size)
 def _build_deb(self,payload,payload_sha):
  if not shutil.which("dpkg-deb"):raise RuntimeError("DPKG_DEB_REQUIRED")
  with tempfile.TemporaryDirectory(prefix="louksna-deb-",dir=os.environ.get("LOUKSNA_BUILD_TMPDIR","/var/lib/custosz/tmp")) as td:
   root=pathlib.Path(td)/"root";(root/"DEBIAN").mkdir(parents=True);(root/"usr/share/louksna").mkdir(parents=True)
   # The hardened V12 systemd unit sets UMask=0077. Debian requires
   # DEBIAN/ to be 0755..0775 and package payload directories readable.
   for directory in (root,root/"DEBIAN",root/"usr",root/"usr/share",root/"usr/share/louksna"):
    os.chmod(directory,0o755)
   shutil.copyfile(payload,root/"usr/share/louksna/payload.tar.gz")
   os.chmod(root/"usr/share/louksna/payload.tar.gz",0o644)
   (root/"usr/share/louksna/payload.sha256").write_text(payload_sha+"  payload.tar.gz\n")
   os.chmod(root/"usr/share/louksna/payload.sha256",0o644)
   (root/"DEBIAN/control").write_text(f"""Package: louksna
Version: {self.version}
Section: utils
Priority: optional
Architecture: {self.arch}
Maintainer: LOUKSNA Project
Description: METAGENTE LUNA persistent local runtime
Depends: python3, python3-venv, python3-pip, systemd, ca-certificates, curl, git, sudo, libwebkit2gtk-4.1-0, libgtk-3-0t64, libayatana-appindicator3-1, librsvg2-2, libasound2t64, alsa-utils, ffmpeg, libopenblas0, libgomp1, libstdc++6, dbus-user-session, pipewire, wireplumber, xwayland, desktop-file-utils, gstreamer1.0-plugins-base, gstreamer1.0-plugins-good, kitty, sqlite3
""")
   os.chmod(root/"DEBIAN/control",0o644)
   (root/"DEBIAN/postinst").write_text("""#!/bin/sh
set -eu
mkdir -p /opt/louksna
(
  cd /usr/share/louksna
  sha256sum -c payload.sha256
)
tar -xzf /usr/share/louksna/payload.tar.gz -C /opt/louksna
if [ -x /opt/louksna/installer/install-runtime.sh ]; then /bin/sh /opt/louksna/installer/install-runtime.sh --dpkg-postinst; fi
systemctl daemon-reload || true
exit 0
""");os.chmod(root/"DEBIAN/postinst",0o755)
   (root/"DEBIAN/prerm").write_text("""#!/bin/sh
set -eu
systemctl disable --now louksna-custoszv12.service 2>/dev/null || true
exit 0
""");os.chmod(root/"DEBIAN/prerm",0o755)
   (root/"DEBIAN/postrm").write_text("""#!/bin/sh
set -eu
if [ "$1" = purge ]; then
  [ ! -x /opt/louksna/installer/uninstall-runtime.sh ] || /bin/sh /opt/louksna/installer/uninstall-runtime.sh || true
  rm -rf /opt/louksna
fi
systemctl daemon-reload || true
exit 0
""");os.chmod(root/"DEBIAN/postrm",0o755)
   for item in sorted(root.rglob("*"),reverse=True):
    os.utime(item,(self.epoch,self.epoch),follow_symlinks=False)
   os.utime(root,(self.epoch,self.epoch),follow_symlinks=False)
   target=self.out/"LOUKSNA.deb"
   if target.exists():target.unlink()
   try:
    subprocess.run(["dpkg-deb","-Zgzip","-z6","--build","--root-owner-group",str(root),str(target)],check=True,capture_output=True,text=True,env={**os.environ,"SOURCE_DATE_EPOCH":str(self.epoch)})
   except subprocess.CalledProcessError as exc:
    detail=(exc.stdout or "")+"\n"+(exc.stderr or "")
    raise RuntimeError("CANONICAL_DEB_BUILD_FAILED:"+detail[-4000:]) from exc
 def _build_shell(self,payload,payload_sha):
  import base64
  header="""#!/bin/sh
set -eu
PAYLOAD_SHA256='__PAYLOAD_SHA__'
if [ "${1:-}" = "--uninstall" ]; then
  if [ "$(id -u)" -ne 0 ]; then exec sudo "$0" --uninstall; fi
  [ ! -x /opt/louksna/installer/uninstall-runtime.sh ] || /bin/sh /opt/louksna/installer/uninstall-runtime.sh || true
  rm -rf /opt/louksna
  systemctl daemon-reload || true
  exit 0
fi
if [ "${1:-}" = "--update" ]; then
  [ "$#" -eq 1 ] || { echo 'LOUKSNA_UPDATE_INVALID_ARGUMENTS' >&2; exit 22; }
elif [ "${1:-}" != "" ]; then
  echo "LOUKSNA_INSTALLER_INVALID_OPTION:$1" >&2
  exit 23
fi
if [ "$(id -u)" -ne 0 ]; then exec sudo "$0" "$@"; fi
if [ "$(dpkg --print-architecture)" != "amd64" ] && [ "$(dpkg --print-architecture)" != "arm64" ]; then echo 'Arquitectura no compatible' >&2; exit 20; fi
command -v tar >/dev/null && command -v gzip >/dev/null && command -v sha256sum >/dev/null
TMP=$(mktemp -d); trap 'rm -rf "$TMP"' EXIT HUP INT TERM
awk 'found {print} /^__LOUKSNA_PAYLOAD__$/ {found=1}' "$0" | base64 -d > "$TMP/payload.tar.gz"
printf '%s  %s\n' "$PAYLOAD_SHA256" "$TMP/payload.tar.gz" | sha256sum -c -
mkdir -p /opt/louksna
tar -xzf "$TMP/payload.tar.gz" -C /opt/louksna
if [ -x /opt/louksna/installer/install-runtime.sh ]; then /bin/sh /opt/louksna/installer/install-runtime.sh; fi
systemctl daemon-reload || true
echo 'LOUKSNA instalado. Los datos de usuario permanecen fuera de /opt/louksna.'
exit 0
__LOUKSNA_PAYLOAD__
"""
  target=self.out/"LOUKSNA.sh"
  with target.open("wb") as dst:
   dst.write(header.replace("__PAYLOAD_SHA__",payload_sha).encode("utf-8"))
   with payload.open("rb") as src:base64.encode(src,dst)
  os.chmod(target,0o755)
