from __future__ import annotations

import hashlib
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
from contextlib import redirect_stdout
import unittest
from pathlib import Path
from unittest.mock import patch

UF_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(UF_ROOT))

from tools.validate_uf_g23_release import G23ValidationError, verify_release
from tools.verify_uf_g23_with_m17 import main as verify_g23_with_m17_main, verify_g23_with_m17
from tools.review_uf_g24_certification import G24ReviewError, create_review, canonical
from tools.verify_uf_g24_certificate import G24CertificateError, verify_certificate
from tools import sign_uf_g24_certificate
from tools.package_uf_g23_review_bundle import build_bundle
from tools.package_uf_g23_validator_distribution import build_distribution, DistributionError
from tools.verify_github_artifact_attestation import PREDICATE_TYPE

TOOLS = UF_ROOT / "tools"
G23_SIGNER = TOOLS / "sign_uf_g23_report.py"
G24_SIGNER = TOOLS / "sign_uf_g24_certificate.py"

REPORT_NAMES = [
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
CHAIN_MAP = {
    "uf-m07-m14-chain-acceptance.json": ["M07", "M14"],
    "uf-m15-m14-chain-acceptance.json": ["M15", "M14"],
    "uf-m11-m14-chain-acceptance.json": ["M11", "M14"],
    "uf-m09-m08-chain-acceptance.json": ["M09", "M08"],
    "uf-m01-m02-chain-acceptance.json": ["M01", "M02"],
    "uf-m22-m23-chain-acceptance.json": ["M22", "M23"],
    "uf-m13-m14-chain-acceptance.json": ["M13", "M14"],
    "uf-m19-m20-cross-engine-chain.json": ["M19", "M20"],
    "uf-m21-m14-chain-acceptance.json": ["M21", "M14"],
    "uf-m25-m27-m14-chain-acceptance.json": ["M03", "M14", "M25", "M26", "M27"],
    "uf-m12-m18-m14-chain-acceptance.json": ["M03", "M12", "M14", "M18"],
    "uf-m04-m06-m14-chain-acceptance.json": ["M03", "M04", "M05", "M06", "M14"],
    "uf-m03-m10-m16-chain-acceptance.json": ["M03", "M10", "M16"],
    "uf-m09-f06-integration.json": ["M09", "M24", "M16"],
}


def canonical(value):
    return json.dumps(value, sort_keys=True, ensure_ascii=False,
                      separators=(",", ":"), allow_nan=False).encode("utf-8")


def sha(data):
    return hashlib.sha256(data).hexdigest()


def write_json(path: Path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, sort_keys=True, indent=2) + "\n", encoding="utf-8")


def make_release_fixture(root: Path) -> tuple[Path, Path, str, str]:
    evidence = root
    candidate = "a" * 40
    parsed = {}
    entries = []
    for name in REPORT_NAMES:
        if name == "uf-m01-semantic-acceptance.json":
            report = {
                "classification_status": "SEMANTIC_CLASSIFIED", "intent": "CREATE", "family": "F01",
                "peak_rss_bytes": 100, "memory_limit_bytes": 1024,
                "artifact_sha256": "b" * 64, "corpus_sha256": "c" * 64,
            }
        elif name == "uf-f01-f14-product-acceptance.json":
            report = {
                "result": "PASS", "product_family_count": 14,
                "products": [{"family": f"F{i:02d}", "result": "PASS"} for i in range(1, 15)],
                "tests_run": 42,
            }
        elif name == "uf-m01-m27-executed-acceptance.json":
            report = {
                "result": "PASS", "registered_engine_count": 27, "engines_with_executed_tests": 27,
                "tests_run": 303, "passed": 303, "failed": 0, "errors": 0, "skipped": 0,
            }
        elif name in CHAIN_MAP:
            report = {"result": "PASS", "cases": [{"case": "DETERMINISTIC_REPLAY", "status": "PASS"}]}
        else:
            report = {"result": "PASS", "acceptance_status": "PASS"}
        parsed[name] = report
        raw = (json.dumps(report, sort_keys=True, ensure_ascii=False, indent=2) + "\n").encode("utf-8")
        (evidence / name).write_bytes(raw)
        entries.append({
            "name": name, "sha256": sha(raw), "size_bytes": len(raw),
            "result": "PASS", "validator": report.get("validator"),
        })

    engines = [f"M{i:02d}" for i in range(1, 28)]
    chain_by_engine = {engine: [] for engine in engines}
    for report_name, engine_ids in CHAIN_MAP.items():
        for engine_id in engine_ids:
            chain_by_engine[engine_id].append(report_name)
    special = [{
        "engine": "M17", "missing": ["G23_EXTERNAL_SIGNED_READBACK"],
        "reason": "M17 is the signed external readback gate, not a normal adapter chain.",
    }]
    replay_name = "uf-m03-m10-m16-chain-acceptance.json"
    manifest = {
        "schema_version": "1.0", "manifest_type": "UF_RELEASE_EVIDENCE_MANIFEST",
        "repository": "Plomillo/luna-linux-bridge", "candidate_commit": candidate,
        "result": "PASS", "evidence_report_count": 24, "evidence_reports": entries,
        "product_acceptance": {
            "status": "PASS", "product_family_count": 14, "tests_run": 42,
            "families": [f"F{i:02d}" for i in range(1, 15)],
            "evidence_report": "uf-f01-f14-product-acceptance.json",
        },
        "engine_execution": {
            "status": "PASS", "registered_engine_count": 27, "tests_run": 303,
            "passed": 303, "evidence_report": "uf-m01-m27-executed-acceptance.json",
        },
        "cross_engine_integration": {
            "covered_engines": [engine for engine in engines if engine != "M17"],
            "engine_chain_map": {k: sorted(v) for k, v in chain_by_engine.items()},
            "missing_or_special_gates": special,
        },
        "deterministic_replay_coverage": {
            "engines_with_replay_chain": ["M03", "M10", "M16"],
            "chain_map": {
                "M03": [replay_name], "M10": [replay_name], "M16": [replay_name],
            },
        },
        "security_and_isolation": {
            "f02_digest_pinned_isolated_acceptance": "PASS",
            "m05_kernel_initramfs_boot_acceptance": "PASS",
            "m04_software_manufacturing_acceptance": "PASS",
        },
        "certification_chain": {
            "G23_independent_validation": "NOT_PERFORMED",
            "G24_certification": "NOT_PERFORMED",
            "certification_status": "NOT_CERTIFIED",
            "automatic_certification_propagation": False,
        },
        "certification_status": "NOT_CERTIFIED",
    }
    manifest["manifest_sha256"] = sha(canonical(manifest))
    manifest_path = root / "uf-release-evidence-manifest.json"
    write_json(manifest_path, manifest)
    raw = manifest_path.read_bytes()
    return manifest_path, evidence, candidate, sha(raw)



class UFG23G24CertificationTests(unittest.TestCase):
    def prepare_g23(self, root: Path):
        manifest, evidence, candidate, manifest_raw_sha = make_release_fixture(root)
        bundle = root / "uf-g23-independent-review-bundle.zip"
        bundle_info = build_bundle(evidence, bundle, candidate)
        self.assertEqual(bundle_info["manifest_sha256"], manifest_raw_sha)
        g23 = verify_release(
            manifest, evidence, candidate, "independent-evaluator:test-01", "d" * 64, bundle
        )
        unsigned_path = root / "g23-unsigned.json"
        attested_path = root / "uf-g23-readback-attested.json"
        write_json(unsigned_path, g23)
        result = subprocess.run([
            sys.executable, str(G23_SIGNER),
            "--report", str(unsigned_path),
            "--attested-report-out", str(attested_path),
        ], check=False, capture_output=True, text=True, timeout=30)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        return manifest, candidate, manifest_raw_sha, attested_path

    def mock_attestation_cli(self):
        def fake_run(command, check, capture_output, text, timeout, env):
            artifact = Path(command[3])
            digest = hashlib.sha256(artifact.read_bytes()).hexdigest()
            output = [{
                "verificationResult": {
                    "statement": {
                        "predicateType": PREDICATE_TYPE,
                        "subject": [{"name": artifact.name, "digest": {"sha256": digest}}],
                    },
                    "signature": {"certificate": {"issuer": "sigstore", "subject": "github-actions"}},
                }
            }]
            return subprocess.CompletedProcess(command, 0, json.dumps(output), "")
        return patch("tools.verify_github_artifact_attestation.subprocess.run", side_effect=fake_run)

    def test_m17_cli_writes_and_summarizes_verified_receipt(self):
        with tempfile.TemporaryDirectory(prefix="uf-m17-cli-receipt-") as directory:
            root = Path(directory)
            _manifest, _candidate, _manifest_sha, g23_path = self.prepare_g23(root)
            receipt_path = root / "uf-m17-verification-receipt.json"
            output = io.StringIO()
            arguments = [
                "verify_uf_g23_with_m17.py",
                "--g23-report", str(g23_path),
                "--repository", "Plomillo/luna-linux-bridge",
                "--out", str(receipt_path),
            ]
            with patch.dict(os.environ, {"GH_TOKEN": "unit-test-token"}, clear=False), \
                    self.mock_attestation_cli(), patch("sys.argv", arguments), redirect_stdout(output):
                self.assertEqual(verify_g23_with_m17_main(), 0)

            summary = json.loads(output.getvalue())
            receipt = json.loads(receipt_path.read_text(encoding="utf-8"))
            self.assertEqual(summary["engine_id"], "M17")
            self.assertEqual(summary["result"], "PASS")
            self.assertEqual(summary["certification_decision"], "ELIGIBLE_FOR_INDEPENDENT_REVIEW")
            self.assertEqual(summary["receipt_sha256"], receipt["receipt_sha256"])
            self.assertEqual(receipt["result"]["functional_result"], "PASS")
            self.assertEqual(receipt["certification_status"], "NOT_CERTIFIED")

    def test_end_to_end_g23_m17_g24_content_chain_is_keyless_and_commit_bound(self):
        with tempfile.TemporaryDirectory(prefix="uf-g23-g24-keyless-") as directory:
            root = Path(directory)
            manifest, candidate, manifest_sha, g23_path = self.prepare_g23(root)
            g23 = json.loads(g23_path.read_text(encoding="utf-8"))
            self.assertEqual(g23["attestation_status"], "ATTESTED")
            self.assertEqual(g23["attestation_provider"], "GITHUB_ACTIONS_ARTIFACT_ATTESTATIONS")
            self.assertNotIn("report_signature", g23)

            with patch.dict(os.environ, {"GH_TOKEN": "unit-test-token"}, clear=False), self.mock_attestation_cli():
                m17 = verify_g23_with_m17(
                    g23_path, "Plomillo/luna-linux-bridge",
                    ".github/workflows/uf-g23-m17-authority.yml",
                )
                self.assertEqual(m17["result"]["certification_decision"], "ELIGIBLE_FOR_INDEPENDENT_REVIEW")
                self.assertEqual(m17["certification_status"], "NOT_CERTIFIED")
                self.assertTrue(m17["result"]["independent_validation_report_attestation_verified"])

                m17_path = root / "uf-m17-verification-receipt.json"
                write_json(m17_path, m17)
                review = create_review(
                    g23_path, m17_path, manifest,
                    "g24-certification-authority:test-01", "UF_CANDIDATE_RELEASE",
                    "Plomillo/luna-linux-bridge",
                )
                self.assertEqual(review["review_status"], "PASS")
                self.assertEqual(review["certification_status"], "NOT_CERTIFIED")
                self.assertNotEqual(review["authority_identity"], review["g23_evaluator_identity"])
                self.assertNotEqual(review["g23_attestation_identity"], review["g24_attestation_workflow_path"])
                self.assertEqual(review["candidate_commit"], candidate)
                self.assertEqual(review["manifest_sha256"], manifest_sha)

            certificate = {
                "schema_version": "1.0",
                "certificate_type": "UF_G24_SCOPE_CERTIFICATE",
                "decision_status": "PASS",
                "certification_status": "CERTIFIED",
                "scope": review["authority_scope"],
                "certified_object": "UF_CANDIDATE_RELEASE",
                "candidate_commit": candidate,
                "manifest_sha256": manifest_sha,
                "g23_report_sha256": review["g23_report_sha256"],
                "g23_attestation_identity": review["g23_attestation_identity"],
                "g23_evaluator_identity": review["g23_evaluator_identity"],
                "m17_receipt_sha256": review["m17_receipt_sha256"],
                "m17_attestation_identity": review["m17_attestation_identity"],
                "m17_decision": "ELIGIBLE_FOR_INDEPENDENT_REVIEW",
                "g24_authority_identity": review["authority_identity"],
                "attestation_provider": "GITHUB_ACTIONS_ARTIFACT_ATTESTATIONS",
                "attestation_repository": "Plomillo/luna-linux-bridge",
                "attestation_workflow_path": ".github/workflows/uf-g24-independent-certification.yml",
                "g24_attestation_identity": "Plomillo/luna-linux-bridge/.github/workflows/uf-g24-independent-certification.yml",
                "issued_at_utc": "2026-11-30T00:00:00Z",
                "source_review_sha256": review["review_sha256"],
                "automatic_certification_propagation": False,
                "canonical_mutation": False,
                "activation_authorized": False,
                "limitations": ["Exact candidate scope only"],
            }
            certificate["certificate_sha256"] = hashlib.sha256(canonical(certificate)).hexdigest()
            verified = verify_certificate(certificate, candidate, manifest_sha)
            self.assertEqual(verified["certification_status"], "CERTIFIED")
            self.assertTrue(verified["g24_attestation_required"])
            self.assertFalse(verified["automatic_certification_propagation"])
            self.assertFalse(verified["activation_authorized"])

            altered = dict(certificate)
            altered["scope"] = "GLOBAL_UNBOUNDED"
            with self.assertRaisesRegex(G24CertificateError, "canonical SHA-256"):
                verify_certificate(altered, candidate, manifest_sha)

    def test_g24_keyless_certificate_signer_binds_exact_review_and_distinct_workflow(self):
        with tempfile.TemporaryDirectory(prefix="uf-g24-keyless-signer-") as directory:
            root = Path(directory)
            manifest, candidate, manifest_sha, g23_path = self.prepare_g23(root)
            with patch.dict(os.environ, {"GH_TOKEN": "unit-test-token"}, clear=False), self.mock_attestation_cli():
                m17 = verify_g23_with_m17(
                    g23_path, "Plomillo/luna-linux-bridge",
                    ".github/workflows/uf-g23-m17-authority.yml",
                )
                m17_path = root / "m17-receipt.json"
                write_json(m17_path, m17)
                review = create_review(
                    g23_path, m17_path, manifest, "g24-certifier:test-02",
                    "UF_CANDIDATE_RELEASE", "Plomillo/luna-linux-bridge",
                )
                review_path = root / "g24-review.json"
                write_json(review_path, review)
                certificate_path = root / "g24-certificate.json"

                def verified_subject(path, repository, workflow, source_ref="refs/heads/main"):
                    return {
                        "schema_version": "1.0",
                        "verification_status": "VERIFIED",
                        "provider": "GITHUB_ACTIONS_ARTIFACT_ATTESTATIONS",
                        "repository": repository,
                        "signer_workflow": f"{repository}/{workflow}",
                        "source_ref": source_ref,
                        "predicate_type": PREDICATE_TYPE,
                        "subject_sha256": sha(Path(path).read_bytes()),
                    }

                with patch("tools.review_uf_g24_certification.verify_github_artifact_attestation",
                           side_effect=verified_subject), \
                        patch("sys.argv", [
                            "sign_uf_g24_certificate.py",
                            "--review", str(review_path),
                            "--g23-report", str(g23_path),
                            "--m17-receipt", str(m17_path),
                            "--manifest", str(manifest),
                            "--repository", "Plomillo/luna-linux-bridge",
                            "--certificate-out", str(certificate_path),
                        ]):
                    self.assertEqual(sign_uf_g24_certificate.main(), 0)

            certificate = json.loads(certificate_path.read_text(encoding="utf-8"))
            verified = verify_certificate(certificate, candidate, manifest_sha)
            self.assertEqual(verified["verification_status"], "CONTENT_VALID")
            self.assertEqual(verified["certification_status"], "CERTIFIED")
            self.assertEqual(
                certificate["g24_attestation_identity"],
                "Plomillo/luna-linux-bridge/.github/workflows/uf-g24-independent-certification.yml",
            )
            self.assertNotIn("certificate_signature", certificate)
            self.assertNotIn("g24_signer_key_id", certificate)

    def test_g24_rejects_same_evaluator_and_tampered_m17_receipt(self):
        with tempfile.TemporaryDirectory(prefix="uf-g23-g24-negative-") as directory:
            root = Path(directory)
            manifest, _candidate, _manifest_sha, g23_path = self.prepare_g23(root)
            with patch.dict(os.environ, {"GH_TOKEN": "unit-test-token"}, clear=False), self.mock_attestation_cli():
                g23 = json.loads(g23_path.read_text(encoding="utf-8"))
                m17 = verify_g23_with_m17(g23_path, "Plomillo/luna-linux-bridge",
                                          ".github/workflows/uf-g23-m17-authority.yml")
                m17_path = root / "m17.json"
                write_json(m17_path, m17)
                with self.assertRaisesRegex(G24ReviewError, "distinct from the G23 evaluator"):
                    create_review(
                        g23_path, m17_path, manifest, g23["distinct_evaluator_identity"],
                        "UF_CANDIDATE_RELEASE", "Plomillo/luna-linux-bridge",
                    )
                tampered = dict(m17)
                tampered["result"] = dict(m17["result"])
                tampered["result"]["certification_decision"] = "BLOCKED"
                tampered["receipt_sha256"] = "0" * 64
                bad_path = root / "m17-tampered.json"
                write_json(bad_path, tampered)
                with self.assertRaises(G24ReviewError):
                    create_review(
                        g23_path, bad_path, manifest, "g24-authority:different",
                        "UF_CANDIDATE_RELEASE", "Plomillo/luna-linux-bridge",
                    )

    def test_github_attestation_verification_fails_closed_on_subject_digest_drift(self):
        with tempfile.TemporaryDirectory(prefix="uf-gh-attestation-drift-") as directory:
            artifact = Path(directory) / "subject.json"
            artifact.write_text('{"subject":"original"}', encoding="utf-8")
            def wrong_subject(command, check, capture_output, text, timeout, env):
                result = [{
                    "verificationResult": {
                        "statement": {"predicateType": PREDICATE_TYPE,
                                      "subject": [{"digest": {"sha256": "0" * 64}}]},
                        "signature": {"certificate": {"issuer": "sigstore"}},
                    }
                }]
                return subprocess.CompletedProcess(command, 0, json.dumps(result), "")
            from tools.verify_github_artifact_attestation import (
                GitHubAttestationError, verify_github_artifact_attestation,
            )
            with patch.dict(os.environ, {"GH_TOKEN": "unit-test-token"}), \
                    patch("tools.verify_github_artifact_attestation.subprocess.run", side_effect=wrong_subject):
                with self.assertRaisesRegex(GitHubAttestationError, "does not bind the exact artifact"):
                    verify_github_artifact_attestation(
                        artifact, "Plomillo/luna-linux-bridge",
                        ".github/workflows/uf-g23-m17-authority.yml",
                    )

    def test_g23_review_bundle_contains_exact_manifest_and_24_raw_reports(self):
        with tempfile.TemporaryDirectory(prefix="uf-g23-bundle-") as directory:
            root = Path(directory)
            manifest, evidence, candidate, manifest_sha = make_release_fixture(root)
            bundle = root / "uf-g23-review.zip"
            result = build_bundle(evidence, bundle, candidate)
            self.assertEqual(result["result"], "PASS")
            self.assertEqual(result["report_count"], 24)
            self.assertEqual(result["manifest_sha256"], manifest_sha)
            with __import__("zipfile").ZipFile(bundle, "r") as archive:
                names = set(archive.namelist())
                self.assertEqual(len(names), 26)
                self.assertIn("uf-release-evidence-manifest.json", names)
                self.assertIn("bundle-index.json", names)
                self.assertEqual(
                    {name.removeprefix("evidence-reports/") for name in names
                     if name.startswith("evidence-reports/")},
                    set(REPORT_NAMES),
                )
                self.assertEqual(sha(archive.read("uf-release-evidence-manifest.json")), manifest_sha)

    def test_g23_readback_rejects_symlinked_evidence_root_and_parent(self):
        with tempfile.TemporaryDirectory(prefix="uf-g23-symlink-root-") as directory:
            root = Path(directory)
            manifest, evidence, candidate, _ = make_release_fixture(root)
            bundle = root / "uf-g23-independent-review-bundle.zip"
            build_bundle(evidence, bundle, candidate)
            linked_root = root / "evidence-root-link"
            linked_root.symlink_to(evidence, target_is_directory=True)
            with self.assertRaisesRegex(G23ValidationError, "evidence root contains a symlink component"):
                verify_release(manifest, linked_root, candidate, "external-evaluator:test", "f" * 64, bundle)

    def test_g23_readback_rejects_raw_evidence_digest_drift(self):
        with tempfile.TemporaryDirectory(prefix="uf-g23-readback-negative-") as directory:
            root = Path(directory)
            manifest, evidence, candidate, _ = make_release_fixture(root)
            bundle = root / "uf-g23-independent-review-bundle.zip"
            build_bundle(evidence, bundle, candidate)
            report_path = evidence / "uf-m03-live-capability-resolution.json"
            report_path.write_bytes(report_path.read_bytes() + b" ")
            with self.assertRaisesRegex(G23ValidationError, "raw evidence bytes"):
                verify_release(manifest, evidence, candidate, "external-evaluator:test", "e" * 64, bundle)

    def test_g23_validator_distribution_is_deterministic_and_kms_free(self):
        with tempfile.TemporaryDirectory(prefix="uf-g23-validator-dist-") as directory:
            root = Path(directory)
            first, second = root / "first.zip", root / "second.zip"
            result_a = build_distribution(UF_ROOT, first, "a" * 40)
            result_b = build_distribution(UF_ROOT, second, "a" * 40)
            self.assertEqual(first.read_bytes(), second.read_bytes())
            self.assertEqual(result_a["distribution_sha256"], result_b["distribution_sha256"])
            self.assertEqual(result_a["file_count"], 3)
            self.assertEqual(result_a["trust_status"], "REQUIRES_OUT_OF_BAND_SHA256_PIN")
            with __import__("zipfile").ZipFile(first, "r") as archive:
                self.assertEqual(len(archive.namelist()), 4)
                manifest = json.loads(archive.read("uf-g23-validator/DISTRIBUTION-MANIFEST.json"))
                paths = {item["path"] for item in manifest["files"]}
                self.assertEqual(paths, {
                    "tools/validate_uf_g23_release.py",
                    "tools/sign_uf_g23_report.py",
                    "tools/verify_github_artifact_attestation.py",
                })
                self.assertFalse(any("kms" in name.lower() or "aws" in name.lower()
                                     for name in archive.namelist()))

    def test_g23_validator_distribution_rejects_symlinked_source(self):
        with tempfile.TemporaryDirectory(prefix="uf-g23-validator-symlink-") as directory:
            root = Path(directory)
            (root / "tools").mkdir()
            outside = root / "outside.py"
            outside.write_text("not trusted", encoding="utf-8")
            (root / "tools" / "validate_uf_g23_release.py").symlink_to(outside)
            (root / "tools" / "sign_uf_g23_report.py").write_text("# signer", encoding="utf-8")
            (root / "tools" / "verify_github_artifact_attestation.py").write_text("# verifier", encoding="utf-8")
            with self.assertRaisesRegex(DistributionError, "symlink"):
                build_distribution(root, root / "distribution.zip", "a" * 40)
            with self.assertRaisesRegex(DistributionError, "source commit"):
                build_distribution(UF_ROOT, root / "invalid-commit.zip", "not-a-git-sha")


if __name__ == "__main__":
    unittest.main()
