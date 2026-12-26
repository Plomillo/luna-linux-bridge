"""CUSTOSZ V12 command-line entry point."""
from __future__ import annotations
import json, sys
from importlib.resources import files
from custoszv11.crfu.durable_store import DurableMissionStore
from . import ARTIFACT_ID, __version__
from .campaign_runtime import StartupService

def main(argv=None) -> int:
    args=list(sys.argv[1:] if argv is None else argv)
    if args==["--version"]:
        print(f"{ARTIFACT_ID} {__version__}"); return 0
    if args==["status"]:
        manifest=json.loads(files("custoszv12").joinpath("data/build_manifest.json").read_text(encoding="utf-8"))
        print(json.dumps({"artifact_id":ARTIFACT_ID,"version":__version__,
            "parent_v11_sha256":manifest["parent"]["package_sha256"],
            "campaign_components":manifest["components"],"operational_authorization":"NOT_GRANTED",
            "canonical_promotion":"NOT_AUTHORIZED","certification":"NOT_GRANTED"},sort_keys=True,indent=2))
        return 0
    if len(args)==2 and args[0]=="verify-db":
        result=DurableMissionStore(args[1]).verify_integrity()
        print(json.dumps(result,sort_keys=True,indent=2)); return 0 if result.get("status")=="PASS" else 2
    if len(args)==3 and args[0]=="recover-on-startup":
        report=StartupService(DurableMissionStore(args[1])).recover_on_startup(args[2])
        print(json.dumps(report,sort_keys=True,indent=2)); return 0 if report.get("status")=="PASS" else 2
    print("usage: CUSTOSZV12.pyz [--version|status|verify-db DATABASE|recover-on-startup DATABASE CAMPAIGN_ID]",file=sys.stderr)
    return 2

if __name__=="__main__":
    raise SystemExit(main())
