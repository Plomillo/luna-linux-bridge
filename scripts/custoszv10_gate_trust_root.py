#!/usr/bin/env python3
"""Trusted CUSTOSZ V10 G22/G23/G24 scope-assurance implementation.

This file is executed only from the default-branch trust-root checkout.
Candidate package/source bytes are treated as untrusted data. G23 execution is
performed in an isolated job without signing credentials. G24 only certifies
the explicitly enumerated standalone software scope and never promotes Louksna.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import subprocess
import sys
import zipfile
from datetime import datetime, timezone
from pathlib import Path, PurePosixPath
from typing import Any

SCOPE_ID = "CUSTOSZV10_STANDALONE_GITHUB_LIFECYCLE_AND_EXACT_V9_PRESERVATION"
SCOPE_SCHEMA = "CUSTOSZV10_STANDALONE_SOFTWARE_SCOPE/1.0"
G22_SCHEMA = "CUSTOSZV10_G22_TESTED_SCOPE/1.0"
G23_SCHEMA = "CUSTOSZV10_G23_INDEPENDENT_VALIDATION/1.0"
G24_SCHEMA = "CUSTOSZV10_G24_SOFTWARE_SCOPE_CERTIFICATE/1.0"
V9_COMMIT = "badd87ddee1a2a00cfcb9b1b54df139cdeda8a59"
V9_SHA256 = "667ceac7d7e59682292c864777ec3e1c228074716dc5dba17fe150e4d826ccf3"
V9_SIZE = 236326
V9_CERT_RUN = 39007291701
V9_CERT_ARTIFACT = "custoszv9-certified-scope-badd87ddee1a2a00cfcb9b1b54df139cdeda8a59"
MAX_PACKAGE_BYTES = 20 * 1024 * 1024
MAX_ZIP_MEMBERS = 4096
MAX_MEMBER_BYTES = 16 * 1024 * 1024
MAX_TOTAL_UNCOMPRESSED = 64 * 1024 * 1024
EXPECTED_TESTS = 16
G23_VALIDATOR_ID = "CUSTOSZV10_G23_GITHUB_ATTESTED_WORKFLOW_RUN"
TRUSTED_WORKFLOW_PATH = ".github/workflows/custoszv10-independent-g22-g23-g24.yml"

ALLOWED_CHANGED_PATHS = (
    ".github/workflows/custoszv10-build.yml",
    "build_custoszv10.py",
    "custoszv10/",
    "formal/crfu/GitHubLifecycleSafety.agda",
    "tests/test_custoszv10.py",
    "docs/custoszv10-github-lifecycle.md",
)


def sha_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def canonical_bytes(value: dict[str, Any]) -> bytes:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")


def write_json(path: Path, value: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, sort_keys=True, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def read_json(path: Path) -> dict[str, Any]:
    value = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(value, dict):
        raise ValueError("JSON_ROOT_NOT_OBJECT:" + str(path))
    return value


def single(root: Path, filename: str) -> Path:
    found = [p for p in root.rglob(filename) if p.is_file()]
    if len(found) != 1:
        raise ValueError(f"MISSING_OR_AMBIGUOUS_FILE:{filename}:{len(found)}")
    return found[0]


def valid_sha(value: Any) -> bool:
    return isinstance(value, str) and re.fullmatch(r"[0-9a-f]{64}", value) is not None


def valid_commit(value: Any) -> bool:
    return isinstance(value, str) and re.fullmatch(r"[0-9a-f]{40}", value) is not None


def git(source: Path, *args: str) -> str:
    return subprocess.check_output(["git", "-C", str(source), *args], text=True, timeout=30).strip()


def validate_zip(path: Path, *, maximum_bytes: int = MAX_PACKAGE_BYTES) -> tuple[zipfile.ZipFile, list[str]]:
    failures: list[str] = []
    if path.is_symlink() or not path.is_file():
        raise ValueError("PACKAGE_MISSING_OR_SYMLINK")
    if path.stat().st_size <= 0 or path.stat().st_size > maximum_bytes:
        raise ValueError("PACKAGE_SIZE_OUT_OF_BOUNDS")
    archive = zipfile.ZipFile(path, "r")
    infos = archive.infolist()
    names = [x.filename for x in infos]
    if len(infos) > MAX_ZIP_MEMBERS:
        failures.append("ZIP_MEMBER_COUNT_LIMIT_EXCEEDED")
    if len(names) != len(set(names)):
        failures.append("DUPLICATE_ZIP_MEMBER_NAMES")
    if sum(x.file_size for x in infos) > MAX_TOTAL_UNCOMPRESSED:
        failures.append("ZIP_TOTAL_UNCOMPRESSED_LIMIT_EXCEEDED")
    for info in infos:
        p = PurePosixPath(info.filename)
        if p.is_absolute() or any(part in {"", ".", ".."} for part in p.parts):
            failures.append("UNSAFE_ZIP_MEMBER:" + info.filename)
        if info.file_size > MAX_MEMBER_BYTES:
            failures.append("ZIP_MEMBER_SIZE_LIMIT_EXCEEDED:" + info.filename)
        mode = (info.external_attr >> 16) & 0xFFFF
        if mode & 0o170000 == 0o120000:
            failures.append("SYMLINK_ZIP_MEMBER_FORBIDDEN:" + info.filename)
        if info.flag_bits & 1:
            failures.append("ENCRYPTED_ZIP_MEMBER_FORBIDDEN:" + info.filename)
    if archive.testzip() is not None:
        failures.append("ZIP_CRC_FAILURE")
    if failures:
        archive.close()
        raise ValueError(";".join(sorted(set(failures))))
    return archive, names


def verify_v9_certificate(parent_root: Path, parent_attestation_verification: Path) -> tuple[Path, dict[str, Any]]:
    certificate_path = single(parent_root, "CUSTOSZV9_CERTIFICATE.json")
    certificate = read_json(certificate_path)
    expected = {
        "schema": "CUSTOSZV9_SOFTWARE_SCOPE_CERTIFICATE/1.0",
        "decision": "CERTIFIED_FOR_DECLARED_STANDALONE_SOFTWARE_SCOPE",
        "package_scope_certified": True,
        "candidate_commit_sha": V9_COMMIT,
        "candidate_package_sha256": V9_SHA256,
        "candidate_package_size_bytes": V9_SIZE,
        "failures": [],
        "canonical_promotion": "NOT_AUTHORIZED",
        "operational_authorization": "NOT_GRANTED",
    }
    for key, value in expected.items():
        if certificate.get(key) != value:
            raise ValueError("PARENT_V9_CERTIFICATE_BINDING_MISMATCH:" + key)
    if not parent_attestation_verification.is_file() or parent_attestation_verification.stat().st_size <= 0:
        raise ValueError("PARENT_V9_G24_ATTESTATION_VERIFICATION_MISSING")

    parent_package = single(parent_root, "CUSTOSZV9.pyz")
    if parent_package.stat().st_size != V9_SIZE or sha_file(parent_package) != V9_SHA256:
        raise ValueError("PARENT_V9_CERTIFIED_PACKAGE_MISMATCH")
    # Bind the downloaded chain records to the already issued V9 certificate.
    g22_path = single(parent_root, "G22.json")
    g23_path = single(parent_root, "G23_UNSIGNED.json")
    g23_verify_path = single(parent_root, "G23_ATTESTATION_VERIFICATION.json")
    g22 = read_json(g22_path)
    g23 = read_json(g23_path)
    if certificate.get("g22_record_sha256") != sha_file(g22_path):
        raise ValueError("PARENT_V9_G22_RECORD_HASH_MISMATCH")
    if certificate.get("g23_record_sha256") != sha_file(g23_path):
        raise ValueError("PARENT_V9_G23_RECORD_HASH_MISMATCH")
    if certificate.get("g23_attestation_verification_sha256") != sha_file(g23_verify_path):
        raise ValueError("PARENT_V9_G23_ATTESTATION_VERIFICATION_HASH_MISMATCH")
    if g22.get("candidate_package_sha256") != V9_SHA256 or g22.get("tested_scope_result") != "PASS":
        raise ValueError("PARENT_V9_G22_EVIDENCE_INVALID")
    if g23.get("candidate_package_sha256") != V9_SHA256 or g23.get("tested_scope_result") != "PASS":
        raise ValueError("PARENT_V9_G23_EVIDENCE_INVALID")
    return parent_package, certificate


def g22(args: argparse.Namespace) -> int:
    failures: list[str] = []
    candidate_sha = args.candidate_sha
    candidate_dir = Path(args.candidate_dir).resolve()
    candidate_source = Path(args.candidate_source).resolve()
    trusted_source = Path(args.trusted_source).resolve()
    parent_dir = Path(args.parent_dir).resolve()
    parent_attestation_verification = Path(args.parent_attestation_verification).resolve()
    package = single(candidate_dir, "CUSTOSZV10.pyz")
    parent_package_from_build = single(candidate_dir, "CUSTOSZV9.pyz")
    report = read_json(single(candidate_dir, "custoszv10-build-report.json"))
    reproducibility = read_json(single(candidate_dir, "custoszv10-reproducibility.json"))
    test_log = single(candidate_dir, "custoszv10-unit-tests.log").read_text(encoding="utf-8", errors="replace")
    if not valid_commit(candidate_sha):
        failures.append("CANDIDATE_COMMIT_SHA_INVALID")
    if git(candidate_source, "rev-parse", "HEAD") != candidate_sha:
        failures.append("CHECKED_OUT_CANDIDATE_COMMIT_MISMATCH")
    try:
        subprocess.run(
            ["git", "-C", str(candidate_source), "merge-base", "--is-ancestor", V9_COMMIT, candidate_sha],
            check=True, timeout=30,
        )
    except (OSError, subprocess.SubprocessError):
        failures.append("V9_BASELINE_NOT_ANCESTOR_OF_V10")
    if not valid_commit(args.trusted_workflow_sha):
        failures.append("TRUSTED_WORKFLOW_SHA_INVALID")

    v9_cert_path, v9_certificate = verify_v9_certificate(parent_dir, parent_attestation_verification)
    if parent_package_from_build.stat().st_size != V9_SIZE or sha_file(parent_package_from_build) != V9_SHA256:
        failures.append("BUILD_ARTIFACT_V9_PARENT_IDENTITY_MISMATCH")
    if package.stat().st_size > MAX_PACKAGE_BYTES:
        failures.append("V10_PACKAGE_SIZE_LIMIT_EXCEEDED")
    archive, names = validate_zip(package)
    try:
        required = {
            "__main__.py", "custoszv8/core.py", "custoszv8/cli.py",
            "custoszv9/crfu/coordinator.py", "custoszv9/crfu/event_queue.py",
            "custoszv9/crfu/recovery.py", "custoszv9/crfu/evidence.py",
            "custoszv10/cli.py", "custoszv10/crfu/github_lifecycle.py",
            "custoszv10/data/CUSTOSZV9.pyz", "custoszv10/data/build_manifest.json",
            "custoszv10/data/certification_scope.json",
            "formal/crfu/GitHubLifecycleSafety.agda",
        }
        if not required.issubset(set(names)):
            failures.append("V10_REQUIRED_PACKAGE_MEMBERS_MISSING")
        v9_embedded = archive.read("custoszv10/data/CUSTOSZV9.pyz")
        if len(v9_embedded) != V9_SIZE or sha_bytes(v9_embedded) != V9_SHA256:
            failures.append("EMBEDDED_V9_PARENT_NOT_BYTE_EXACT")
        with zipfile.ZipFile(parent_package_from_build, "r") as parent_zip:
            parent_names = parent_zip.namelist()
            if parent_zip.testzip() is not None:
                failures.append("V9_PARENT_ZIP_CRC_FAILURE")
            for member in parent_names:
                if member == "__main__.py" or member.endswith("/"):
                    continue
                if member not in names:
                    failures.append("V9_MEMBER_MISSING_FROM_V10:" + member)
                    continue
                if archive.read(member) != parent_zip.read(member):
                    failures.append("V9_MEMBER_CHANGED_IN_V10:" + member)

        # Bind V10 runtime source files to the exact checked-out candidate source.
        for relative in (
            "custoszv10/__init__.py",
            "custoszv10/cli.py",
            "custoszv10/crfu/__init__.py",
            "custoszv10/crfu/github_lifecycle.py",
            "custoszv10/data/certification_scope.json",
            "formal/crfu/GitHubLifecycleSafety.agda",
        ):
            source_file = candidate_source / relative
            if not source_file.is_file() or source_file.is_symlink():
                failures.append("CANDIDATE_RUNTIME_SOURCE_MISSING:" + relative)
                continue
            if archive.read(relative) != source_file.read_bytes():
                failures.append("RUNTIME_SOURCE_PACKAGE_BYTE_MISMATCH:" + relative)

        manifest = json.loads(archive.read("custoszv10/data/build_manifest.json"))
        embedded_scope = archive.read("custoszv10/data/certification_scope.json")
    finally:
        archive.close()

    trusted_scope = trusted_source / "scripts" / "custoszv10_scope_policy.json"
    candidate_scope = candidate_source / "custoszv10" / "data" / "certification_scope.json"
    if not trusted_scope.is_file() or trusted_scope.is_symlink():
        failures.append("TRUSTED_V10_SCOPE_POLICY_MISSING")
        trusted_scope_sha = None
    else:
        trusted_scope_sha = sha_file(trusted_scope)
    if not candidate_scope.is_file() or candidate_scope.is_symlink():
        failures.append("CANDIDATE_V10_SCOPE_POLICY_MISSING")
    else:
        if embedded_scope != candidate_scope.read_bytes():
            failures.append("V10_SCOPE_POLICY_SOURCE_PACKAGE_MISMATCH")
        if trusted_scope_sha is not None and sha_file(candidate_scope) != trusted_scope_sha:
            failures.append("V10_SCOPE_POLICY_TRUST_ROOT_MISMATCH")
    scope_doc = json.loads(embedded_scope)
    if scope_doc.get("schema") != SCOPE_SCHEMA or scope_doc.get("scope_id") != SCOPE_ID:
        failures.append("V10_SCOPE_POLICY_IDENTITY_INVALID")
    scope_sha = sha_bytes(embedded_scope)
    scope_binding = manifest.get("assurance_scope", {})
    if scope_binding.get("scope_id") != SCOPE_ID or scope_binding.get("sha256") != scope_sha:
        failures.append("V10_SCOPE_MANIFEST_BINDING_MISMATCH")
    if scope_binding.get("embedded_byte_exact") is not True:
        failures.append("V10_SCOPE_EMBEDDING_NOT_PROVEN")

    for name in ("Louksna.md", "PUAC2.md"):
        trusted_file = trusted_source / name
        candidate_file = candidate_source / name
        if not trusted_file.is_file() or not candidate_file.is_file():
            failures.append("CANONICAL_AUTHORITY_FILE_MISSING:" + name)
        elif sha_file(trusted_file) != sha_file(candidate_file):
            failures.append("CANONICAL_AUTHORITY_BYTE_DRIFT:" + name)

    changed = git(candidate_source, "diff", "--name-only", V9_COMMIT, candidate_sha).splitlines()
    unexpected = []
    for path in changed:
        if not any(path == prefix or path.startswith(prefix) for prefix in ALLOWED_CHANGED_PATHS):
            unexpected.append(path)
    if unexpected:
        failures.append("CHANGE_OUTSIDE_V10_SCOPE:" + ",".join(unexpected))

    if report.get("schema") != "CUSTOSZV10_BUILD_REPORT/1.0":
        failures.append("V10_BUILD_REPORT_SCHEMA_INVALID")
    if report.get("status") != "PASS_BUILD_ONLY_NOT_CERTIFIED":
        failures.append("V10_BUILD_REPORT_STATUS_INVALID")
    if report.get("source_commit") != candidate_sha or manifest.get("source_commit") != candidate_sha:
        failures.append("V10_SOURCE_COMMIT_BINDING_MISMATCH")
    package_sha = sha_file(package)
    if report.get("package_sha256") != package_sha or report.get("package_size_bytes") != package.stat().st_size:
        failures.append("V10_BUILD_REPORT_PACKAGE_IDENTITY_MISMATCH")
    if report.get("v9_baseline_sha256") != V9_SHA256 or report.get("v9_baseline_size_bytes") != V9_SIZE:
        failures.append("V10_BUILD_REPORT_PARENT_BASELINE_MISMATCH")
    if report.get("assurance_scope_sha256") != scope_sha or report.get("assurance_scope_id") != SCOPE_ID:
        failures.append("V10_BUILD_REPORT_SCOPE_BINDING_MISMATCH")
    if report.get("v9_baseline_embedded_byte_exact") is not True or report.get("v9_functional_members_preserved") is not True:
        failures.append("V10_PARENT_PRESERVATION_CLAIM_MISSING")
    if reproducibility.get("schema") != "CUSTOSZV10_REPRODUCIBILITY/1.0" or reproducibility.get("status") != "PASS":
        failures.append("V10_REPRODUCIBILITY_NOT_PASS")
    if reproducibility.get("source_commit") != candidate_sha or reproducibility.get("first_sha256") != package_sha or reproducibility.get("second_sha256") != package_sha:
        failures.append("V10_REPRODUCIBILITY_BINDING_MISMATCH")
    if not re.search(r"Ran\s+" + str(EXPECTED_TESTS) + r"\s+tests?\s+in\s+", test_log) or not re.search(r"^\s*OK\s*$", test_log, re.M):
        failures.append("V10_G23_TEST_LOG_NOT_PASS_OR_COUNT_MISMATCH")
    formal_record = manifest.get("formal_assurance", {})
    formal_source = formal_record.get("sources", {}).get("GitHubLifecycleSafety.agda", {})
    formal_path = candidate_source / "formal/crfu/GitHubLifecycleSafety.agda"
    if not formal_path.is_file() or formal_source.get("sha256") != sha_file(formal_path):
        failures.append("V10_FORMAL_SOURCE_HASH_BINDING_MISMATCH")
    if formal_source.get("embedded_in_runtime") is not False:
        failures.append("V10_FORMAL_SOURCE_EMBED_STATUS_INVALID")
    if formal_record.get("runtime_implementation_correspondence") is not False:
        failures.append("V10_FORMAL_SCOPE_OVERCLAIMED")
    governance = manifest.get("governance", {})
    if any(governance.get(key) != "NOT_GRANTED" for key in ("g22", "g23", "g24", "certification")):
        failures.append("V10_MANIFEST_FALSE_CERTIFICATION")
    if governance.get("canonical_promotion") != "NOT_AUTHORIZED" or governance.get("operational_authorization") != "NOT_GRANTED":
        failures.append("V10_GOVERNANCE_FALSE_AUTHORIZATION")
    if manifest.get("composition", {}).get("second_worker") is not False:
        failures.append("V10_SECOND_WORKER_INVARIANT_BROKEN")

    # The parent certificate is separately certified and G24-attested. Its
    # certificate digest and decision are included in the G22 evidence record.
    value = {
        "schema": G22_SCHEMA,
        "status": "PASS" if not failures else "FAIL",
        "tested_scope_result": "PASS" if not failures else "FAIL",
        "candidate_commit_sha": candidate_sha,
        "candidate_package_sha256": package_sha,
        "candidate_package_size_bytes": package.stat().st_size,
        "trusted_workflow_sha": args.trusted_workflow_sha,
        "scope_id": SCOPE_ID,
        "scope_sha256": scope_sha,
        "parent_v9_commit_sha": V9_COMMIT,
        "parent_v9_package_sha256": V9_SHA256,
        "parent_v9_package_size_bytes": V9_SIZE,
        "parent_v9_certificate_sha256": sha_file(v9_cert_path),
        "parent_v9_certificate_attestation_verification_sha256": sha_file(parent_attestation_verification),
        "parent_v9_certificate_decision": v9_certificate.get("decision"),
        "parent_v9_certificate_attested": True,
        "changed_paths": changed,
        "canonical_authority_byte_identity": True,
        "v9_runtime_member_preservation": True,
        "formal_source_sha256": formal_source.get("sha256"),
        "test_count": EXPECTED_TESTS,
        "failures": sorted(set(failures)),
        "release_eligible": False,
        "canonical_promotion": "NOT_AUTHORIZED",
        "operational_authorization": "NOT_GRANTED",
        "checked_at_utc": utc_now(),
    }
    write_json(Path(args.out), value)
    print(json.dumps(value, sort_keys=True, indent=2))
    return 0 if not failures else 2


def _run_command(name: str, command: list[str], *, cwd: Path, env: dict[str, str], timeout: int = 90) -> dict[str, Any]:
    try:
        result = subprocess.run(command, cwd=str(cwd), env=env, capture_output=True, text=True, timeout=timeout)
        return {
            "name": name,
            "returncode": result.returncode,
            "status": "PASS" if result.returncode == 0 else "FAIL",
            "stdout_sha256": sha_bytes(result.stdout.encode("utf-8")),
            "stderr_sha256": sha_bytes(result.stderr.encode("utf-8")),
            "stdout_tail": result.stdout[-3000:],
            "stderr_tail": result.stderr[-3000:],
        }
    except (OSError, subprocess.SubprocessError) as exc:
        return {"name": name, "status": "FAIL", "returncode": -1, "error": type(exc).__name__ + ":" + str(exc)}


def g23(args: argparse.Namespace) -> int:
    candidate_dir = Path(args.candidate_dir).resolve()
    candidate_source = Path(args.candidate_source).resolve()
    package = single(candidate_dir, "CUSTOSZV10.pyz")
    package_sha = sha_file(package)
    g22 = read_json(Path(args.g22))
    failures: list[str] = []
    if g22.get("schema") != G22_SCHEMA or g22.get("tested_scope_result") != "PASS":
        failures.append("G22_TESTED_SCOPE_NOT_PASS")
    if g22.get("candidate_commit_sha") != args.candidate_sha or g22.get("candidate_package_sha256") != package_sha:
        failures.append("G22_CANDIDATE_PACKAGE_BINDING_MISMATCH")
    if g22.get("trusted_workflow_sha") != args.trusted_workflow_sha:
        failures.append("G22_TRUSTED_WORKFLOW_SHA_MISMATCH")
    if args.validator_id != G23_VALIDATOR_ID:
        failures.append("G23_VALIDATOR_ID_MISMATCH")

    env = {
        "PATH": os.environ.get("PATH", "/usr/bin:/bin"),
        "HOME": os.environ.get("RUNNER_TEMP", "/tmp"),
        "LANG": "C.UTF-8",
        "PYTHONNOUSERSITE": "1",
        "PYTHONDONTWRITEBYTECODE": "1",
    }
    commands = [
        ("v10-version", [sys.executable, "-I", str(package), "--version"]),
        ("v10-status", [sys.executable, "-I", str(package), "status"]),
        ("crfu-selftest", [sys.executable, "-I", str(package), "crfu", "selftest"]),
        ("v8-selftest", [sys.executable, "-I", str(package), "selftest"]),
        ("v8-status", [sys.executable, "-I", str(package), "status"]),
    ]
    command_results = [_run_command(name, command, cwd=candidate_dir, env=env) for name, command in commands]
    for result in command_results:
        if result["status"] != "PASS":
            failures.append("INDEPENDENT_PACKAGE_COMMAND_FAILED:" + result["name"])

    status_result = next((x for x in command_results if x["name"] == "v10-status"), None)
    if status_result and status_result["status"] == "PASS":
        try:
            parsed = json.loads(status_result["stdout_tail"])
            if parsed.get("artifact_id") != "CUSTOSZV10" or parsed.get("baseline_v9_sha256") != V9_SHA256:
                failures.append("V10_STATUS_OUTPUT_IDENTITY_MISMATCH")
            if parsed.get("certification") != "NOT_GRANTED" or parsed.get("canonical_promotion") != "NOT_AUTHORIZED":
                failures.append("V10_STATUS_FALSE_CERTIFICATION")
        except (ValueError, AttributeError):
            failures.append("V10_STATUS_OUTPUT_NOT_JSON")

    version_result = next((x for x in command_results if x["name"] == "v10-version"), None)
    if not version_result or "CUSTOSZV10 10.0.0-candidate" not in version_result.get("stdout_tail", ""):
        failures.append("V10_VERSION_IDENTITY_OUTPUT_INVALID")
    crfu_result = next((x for x in command_results if x["name"] == "crfu-selftest"), None)
    if crfu_result and crfu_result["status"] == "PASS":
        try:
            crfu_report = json.loads(crfu_result["stdout_tail"])
            if crfu_report.get("status") != "PASS":
                failures.append("CRFU_SELFTEST_REPORT_NOT_PASS")
        except (ValueError, AttributeError):
            failures.append("CRFU_SELFTEST_OUTPUT_NOT_JSON")

    # Run the actual 16-test integration suite in this independent no-secret job.
    test_env = dict(env)
    parent_package = single(candidate_dir, "CUSTOSZV9.pyz")
    test_env["PYTHONPATH"] = str(parent_package)
    test_run = _run_command(
        "v10-isolated-integration-suite",
        [sys.executable, "-m", "unittest", "discover", "-s", "tests", "-p", "test_custoszv10.py", "-v"],
        cwd=candidate_source,
        env=test_env,
        timeout=180,
    )
    test_text = test_run.get("stdout_tail", "") + "\n" + test_run.get("stderr_tail", "")
    if test_run["status"] != "PASS" or not re.search(r"Ran\s+" + str(EXPECTED_TESTS) + r"\s+tests?\s+in\s+", test_text) or not re.search(r"^\s*OK\s*$", test_text, re.M):
        failures.append("G23_INDEPENDENT_INTEGRATION_TESTS_NOT_PASS")
    command_results.append(test_run)

    # Read-only live REST smoke test against the public repository. No token,
    # dispatch, write, webhook mutation, or production workflow action occurs.
    smoke_code = (
        "import sys,json; "
        "sys.path.insert(0, " + repr(str(candidate_source)) + "); "
        "sys.path.insert(0, " + repr(str(parent_package)) + "); "
        "from custoszv10.crfu.github_lifecycle import HeaderAwareGitHubBridge; "
        "bridge=HeaderAwareGitHubBridge(token=None); "
        "payload=bridge.workflow_runs_page('Plomillo','luna-linux-bridge',page=1,per_page=10); "
        "assert isinstance(payload,dict) and isinstance(payload.get('workflow_runs'),list); "
        "print(json.dumps({'total_count':payload.get('total_count'),'rows':len(payload.get('workflow_runs',[]))}))"
    )
    live_result = _run_command(
        "live-github-rest-read-only-smoke",
        [sys.executable, "-I", "-c", smoke_code],
        cwd=candidate_source,
        env=env,
        timeout=45,
    )
    live_result["side_effects"] = "READ_ONLY"
    command_results.append(live_result)
    if live_result["status"] != "PASS":
        failures.append("LIVE_GITHUB_REST_SMOKE_FAILED")

    agda_version = subprocess.run([args.agda, "--version"], capture_output=True, text=True, timeout=30)
    expected_version = "Agda version 2.8.0.2"
    if agda_version.returncode != 0 or expected_version not in agda_version.stdout:
        failures.append("G23_AGDA_TOOLCHAIN_VERSION_MISMATCH")
    formal_source = candidate_source / "formal/crfu/GitHubLifecycleSafety.agda"
    formal_run = _run_command(
        "agda-formal-lifecycle",
        [args.agda, "--no-libraries", "--safe", "--without-K", "-i", ".", "formal/crfu/GitHubLifecycleSafety.agda"],
        cwd=candidate_source,
        env=env,
        timeout=120,
    )
    if formal_run["status"] != "PASS":
        failures.append("G23_AGDA_FORMAL_LIFECYCLE_NOT_PASS")
    command_results.append(formal_run)

    passed = not failures and all(x.get("status") == "PASS" for x in command_results)
    record = {
        "schema": G23_SCHEMA,
        "status": "PASS_FOR_DECLARED_SCOPE" if passed else "FAIL",
        "tested_scope_result": "PASS" if passed else "FAIL",
        "candidate_commit_sha": args.candidate_sha,
        "candidate_package_sha256": package_sha,
        "candidate_package_size_bytes": package.stat().st_size,
        "g22_record_sha256": sha_file(Path(args.g22)),
        "trusted_workflow_sha": args.trusted_workflow_sha,
        "scope_id": SCOPE_ID,
        "scope_sha256": g22.get("scope_sha256"),
        "producer_identity": "CUSTOSZV10_CANDIDATE_BUILD_WORKFLOW",
        "validator_identity": args.validator_id,
        "agda_release": agda_version.stdout.strip(),
        "formal_source_sha256": sha_file(formal_source) if formal_source.is_file() else None,
        "execution_results": command_results,
        "failures": sorted(set(failures)),
        "canonical_G23_status": "HOLD_FULL_CANONICAL_SCOPE_NOT_PROVEN",
        "production_dispatches_performed": False,
        "live_github_test": "READ_ONLY",
        "release_eligible": False,
        "activation_authorized": False,
        "checked_at_utc": utc_now(),
    }
    write_json(Path(args.out), record)
    print(json.dumps(record, sort_keys=True, indent=2))
    return 0 if passed else 2


def g24(args: argparse.Namespace) -> int:
    package = single(Path(args.candidate_dir), "CUSTOSZV10.pyz")
    package_sha = sha_file(package)
    g22 = read_json(Path(args.g22))
    g23 = read_json(Path(args.g23))
    failures: list[str] = []
    if not Path(args.g23_attestation_verification).is_file() or Path(args.g23_attestation_verification).stat().st_size <= 0:
        failures.append("G23_SIGSTORE_ATTESTATION_VERIFICATION_MISSING")
    if g22.get("schema") != G22_SCHEMA or g22.get("tested_scope_result") != "PASS":
        failures.append("G22_NOT_PASS")
    if g23.get("schema") != G23_SCHEMA or g23.get("tested_scope_result") != "PASS":
        failures.append("G23_NOT_PASS")
    for record, name in ((g22, "G22"), (g23, "G23")):
        if record.get("candidate_commit_sha") != args.candidate_sha:
            failures.append(name + "_CANDIDATE_COMMIT_MISMATCH")
        if record.get("candidate_package_sha256") != package_sha:
            failures.append(name + "_PACKAGE_SHA_MISMATCH")
        if record.get("trusted_workflow_sha") != args.trusted_workflow_sha:
            failures.append(name + "_TRUSTED_WORKFLOW_SHA_MISMATCH")
    if g23.get("g22_record_sha256") != sha_file(Path(args.g22)):
        failures.append("G23_G22_RECORD_HASH_MISMATCH")
    if g23.get("scope_id") != SCOPE_ID or g22.get("scope_id") != SCOPE_ID:
        failures.append("G22_G23_SCOPE_ID_MISMATCH")
    if g23.get("scope_sha256") != g22.get("scope_sha256"):
        failures.append("G22_G23_SCOPE_HASH_MISMATCH")
    if failures:
        decision = "HOLD"
        certified = False
    else:
        decision = "CERTIFIED_FOR_DECLARED_STANDALONE_SOFTWARE_SCOPE"
        certified = True
    certificate = {
        "schema": G24_SCHEMA,
        "decision": decision,
        "package_scope_certified": certified,
        "candidate_commit_sha": args.candidate_sha,
        "candidate_package_sha256": package_sha,
        "candidate_package_size_bytes": package.stat().st_size,
        "scope_id": SCOPE_ID,
        "scope_sha256": g22.get("scope_sha256"),
        "parent_v9_commit_sha": V9_COMMIT,
        "parent_v9_package_sha256": V9_SHA256,
        "parent_v9_certificate_sha256": g22.get("parent_v9_certificate_sha256"),
        "parent_v9_certificate_attestation_verification_sha256": g22.get("parent_v9_certificate_attestation_verification_sha256"),
        "g22_record_sha256": sha_file(Path(args.g22)),
        "g23_record_sha256": sha_file(Path(args.g23)),
        "g23_attestation_verification_sha256": sha_file(Path(args.g23_attestation_verification)) if Path(args.g23_attestation_verification).is_file() else None,
        "trusted_workflow_sha": args.trusted_workflow_sha,
        "producer_identity": "CUSTOSZV10_CANDIDATE_BUILD_WORKFLOW",
        "independent_validator_identity": g23.get("validator_identity"),
        "certifier_identity": "CUSTOSZV10_G24_GITHUB_ATTESTED_WORKFLOW_JOB",
        "g22_tested_scope_result": g22.get("tested_scope_result"),
        "g23_tested_scope_result": g23.get("tested_scope_result"),
        "g23_live_github_test": g23.get("live_github_test", "READ_ONLY" if g23.get("tested_scope_result") == "PASS" else "FAILED"),
        "failures": sorted(set(failures)),
        "canonical_G01_G24_status": "HOLD_FULL_CANONICAL_SCOPE_NOT_PROVEN",
        "protected_v25_exact_byte_comparison": "UNAVAILABLE_V25_BASELINE_NOT_PRESENT_IN_REPOSITORY",
        "formal_runtime_implementation_correspondence": "NOT_PROVEN",
        "production_workflow_dispatches": "NOT_RUN_OUTSIDE_DECLARED_SCOPE",
        "production_host_mTLS_or_remote_rollback": "NOT_RUN_OUTSIDE_DECLARED_SCOPE",
        "C05_modification": False,
        "v9_certificate_propagation": False,
        "canonical_promotion": "NOT_AUTHORIZED",
        "operational_authorization": "NOT_GRANTED",
        "full_release_eligible": False,
        "activation_authorized": False,
        "certification": "CERTIFIED_FOR_DECLARED_SCOPE" if certified else "NOT_GRANTED",
        "issued_at_utc": utc_now(),
    }
    write_json(Path(args.out), certificate)
    print(json.dumps(certificate, sort_keys=True, indent=2))
    return 0 if certified else 2


def main() -> int:
    parser = argparse.ArgumentParser()
    sub = parser.add_subparsers(dest="gate", required=True)
    for name in ("g22", "g23", "g24"):
        command = sub.add_parser(name)
        command.add_argument("--candidate-dir", required=True)
        command.add_argument("--candidate-sha", required=True)
        command.add_argument("--trusted-workflow-sha", required=True)
        command.add_argument("--out", required=True)
        if name == "g22":
            command.add_argument("--candidate-source", required=True)
            command.add_argument("--trusted-source", required=True)
            command.add_argument("--parent-dir", required=True)
            command.add_argument("--parent-attestation-verification", required=True)
        elif name == "g23":
            command.add_argument("--candidate-source", required=True)
            command.add_argument("--validator-id", required=True)
            command.add_argument("--g22", required=True)
            command.add_argument("--agda", required=True)
        else:
            command.add_argument("--g22", required=True)
            command.add_argument("--g23", required=True)
            command.add_argument("--g23-attestation-verification", required=True)
    args = parser.parse_args()
    try:
        return {"g22": g22, "g23": g23, "g24": g24}[args.gate](args)
    except Exception as exc:
        record = {
            "schema": "CUSTOSZV10_GATE_FAILURE/1.0",
            "gate": args.gate,
            "status": "HOLD",
            "tested_scope_result": "HOLD",
            "candidate_commit_sha": getattr(args, "candidate_sha", None),
            "release_eligible": False,
            "certification": "NOT_GRANTED",
            "reason": type(exc).__name__ + ":" + str(exc),
            "checked_at_utc": utc_now(),
        }
        write_json(Path(args.out), record)
        print(json.dumps(record, sort_keys=True, indent=2))
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
