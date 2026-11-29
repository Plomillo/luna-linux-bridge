#!/usr/bin/env python3
"""Run M01 semantic acceptance in a fresh process and enforce the 256 MiB RSS ceiling."""
from __future__ import annotations

import json
import resource
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from UNIVERSAL_TECHNOLOGY_FACTORY.runtime.semantic_classifier import classify_request


def main() -> int:
    result = classify_request("Build a Linux initramfs")
    peak_rss_bytes = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss * 1024
    report = {
        "classification_status": result["classification_status"],
        "intent": result["intent_candidates"][0]["category"],
        "family": result["family_candidates"][0]["category"],
        "joint_validation_accuracy": result["semantic_model"]["validation_metrics"]["joint_accuracy"],
        "intent_validation_coverage": result["semantic_model"]["validation_metrics"]["intent_coverage"],
        "family_validation_coverage": result["semantic_model"]["validation_metrics"]["family_coverage"],
        "peak_rss_bytes": peak_rss_bytes,
        "memory_limit_bytes": 256 * 1024 * 1024,
        "artifact_sha256": result["semantic_model"]["artifact_sha256"],
        "corpus_sha256": result["semantic_model"]["corpus_sha256"],
    }
    print(json.dumps(report, sort_keys=True))
    if result["classification_status"] != "SEMANTIC_CLASSIFIED":
        raise SystemExit("M01 semantic acceptance request was not classified")
    if result["intent_candidates"][0]["category"] != "CREATE" or result["family_candidates"][0]["category"] != "F01":
        raise SystemExit("M01 semantic acceptance selected the wrong intent or family")
    if peak_rss_bytes > 256 * 1024 * 1024:
        raise SystemExit(f"M01 peak RSS exceeds the 256 MiB memory ceiling: {peak_rss_bytes}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
