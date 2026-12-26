"""CUSTOSZV10 command entrypoint; legacy V9/V8 commands remain available."""
from __future__ import annotations
import argparse
import json
import sys
from pathlib import Path
from . import ARTIFACT_ID, __version__


def _emit(value: object) -> None:
    print(json.dumps(value, ensure_ascii=False, sort_keys=True, indent=2))


def main() -> int:
    args = sys.argv[1:]
    if args == ["--version"]:
        print(f"{ARTIFACT_ID} {__version__}")
        return 0
    parser = argparse.ArgumentParser(prog="CUSTOSZV10.pyz")
    sub = parser.add_subparsers(dest="command")
    sub.add_parser("status")
    resume = sub.add_parser("github-resume")
    resume.add_argument("--db", type=Path, required=True)
    resume.add_argument("--journal", type=Path)
    resume.add_argument("--max-pages", type=int, default=20)
    if args and args[0] in {"status", "github-resume"}:
        ns = parser.parse_args(args)
        if ns.command == "status":
            _emit({
                "artifact_id": ARTIFACT_ID, "version": __version__,
                "baseline_v9_sha256": "667ceac7d7e59682292c864777ec3e1c228074716dc5dba17fe150e4d826ccf3",
                "baseline_v9_size_bytes": 236326,
                "persistent_worker": "CUSTOSZV10_SINGLE_PROCESS",
                "github_lifecycle": "AVAILABLE",
                "certification": "NOT_GRANTED",
                "operational_authorization": "NOT_GRANTED",
                "canonical_promotion": "NOT_AUTHORIZED",
            })
            return 0
        from .crfu.github_lifecycle import PersistentGitHubMissionRuntime
        runtime = PersistentGitHubMissionRuntime(ns.db, journal_path=ns.journal, max_pages=ns.max_pages)
        result = runtime.resume_pending()
        _emit(result)
        return 0 if result.get("status") == "PASS" else 2
    # Preserve the certified V9/V8 CLI in the same interpreter.
    from custoszv9.cli import main as v9_main
    return int(v9_main())


if __name__ == "__main__":
    raise SystemExit(main())
