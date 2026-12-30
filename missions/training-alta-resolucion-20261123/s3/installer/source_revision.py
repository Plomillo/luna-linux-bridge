#!/usr/bin/env python3
"""Verify byte-exact SOURCE_REVISION metadata against the canonical installer manifest."""
from __future__ import annotations
import argparse
import hashlib
import json
import pathlib
import re

def verify_source_revision(payload_path, installed_path, manifest_path):
    payload=pathlib.Path(payload_path)
    installed=pathlib.Path(installed_path)
    manifest_file=pathlib.Path(manifest_path)
    payload_bytes=payload.read_bytes()
    installed_bytes=installed.read_bytes()
    if payload_bytes != installed_bytes:
        raise ValueError("SOURCE_REVISION_INSTALLED_BYTES_MISMATCH")
    revision=json.loads(installed_bytes)
    manifest=json.loads(manifest_file.read_text(encoding="utf-8"))
    branch=revision.get("branch")
    commit=revision.get("source_commit")
    if not isinstance(branch,str) or not branch:
        raise ValueError("SOURCE_REVISION_BRANCH_MISSING")
    if not isinstance(commit,str) or not re.fullmatch(r"[0-9a-f]{40}",commit):
        raise ValueError("SOURCE_REVISION_COMMIT_INVALID")
    if branch != manifest.get("source_branch"):
        raise ValueError("SOURCE_REVISION_BRANCH_MANIFEST_MISMATCH")
    if commit != manifest.get("source_commit"):
        raise ValueError("SOURCE_REVISION_COMMIT_MANIFEST_MISMATCH")
    if revision.get("private_key_material_found") is not False:
        raise ValueError("SOURCE_REVISION_PRIVATE_KEY_SCAN_NOT_PASS")
    rows=manifest.get("files")
    if not isinstance(rows,list):
        raise ValueError("SOURCE_REVISION_MANIFEST_FILES_INVALID")
    row=next((x for x in rows if x.get("path")=="payload_assets/source/SOURCE_REVISION.json"),None)
    digest=hashlib.sha256(installed_bytes).hexdigest()
    if not row or row.get("sha256") != digest or row.get("size") != len(installed_bytes):
        raise ValueError("SOURCE_REVISION_PAYLOAD_MANIFEST_HASH_MISMATCH")
    return {"status":"PASS","branch":branch,"source_commit":commit,
            "source_revision_sha256":digest,"source_revision_bytes":len(installed_bytes)}

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("payload")
    parser.add_argument("installed")
    parser.add_argument("manifest")
    args=parser.parse_args()
    print(json.dumps(verify_source_revision(args.payload,args.installed,args.manifest),sort_keys=True))

if __name__=="__main__":
    main()
