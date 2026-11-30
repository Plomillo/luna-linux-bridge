#!/usr/bin/env python3
"""Build a deterministic, dependency-free G23 validator distribution.

The resulting archive is only a transport artifact. Its SHA-256 must be
pinned by the independent G23 evaluator through an out-of-band channel.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import stat
import zipfile
from pathlib import Path

DISTRIBUTION_FILES = (
    "tools/validate_uf_g23_release.py",
    "tools/sign_uf_g23_report.py",
    "tools/verify_github_artifact_attestation.py",
)
ARCHIVE_PREFIX = "uf-g23-validator/"
FIXED_TIME = (2020, 1, 1, 0, 0, 0)


class DistributionError(ValueError):
    """Raised when the validator distribution cannot be built safely."""


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def regular_source(root: Path, relative: str) -> tuple[Path, bytes]:
    path = root / relative
    absolute = Path(os.path.abspath(path))
    for component in (absolute, *absolute.parents):
        if component.is_symlink():
            raise DistributionError(f"source path contains symlink: {component}")
    if not absolute.is_file():
        raise DistributionError(f"required source is not a regular file: {relative}")
    mode = absolute.stat().st_mode
    if not stat.S_ISREG(mode):
        raise DistributionError(f"required source is not regular: {relative}")
    data = absolute.read_bytes()
    if not data:
        raise DistributionError(f"required source is empty: {relative}")
    return absolute, data


def build_distribution(root: Path, output: Path, source_commit: str) -> dict:
    if not isinstance(source_commit, str) or not re.fullmatch(r"[0-9a-f]{40}", source_commit):
        raise DistributionError("source commit must be a lowercase 40-hex Git SHA")
    root = Path(os.path.abspath(root))
    if root.is_symlink() or not root.is_dir():
        raise DistributionError("source root must be a real directory")
    output = Path(os.path.abspath(output))
    for component in (output, *output.parents):
        if component.is_symlink():
            raise DistributionError(f"output path contains symlink: {component}")
    if output.exists():
        raise DistributionError("output already exists; refusing to overwrite an existing artifact")
    if output in (root, *root.parents):
        raise DistributionError("output cannot replace the source root")

    payloads = {}
    for relative in DISTRIBUTION_FILES:
        _, data = regular_source(root, relative)
        payloads[relative] = data

    inventory = {
        "schema_version": "1.0",
        "distribution": "UF-G23-VALIDATOR",
        "source_commit": source_commit,
        "files": [
            {"path": relative, "size": len(data), "sha256": sha256(data)}
            for relative, data in sorted(payloads.items())
        ],
        "private_keys_included": False,
        "candidate_code_included": False,
        "trust_status": "REQUIRES_OUT_OF_BAND_SHA256_PIN",
    }
    inventory_bytes = (json.dumps(inventory, sort_keys=True, ensure_ascii=False,
                                  separators=(",", ":"), allow_nan=False) + "\n").encode("utf-8")
    output.parent.mkdir(parents=True, exist_ok=True)
    temp = output.with_name(output.name + ".tmp")
    if temp.exists() or temp.is_symlink():
        raise DistributionError("temporary output already exists; refusing overwrite")
    try:
        with zipfile.ZipFile(temp, "w", compression=zipfile.ZIP_STORED) as archive:
            entries = {**payloads, "DISTRIBUTION-MANIFEST.json": inventory_bytes}
            for relative, data in sorted(entries.items()):
                name = ARCHIVE_PREFIX + relative if relative != "DISTRIBUTION-MANIFEST.json" else ARCHIVE_PREFIX + relative
                info = zipfile.ZipInfo(name, FIXED_TIME)
                info.compress_type = zipfile.ZIP_STORED
                info.create_system = 3
                info.external_attr = (stat.S_IFREG | 0o644) << 16
                archive.writestr(info, data)
        raw = temp.read_bytes()
        with zipfile.ZipFile(temp, "r") as archive:
            names = archive.namelist()
            expected = sorted(ARCHIVE_PREFIX + item for item in (*DISTRIBUTION_FILES, "DISTRIBUTION-MANIFEST.json"))
            if sorted(names) != expected or len(names) != len(set(names)):
                raise DistributionError("generated distribution inventory mismatch")
            if archive.testzip() is not None:
                raise DistributionError("generated distribution CRC verification failed")
            for relative, data in payloads.items():
                if archive.read(ARCHIVE_PREFIX + relative) != data:
                    raise DistributionError(f"generated distribution readback mismatch: {relative}")
        # Hard-link publication is atomic and refuses an existing destination.
        os.link(temp, output)
        temp.unlink()
    finally:
        if temp.exists():
            temp.unlink()
    return {
        "result": "PASS",
        "distribution": str(output),
        "distribution_sha256": sha256(raw),
        "size_bytes": len(raw),
        "file_count": len(payloads),
        "manifest_sha256": sha256(inventory_bytes),
        "source_commit": source_commit,
        "trust_status": "REQUIRES_OUT_OF_BAND_SHA256_PIN",
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path(__file__).resolve().parents[1])
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--source-commit", required=True)
    args = parser.parse_args()
    try:
        result = build_distribution(args.root, args.output, args.source_commit)
    except (OSError, zipfile.BadZipFile, DistributionError) as exc:
        raise SystemExit(f"G23 distribution build failed: {exc}") from exc
    print(json.dumps(result, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
