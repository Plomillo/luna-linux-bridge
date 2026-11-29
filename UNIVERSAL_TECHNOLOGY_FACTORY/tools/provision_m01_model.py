#!/usr/bin/env python3
"""Provision the pinned hs-embed-1 multilingual ONNX model for UF M01."""
from __future__ import annotations

import argparse
import hashlib
import json
import shutil
from pathlib import Path

from huggingface_hub import hf_hub_download

REPOSITORY = "hindsight-ai/hs-embed-1"
REVISION = "3164caa"
MODEL_FILE = "onnx/model.onnx"
TOKENIZER_FILE = "tokenizer.json"
MODEL_SHA256 = "ad880bb19889113774d139ca02c20d4eeda936ebefb3e0d647492b20968ce432"


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--model-dir", type=Path, required=True)
    args = parser.parse_args()
    destination = args.model_dir.expanduser().resolve()
    destination.mkdir(parents=True, exist_ok=True)
    files = {}
    for relative in (MODEL_FILE, TOKENIZER_FILE, "config.json", "tokenizer_config.json"):
        cached = Path(hf_hub_download(
            repo_id=REPOSITORY,
            filename=relative,
            revision=REVISION,
        ))
        target = destination / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(cached, target)
        files[relative] = {
            "sha256": sha256(target),
            "size_bytes": target.stat().st_size,
        }
    if files[MODEL_FILE]["sha256"] != MODEL_SHA256:
        raise SystemExit(
            f"ONNX model SHA-256 mismatch: {files[MODEL_FILE]['sha256']}"
        )
    manifest = {
        "repository": REPOSITORY,
        "revision": REVISION,
        "files": files,
    }
    manifest_path = destination / "model_manifest.json"
    manifest_path.write_text(json.dumps(manifest, sort_keys=True, indent=2) + "\n", encoding="utf-8")
    print(f"UF M01 model provisioned: {destination}")
    print(json.dumps(manifest, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
