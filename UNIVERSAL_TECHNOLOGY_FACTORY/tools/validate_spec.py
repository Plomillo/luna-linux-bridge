#!/usr/bin/env python3
"""Validate structural consistency of the UF V1.0 specification.

Uses only the Python standard library. This validates the specification scaffold;
it does not certify runtime functionality or any production engine.
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def _ids(path: Path, pattern: str) -> list[str]:
    text = path.read_text(encoding="utf-8")
    return re.findall(pattern, text, flags=re.MULTILINE)


def validate() -> list[str]:
    errors: list[str] = []
    manifest_path = ROOT / "uf.manifest.json"
    if not manifest_path.is_file():
        return ["Missing uf.manifest.json"]

    try:
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        return [f"Invalid uf.manifest.json: {exc}"]

    checks = [
        ("AXIOMS.md", r"^- \*\*AX-UF-(\d{4})", 84, "axioms"),
        ("PRODUCT_TAXONOMY.md", r"^\| (F\d{2}) \|", 14, "product families"),
        ("ENGINE_REGISTRY.md", r"^\| (M\d{2}) \|", 27, "engines"),
        ("KNOWLEDGE_DOMAINS.md", r"^\| (D\d{2}) \|", 8, "knowledge domains"),
        ("UNIVERSAL_CONTRACTS.md", r"^\| (C\d{2}) \|", 12, "contracts"),
        ("LIFECYCLE.md", r"^\| (O\d{2}) \|", 5, "lifecycle modalities"),
        ("SPECIFICATION.md", r"^\| (A\d{2}) \|", 13, "root areas"),
    ]
    for filename, pattern, expected, label in checks:
        path = ROOT / filename
        if not path.is_file():
            errors.append(f"Missing {filename}")
            continue
        found = _ids(path, pattern)
        if len(found) != expected:
            errors.append(f"{label}: expected {expected}, found {len(found)}")
        if len(found) != len(set(found)):
            errors.append(f"{label}: duplicate identifiers detected")

    expected_counts = {
        "root_areas": 13,
        "product_families": 14,
        "interdisciplinary_engines": 27,
        "knowledge_domains": 8,
        "universal_contracts": 12,
        "lifecycle_modalities": 5,
        "initial_language_coverage_target": 560,
    }
    architecture = manifest.get("architecture", {})
    for key, expected in expected_counts.items():
        if architecture.get(key) != expected:
            errors.append(f"manifest architecture.{key}: expected {expected}, found {architecture.get(key)!r}")

    certification_status = manifest.get("certification_status")
    if certification_status == "certified":
        # Baseline certification is valid only when the separately pinned G24
        # evidence chain validates. This does not certify the current mission.
        if str(ROOT) not in sys.path:
            sys.path.insert(0, str(ROOT))
        from validate_certification_manifest import validate_manifest

        for error in validate_manifest(manifest):
            errors.append(f"certification evidence: {error}")
    elif certification_status != "not_certified":
        errors.append("certification_status must be not_certified or certified with valid baseline evidence")

    required_files = [
        "README.md", "SPECIFICATION.md", "AXIOMS.md", "PRODUCT_TAXONOMY.md",
        "ENGINE_REGISTRY.md", "KNOWLEDGE_DOMAINS.md", "UNIVERSAL_CONTRACTS.md",
        "LIFECYCLE.md", "GOVERNANCE_AND_ASSURANCE.md", "IMPLEMENTATION_PLAN.md",
        "STATUS.md", "uf.manifest.yaml",
    ]
    for filename in required_files:
        if not (ROOT / filename).is_file():
            errors.append(f"Missing required file: {filename}")

    return errors


def main() -> int:
    errors = validate()
    if errors:
        print("UF SPEC VALIDATION: FAIL")
        for error in errors:
            print(f"- {error}")
        return 1
    print("UF SPEC VALIDATION: PASS")
    print("Validated: 84 axioms, 13 root areas, 14 families, 27 engines,")
    print("8 knowledge domains, 12 contracts, 5 lifecycle modalities, target 560 languages.")
    print("Scope: specification integrity only; no runtime certification implied.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
