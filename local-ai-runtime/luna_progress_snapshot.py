#!/usr/bin/env python3
"""Read-only Luna progress snapshot using the task queue owner's user session."""
from __future__ import annotations
import json
from pathlib import Path
from luna_supervisor_guard import read_only_snapshot


def main() -> int:
    runtime = Path(__file__).resolve().parent
    queue = runtime / "state" / "queue"
    if queue.is_symlink() or not queue.is_dir():
        print(json.dumps({
            "observation_mode": "READ_ONLY",
            "overall_state": "UNKNOWN",
            "error": "TASK_QUEUE_UNAVAILABLE_OR_UNSAFE",
            "task_progress_percent": None,
        }, ensure_ascii=False, separators=(",", ":")))
        return 2
    try:
        owner_uid = queue.stat().st_uid
        snapshot = read_only_snapshot(queue, owner_uid)
    except Exception as exc:
        snapshot = {
            "observation_mode": "READ_ONLY",
            "overall_state": "UNKNOWN",
            "error": type(exc).__name__,
            "task_progress_percent": None,
        }
    print(json.dumps(snapshot, ensure_ascii=False, separators=(",", ":")))
    return 0 if snapshot.get("queue", {}).get("available") else 2


if __name__ == "__main__":
    raise SystemExit(main())
