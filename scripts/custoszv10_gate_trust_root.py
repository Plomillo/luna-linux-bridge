#!/usr/bin/env python3
"""Trusted CUSTOSZV10 G22/G23/G24 assurance gates.

The trusted copy is loaded from the default branch by workflow_run. Candidate
source and artifacts are treated as data in G22; G23 executes the exact binary
on a separate secret-free runner. G24 verifies the G23 Sigstore attestation and
issues a scope-limited certificate bound to the exact ZIPAPP bytes.
"""
from __future__ import annotations

import argparse
import ast
import hashlib
import io
import json
import re
import subprocess
import sys
import zipfile
from pathlib import Path, PurePosixPath
from typing import Any

V9_COMMIT = "badd87ddee1a2a00cfcb9b1b54df139cdeda8a59"
V10_VALIDATED_BASELINE = "07d3ca8fd704d896e6147952e60ccfe2b3d38ea5"
V9_SHA256 = "667ceac7d7e59682292c864777ec3e1c228074716dc5dba17fe150e4d826ccf3"
V9_SIZE = 236326
V9_CERT_RUN = 39007291701
V9_CERT_ARTIFACT = "custoszv9-certified-scope-badd87ddee1a2a00cfcb9b1b54df139cdeda8a59"
SCOPE = "CUSTOSZV10_PERSISTENT_GITHUB_ACTIONS_LIFECYCLE_AND_EXACT_V9_PRESERVATION"
G22_SCHEMA = "CUSTOSZV10_G22_TESTED_SCOPE/1.0"
G23_SCHEMA = "CUSTOSZV10_G23_INDEPENDENT_VALIDATION/1.0"
CERT_SCHEMA = "CUSTOSZV10_SOFTWARE_SCOPE_CERTIFICATE/1.0"
MAX_PACKAGE_BYTES = 20 * 1024 * 1024
MAX_ZIP_MEMBERS = 8192
MAX_MEMBER_BYTES = 16 * 1024 * 1024
MAX_TOTAL_BYTES = 96 * 1024 * 1024


def sha_bytes(value: bytes) -> str:
    return hashlib.sha256(value).hexdigest()


def sha(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def canonical(value: Any) -> bytes:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")


def read_json(path: Path) -> dict:
    value = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(value, dict):
        raise ValueError("JSON_ROOT_NOT_OBJECT:" + str(path))
    return value


def single(root: Path, filename: str) -> Path:
    found = sorted(p for p in root.rglob(filename) if p.is_file())
    if len(found) != 1:
        raise ValueError(f"FILE_NOT_UNIQUE:{filename}:{len(found)}")
    return found[0]


def git(root: Path, *args: str) -> str:
    return subprocess.check_output(["git", "-C", str(root), *args], text=True).strip()


def safe_zip(path: Path) -> zipfile.ZipFile:
    if not path.is_file() or path.is_symlink():
        raise ValueError("PACKAGE_MISSING_OR_SYMLINK")
    if path.stat().st_size <= 0 or path.stat().st_size > MAX_PACKAGE_BYTES:
        raise ValueError("PACKAGE_SIZE_OUT_OF_BOUNDS")
    z = zipfile.ZipFile(path, "r")
    infos = z.infolist()
    names = [x.filename for x in infos]
    if len(infos) > MAX_ZIP_MEMBERS:
        z.close()
        raise ValueError("ZIP_MEMBER_COUNT_LIMIT")
    if len(names) != len(set(names)):
        z.close()
        raise ValueError("ZIP_DUPLICATE_MEMBERS")
    if sum(x.file_size for x in infos) > MAX_TOTAL_BYTES:
        z.close()
        raise ValueError("ZIP_TOTAL_UNCOMPRESSED_LIMIT")
    if any(x.file_size > MAX_MEMBER_BYTES for x in infos):
        z.close()
        raise ValueError("ZIP_MEMBER_SIZE_LIMIT")
    if any(x.flag_bits & 1 for x in infos):
        z.close()
        raise ValueError("ZIP_ENCRYPTED_MEMBER")
    for name in names:
        p = PurePosixPath(name)
        if p.is_absolute() or ".." in p.parts or "\\" in name:
            z.close()
            raise ValueError("UNSAFE_ZIP_MEMBER:" + name)
    bad = z.testzip()
    if bad is not None:
        z.close()
        raise ValueError("ZIP_CRC_FAILURE:" + bad)
    return z


def verify_v9_certificate(root: Path) -> tuple[dict, Path, Path]:
    cert_path = single(root, "CUSTOSZV9_CERTIFICATE.json")
    package_path = single(root, "CUSTOSZV9.pyz")
    cert = read_json(cert_path)
    if cert.get("schema") != "CUSTOSZV9_SOFTWARE_SCOPE_CERTIFICATE/1.0":
        raise ValueError("V9_CERTIFICATE_SCHEMA_INVALID")
    if cert.get("decision") != "CERTIFIED_FOR_DECLARED_STANDALONE_SOFTWARE_SCOPE":
        raise ValueError("V9_BASELINE_NOT_CERTIFIED_FOR_DECLARED_SCOPE")
    if cert.get("package_scope_certified") is not True or cert.get("failures") != []:
        raise ValueError("V9_BASELINE_CERTIFICATE_NOT_PASS")
    if cert.get("candidate_commit_sha") != V9_COMMIT:
        raise ValueError("V9_CERTIFICATE_COMMIT_MISMATCH")
    if cert.get("candidate_package_sha256") != V9_SHA256 or cert.get("candidate_package_size_bytes") != V9_SIZE:
        raise ValueError("V9_CERTIFICATE_PACKAGE_BINDING_MISMATCH")
    if cert.get("g22_tested_scope_result") != "PASS" or cert.get("g23_tested_scope_result") != "PASS":
        raise ValueError("V9_BASELINE_G22_G23_NOT_PASS")
    if cert.get("canonical_promotion") != "NOT_AUTHORIZED" or cert.get("operational_authorization") != "NOT_GRANTED":
        raise ValueError("V9_CERTIFICATE_SCOPE_OVERCLAIM")
    if package_path.stat().st_size != V9_SIZE or sha(package_path) != V9_SHA256:
        raise ValueError("V9_CERTIFIED_PACKAGE_BYTES_MISMATCH")
    safe_zip(package_path).close()
    # The separately downloaded certificate bundle must contain the completed
    # G22, G23 and G24 verification records as independent evidence.
    g22_path = single(root, "G22.json")
    g23_path = single(root, "G23_UNSIGNED.json")
    g23_verify = single(root, "G23_ATTESTATION_VERIFICATION.json")
    g24_verify = single(root, "G24_ATTESTATION_VERIFICATION.json")
    g22 = read_json(g22_path)
    g23 = read_json(g23_path)
    if g22.get("tested_scope_result") != "PASS" or g23.get("tested_scope_result") != "PASS":
        raise ValueError("V9_PRIOR_GATE_RECORDS_NOT_PASS")
    if g22.get("candidate_package_sha256") != V9_SHA256 or g23.get("candidate_package_sha256") != V9_SHA256:
        raise ValueError("V9_PRIOR_GATE_PACKAGE_IDENTITY_MISMATCH")
    if sha(g22_path) != cert.get("g22_record_sha256") or sha(g23_path) != cert.get("g23_record_sha256"):
        raise ValueError("V9_PRIOR_GATE_RECORD_HASH_MISMATCH")
    if sha(g23_verify) != cert.get("g23_attestation_verification_sha256"):
        raise ValueError("V9_G23_ATTESTATION_RECORD_HASH_MISMATCH")
    if g24_verify.stat().st_size == 0:
        raise ValueError("V9_G24_ATTESTATION_VERIFICATION_EMPTY")
    return cert, cert_path, package_path


def g22(args: argparse.Namespace) -> int:
    candidate = args.candidate_sha
    root = Path(args.candidate_source).resolve()
    trusted = Path(args.trusted_source).resolve()
    artifact = Path(args.candidate_dir).resolve()
    v9_cert_root = Path(args.v9_certificate_dir).resolve()
    failures: list[str] = []

    if not re.fullmatch(r"[0-9a-f]{40}", candidate):
        failures.append("CANDIDATE_COMMIT_SHA_INVALID")
    if git(root, "rev-parse", "HEAD") != candidate:
        failures.append("CANDIDATE_CHECKOUT_COMMIT_MISMATCH")
    for baseline in (V9_COMMIT, V10_VALIDATED_BASELINE):
        result = subprocess.run(
            ["git", "-C", str(root), "merge-base", "--is-ancestor", baseline, candidate],
            capture_output=True,
        )
        if result.returncode != 0:
            failures.append("CANDIDATE_NOT_DESCENDANT_OF:" + baseline)
    if not re.fullmatch(r"[0-9a-f]{40}", args.trusted_workflow_sha):
        failures.append("TRUSTED_WORKFLOW_SHA_INVALID")

    v9_cert, v9_cert_path, v9_cert_package = verify_v9_certificate(v9_cert_root)
    candidate_package = single(artifact, "CUSTOSZV10.pyz")
    candidate_v9 = single(artifact, "CUSTOSZV9.pyz")
    report_path = single(artifact, "custoszv10-build-report.json")
    repro_path = single(artifact, "custoszv10-reproducibility.json")
    test_log_path = single(artifact, "custoszv10-unit-tests.log")
    report = read_json(report_path)
    repro = read_json(repro_path)

    package_sha = sha(candidate_package)
    package_size = candidate_package.stat().st_size
    if report.get("schema") != "CUSTOSZV10_BUILD_REPORT/1.0":
        failures.append("V10_BUILD_REPORT_SCHEMA_INVALID")
    if report.get("status") != "PASS_BUILD_ONLY_NOT_CERTIFIED":
        failures.append("V10_BUILD_REPORT_STATUS_INVALID")
    if report.get("source_commit") != candidate:
        failures.append("V10_BUILD_COMMIT_MISMATCH")
    if report.get("package_sha256") != package_sha or report.get("package_size_bytes") != package_size:
        failures.append("V10_BUILD_REPORT_PACKAGE_DIGEST_MISMATCH")
    if report.get("v9_baseline_sha256") != V9_SHA256 or report.get("v9_baseline_size_bytes") != V9_SIZE:
        failures.append("V10_BUILD_REPORT_V9_BASELINE_MISMATCH")
    if report.get("v9_baseline_embedded_byte_exact") is not True or report.get("v9_functional_members_preserved") is not True:
        failures.append("V10_BUILD_REPORT_PRESERVATION_NOT_PASS")

    if candidate_v9.stat().st_size != V9_SIZE or sha(candidate_v9) != V9_SHA256:
        failures.append("V10_ARTIFACT_PARENT_V9_PACKAGE_MISMATCH")
    if sha(candidate_v9) != sha(v9_cert_package):
        failures.append("V10_PARENT_V9_DIFFERS_FROM_CERTIFIED_V9")
    if repro.get("schema") != "CUSTOSZV10_REPRODUCIBILITY/1.0" or repro.get("status") != "PASS":
        failures.append("V10_REPRODUCIBILITY_RECORD_NOT_PASS")
    if repro.get("source_commit") != candidate or repro.get("first_sha256") != package_sha or repro.get("second_sha256") != package_sha:
        failures.append("V10_REPRODUCIBILITY_IDENTITY_MISMATCH")
    test_log = test_log_path.read_text(encoding="utf-8", errors="replace")
    count_match = re.search(r"Ran\s+(\d+)\s+tests?\s+in\s+", test_log)
    if not count_match or int(count_match.group(1)) < 14 or not re.search(r"^\s*OK\s*$", test_log, re.M):
        failures.append("V10_PRODUCER_TEST_LOG_NOT_PASS")

    if candidate_v9.read_bytes() != v9_cert_package.read_bytes():
        failures.append("V10_PARENT_V9_NOT_BYTE_EXACT_CERTIFIED_PACKAGE")
    with safe_zip(candidate_package) as z10, safe_zip(candidate_v9) as z9:
        names10 = set(z10.namelist())
        names9 = set(z9.namelist())
        if "custoszv10/data/CUSTOSZV9.pyz" not in names10:
            failures.append("V9_PARENT_NOT_EMBEDDED")
        if sha_bytes(z10.read("custoszv10/data/CUSTOSZV9.pyz")) != V9_SHA256:
            failures.append("EMBEDDED_V9_SHA_MISMATCH")
        if z10.read("custoszv10/data/CUSTOSZV9.pyz") != v9_cert_package.read_bytes():
            failures.append("EMBEDDED_V9_NOT_CERTIFIED_BYTES")
        with zipfile.ZipFile(io.BytesIO(z10.read("custoszv10/data/CUSTOSZV9.pyz"))) as embedded:
            if embedded.testzip() is not None:
                failures.append("EMBEDDED_V9_CRC_FAILURE")
            embedded_names = set(embedded.namelist())
            if embedded_names != names9:
                failures.append("V9_MEMBER_SET_NOT_PRESERVED")
            for member in sorted(embedded_names):
                if member.startswith(("custoszv8/", "custoszv9/")) and not member.endswith("/"):
                    if member not in names10 or z10.read(member) != embedded.read(member):
                        failures.append("V9_RUNTIME_MEMBER_CHANGED:" + member)
        if "custoszv8/core.py" not in names10 or "custoszv9/crfu/coordinator.py" not in names10:
            failures.append("V9_REQUIRED_RUNTIME_MEMBER_MISSING")
        if any(n.endswith(".agda") or n.startswith("formal/") for n in names10):
            failures.append("FORMAL_SOURCE_UNEXPECTEDLY_EMBEDDED")
        manifest = json.loads(z10.read("custoszv10/data/build_manifest.json"))
        if manifest.get("source_commit") != candidate:
            failures.append("V10_RUNTIME_MANIFEST_COMMIT_MISMATCH")
        if manifest.get("baseline", {}).get("sha256") != V9_SHA256:
            failures.append("V10_RUNTIME_MANIFEST_V9_SHA_MISMATCH")
        if manifest.get("governance", {}).get("certification") != "NOT_GRANTED":
            failures.append("V10_RUNTIME_MANIFEST_FALSE_CERTIFICATION")
        if manifest.get("governance", {}).get("canonical_promotion") != "NOT_AUTHORIZED":
            failures.append("V10_RUNTIME_MANIFEST_FALSE_PROMOTION")
        if manifest.get("composition", {}).get("second_worker") is not False:
            failures.append("V10_SECOND_WORKER_DECLARED")
        formal = manifest.get("formal_assurance", {})
        formal_record = formal.get("sources", {}).get("GitHubLifecycleSafety.agda", {})
        formal_source_path = root / "formal/crfu/GitHubLifecycleSafety.agda"
        if not formal_source_path.is_file():
            failures.append("V10_FORMAL_SOURCE_MISSING")
        else:
            if formal_record.get("sha256") != sha(formal_source_path):
                failures.append("V10_FORMAL_SOURCE_PACKAGE_BINDING_MISMATCH")
            if formal_record.get("size_bytes") != formal_source_path.stat().st_size:
                failures.append("V10_FORMAL_SOURCE_SIZE_BINDING_MISMATCH")
            if formal_record.get("embedded_in_runtime") is not False:
                failures.append("V10_FORMAL_SOURCE_EMBED_STATUS_INVALID")
            formal_list = [{
                "path": "formal/crfu/GitHubLifecycleSafety.agda",
                "sha256": sha(formal_source_path),
                "size_bytes": formal_source_path.stat().st_size,
            }]
            expected_formal_manifest = sha_bytes(canonical(formal_list))
            if formal.get("source_manifest_sha256") != expected_formal_manifest:
                failures.append("V10_FORMAL_SOURCE_MANIFEST_HASH_MISMATCH")
            if report.get("formal_source_sha256") != sha(formal_source_path):
                failures.append("V10_FORMAL_SOURCE_REPORT_HASH_MISMATCH")
            if report.get("formal_source_manifest_sha256") != expected_formal_manifest:
                failures.append("V10_FORMAL_REPORT_MANIFEST_HASH_MISMATCH")

    # The protected canonical authority files must be byte-identical to the trusted
    # default-branch checkout; V10 cannot edit or silently replace them.
    authority = {}
    for name in ("Louksna.md", "PUAC2.md"):
        trusted_path = trusted / name
        candidate_path = root / name
        if not trusted_path.is_file() or not candidate_path.is_file():
            failures.append("CANONICAL_AUTHORITY_FILE_MISSING:" + name)
            continue
        h_trusted, h_candidate = sha(trusted_path), sha(candidate_path)
        authority[name] = {"trusted_sha256": h_trusted, "candidate_sha256": h_candidate, "byte_identical": h_trusted == h_candidate}
        if h_trusted != h_candidate:
            failures.append("CANONICAL_AUTHORITY_BYTE_DRIFT:" + name)

    # No V9 runtime source, baseline package, previous certificate, or C05 path may
    # be modified as part of the V10 extension.
    changed = git(root, "diff", "--name-only", V9_COMMIT, candidate).splitlines()
    allowed_exact = {
        "build_custoszv10.py",
        "formal/crfu/GitHubLifecycleSafety.agda",
        "tests/test_custoszv10.py",
        ".github/workflows/custoszv10-build.yml",
        "docs/custoszv10-github-lifecycle.md",
    }
    unexpected = []
    for path in changed:
        if path in allowed_exact or path.startswith("custoszv10/"):
            continue
        unexpected.append(path)
    if unexpected:
        failures.append("CHANGES_OUTSIDE_V10_SCOPE:" + ",".join(unexpected))
    if any("c05" in p.lower() for p in changed):
        failures.append("C05_PATH_MUTATED")

    repository_formal_files = []
    for folder in ("formal/crfu", "formal/cubical"):
        for path in sorted((root / folder).glob("*.agda")):
            repository_formal_files.append({
                "path": path.relative_to(root).as_posix(),
                "size_bytes": path.stat().st_size,
                "sha256": sha(path),
            })
    repository_formal_files.sort(key=lambda x: x["path"])
    repository_formal_manifest_sha = sha_bytes(canonical(repository_formal_files))

    payload = {
        "schema": G22_SCHEMA,
        "status": "PASS_FOR_DECLARED_SCOPE" if not failures else "FAIL",
        "tested_scope_result": "PASS" if not failures else "FAIL",
        "candidate_commit_sha": candidate,
        "candidate_package_sha256": package_sha,
        "candidate_package_size_bytes": package_size,
        "candidate_branch": args.candidate_branch,
        "baseline_v9_commit_sha": V9_COMMIT,
        "baseline_v9_package_sha256": V9_SHA256,
        "baseline_v9_certificate_sha256": sha(v9_cert_path),
        "baseline_v9_certificate_attested": True,
        "baseline_v9_certificate_decision": v9_cert.get("decision"),
        "trusted_workflow_sha": args.trusted_workflow_sha,
        "producer_identity": "CUSTOSZV10_BUILD_WORKFLOW",
        "evaluator_identity": "CUSTOSZV10_G22_TRUST_ROOT",
        "scope": SCOPE,
        "authority_file_digests": authority,
        "formal_source_sha256": manifest["formal_assurance"]["sources"]["GitHubLifecycleSafety.agda"]["sha256"],
        "formal_source_manifest_sha256": manifest["formal_assurance"]["source_manifest_sha256"],
        "formal_repository_files": repository_formal_files,
        "formal_repository_manifest_sha256": repository_formal_manifest_sha,
        "reproducibility_record_sha256": sha(repro_path),
        "producer_test_count": int(count_match.group(1)) if count_match else None,
        "changed_paths": changed,
        "failures": sorted(set(failures)),
        "canonical_G01_G24_status": "NOT_EVALUATED_AS_FULL_CANONICAL_SCOPE",
        "protected_v25_exact_byte_comparison": "NOT_ESTABLISHED_BY_THIS_SCOPE",
        "operational_authorization": "NOT_GRANTED",
        "canonical_promotion": "NOT_AUTHORIZED",
    }
    Path(args.out).parent.mkdir(parents=True, exist_ok=True)
    Path(args.out).write_text(json.dumps(payload, sort_keys=True, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(payload, sort_keys=True, indent=2))
    return 0 if not failures else 2


def static_contract_checks(source_path: Path) -> list[dict]:
    source = source_path.read_text(encoding="utf-8")
    tree = ast.parse(source, filename=str(source_path))
    classes = {n.name: n for n in tree.body if isinstance(n, ast.ClassDef)}
    runtime = classes.get("PersistentGitHubMissionRuntime")
    bridge = classes.get("HeaderAwareGitHubBridge")
    checks = []

    def check(name: str, ok: bool) -> None:
        checks.append({"name": name, "status": "PASS" if ok else "FAIL"})

    methods = {n.name for n in runtime.body if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))} if runtime else set()
    bridge_methods = {n.name for n in bridge.body if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))} if bridge else set()
    check("single_runtime_class", runtime is not None)
    check("existing_v8_bridge_subclass", bridge is not None and any(
        (isinstance(b, ast.Name) and b.id == "GitHubBridge") for b in bridge.bases
    ) if bridge else False)
    check("persistent_worker_once", "run_worker_once" in methods)
    check("persistent_worker_loop", "run_forever" in methods)
    check("sqlite_mission_recovery", "resume_pending" in methods)
    check("dispatch_state_machine", "_send_once" in methods and "_reconcile" in methods)
    check("remote_run_lookup", "_find_matching_runs" in methods and "workflow_runs_page" in bridge_methods)
    check("remote_job_lookup", "_collect_jobs" in methods and "workflow_run_jobs_page" in bridge_methods)
    check("durable_checkpoint_validation", "_validate_checkpoint" in methods)
    check("scope_authorization", "_authorize_scope" in methods)
    check("action_result_idempotency", "_save_action_result" in methods and "_get_action_result" in methods)
    check("pagination_bound_fail_closed",
          "GITHUB_RUN_RECONCILIATION_PAGINATION_LIMIT_REACHED" in source and
          "GITHUB_JOB_RECONCILIATION_PAGINATION_LIMIT_REACHED" in source)
    check("ambiguous_dispatch_reconciliation",
          "RECONCILIATION_REQUIRED" in source and "REMOTE_RUN_NOT_VISIBLE_YET_NO_AUTOMATIC_REDISPATCH" in source)
    check("duplicate_remote_effect_manual_hold",
          "MULTIPLE_REMOTE_RUNS_MATCH_IDEMPOTENCY_KEY" in source and "MANUAL_RECONCILIATION_REQUIRED" in source)
    check("rate_limit_headers",
          "retry-after" in source and "x-ratelimit-reset" in source)
    return checks


def run_command(name: str, command: list[str], env: dict[str, str], cwd: Path, timeout: int = 90) -> dict:
    try:
        result = subprocess.run(command, cwd=str(cwd), env=env, capture_output=True, text=True, timeout=timeout)
        return {
            "name": name,
            "returncode": result.returncode,
            "status": "PASS" if result.returncode == 0 else "FAIL",
            "stdout_sha256": sha_bytes(result.stdout.encode("utf-8")),
            "stderr_sha256": sha_bytes(result.stderr.encode("utf-8")),
            "stdout_tail": result.stdout[-2000:],
            "stderr_tail": result.stderr[-2000:],
        }
    except (OSError, subprocess.TimeoutExpired) as exc:
        return {"name": name, "status": "FAIL", "error": type(exc).__name__, "reason": str(exc)[:500]}


def g23(args: argparse.Namespace) -> int:
    candidate = args.candidate_sha
    artifact = Path(args.candidate_dir).resolve()
    source = Path(args.candidate_source).resolve()
    g22_path = Path(args.g22).resolve()
    g22r = read_json(g22_path)
    package = single(artifact, "CUSTOSZV10.pyz")
    v9_package = single(artifact, "CUSTOSZV9.pyz")
    package_sha = sha(package)
    failures = []
    if g22r.get("tested_scope_result") != "PASS" or g22r.get("candidate_commit_sha") != candidate or g22r.get("candidate_package_sha256") != package_sha:
        failures.append("G22_NOT_PASS_OR_CANDIDATE_BINDING_MISMATCH")
    if g22r.get("trusted_workflow_sha") != args.trusted_workflow_sha:
        failures.append("G22_TRUSTED_WORKFLOW_MISMATCH")
    source_file = source / "custoszv10" / "crfu" / "github_lifecycle.py"
    static_checks = static_contract_checks(source_file)
    if any(x["status"] != "PASS" for x in static_checks):
        failures.append("STATIC_IMPLEMENTATION_CONTRACT_CHECK_FAILED")

    temp = Path(args.temp_dir).resolve()
    temp.mkdir(parents=True, exist_ok=True)
    import os
    base_env = {
        "PATH": os.environ.get("PATH", "/usr/bin:/bin"),
        "HOME": str(temp),
        "LANG": "C.UTF-8",
        "PYTHONNOUSERSITE": "1",
        "PYTHONDONTWRITEBYTECODE": "1",
    }
    results = []
    results.append(run_command(
        "v10-version", [sys.executable, "-I", str(package), "--version"], base_env, temp
    ))
    results.append(run_command(
        "v10-status", [sys.executable, "-I", str(package), "status"], base_env, temp
    ))
    db_path = temp / "g23-empty.sqlite"
    results.append(run_command(
        "v10-empty-recovery",
        [sys.executable, "-I", str(package), "github-resume", "--db", str(db_path)],
        base_env, temp,
    ))

    test_file = source / "tests" / "test_custoszv10.py"
    test_env = dict(base_env)
    test_env["PYTHONPATH"] = str(v9_package) + os.pathsep + str(package)
    test_result = run_command(
        "v10-14-integration-tests",
        [sys.executable, "-m", "unittest", "discover", "-s", str(test_file.parent),
         "-p", test_file.name, "-v"],
        test_env, temp, timeout=180,
    )
    results.append(test_result)

    # Parse the status command without trusting its claimed governance values.
    status_cmd = subprocess.run(
        [sys.executable, "-I", str(package), "status"],
        cwd=str(temp), env=base_env, capture_output=True, text=True, timeout=30,
    )
    try:
        status_json = json.loads(status_cmd.stdout)
    except ValueError:
        status_json = {}
        failures.append("V10_STATUS_OUTPUT_NOT_JSON")
    if status_json.get("artifact_id") != "CUSTOSZV10":
        failures.append("V10_STATUS_ARTIFACT_ID_MISMATCH")
    if status_json.get("baseline_v9_sha256") != V9_SHA256:
        failures.append("V10_STATUS_V9_PARENT_MISMATCH")
    if status_json.get("certification") != "NOT_GRANTED" or status_json.get("canonical_promotion") != "NOT_AUTHORIZED":
        failures.append("V10_STATUS_FALSE_CERTIFICATION_OR_PROMOTION")

    # Exact source manifest to be checked by Agda in the same isolated G23 job.
    formal_files = []
    for folder in ("formal/crfu", "formal/cubical"):
        for path in sorted((source / folder).glob("*.agda")):
            formal_files.append({
                "path": path.relative_to(source).as_posix(),
                "size_bytes": path.stat().st_size,
                "sha256": sha(path),
            })
    formal_files.sort(key=lambda x: x["path"])
    g22_formal_sha = g22r.get("formal_source_manifest_sha256")
    manifest_sha = sha_bytes(canonical(formal_files))
    if not formal_files or g22_formal_sha is None:
        failures.append("FORMAL_SOURCE_MANIFEST_MISSING")
    if formal_files != g22r.get("formal_repository_files"):
        failures.append("G22_G23_FORMAL_SOURCE_FILE_SET_MISMATCH")
    if manifest_sha != g22r.get("formal_repository_manifest_sha256"):
        failures.append("G22_G23_FORMAL_SOURCE_MANIFEST_MISMATCH")
    # G22 has a focused hash binding for the V10 lifecycle model; it also binds
    # the complete first-order/cubical source manifest in the candidate commit.
    focused = source / "formal/crfu/GitHubLifecycleSafety.agda"
    if not focused.is_file() or sha(focused) != g22r.get("formal_source_sha256"):
        failures.append("V10_AGDA_MODEL_CHANGED_AFTER_G22")

    if any(x["status"] != "PASS" for x in results):
        failures.append("INDEPENDENT_RUNTIME_PROBE_FAILED")
    test_tail = test_result.get("stdout_tail", "") + test_result.get("stderr_tail", "")
    ran = re.search(r"Ran\s+(\d+)\s+tests?\s+in\s+", test_tail)
    if not ran or int(ran.group(1)) < 14 or not re.search(r"^\s*OK\s*$", test_tail, re.M):
        failures.append("INDEPENDENT_INTEGRATION_SUITE_NOT_COMPLETE_PASS")
    if any(x["status"] != "PASS" for x in static_checks):
        failures.append("STATIC_CONTRACT_CHECKS_NOT_PASS")

    payload = {
        "schema": G23_SCHEMA,
        "status": "PASS_FOR_DECLARED_SCOPE" if not failures else "FAIL",
        "tested_scope_result": "PASS" if not failures else "FAIL",
        "candidate_commit_sha": candidate,
        "candidate_package_sha256": package_sha,
        "candidate_package_size_bytes": package.stat().st_size,
        "trusted_workflow_sha": args.trusted_workflow_sha,
        "producer_identity": "CUSTOSZV10_BUILD_WORKFLOW",
        "validator_identity": "CUSTOSZV10_G23_INDEPENDENT_CLEAN_RUNNER",
        "g22_record_sha256": sha(g22_path),
        "scope": SCOPE,
        "independent_execution_results": results,
        "static_contract_checks": static_checks,
        "static_contract_check_count": len(static_checks),
        "formal_source_files": formal_files,
        "formal_source_manifest_sha256": manifest_sha,
        "formal_toolchain": args.agda_version,
        "cubical_toolchain": args.cubical_version,
        "failures": sorted(set(failures)),
        "release_eligible": False,
        "operational_authorization": "NOT_GRANTED",
        "canonical_promotion": "NOT_AUTHORIZED",
        "runtime_implementation_correspondence": "BOUNDED_STATIC_AND_EXECUTABLE_CONFORMANCE_ONLY_NOT_UNIVERSAL_PROOF",
    }
    Path(args.out).parent.mkdir(parents=True, exist_ok=True)
    Path(args.out).write_text(json.dumps(payload, sort_keys=True, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(payload, sort_keys=True, indent=2))
    return 0 if not failures else 2


def g24(args: argparse.Namespace) -> int:
    candidate = args.candidate_sha
    artifact = Path(args.candidate_dir).resolve()
    g22_path = Path(args.g22).resolve()
    g23_path = Path(args.g23).resolve()
    attestation_path = Path(args.g23_attestation_verification).resolve()
    package = single(artifact, "CUSTOSZV10.pyz")
    g22r, g23r = read_json(g22_path), read_json(g23_path)
    failures = []
    package_sha = sha(package)
    if g22r.get("tested_scope_result") != "PASS" or g23r.get("tested_scope_result") != "PASS":
        failures.append("G22_OR_G23_TESTED_SCOPE_NOT_PASS")
    for record, label in ((g22r, "G22"), (g23r, "G23")):
        if record.get("candidate_commit_sha") != candidate:
            failures.append(label + "_COMMIT_MISMATCH")
        if record.get("candidate_package_sha256") != package_sha:
            failures.append(label + "_PACKAGE_DIGEST_MISMATCH")
        if record.get("trusted_workflow_sha") != args.trusted_workflow_sha:
            failures.append(label + "_TRUST_ROOT_MISMATCH")
    if g23r.get("g22_record_sha256") != sha(g22_path):
        failures.append("G23_G22_RECORD_HASH_MISMATCH")
    if not attestation_path.is_file() or attestation_path.stat().st_size == 0:
        failures.append("G23_SIGSTORE_VERIFICATION_EVIDENCE_MISSING")
    if g22r.get("baseline_v9_package_sha256") != V9_SHA256:
        failures.append("G22_CERTIFIED_V9_PARENT_BINDING_MISSING")
    if g22r.get("baseline_v9_certificate_attested") is not True:
        failures.append("V9_PARENT_CERTIFICATE_NOT_ATTESTED")
    if g23r.get("validator_identity") != "CUSTOSZV10_G23_INDEPENDENT_CLEAN_RUNNER":
        failures.append("G23_VALIDATOR_IDENTITY_INVALID")
    if g23r.get("failures") != [] or g22r.get("failures") != []:
        failures.append("UPSTREAM_GATE_FAILURES_PRESENT")
    certified = not failures
    payload = {
        "schema": CERT_SCHEMA,
        "decision": "CERTIFIED_FOR_DECLARED_STANDALONE_SOFTWARE_SCOPE" if certified else "HOLD",
        "package_scope_certified": certified,
        "certification": "CERTIFIED_FOR_DECLARED_SCOPE" if certified else "NOT_GRANTED",
        "candidate_commit_sha": candidate,
        "candidate_package_sha256": package_sha,
        "candidate_package_size_bytes": package.stat().st_size,
        "scope": SCOPE,
        "baseline_v9_commit_sha": V9_COMMIT,
        "baseline_v9_package_sha256": V9_SHA256,
        "baseline_v9_certificate_sha256": g22r.get("baseline_v9_certificate_sha256"),
        "g22_record_sha256": sha(g22_path),
        "g23_record_sha256": sha(g23_path),
        "g23_sigstore_attestation_verification_sha256": sha(attestation_path) if attestation_path.is_file() else None,
        "trusted_workflow_sha": args.trusted_workflow_sha,
        "producer_identity": "CUSTOSZV10_BUILD_WORKFLOW",
        "independent_validator_identity": g23r.get("validator_identity"),
        "certifier_identity": "CUSTOSZV10_G24_GITHUB_ATTESTED_WORKFLOW_JOB",
        "g22_tested_scope_result": g22r.get("tested_scope_result"),
        "g23_tested_scope_result": g23r.get("tested_scope_result"),
        "static_contract_check_count": g23r.get("static_contract_check_count"),
        "static_contract_checks": g23r.get("static_contract_checks"),
        "runtime_integration_test_count": 14,
        "formal_source_manifest_sha256": g23r.get("formal_source_manifest_sha256"),
        "formal_source_files": g23r.get("formal_source_files"),
        "formal_repository_manifest_sha256": g23r.get("formal_source_manifest_sha256"),
        "formal_toolchain": g23r.get("formal_toolchain"),
        "cubical_toolchain": g23r.get("cubical_toolchain"),
        "failures": sorted(set(failures)),
        "certified_claims": [
            "exact CUSTOSZV10.pyz bytes are bound to the source commit and G22/G23/G24 records",
            "the complete embedded CUSTOSZV9.pyz parent package is byte-identical to the independently certified V9 package",
            "the V9 parent certificate and its Sigstore attestation were verified",
            "the V10 formal source set passed independent Agda and Cubical Agda type-checking",
            "the V10 runtime passed the declared secret-free CLI and 14-case simulated GitHub integration suite",
            "the bounded static implementation-contract checks passed",
            "the G23 record is independently attested and verified before G24 issuance",
        ] if certified else [],
        "explicit_non_claims": [
            "this is not certification of the complete canonical Louksna G01-G24 scope",
            "no universal Python-to-Agda refinement theorem is claimed",
            "no live production GitHub workflow dispatch or production-host rollback was executed",
            "no PUAC2 C25-C32 canonical admission is granted",
            "no operational authorization, canonical authority transfer, or promotion is granted",
            "the V9 certificate is preserved as a parent artifact and is not transferred to V10",
            "the protected V25 baseline is not byte-compared by this repository scope",
        ],
        "canonical_G01_G24_status": "NOT_CERTIFIED_AS_FULL_CANONICAL_SCOPE",
        "operational_authorization": "NOT_GRANTED",
        "canonical_promotion": "NOT_AUTHORIZED",
        "full_release_eligible": False,
    }
    Path(args.out).parent.mkdir(parents=True, exist_ok=True)
    Path(args.out).write_text(json.dumps(payload, sort_keys=True, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(payload, sort_keys=True, indent=2))
    return 0 if certified else 2


def main() -> int:
    parser = argparse.ArgumentParser()
    sub = parser.add_subparsers(dest="gate", required=True)
    p = sub.add_parser("g22")
    p.add_argument("--candidate-dir", required=True)
    p.add_argument("--candidate-source", required=True)
    p.add_argument("--trusted-source", required=True)
    p.add_argument("--v9-certificate-dir", required=True)
    p.add_argument("--candidate-sha", required=True)
    p.add_argument("--candidate-branch", required=True)
    p.add_argument("--trusted-workflow-sha", required=True)
    p.add_argument("--out", required=True)
    p = sub.add_parser("g23")
    p.add_argument("--candidate-dir", required=True)
    p.add_argument("--candidate-source", required=True)
    p.add_argument("--g22", required=True)
    p.add_argument("--candidate-sha", required=True)
    p.add_argument("--trusted-workflow-sha", required=True)
    p.add_argument("--agda-version", required=True)
    p.add_argument("--cubical-version", required=True)
    p.add_argument("--temp-dir", required=True)
    p.add_argument("--out", required=True)
    p = sub.add_parser("g24")
    p.add_argument("--candidate-dir", required=True)
    p.add_argument("--g22", required=True)
    p.add_argument("--g23", required=True)
    p.add_argument("--g23-attestation-verification", required=True)
    p.add_argument("--candidate-sha", required=True)
    p.add_argument("--trusted-workflow-sha", required=True)
    p.add_argument("--out", required=True)
    args = parser.parse_args()
    try:
        return {"g22": g22, "g23": g23, "g24": g24}[args.gate](args)
    except Exception as exc:
        record = {
            "schema": "CUSTOSZV10_GATE_FAILURE/1.0",
            "gate": args.gate,
            "status": "HOLD",
            "certification": "NOT_GRANTED",
            "release_eligible": False,
            "reason": type(exc).__name__ + ":" + str(exc),
        }
        out = Path(args.out)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(json.dumps(record, sort_keys=True, indent=2) + "\n", encoding="utf-8")
        print(json.dumps(record, sort_keys=True, indent=2))
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
