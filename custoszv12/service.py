"""Boot-time recovery inventory for CUSTOSZ V12."""
from __future__ import annotations
import json, os, sys
from custoszv11.crfu.durable_store import DurableMissionStore
from .campaign_runtime import StartupService

def main() -> int:
    database=os.environ.get("CUSTOSZ_DATABASE")
    campaign=os.environ.get("CUSTOSZ_CAMPAIGN_ID")
    if not database or not campaign:
        print("CUSTOSZ_DATABASE_AND_CUSTOSZ_CAMPAIGN_ID_REQUIRED",file=sys.stderr)
        return 2
    report=StartupService(DurableMissionStore(database)).recover_on_startup(campaign)
    print(json.dumps(report,sort_keys=True,indent=2))
    return 0 if report.get("status")=="PASS" else 2

if __name__=="__main__":
    raise SystemExit(main())
