#!/usr/bin/env python3
"""Deterministic additive CUSTOSZV10 ZIPAPP builder with exact V9 package pinning."""
from __future__ import annotations
import argparse
import hashlib
import json
import os
import re
import shutil
import subprocess
import zipfile
from datetime import datetime, timezone
from pathlib import Path, PurePosixPath

ROOT = Path(__file__).resolve().parent
EXPECTED_V9_SHA256 = "667ceac7d7e59682292c864777ec3e1c228074716dc5dba17fe150e4d826ccf3"
EXPECTED_V9_SIZE = 236326
MIN_ZIP_EPOCH = 315532800


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def digest(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def source_identity() -> tuple[str, int]:
    commit = os.environ.get("CUSTOSZV10_SOURCE_COMMIT") or os.environ.get("GITHUB_SHA") or "UNBOUND_LOCAL_BUILD"
    if commit != "UNBOUND_LOCAL_BUILD":
        if not re.fullmatch(r"[0-9a-f]{40}", commit):
            raise SystemExit("V10_SOURCE_COMMIT_INVALID")
        try:
            stamp = int(subprocess.run(
                ["git", "show", "-s", "--format=%ct", commit],
                cwd=ROOT, capture_output=True, text=True, timeout=10, check=True
            ).stdout.strip())
        except (OSError, ValueError, subprocess.SubprocessError):
            raise SystemExit("V10_SOURCE_COMMIT_TIMESTAMP_UNRESOLVED")
    else:
        stamp = MIN_ZIP_EPOCH
    return commit, max(MIN_ZIP_EPOCH, stamp)


def deterministic_zip(stage: Path, output: Path, epoch: int) -> None:
    dt = datetime.fromtimestamp(min(max(epoch, MIN_ZIP_EPOCH), 4354819198), timezone.utc)
    if dt.year > 2107:
        dt = dt.replace(year=2107, month=12, day=31, hour=23, minute=59, second=58)
    ztime = (dt.year, dt.month, dt.day, dt.hour, dt.minute, dt.second - dt.second % 2)
    output.parent.mkdir(parents=True, exist_ok=True)
    with output.open("wb") as raw:
        raw.write(b"#!/usr/bin/env python3\n")
        with zipfile.ZipFile(raw, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=9) as archive:
            for path in sorted(p for p in stage.rglob("*") if p.is_file()):
                if path.is_symlink():
                    raise SystemExit("SYMLINK_IN_V10_PACKAGE")
                name = path.relative_to(stage).as_posix()
                rel = PurePosixPath(name)
                if rel.is_absolute() or ".." in rel.parts:
                    raise SystemExit("UNSAFE_V10_PACKAGE_MEMBER")
                info = zipfile.ZipInfo(name, date_time=ztime)
                info.compress_type = zipfile.ZIP_DEFLATED
                info.create_system = 3
                info.external_attr = 0o100644 << 16
                info.flag_bits |= 0x800
                archive.writestr(info, path.read_bytes(), compress_type=zipfile.ZIP_DEFLATED, compresslevel=9)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--v9-package", type=Path, required=True)
    parser.add_argument("--output", type=Path, default=ROOT / "dist" / "CUSTOSZV10.pyz")
    args = parser.parse_args()
    v9 = args.v9_package.resolve(strict=True)
    if v9.stat().st_size != EXPECTED_V9_SIZE or digest(v9) != EXPECTED_V9_SHA256:
        raise SystemExit("CERTIFIED_V9_BASELINE_IDENTITY_MISMATCH")
    try:
        with zipfile.ZipFile(v9, "r") as archive:
            if archive.testzip() is not None:
                raise SystemExit("V9_BASELINE_ZIP_CRC_FAILURE")
            names = archive.namelist()
            required = {
                "custoszv8/core.py", "custoszv8/cli.py",
                "custoszv9/crfu/coordinator.py", "custoszv9/crfu/event_queue.py",
                "custoszv9/crfu/recovery.py", "custoszv9/crfu/evidence.py",
            }
            if not required.issubset(set(names)):
                raise SystemExit("V9_REQUIRED_RUNTIME_MEMBER_MISSING")
            for name in names:
                rel = PurePosixPath(name)
                if rel.is_absolute() or ".." in rel.parts:
                    raise SystemExit("UNSAFE_V9_MEMBER")
                if not (name.startswith("custoszv8/") or name.startswith("custoszv9/") or name == "__main__.py"):
                    raise SystemExit("UNEXPECTED_V9_RUNTIME_MEMBER:" + name)
    except (OSError, zipfile.BadZipFile, RuntimeError) as exc:
        raise SystemExit(f"V9_BASELINE_ARCHIVE_INVALID:{type(exc).__name__}:{exc}")

    commit, epoch = source_identity()
    stage = ROOT / "build" / "custoszv10-stage"
    if stage.exists():
        shutil.rmtree(stage)
    stage.mkdir(parents=True)
    shutil.copytree(ROOT / "custoszv10", stage / "custoszv10")
    with zipfile.ZipFile(v9, "r") as archive:
        for name in archive.namelist():
            if name == "__main__.py" or name.endswith("/"):
                continue
            rel = PurePosixPath(name)
            target = stage.joinpath(*rel.parts)
            target.parent.mkdir(parents=True, exist_ok=True)
            payload = archive.read(name)
            if target.exists() and target.read_bytes() != payload:
                raise SystemExit("V9_RUNTIME_MEMBER_COLLISION:" + name)
            target.write_bytes(payload)
    data = stage / "custoszv10" / "data"
    data.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(v9, data / "CUSTOSZV9.pyz")
    scope_path = ROOT / "custoszv10" / "data" / "certification_scope.json"
    if not scope_path.is_file() or scope_path.is_symlink():
        raise SystemExit("V10_CERTIFICATION_SCOPE_MISSING_OR_UNSAFE")
    scope_record = json.loads(scope_path.read_text(encoding="utf-8"))
    expected_scope = "CUSTOSZV10_STANDALONE_GITHUB_LIFECYCLE_AND_EXACT_V9_PRESERVATION"
    if scope_record.get("schema") != "CUSTOSZV10_STANDALONE_SOFTWARE_SCOPE/1.0" or scope_record.get("scope_id") != expected_scope:
        raise SystemExit("V10_CERTIFICATION_SCOPE_IDENTITY_INVALID")
    scope_evidence = {
        "scope_id": expected_scope,
        "path": "custoszv10/data/certification_scope.json",
        "sha256": digest(scope_path),
        "size_bytes": scope_path.stat().st_size,
        "embedded_byte_exact": True,
    }
    formal_path = ROOT / "formal" / "crfu" / "GitHubLifecycleSafety.agda"
    if not formal_path.is_file() or formal_path.is_symlink():
        raise SystemExit("V10_FORMAL_SOURCE_MISSING_OR_UNSAFE")
    formal_bytes = formal_path.read_bytes()
    formal_source = {
        "path": "formal/crfu/GitHubLifecycleSafety.agda",
        "sha256": sha(formal_bytes),
        "size_bytes": len(formal_bytes),
        "embedded_in_runtime": False,
    }
    formal_manifest_bytes = json.dumps(
        [formal_source], sort_keys=True, separators=(",", ":")
    ).encode("utf-8")
    formal_manifest_sha256 = sha(formal_manifest_bytes)
    manifest = {
        "schema": "CUSTOSZV10_BUILD_MANIFEST/1.0",
        "artifact_id": "CUSTOSZV10",
        "artifact_filename": "CUSTOSZV10.pyz",
        "artifact_status": "PROPOSED_UNCERTIFIED_SUCCESSOR",
        "source_commit": commit,
        "assurance_scope": scope_evidence,
        "baseline": {
            "artifact_id": "CUSTOSZV9", "filename": "CUSTOSZV9.pyz",
            "sha256": EXPECTED_V9_SHA256, "size_bytes": EXPECTED_V9_SIZE,
            "source_commit": "badd87ddee1a2a00cfcb9b1b54df139cdeda8a59",
            "embedded_path": "custoszv10/data/CUSTOSZV9.pyz",
            "embedded_byte_exact": True,
        },
        "composition": {
            "legacy_v8_and_v9_members_extracted_from_exact_v9_package": True,
            "v9_package_embedded_byte_exact": True,
            "second_worker": False, "external_orchestrator": False,
            "existing_crfu_queue_coordinator_recovery_reused": True,
        },
        "github_lifecycle": {
            "persistent_sqlite_operations": True,
            "idempotency_marker": "workflow_dispatch input custosz_operation_key + run-name CUSTOSZ:<key>",
            "ambiguous_dispatch": "RECONCILE_BEFORE_ANY_RETRY",
            "pre_dispatch_remote_absence_scan": "COMPLETE_PAGINATED_MARKER_SCAN_BEFORE_EVERY_POST",
            "existing_remote_marker": "ADOPT_AND_RECONCILE_WITHOUT_REDISPATCH",
            "incomplete_remote_scan": "BLOCK_POST_FAIL_CLOSED",
            "pagination": True, "run_and_job_followup": True,
            "rate_limit_headers": True,
            "unmatched_or_duplicate_remote_effect": "HOLD_MANUAL_RECONCILIATION",
            "scope_authorization_required": True,
        },
        "formal_assurance": {
            "abstract_lifecycle_source": "formal/crfu/GitHubLifecycleSafety.agda",
            "proof_scope": "AUTHORIZED_DISPATCH_PREREQUISITES_UNCERTAIN_EFFECT_RECONCILIATION_DUPLICATE_HOLD_REMOTE_COMPLETION_AND_RECOVERY_GATES",
            "sources": {"GitHubLifecycleSafety.agda": formal_source},
            "source_manifest_sha256": formal_manifest_sha256,
            "runtime_implementation_correspondence": False,
            "formal_toolchain_executed_by_builder": False,
            "independent_toolchain_validation_required": True,
        },
        "governance": {
            "doctrine": "EXTEND_DO_NOT_REPLACE", "v9_package_certificate_propagation": False,
            "g22": "NOT_GRANTED", "g23": "NOT_GRANTED", "g24": "NOT_GRANTED",
            "certification": "NOT_GRANTED", "operational_authorization": "NOT_GRANTED",
            "canonical_promotion": "NOT_AUTHORIZED",
        },
        "build": {"deterministic_zip": True, "source_date_epoch": epoch, "runtime_dependencies_added": []},
    }
    (data / "build_manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, sort_keys=True, indent=2) + "\n",
        encoding="utf-8",
    )
    (stage / "__main__.py").write_text(
        "from custoszv10.cli import main\nraise SystemExit(main())\n", encoding="utf-8"
    )
    deterministic_zip(stage, args.output, epoch)
    with zipfile.ZipFile(v9, "r") as original, zipfile.ZipFile(args.output, "r") as archive:
        if archive.testzip() is not None:
            raise SystemExit("V10_ZIP_CRC_FAILURE")
        embedded = archive.read("custoszv10/data/CUSTOSZV9.pyz")
        if len(embedded) != EXPECTED_V9_SIZE or sha(embedded) != EXPECTED_V9_SHA256:
            raise SystemExit("EMBEDDED_V9_NOT_BYTE_EXACT")
        for member in ("custoszv9/crfu/coordinator.py", "custoszv8/core.py"):
            if archive.read(member) != original.read(member):
                raise SystemExit("V9_RUNTIME_MEMBER_MUTATED:" + member)
        check = json.loads(archive.read("custoszv10/data/build_manifest.json"))
        if check["governance"]["certification"] != "NOT_GRANTED":
            raise SystemExit("FALSE_CERTIFICATION_STATUS")
        if archive.read("custoszv10/data/certification_scope.json") != scope_path.read_bytes():
            raise SystemExit("V10_SCOPE_POLICY_NOT_EMBEDDED_BYTE_EXACT")
        if check.get("assurance_scope", {}).get("sha256") != digest(scope_path):
            raise SystemExit("V10_SCOPE_POLICY_MANIFEST_HASH_MISMATCH")
    report = {
        "schema": "CUSTOSZV10_BUILD_REPORT/1.0",
        "status": "PASS_BUILD_ONLY_NOT_CERTIFIED", "source_commit": commit,
        "package_sha256": digest(args.output), "package_size_bytes": args.output.stat().st_size,
        "v9_baseline_sha256": EXPECTED_V9_SHA256, "v9_baseline_size_bytes": EXPECTED_V9_SIZE,
        "assurance_scope_sha256": digest(scope_path), "assurance_scope_id": scope_evidence["scope_id"],
        "v9_baseline_embedded_byte_exact": True, "v9_functional_members_preserved": True,
        "zip_crc": "PASS", "formal_toolchain": "NOT_EXECUTED_BY_BUILDER",
        "G22": "NOT_GRANTED", "G23": "NOT_GRANTED", "G24": "NOT_GRANTED",
        "certification": "NOT_GRANTED", "canonical_promotion": "NOT_AUTHORIZED",
    }
    evidence = ROOT / "evidence"
    evidence.mkdir(parents=True, exist_ok=True)
    (evidence / "custoszv10-build-report.json").write_text(
        json.dumps(report, ensure_ascii=False, sort_keys=True, indent=2) + "\n",
        encoding="utf-8",
    )
    print(json.dumps(report, ensure_ascii=False, sort_keys=True, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
