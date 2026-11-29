#!/usr/bin/env python3
"""Package the exact UF manifest and 24 raw reports for independent G23 review."""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import stat
import zipfile
from pathlib import Path

REPORTS = [
    "uf-m01-semantic-acceptance.json",
    "uf-m03-live-capability-resolution.json",
    "uf-m06-artifact-lifecycle.json",
    "uf-m07-isolated-tool.json",
    "uf-m07-m14-chain-acceptance.json",
    "uf-m15-m14-chain-acceptance.json",
    "uf-m11-m14-chain-acceptance.json",
    "uf-m08-training-evaluation.json",
    "uf-m09-f06-integration.json",
    "uf-m01-m27-executed-acceptance.json",
    "uf-m09-m08-chain-acceptance.json",
    "uf-m01-m02-chain-acceptance.json",
    "uf-m22-m23-chain-acceptance.json",
    "uf-m13-m14-chain-acceptance.json",
    "uf-m19-m20-cross-engine-chain.json",
    "uf-m21-m14-chain-acceptance.json",
    "uf-m25-m27-m14-chain-acceptance.json",
    "uf-m12-m18-m14-chain-acceptance.json",
    "uf-m04-m06-m14-chain-acceptance.json",
    "uf-m03-m10-m16-chain-acceptance.json",
    "uf-f01-f14-product-acceptance.json",
    "uf-m05-kernel-rootfs-boot.json",
    "uf-m04-software-acceptance.json",
    "uf-live-f02-acceptance.json",
]
MANIFEST = "uf-release-evidence-manifest.json"


def canonical(value):
    return json.dumps(value, sort_keys=True, ensure_ascii=False,
                      separators=(",", ":"), allow_nan=False).encode("utf-8")


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _safe_input(path: Path) -> bytes:
    if path.is_symlink() or not path.is_file():
        raise SystemExit(f"bundle input is missing, symlinked or not regular: {path.name}")
    raw = path.read_bytes()
    if not raw or len(raw) > 10_000_000:
        raise SystemExit(f"bundle input has invalid size: {path.name}")
    return raw


def _zip_write(archive: zipfile.ZipFile, name: str, raw: bytes) -> None:
    info = zipfile.ZipInfo(name, date_time=(1980, 1, 1, 0, 0, 0))
    info.compress_type = zipfile.ZIP_DEFLATED
    info.create_system = 3
    info.external_attr = (stat.S_IFREG | 0o644) << 16
    archive.writestr(info, raw)


def build_bundle(root: Path, output: Path, commit: str) -> dict:
    if not re.fullmatch(r"[0-9a-f]{40}", commit):
        raise SystemExit("bundle candidate commit must be a full 40-character SHA")
    if output.is_symlink() or output.exists():
        raise SystemExit("bundle output must be a new, non-symlink path")
    manifest_raw = _safe_input(root / MANIFEST)
    try:
        manifest = json.loads(manifest_raw.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise SystemExit("release manifest is not valid UTF-8 JSON") from exc
    if not isinstance(manifest, dict) or manifest.get("manifest_type") != "UF_RELEASE_EVIDENCE_MANIFEST":
        raise SystemExit("release manifest type is invalid")
    if manifest.get("result") != "PASS" or manifest.get("certification_status") != "NOT_CERTIFIED":
        raise SystemExit("only a passing, not-yet-certified UF manifest can be bundled")
    if manifest.get("candidate_commit") != commit:
        raise SystemExit("release manifest candidate commit differs from bundle commit")
    manifest_sha = manifest.get("manifest_sha256")
    unsigned = dict(manifest)
    unsigned.pop("manifest_sha256", None)
    if not isinstance(manifest_sha, str) or sha(canonical(unsigned)) != manifest_sha:
        raise SystemExit("release manifest canonical SHA-256 does not verify")
    if manifest.get("evidence_report_count") != len(REPORTS):
        raise SystemExit("release manifest does not contain exactly 24 reports")
    entries = manifest.get("evidence_reports")
    if not isinstance(entries, list) or {x.get("name") for x in entries if isinstance(x, dict)} != set(REPORTS):
        raise SystemExit("release manifest report inventory differs from the canonical 24")
    by_name = {entry["name"]: entry for entry in entries}
    reports: list[tuple[str, bytes]] = []
    index_rows = []
    for name in REPORTS:
        raw = _safe_input(root / name)
        record = by_name[name]
        if record.get("sha256") != sha(raw) or record.get("size_bytes") != len(raw) or record.get("result") != "PASS":
            raise SystemExit(f"raw evidence does not match the release manifest: {name}")
        try:
            report = json.loads(raw.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise SystemExit(f"evidence report is invalid JSON: {name}") from exc
        if not isinstance(report, dict):
            raise SystemExit(f"evidence report root is not an object: {name}")
        native = report.get("result", report.get("acceptance_status"))
        if name == "uf-m01-semantic-acceptance.json":
            native = "PASS" if (
                report.get("classification_status") == "SEMANTIC_CLASSIFIED"
                and report.get("intent") == "CREATE"
                and report.get("family") == "F01"
                and isinstance(report.get("peak_rss_bytes"), int)
                and report.get("peak_rss_bytes", 0) <= report.get("memory_limit_bytes", -1)
                and len(report.get("artifact_sha256", "")) == 64
                and len(report.get("corpus_sha256", "")) == 64
            ) else "FAIL"
        if native != "PASS":
            raise SystemExit(f"native acceptance status is not PASS: {name}")
        archive_path = f"evidence-reports/{name}"
        reports.append((archive_path, raw))
        index_rows.append({"path": archive_path, "sha256": sha(raw), "size_bytes": len(raw)})

    index = {
        "schema_version": "1.0",
        "bundle_type": "UF_G23_REVIEW_EVIDENCE_BUNDLE",
        "repository": manifest.get("repository"),
        "candidate_commit": commit,
        "manifest_path": MANIFEST,
        "manifest_sha256": sha(manifest_raw),
        "report_count": len(REPORTS),
        "reports": index_rows,
    }
    index["index_sha256"] = sha(canonical(index))
    index_raw = (json.dumps(index, sort_keys=True, ensure_ascii=False, indent=2) + "\n").encode("utf-8")

    output.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(output, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=9) as archive:
        _zip_write(archive, MANIFEST, manifest_raw)
        for archive_path, raw in reports:
            _zip_write(archive, archive_path, raw)
        _zip_write(archive, "bundle-index.json", index_raw)
    return {
        "result": "PASS",
        "candidate_commit": commit,
        "manifest_sha256": sha(manifest_raw),
        "report_count": len(reports),
        "bundle_sha256": sha(output.read_bytes()),
        "bundle_size_bytes": output.stat().st_size,
        "index_sha256": index["index_sha256"],
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--commit", required=True)
    args = parser.parse_args()
    result = build_bundle(args.root, args.output, args.commit)
    print(json.dumps(result, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
