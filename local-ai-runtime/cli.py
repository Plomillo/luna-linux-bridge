#!/usr/bin/env python3
"""Standalone local Qwen3-Omni/Qwen4/Piper commands; independent of other application routers."""
from __future__ import annotations
import argparse, hashlib, json, sys
from pathlib import Path
from louksna_local_ai_runtime import LocalModelRuntime, LocalRuntimeError, discover_local_assets, load_config

def main(argv=None):
    parser=argparse.ArgumentParser(description=__doc__)
    sub=parser.add_subparsers(dest="command",required=True)
    sub.add_parser("discover",help="Read-only inventory of preinstalled local assets")
    sub.add_parser("preflight",help="Validate explicit local executable/model/voice configuration")
    run=sub.add_parser("run",help="Run local Omni -> Qwen4 -> Piper pipeline")
    run.add_argument("--request-json",required=True)
    run.add_argument("--output-wav",required=True)
    args=parser.parse_args(argv)
    try:
        if args.command=="discover":
            print(json.dumps(discover_local_assets(),ensure_ascii=False,indent=2)); return 0
        config=load_config()
        if args.command=="preflight":
            print(json.dumps({"status":"PREFLIGHT_PASS","omni_model":str(config.omni.model),
              "qwen4_model":str(config.qwen4.model),"piper_model":str(config.piper_model),
              "piper_language":"Spanish","piper_gender":"female",
              "resource_enforcement":"NOT_ESTABLISHED"},ensure_ascii=False,indent=2)); return 0
        request_path=Path(args.request_json).expanduser()
        output_path=Path(args.output_wav).expanduser()
        if not request_path.is_absolute() or not request_path.is_file() or request_path.is_symlink():
            raise LocalRuntimeError("REQUEST_FILE_MUST_EXIST_AS_ABSOLUTE_NON_SYMLINK")
        if not output_path.is_absolute():
            raise LocalRuntimeError("OUTPUT_PATH_MUST_BE_ABSOLUTE")
        payload=json.loads(request_path.read_text(encoding="utf-8"))
        if not isinstance(payload,dict) or set(payload)!={"messages","task"}:
            raise LocalRuntimeError("REQUEST_SCHEMA_MUST_CONTAIN_EXACTLY_MESSAGES_AND_TASK")
        runtime=LocalModelRuntime(config)
        try:
            answer=runtime.converse_and_handoff(payload["messages"],qwen4_task=payload["task"])
            runtime.speak_spanish_female(answer,output_path)
        finally:
            runtime.close()
        digest=hashlib.sha256(output_path.read_bytes()).hexdigest()
        print(json.dumps({"status":"EXECUTION_COMPLETED","output_wav":str(output_path),
          "output_bytes":output_path.stat().st_size,"output_sha256":digest,
          "inference_network_policy":"LOOPBACK_ONLY_NO_CLOUD_FALLBACK"},indent=2))
        return 0
    except (LocalRuntimeError,OSError,ValueError,json.JSONDecodeError) as exc:
        print(json.dumps({"status":"FAIL_CLOSED","error":str(exc),"certification":"NOT_GRANTED"}),file=sys.stderr)
        return 2

if __name__=="__main__":
    raise SystemExit(main())
