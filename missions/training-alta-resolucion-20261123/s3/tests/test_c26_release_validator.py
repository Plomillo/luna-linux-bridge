import pathlib,sys
import pytest
sys.path.insert(0,str(pathlib.Path(__file__).resolve().parents[1]/"runtime"/"louksna-agent"))
from release_validator import IndependentReleaseValidator
def test_c26_requires_two_independent_native_wayland_clean_installations(tmp_path):
 for n in ("deb","sh","manifest"): (tmp_path/n).write_text(n)
 v=IndependentReleaseValidator(deb_path=tmp_path/"deb",shell_path=tmp_path/"sh",manifest_path=tmp_path/"manifest")
 missing=v.validate_report({})
 assert missing["status"]=="BLOCKED"
 report={"clean_vm_installations":{k:{"state":"PASS","target_os":"Debian GNU/Linux 13","desktop":"KDE Plasma","display_protocol":"Wayland","native_wayland":True} for k in ("deb","shell")},
   "functional_parity":True,"independent_environments":True}
 assert v.validate_report(report)["status"]=="PASS"
 report["clean_vm_installations"]["shell"]["display_protocol"]="X11"
 assert v.validate_report(report)["status"]=="BLOCKED"
def test_c26_no_qemu_media_means_no_installs(tmp_path):
 for n in ("deb","sh","manifest"): (tmp_path/n).write_text(n)
 v=IndependentReleaseValidator(deb_path=tmp_path/"deb",shell_path=tmp_path/"sh",manifest_path=tmp_path/"manifest")
 vm=v.inspect_virtualization()
 assert vm["clean_vm_installations"]["deb"]["state"]=="NOT_RUN" and vm["native_wayland_verified"] is False
