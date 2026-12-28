#!/usr/bin/env python3
from pathlib import Path
import sys
REPO=Path(__file__).resolve().parents[5]
PRODUCT=REPO/"cajita-luna-runtime"
if str(PRODUCT) not in sys.path: sys.path.insert(0,str(PRODUCT))
from luna_core.entrypoint import main, verify_installation
if __name__=="__main__": raise SystemExit(main())
