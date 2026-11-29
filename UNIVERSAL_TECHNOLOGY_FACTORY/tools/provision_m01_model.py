#!/usr/bin/env python3
"""Provision the pinned, quantized multilingual E5 model used by UF M01."""
from __future__ import annotations

import argparse
import hashlib
import shutil
from pathlib import Path

from huggingface_hub import hf_hub_download

REPOSITORY = "deepfile/multilingual-e5-small-onnx-qint8"
REVISION = "953f3cb"
FILES = {
    "onnx/model_quint8_avx2.onnx": "7486bedf9a52c6bab73586272c5bdc866ac077a77d6aac4ff1d8f3bdb02c7610",
    "tokenizer.json": "cd98e5698b201ba914efb8c18b6709fa8735ab71dcad8d2b431e52e8bf68d932",
}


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
    for relative, expected in FILES.items():
        cached = Path(hf_hub_download(
            repo_id=REPOSITORY,
            filename=relative,
            revision=REVISION,
        ))
        actual = sha256(cached)
        if actual != expected:
            raise SystemExit(f"SHA-256 mismatch for {relative}: {actual}")
        target = destination / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(cached, target)
        if sha256(target) != expected:
            raise SystemExit(f"copied model asset failed SHA-256 verification: {relative}")
    # Tokenizer metadata is pinned by the immutable repository revision.
    for relative in ("config.json", "tokenizer_config.json", "special_tokens_map.json"):
        cached = Path(hf_hub_download(
            repo_id=REPOSITORY,
            filename=relative,
            revision=REVISION,
        ))
        target = destination / relative
        shutil.copyfile(cached, target)
    print(f"UF M01 model provisioned and hash-verified: {destination}")
    print(f"model_sha256={FILES['onnx/model_quint8_avx2.onnx']}")
    print(f"tokenizer_sha256={FILES['tokenizer.json']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
