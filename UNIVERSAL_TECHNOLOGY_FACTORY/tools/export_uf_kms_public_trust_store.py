#!/usr/bin/env python3
"""Export a canonical public-only RSA trust store from an AWS KMS key."""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

try:
    from tools.uf_kms_rsa_signing import kms_public_key
except ModuleNotFoundError:
    from uf_kms_rsa_signing import kms_public_key


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--kms-key-id", required=True)
    parser.add_argument("--key-id", required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    public_key, _ = kms_public_key(args.kms_key_id)
    trust_store = {args.key_id: public_key}
    raw = (json.dumps(trust_store, sort_keys=True, separators=(",", ":")) + "\n").encode("utf-8")
    if args.out.exists() or args.out.is_symlink():
        raise SystemExit("refusing to overwrite an existing trust-store file")
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_bytes(raw)
    print(json.dumps({
        "result": "PASS",
        "key_id": args.key_id,
        "trust_store_sha256": hashlib.sha256(raw).hexdigest(),
        "private_key_exported": False,
        "output": str(args.out),
    }, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
