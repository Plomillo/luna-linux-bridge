"""Standalone command-line entry point for each UF engine M01-M27.

Input is one JSON request on stdin or --input. The caller must provide an
explicit mission-scoped authorization; this CLI never manufactures approval.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

from .engine_execution import EngineExecutionError, execute_engine
from .engine_runtime import ENGINE_SPECS

ENGINE_IDS = tuple(sorted(ENGINE_SPECS))


def run_engine_request(engine_id: str, request: Any) -> dict[str, Any]:
    """Execute exactly one independently selected engine from a JSON request."""
    if not isinstance(engine_id, str) or engine_id not in ENGINE_SPECS:
        raise EngineExecutionError(f"unknown engine identifier: {engine_id!r}")
    if not isinstance(request, dict):
        raise EngineExecutionError("request must be a JSON object")
    required = {"mission_id", "payload", "authorization"}
    missing = sorted(required - set(request))
    extra = sorted(set(request) - required)
    if missing:
        raise EngineExecutionError(f"request is missing fields: {', '.join(missing)}")
    if extra:
        raise EngineExecutionError(f"request contains unsupported fields: {', '.join(extra)}")
    return execute_engine(
        engine_id,
        request["mission_id"],
        request["payload"],
        request["authorization"],
    )


def _read_request(path: str | None) -> Any:
    raw = Path(path).read_text(encoding="utf-8") if path else sys.stdin.read()
    try:
        return json.loads(raw)
    except json.JSONDecodeError as exc:
        raise EngineExecutionError(
            f"invalid JSON at line {exc.lineno}, column {exc.colno}: {exc.msg}"
        ) from exc


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="uf-engine",
        description="Run one bounded UF engine independently (M01-M27).",
    )
    parser.add_argument("engine_id", nargs="?", choices=ENGINE_IDS)
    parser.add_argument("--input", help="JSON request file; stdin is used when omitted")
    parser.add_argument("--list", action="store_true", help="list registered engine IDs")
    parser.add_argument("--pretty", action="store_true", help="indent JSON output")
    args = parser.parse_args(argv)

    if args.list:
        if args.engine_id or args.input:
            parser.error("--list cannot be combined with an engine ID or --input")
        print(json.dumps({"engines": list(ENGINE_IDS)}, separators=(",", ":")))
        return 0
    if not args.engine_id:
        parser.error("an engine ID is required unless --list is used")

    try:
        receipt = run_engine_request(args.engine_id, _read_request(args.input))
    except (EngineExecutionError, OSError) as exc:
        print(json.dumps({"status": "ERROR", "engine_id": args.engine_id, "error": str(exc)}),
              file=sys.stderr)
        return 2

    print(json.dumps(receipt, ensure_ascii=False, sort_keys=True,
                     indent=2 if args.pretty else None,
                     separators=None if args.pretty else (",", ":")))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
