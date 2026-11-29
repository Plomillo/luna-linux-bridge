#!/usr/bin/env python3
"""Independent, read-only validation of a UF release evidence manifest.

Run this tool from a separately controlled environment. It treats candidate
outputs as data only and never imports or executes candidate repository code.
The resulting report is deliberately UNATTESTED until a separate G23 signer
uses an out-of-band RSA private key.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import stat
import sys
import zipfile
from pathlib import Path, PurePosixPath
from typing import Any

EXPECTED_REPORT_COUNT = 24
EXPECTED_PRODUCT_FAMILIES = [f"F{i:02d}" for i in range(1, 15)]
EXPECTED_ENGINES = [f"M{i:02d}" for i in range(1, 28)]
EXPECTED_CHAIN_ENGINES = [engine for engine in EXPECTED_ENGINES if engine != "M17"]
MANIFEST_NAME = "uf-release-evidence-manifest.json"
MAX_REPORT_BYTES = 10_000_000
EXPECTED_REPORTS = {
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
}


class G23ValidationError(ValueError):
    """Raised when release evidence fails independent readback."""


def _strict_object(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise G23ValidationError(f"duplicate JSON key: {key}")
        result[key] = value
    return result


def _reject_symlink_components(path: Path, label: str) -> Path:
    """Reject symlinks in the supplied path and every parent component."""
    absolute = Path(os.path.abspath(path))
    for component in (absolute, *absolute.parents):
        if component.is_symlink():
            raise G23ValidationError(f"{label} contains a symlink component: {component}")
    return absolute


def _load_json(path: Path) -> tuple[dict[str, Any], bytes]:
    if path.is_symlink() or not path.is_file():
        raise G23ValidationError(f"evidence path is missing, symlinked, or not regular: {path.name}")
    raw = path.read_bytes()
    if not raw or len(raw) > MAX_REPORT_BYTES:
        raise G23ValidationError(f"evidence file size is invalid: {path.name}")
    try:
        value = json.loads(raw.decode("utf-8"), object_pairs_hook=_strict_object)
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise G23ValidationError(f"invalid strict UTF-8 JSON in {path.name}") from exc
    if not isinstance(value, dict):
        raise G23ValidationError(f"JSON root is not an object: {path.name}")
    return value, raw


def _canonical(value: Any) -> bytes:
    try:
        return json.dumps(
            value, sort_keys=True, ensure_ascii=False, separators=(",", ":"), allow_nan=False
        ).encode("utf-8")
    except (TypeError, ValueError) as exc:
        raise G23ValidationError("evidence contains non-canonical JSON values") from exc


def _sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _verify_bundle_archive(bundle_path: Path, manifest_raw: bytes, candidate_commit: str,
                            entries: list[dict[str, Any]], evidence_root: Path) -> dict[str, Any]:
    if bundle_path.is_symlink() or not bundle_path.is_file():
        raise G23ValidationError("G23 review bundle must be a regular, non-symlink file")
    bundle_size = bundle_path.stat().st_size
    if bundle_size <= 0 or bundle_size > 60_000_000:
        raise G23ValidationError("G23 review bundle is empty or exceeds 60 MB")
    expected_names = {MANIFEST_NAME, "bundle-index.json"} | {
        f"evidence-reports/{item['name']}" for item in entries
    }
    try:
        with zipfile.ZipFile(bundle_path, "r") as archive:
            infos = archive.infolist()
            names = [item.filename for item in infos]
            if len(names) != len(set(names)):
                raise G23ValidationError("G23 review bundle contains duplicate ZIP members")
            if set(names) != expected_names:
                raise G23ValidationError("G23 review bundle member inventory is not the exact manifest + index + 24 reports")
            total_uncompressed = 0
            for info in infos:
                name = info.filename
                relative = PurePosixPath(name)
                if (not name or "\\" in name or relative.is_absolute()
                        or any(part in {"", ".", ".."} for part in relative.parts)
                        or info.is_dir()):
                    raise G23ValidationError(f"unsafe or non-regular G23 ZIP member: {name!r}")
                mode = (info.external_attr >> 16) & 0xFFFF
                file_type = stat.S_IFMT(mode)
                if file_type not in {0, stat.S_IFREG}:
                    raise G23ValidationError(f"G23 ZIP member is not a regular file: {name}")
                if info.flag_bits & 0x1:
                    raise G23ValidationError(f"encrypted G23 ZIP member is prohibited: {name}")
                if info.file_size > MAX_REPORT_BYTES:
                    raise G23ValidationError(f"G23 ZIP member exceeds 10 MB: {name}")
                total_uncompressed += info.file_size
                if total_uncompressed > 50_000_000:
                    raise G23ValidationError("G23 review bundle expands beyond 50 MB")
            bad_member = archive.testzip()
            if bad_member is not None:
                raise G23ValidationError(f"G23 review bundle ZIP CRC failed: {bad_member}")
            if archive.read(MANIFEST_NAME) != manifest_raw:
                raise G23ValidationError("G23 bundle manifest bytes differ from the reviewed manifest file")
            index_raw = archive.read("bundle-index.json")
            try:
                index = json.loads(index_raw.decode("utf-8"), object_pairs_hook=_strict_object)
            except (UnicodeDecodeError, json.JSONDecodeError) as exc:
                raise G23ValidationError("G23 bundle index is not strict UTF-8 JSON") from exc
            if not isinstance(index, dict):
                raise G23ValidationError("G23 bundle index root must be an object")
            stored_index_hash = index.get("index_sha256")
            unsigned_index = dict(index)
            unsigned_index.pop("index_sha256", None)
            if (index.get("schema_version") != "1.0"
                    or index.get("bundle_type") != "UF_G23_REVIEW_EVIDENCE_BUNDLE"
                    or index.get("candidate_commit") != candidate_commit
                    or index.get("manifest_path") != MANIFEST_NAME
                    or index.get("manifest_sha256") != _sha256(manifest_raw)
                    or index.get("report_count") != EXPECTED_REPORT_COUNT
                    or not isinstance(stored_index_hash, str)
                    or _sha256(_canonical(unsigned_index)) != stored_index_hash):
                raise G23ValidationError("G23 bundle index identity, manifest binding or self-hash is invalid")
            index_reports = index.get("reports")
            if not isinstance(index_reports, list) or len(index_reports) != EXPECTED_REPORT_COUNT:
                raise G23ValidationError("G23 bundle index report inventory is incomplete")
            expected_index = []
            for item in entries:
                name = item["name"]
                archive_path = f"evidence-reports/{name}"
                raw = archive.read(archive_path)
                if _sha256(raw) != item["sha256"] or len(raw) != item["size_bytes"]:
                    raise G23ValidationError(f"G23 archive report digest/size differs from manifest: {name}")
                disk_path = evidence_root / name
                if disk_path.is_symlink() or not disk_path.is_file() or disk_path.read_bytes() != raw:
                    raise G23ValidationError(f"G23 extracted report differs from the exact archive bytes: {name}")
                expected_index.append({
                    "path": archive_path, "sha256": item["sha256"], "size_bytes": item["size_bytes"],
                })
            if index_reports != expected_index:
                raise G23ValidationError("G23 bundle index report rows differ from the canonical manifest inventory")
    except (OSError, zipfile.BadZipFile, RuntimeError) as exc:
        if isinstance(exc, G23ValidationError):
            raise
        raise G23ValidationError("G23 review bundle cannot be safely opened and verified") from exc
    bundle_raw = bundle_path.read_bytes()
    return {
        "bundle_sha256": _sha256(bundle_raw),
        "bundle_size_bytes": len(bundle_raw),
        "index_sha256": _sha256(index_raw),
        "index_size_bytes": len(index_raw),
        "index_canonical_sha256": stored_index_hash,
    }


def _safe_report_name(value: Any) -> str:
    if not isinstance(value, str) or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]{0,180}\.json", value):
        raise G23ValidationError(f"unsafe evidence report filename: {value!r}")
    path = PurePosixPath(value)
    if path.is_absolute() or len(path.parts) != 1 or value in {".", ".."}:
        raise G23ValidationError(f"evidence report must be a basename: {value!r}")
    return value


def _verify_m01_native_report(report: dict[str, Any]) -> bool:
    return (
        report.get("classification_status") == "SEMANTIC_CLASSIFIED"
        and report.get("intent") == "CREATE"
        and report.get("family") == "F01"
        and isinstance(report.get("peak_rss_bytes"), int)
        and not isinstance(report.get("peak_rss_bytes"), bool)
        and isinstance(report.get("memory_limit_bytes"), int)
        and report["peak_rss_bytes"] <= report["memory_limit_bytes"]
        and isinstance(report.get("artifact_sha256"), str)
        and re.fullmatch(r"[0-9a-f]{64}", report["artifact_sha256"]) is not None
        and isinstance(report.get("corpus_sha256"), str)
        and re.fullmatch(r"[0-9a-f]{64}", report["corpus_sha256"]) is not None
    )


def verify_release(manifest_path: Path, evidence_root: Path, candidate_commit: str,
                   evaluator_identity: str, validator_trust_root_sha: str,
                   bundle_archive_path: Path) -> dict[str, Any]:
    if not re.fullmatch(r"[0-9a-f]{40}", candidate_commit):
        raise G23ValidationError("candidate commit must be a full 40-character SHA")
    if not evaluator_identity or len(evaluator_identity) > 256:
        raise G23ValidationError("a distinct external evaluator identity is required")
    if not re.fullmatch(r"[0-9a-f]{64}", validator_trust_root_sha):
        raise G23ValidationError("validator trust-root SHA-256 must be supplied out-of-band")

    # Resolve to an absolute lexical path and reject symlinks in every component.
    # Checking only report files would still allow the entire evidence directory
    # (or one of its parents) to be redirected outside the evaluator's read-only root.
    manifest_path = _reject_symlink_components(manifest_path, "manifest path")
    evidence_root = _reject_symlink_components(evidence_root, "evidence root")
    bundle_archive_path = _reject_symlink_components(bundle_archive_path, "bundle archive path")
    if not evidence_root.is_dir():
        raise G23ValidationError("evidence root is missing or is not a directory")
    if not manifest_path.is_file():
        raise G23ValidationError("manifest path is missing or is not a regular file")
    if not bundle_archive_path.is_file():
        raise G23ValidationError("bundle archive path is missing or is not a regular file")

    manifest, manifest_raw = _load_json(manifest_path)
    if manifest.get("schema_version") != "1.0" or manifest.get("manifest_type") != "UF_RELEASE_EVIDENCE_MANIFEST":
        raise G23ValidationError("unknown UF release manifest schema")
    if manifest.get("result") != "PASS" or manifest.get("certification_status") != "NOT_CERTIFIED":
        raise G23ValidationError("release manifest is not PASS / NOT_CERTIFIED")
    if manifest.get("candidate_commit") != candidate_commit:
        raise G23ValidationError("candidate commit does not match the release manifest")
    if manifest.get("evidence_report_count") != EXPECTED_REPORT_COUNT:
        raise G23ValidationError("release manifest evidence report count is not exactly 24")

    manifest_digest = manifest.get("manifest_sha256")
    unsigned_manifest = dict(manifest)
    unsigned_manifest.pop("manifest_sha256", None)
    if not isinstance(manifest_digest, str) or _sha256(_canonical(unsigned_manifest)) != manifest_digest:
        raise G23ValidationError("release manifest canonical SHA-256 does not verify")

    entries = manifest.get("evidence_reports")
    if not isinstance(entries, list) or len(entries) != EXPECTED_REPORT_COUNT:
        raise G23ValidationError("release manifest evidence_reports is incomplete")
    names: set[str] = set()
    checked: list[dict[str, Any]] = []
    parsed: dict[str, dict[str, Any]] = {}
    for item in entries:
        if not isinstance(item, dict):
            raise G23ValidationError("evidence manifest entry must be an object")
        name = _safe_report_name(item.get("name"))
        if name in names:
            raise G23ValidationError(f"duplicate evidence report entry: {name}")
        names.add(name)
        path = evidence_root / name
        report, raw = _load_json(path)
        digest = _sha256(raw)
        if item.get("sha256") != digest or item.get("size_bytes") != len(raw):
            raise G23ValidationError(f"raw evidence bytes do not match manifest digest/size: {name}")
        normalized_result = item.get("result")
        native_status = report.get("result", report.get("acceptance_status"))
        if name == "uf-m01-semantic-acceptance.json":
            if not _verify_m01_native_report(report):
                raise G23ValidationError("M01 native semantic acceptance predicates failed")
            native_status = "PASS"
        if native_status != "PASS" or normalized_result != "PASS":
            raise G23ValidationError(f"evidence acceptance is not PASS: {name}")
        parsed[name] = report
        checked.append({
            "path": f"artifacts/{name}",
            "size_bytes": len(raw),
            "sha256": digest,
            "format_check": {
                "format": "STRICT_JSON_OBJECT",
                "duplicate_keys": "REJECTED",
                "utf8": "PASS",
                "manifest_digest": "PASS",
            },
        })

    if len(names) != EXPECTED_REPORT_COUNT or names != EXPECTED_REPORTS:
        missing_names = sorted(EXPECTED_REPORTS - names)
        unexpected_names = sorted(names - EXPECTED_REPORTS)
        raise G23ValidationError(
            "evidence report set differs from the canonical 24-report inventory; "
            f"missing={missing_names}, unexpected={unexpected_names}"
        )

    bundle_info = _verify_bundle_archive(bundle_archive_path, manifest_raw, candidate_commit, entries, evidence_root)

    products = parsed["uf-f01-f14-product-acceptance.json"]
    product_acceptance = manifest.get("product_acceptance", {})
    if (product_acceptance.get("status") != "PASS"
            or product_acceptance.get("product_family_count") != 14
            or product_acceptance.get("families") != EXPECTED_PRODUCT_FAMILIES
            or products.get("product_family_count") != 14
            or [x.get("family") for x in products.get("products", [])] != EXPECTED_PRODUCT_FAMILIES
            or any(x.get("result") != "PASS" for x in products.get("products", []))):
        raise G23ValidationError("F01-F14 product acceptance matrix is incomplete")

    inventory = parsed["uf-m01-m27-executed-acceptance.json"]
    engine_acceptance = manifest.get("engine_execution", {})
    if (engine_acceptance.get("status") != "PASS"
            or engine_acceptance.get("registered_engine_count") != 27
            or engine_acceptance.get("passed", 0) <= 0
            or inventory.get("registered_engine_count") != 27
            or inventory.get("engines_with_executed_tests") != 27
            or inventory.get("failed", 0) != 0
            or inventory.get("errors", 0) != 0
            or inventory.get("skipped", 0) != 0):
        raise G23ValidationError("M01-M27 executed-test inventory is incomplete or contains failures")

    integration = manifest.get("cross_engine_integration", {})
    covered = integration.get("covered_engines")
    chain_map = integration.get("engine_chain_map")
    special = integration.get("missing_or_special_gates")
    if (not isinstance(covered, list) or sorted(covered) != EXPECTED_CHAIN_ENGINES
            or not isinstance(chain_map, dict)
            or any(not isinstance(chain_map.get(engine), list) or not chain_map[engine] for engine in EXPECTED_CHAIN_ENGINES)
            or not isinstance(special, list) or len(special) != 1
            or special[0].get("engine") != "M17"
            or "G23_EXTERNAL_SIGNED_READBACK" not in special[0].get("missing", [])):
        raise G23ValidationError("cross-engine integration coverage is incomplete or the M17 G23 gate was misclassified")

    replay = manifest.get("deterministic_replay_coverage", {})
    replay_map = replay.get("chain_map")
    if not isinstance(replay_map, dict) or not replay_map:
        raise G23ValidationError("deterministic replay evidence map is missing")
    for engine, chain_names in replay_map.items():
        if engine not in EXPECTED_CHAIN_ENGINES or not isinstance(chain_names, list) or not chain_names:
            raise G23ValidationError("deterministic replay map contains an invalid engine or chain list")
        for name in chain_names:
            if name not in parsed:
                raise G23ValidationError(f"deterministic replay references an unverified evidence report: {name}")
            cases = parsed[name].get("cases", [])
            if not any(isinstance(case, dict) and ("DETERMINISTIC" in str(case.get("case", "")).upper()
                                                  or "REPLAY" in str(case.get("case", "")).upper())
                       for case in cases):
                raise G23ValidationError(f"replay claim is not backed by a case in {name}")

    security = manifest.get("security_and_isolation", {})
    for key in ("f02_digest_pinned_isolated_acceptance", "m05_kernel_initramfs_boot_acceptance",
                "m04_software_manufacturing_acceptance"):
        if security.get(key) != "PASS":
            raise G23ValidationError(f"security/isolation evidence is not PASS: {key}")

    certification = manifest.get("certification_chain", {})
    if (certification.get("G23_independent_validation") != "NOT_PERFORMED"
            or certification.get("G24_certification") != "NOT_PERFORMED"
            or certification.get("certification_status") != "NOT_CERTIFIED"
            or certification.get("automatic_certification_propagation") is not False
            or manifest.get("certification_status") != "NOT_CERTIFIED"):
        raise G23ValidationError("manifest has an invalid certification state or propagation flag")

    checked.append({
        "path": f"artifacts/{manifest_path.name}",
        "size_bytes": len(manifest_raw),
        "sha256": _sha256(manifest_raw),
        "format_check": {
            "format": "UF_RELEASE_MANIFEST",
            "canonical_manifest_sha256": "PASS",
            "report_count": EXPECTED_REPORT_COUNT,
            "candidate_commit": candidate_commit,
        },
    })
    checked.append({
        "path": "artifacts/bundle-index.json",
        "size_bytes": bundle_info["index_size_bytes"],
        "sha256": bundle_info["index_sha256"],
        "format_check": {
            "format": "UF_G23_REVIEW_BUNDLE_INDEX",
            "canonical_index_sha256": bundle_info["index_canonical_sha256"],
            "report_count": EXPECTED_REPORT_COUNT,
        },
    })
    checked.append({
        "path": "artifacts/uf-g23-independent-review-bundle.zip",
        "size_bytes": bundle_info["bundle_size_bytes"],
        "sha256": bundle_info["bundle_sha256"],
        "format_check": {
            "format": "ZIP",
            "member_inventory": "EXACT_26_FILES",
            "CRC": "PASS",
        },
    })
    functional_receipt_sha = _sha256(manifest_raw)
    report: dict[str, Any] = {
        "schema_version": "1.0",
        "mission_id": "UF-PROJ-9299",
        "operation": "INDEPENDENT_UF_RELEASE_READBACK",
        "validator": "UF-INDEPENDENT-READBACK-V1",
        "validation_scope": "read-only independent revalidation of exact candidate commit, 24 raw evidence reports, F01-F14 product matrix, M01-M27 execution inventory, 26 cross-engine chains, deterministic replay receipts, isolation reports, and certification-state invariants",
        "result": "PASS",
        "functional_result": "PASS",
        "candidate_commit": candidate_commit,
        "bundle_archive_sha256": bundle_info["bundle_sha256"],
        "bundle_index_sha256": bundle_info["index_sha256"],
        "candidate_code_executed": False,
        "write_access_to_candidate": False,
        "repair_allowed": False,
        "distinct_evaluator_identity": evaluator_identity,
        "validator_trust_root_sha": validator_trust_root_sha,
        "validator_script_sha256": _sha256(Path(__file__).read_bytes()),
        "functional_receipt": {
            "path": "evidence/uf-release-evidence-manifest.json",
            "sha256": functional_receipt_sha,
            "receipt_sha256": functional_receipt_sha,
        },
        "checked_output_count": len(checked),
        "checked_outputs": checked,
        "certification_status": "NOT_CERTIFIED",
        "attestation_status": "UNATTESTED",
        "limitations": [
            "This report is an independent readback result only when executed by the stated separate evaluator in a separately controlled, read-only environment.",
            "The report is unsigned and is not accepted by M17 until a separately controlled G23 signer attests it using an out-of-band trusted RSA key.",
            "G23 does not issue G24 certification; a distinct G24 authority must separately verify the signed G23 report and issue a separate decision.",
            "The readback validates integrity and declared acceptance predicates, not all semantic, legal, operational, hardware, or deployment suitability claims.",
        ],
    }
    report["report_sha256"] = _sha256(_canonical(report))
    return report


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--manifest", type=Path, required=True)
    parser.add_argument("--evidence-root", type=Path, required=True)
    parser.add_argument("--bundle-archive", type=Path, required=True)
    parser.add_argument("--candidate-commit", required=True)
    parser.add_argument("--evaluator-identity", required=True)
    parser.add_argument("--validator-trust-root-sha", required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    report = verify_release(args.manifest, args.evidence_root, args.candidate_commit,
                            args.evaluator_identity, args.validator_trust_root_sha,
                            args.bundle_archive)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(report, indent=2, ensure_ascii=False, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps({
        "result": report["result"],
        "candidate_commit": report["candidate_commit"],
        "checked_output_count": report["checked_output_count"],
        "report_sha256": report["report_sha256"],
        "attestation_status": report["attestation_status"],
        "certification_status": report["certification_status"],
    }, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
