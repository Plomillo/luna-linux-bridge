#!/usr/bin/env python3
from pathlib import Path
import sys
REPO=Path(__file__).resolve().parents[5]
PRODUCT=REPO/"luna_core"
if not (PRODUCT/"manifest.json").is_file(): raise SystemExit("METAGENTE_LUNA_CORE_PACKAGE_MISSING")
if str(REPO) not in sys.path: sys.path.insert(0,str(REPO))
from luna_core.entrypoint import main, verify_installation
if __name__=="__main__": raise SystemExit(main())
