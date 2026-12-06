#!/usr/bin/env python3
"""Use the installed local voice bridge and model launcher without provisioning."""
from __future__ import annotations
import argparse, json, sys
from pathlib import Path
from louksna_local_ai_runtime import LocalRuntimeError, discover_local_assets, preflight, run_voice_task

def main(argv=None):
    parser=argparse.ArgumentParser(description=__doc__)
    sub=parser.add_subparsers(dest="command",required=True)
    sub.add_parser("discover",help="Read-only inventory of existing local launchers and model files")
    sub.add_parser("preflight",help="Validate the installed launcher and Spanish female Piper profile")
    run=sub.add_parser("voice",help="Run the installed Omni -> Qwen4 voice-task bridge")
    run.add_argument("--audio",required=True)
    run.add_argument("--workspace",required=True)
    run.add_argument("--prompt",default="Responde en español a mi consulta oral.")
    args=parser.parse_args(argv)
    try:
        if args.command=="discover":
            print(json.dumps(discover_local_assets(),ensure_ascii=False,indent=2)); return 0
        if args.command=="preflight":
            print(json.dumps(preflight(),ensure_ascii=False,indent=2)); return 0
        result=run_voice_task(Path(args.audio).expanduser(),Path(args.workspace).expanduser(),args.prompt)
        print(json.dumps(result,ensure_ascii=False,indent=2)); return 0
    except (LocalRuntimeError,OSError,ValueError) as exc:
        print(json.dumps({"status":"FAIL_CLOSED","error":str(exc),"certification":"NOT_GRANTED"}),file=sys.stderr)
        return 2

if __name__=="__main__":
    raise SystemExit(main())
