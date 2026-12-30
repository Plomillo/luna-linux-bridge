"""Independent-release evidence validator; never substitutes host/X11 for clean Wayland VMs."""
from __future__ import annotations
import errno,hashlib,json,os,pathlib,shutil
def detect_qemu_accelerator():
 device=pathlib.Path("/dev/kvm")
 present=device.exists()
 if not present:
  return {"accelerator":"tcg","kvm_device_present":False,"kvm_accessible":False,
    "accelerator_reason":"KVM_DEVICE_MISSING_TCG_FALLBACK"}
 try:
  fd=os.open(str(device),os.O_RDWR|os.O_CLOEXEC)
 except OSError as exc:
  reason="KVM_ACCESS_DENIED" if exc.errno in (errno.EACCES,errno.EPERM) else "KVM_OPEN_FAILED"
  return {"accelerator":"tcg","kvm_device_present":True,"kvm_accessible":False,
    "accelerator_reason":reason+":"+str(exc.errno)}
 os.close(fd)
 return {"accelerator":"kvm","kvm_device_present":True,"kvm_accessible":True,
  "accelerator_reason":None}


class IndependentReleaseValidator:
 def __init__(self,*,deb_path,shell_path,manifest_path,required_os="Debian GNU/Linux 13"):
  self.deb=pathlib.Path(deb_path);self.sh=pathlib.Path(shell_path);self.manifest=pathlib.Path(manifest_path);self.os=required_os
 def inspect_build(self):
  if not all(p.is_file() for p in (self.deb,self.sh,self.manifest)):raise FileNotFoundError("FINAL_INSTALLER_ARTIFACT_MISSING")
  m=json.loads(self.manifest.read_text());sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
  return {"deb_sha256":sha(self.deb),"shell_sha256":sha(self.sh),"payload_sha256":m.get("payload_archive_sha256"),
    "source_commit":m.get("source_commit"),"file_count":m.get("file_count"),"common_payload_declared":bool(m.get("payload_archive_sha256") and m.get("file_count",0)>0)}
 def inspect_virtualization(self,iso_path=None):
  qemu=shutil.which("qemu-system-x86_64");img=shutil.which("qemu-img")
  accel=detect_qemu_accelerator();iso=pathlib.Path(iso_path) if iso_path else None
  media=bool(iso and iso.is_file() and iso.stat().st_size>100_000_000)
  return {"qemu_available":bool(qemu),"qemu_img_available":bool(img),
    "kvm_available":accel["kvm_accessible"],"kvm_device_present":accel["kvm_device_present"],
    "kvm_accessible":accel["kvm_accessible"],"accelerator":accel["accelerator"],
    "accelerator_reason":accel["accelerator_reason"],
    "debian13_install_media_available":media,"media_path":str(iso) if media else None,
    "clean_vm_installations":{"deb":{"state":"NOT_RUN"},"shell":{"state":"NOT_RUN"}},
    "native_wayland_verified":False,"x11_substitution_used":False}
 def validate_report(self,report):
  ok=True;installs=report.get("clean_vm_installations",{})
  for kind in ("deb","shell"):
   x=installs.get(kind,{})
   ok=ok and x.get("state")=="PASS" and x.get("target_os")==self.os and x.get("desktop")=="KDE Plasma" and x.get("display_protocol")=="Wayland" and x.get("native_wayland") is True
  ok=ok and report.get("functional_parity") is True and report.get("independent_environments") is True
  virtual=report.get("virtualization",{})
  selected=virtual.get("accelerator")
  used=virtual.get("qemu_instance_accelerators",[])
  ok=ok and selected in {"kvm","tcg"} and virtual.get("accelerator_used")==selected
  ok=ok and isinstance(used,list) and len(used)>0 and all(x==selected for x in used)
  ok=ok and virtual.get("x11_substitution_used") is False
  return {"status":"PASS" if ok else "BLOCKED","condition_id":"C26",
    "reason":None if ok else "TWO_CLEAN_DEBIAN13_KDE_NATIVE_WAYLAND_INSTALLATIONS_NOT_EVIDENCED"}
