from __future__ import annotations

import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

UF_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(UF_ROOT))

from tools.validate_uf_g23_release import G23ValidationError, verify_release
from tools.verify_uf_g23_with_m17 import verify_g23_with_m17
from tools.review_uf_g24_certification import G24ReviewError, create_review
from tools.attest_uf_m17_receipt import attest as attest_m17_receipt
from tools.verify_uf_g24_certificate import G24CertificateError, verify_certificate
from tools.package_uf_g23_review_bundle import build_bundle
from tools.package_uf_g23_validator_distribution import build_distribution, DistributionError
from tools.sign_uf_g23_report import reject_symlink_components as reject_g23_signer_symlinks
from tools.verify_uf_g24_certificate import reject_symlink_components as reject_g24_verifier_symlinks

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


def generate_key(path: Path):
    subprocess.run([
        "openssl", "genpkey", "-algorithm", "RSA",
        "-pkeyopt", "rsa_keygen_bits:2048", "-out", str(path),
    ], check=True, capture_output=True, timeout=30)
    path.chmod(0o600)


@unittest.skipUnless(shutil.which("openssl"), "OpenSSL CLI is required for G23/G24 signature tests")
class UFG23G24CertificationTests(unittest.TestCase):
    def prepare_g23(self, root: Path):
        manifest, evidence, candidate, manifest_raw_sha = make_release_fixture(root)
        bundle = root / "uf-g23-independent-review-bundle.zip"
        bundle_info = build_bundle(evidence, bundle, candidate)
        self.assertEqual(bundle_info["manifest_sha256"], manifest_raw_sha)
        g23 = verify_release(
            manifest, evidence, candidate, "independent-evaluator:test-01", "d" * 64, bundle
        )
        g23_path = root / "g23-unsigned.json"
        write_json(g23_path, g23)
        private = root / "g23-private.pem"
        signed = root / "g23-signed.json"
        trust = root / "g23-trust.json"
        generate_key(private)
        result = subprocess.run([
            sys.executable, str(G23_SIGNER),
            "--report", str(g23_path),
            "--private-key", str(private),
            "--key-id", "g23-independent-key",
            "--signed-report-out", str(signed),
            "--m17-trust-store-out", str(trust),
        ], check=False, capture_output=True, text=True, timeout=45)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        return manifest, candidate, manifest_raw_sha, signed, trust, private

    def test_end_to_end_g23_m17_g24_and_scoped_certificate_verification(self):
        with tempfile.TemporaryDirectory(prefix="uf-g23-g24-e2e-") as directory:
            root = Path(directory)
            manifest, candidate, manifest_sha, g23_signed_path, g23_trust_path, g23_private = self.prepare_g23(root)
            g23 = json.loads(g23_signed_path.read_text(encoding="utf-8"))
            g23_trust = json.loads(g23_trust_path.read_text(encoding="utf-8"))

            # M17 is executed with only the G23 public key supplied out-of-band.
            m17_receipt = verify_g23_with_m17(g23, g23_trust)
            m17_path = root / "m17-receipt.json"
            write_json(m17_path, m17_receipt)
            self.assertEqual(m17_receipt["result"]["certification_decision"], "ELIGIBLE_FOR_INDEPENDENT_REVIEW")
            self.assertEqual(m17_receipt["certification_status"], "NOT_CERTIFIED")
            m17_attestation = attest_m17_receipt(
                g23_signed_path, g23_trust_path, m17_path, manifest, g23_private
            )
            m17_attestation_path = root / "m17-receipt-attested.json"
            write_json(m17_attestation_path, m17_attestation)

            # A distinct G24 authority verifies signed G23, G23-attested M17 receipt and manifest.
            review = create_review(
                g23_signed_path, g23_trust_path, m17_attestation_path, manifest,
                "g24-certification-authority:test-01", "UF_CANDIDATE_RELEASE",
            )
            self.assertEqual(review["review_status"], "PASS")
            self.assertEqual(review["certification_status"], "NOT_CERTIFIED")
            self.assertNotEqual(review["authority_identity"], review["g23_evaluator_identity"])
            review_path = root / "g24-review.json"
            write_json(review_path, review)

            g24_private = root / "g24-private.pem"
            g24_cert = root / "g24-certificate.json"
            g24_trust_path = root / "g24-trust.json"
            generate_key(g24_private)
            sign_result = subprocess.run([
                sys.executable, str(G24_SIGNER),
                "--review", str(review_path),
                "--g23-report", str(g23_signed_path),
                "--g23-trust-store", str(g23_trust_path),
                "--m17-attestation", str(m17_attestation_path),
                "--manifest", str(manifest),
                "--private-key", str(g24_private),
                "--key-id", "g24-certifier-key",
                "--certificate-out", str(g24_cert),
                "--trust-store-out", str(g24_trust_path),
            ], check=False, capture_output=True, text=True, timeout=45)
            self.assertEqual(sign_result.returncode, 0, sign_result.stdout + sign_result.stderr)

            certificate = json.loads(g24_cert.read_text(encoding="utf-8"))
            public_trust = json.loads(g24_trust_path.read_text(encoding="utf-8"))
            verified = verify_certificate(certificate, public_trust, candidate, manifest_sha)
            self.assertEqual(verified["verification_status"], "PASS")
            self.assertEqual(verified["certification_status"], "CERTIFIED")
            self.assertTrue(verified["key_separation_verified"])
            self.assertFalse(verified["automatic_certification_propagation"])
            self.assertFalse(verified["activation_authorized"])

            g24_trust_sha = sha(g24_trust_path.read_bytes())
            verifier_run = subprocess.run([
                sys.executable, str(TOOLS / "verify_uf_g24_certificate.py"),
                "--certificate", str(g24_cert),
                "--trust-store", str(g24_trust_path),
                "--expected-trust-store-sha256", g24_trust_sha,
                "--expected-candidate-commit", candidate,
                "--expected-manifest-sha256", manifest_sha,
            ], capture_output=True, text=True, timeout=45)
            self.assertEqual(verifier_run.returncode, 0, verifier_run.stdout + verifier_run.stderr)
            self.assertIn('"g24_trust_store_pin_verified": true', verifier_run.stdout)

            wrong_pin = subprocess.run([
                sys.executable, str(TOOLS / "verify_uf_g24_certificate.py"),
                "--certificate", str(g24_cert),
                "--trust-store", str(g24_trust_path),
                "--expected-trust-store-sha256", "0" * 64,
            ], capture_output=True, text=True, timeout=45)
            self.assertNotEqual(wrong_pin.returncode, 0)
            self.assertIn("out-of-band pinned SHA-256", wrong_pin.stdout + wrong_pin.stderr)

            with self.assertRaisesRegex(G24CertificateError, "different candidate"):
                verify_certificate(certificate, public_trust, "f" * 40, manifest_sha)
            altered = dict(certificate)
            altered["scope"] = "GLOBAL_UNBOUNDED"
            with self.assertRaisesRegex(G24CertificateError, "canonical SHA-256"):
                verify_certificate(altered, public_trust)

    def test_g24_fails_closed_for_same_evaluator_identity_and_tampered_m17_receipt(self):
        with tempfile.TemporaryDirectory(prefix="uf-g23-g24-negative-") as directory:
            root = Path(directory)
            manifest, candidate, _manifest_sha, g23_signed_path, g23_trust_path, g23_private = self.prepare_g23(root)
            g23 = json.loads(g23_signed_path.read_text(encoding="utf-8"))
            g23_trust = json.loads(g23_trust_path.read_text(encoding="utf-8"))
            m17 = verify_g23_with_m17(g23, g23_trust)
            m17_path = root / "m17.json"
            write_json(m17_path, m17)
            m17_attested = attest_m17_receipt(
                g23_signed_path, g23_trust_path, m17_path, manifest, g23_private
            )
            attested_path = root / "m17-attested.json"
            write_json(attested_path, m17_attested)

            with self.assertRaisesRegex(G24ReviewError, "distinct from the G23 evaluator"):
                create_review(
                    g23_signed_path, g23_trust_path, attested_path, manifest,
                    g23["distinct_evaluator_identity"], "UF_CANDIDATE_RELEASE",
                )

            tampered = dict(m17_attested)
            tampered["m17_receipt"] = dict(m17_attested["m17_receipt"])
            tampered["m17_receipt"]["result"] = dict(tampered["m17_receipt"]["result"])
            tampered["m17_receipt"]["result"]["certification_decision"] = "BLOCKED"
            bad_m17 = root / "m17-attested-tampered.json"
            write_json(bad_m17, tampered)
            with self.assertRaises(G24ReviewError):
                create_review(
                    g23_signed_path, g23_trust_path, bad_m17, manifest,
                    "g24-authority:different", "UF_CANDIDATE_RELEASE",
                )

    def test_g24_signer_rejects_reusing_g23_private_key_under_a_different_key_id(self):
        with tempfile.TemporaryDirectory(prefix="uf-g23-g24-key-separation-") as directory:
            root = Path(directory)
            manifest, candidate, _manifest_sha, g23_signed_path, g23_trust_path, g23_private = self.prepare_g23(root)
            g23 = json.loads(g23_signed_path.read_text(encoding="utf-8"))
            g23_trust = json.loads(g23_trust_path.read_text(encoding="utf-8"))
            m17 = verify_g23_with_m17(g23, g23_trust)
            m17_path = root / "m17.json"
            write_json(m17_path, m17)
            m17_attestation = attest_m17_receipt(
                g23_signed_path, g23_trust_path, m17_path, manifest, g23_private
            )
            attested_path = root / "m17-attested.json"
            write_json(attested_path, m17_attestation)
            review = create_review(
                g23_signed_path, g23_trust_path, attested_path, manifest,
                "g24-authority:separate-identity", "UF_CANDIDATE_RELEASE",
            )
            review_path = root / "g24-review.json"
            write_json(review_path, review)
            certificate_path = root / "unexpected-certificate.json"
            trust_path = root / "unexpected-g24-trust.json"
            result = subprocess.run([
                sys.executable, str(G24_SIGNER),
                "--review", str(review_path),
                "--g23-report", str(g23_signed_path),
                "--g23-trust-store", str(g23_trust_path),
                "--m17-attestation", str(attested_path),
                "--manifest", str(manifest),
                "--private-key", str(g23_private),
                "--key-id", "different-g24-key-id",
                "--certificate-out", str(certificate_path),
                "--trust-store-out", str(trust_path),
            ], capture_output=True, text=True, timeout=45)
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("distinct RSA public key", result.stdout + result.stderr)
            self.assertFalse(certificate_path.exists())
            self.assertFalse(trust_path.exists())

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
                self.assertEqual(
                    sha(archive.read("uf-release-evidence-manifest.json")),
                    manifest_sha,
                )

    def test_g23_readback_rejects_symlinked_evidence_root_and_parent(self):
        with tempfile.TemporaryDirectory(prefix="uf-g23-symlink-root-") as directory:
            root = Path(directory)
            manifest, evidence, candidate, _ = make_release_fixture(root)
            bundle = root / "uf-g23-independent-review-bundle.zip"
            build_bundle(evidence, bundle, candidate)

            linked_root = root / "evidence-root-link"
            linked_root.symlink_to(evidence, target_is_directory=True)
            with self.assertRaisesRegex(G23ValidationError, "evidence root contains a symlink component"):
                verify_release(
                    manifest, linked_root, candidate, "external-evaluator:test",
                    "f" * 64, bundle,
                )

            real_parent = root / "real-parent"
            real_evidence = real_parent / "evidence"
            real_evidence.mkdir(parents=True)
            linked_parent = root / "parent-link"
            linked_parent.symlink_to(real_parent, target_is_directory=True)
            linked_evidence = linked_parent / "evidence"
            with self.assertRaisesRegex(G23ValidationError, "evidence root contains a symlink component"):
                verify_release(
                    manifest, linked_evidence, candidate, "external-evaluator:test",
                    "f" * 64, bundle,
                )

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

    def test_external_g23_signer_rejects_symlinked_parent_components(self):
        with tempfile.TemporaryDirectory(prefix="uf-g23-signer-path-") as directory:
            root = Path(directory)
            real = root / "real"
            real.mkdir()
            linked = root / "linked"
            linked.symlink_to(real, target_is_directory=True)
            with self.assertRaisesRegex(ValueError, "symlink path component"):
                reject_g23_signer_symlinks(linked / "report.json", "G23 report")

    def test_g24_certificate_verifier_rejects_symlinked_parent_components(self):
        with tempfile.TemporaryDirectory(prefix="uf-g24-verifier-path-") as directory:
            root = Path(directory)
            real = root / "real"
            real.mkdir()
            linked = root / "linked"
            linked.symlink_to(real, target_is_directory=True)
            with self.assertRaisesRegex(G24CertificateError, "symlink path component"):
                reject_g24_verifier_symlinks(linked / "trust-store.json", "G24 trust store")


    def test_g23_validator_distribution_is_deterministic_and_self_describing(self):
        with tempfile.TemporaryDirectory(prefix="uf-g23-validator-dist-") as directory:
            root = Path(directory)
            first = root / "first.zip"
            second = root / "second.zip"
            result_a = build_distribution(UF_ROOT, first, "a" * 40)
            result_b = build_distribution(UF_ROOT, second, "a" * 40)
            self.assertEqual(result_a["source_commit"], "a" * 40)
            self.assertEqual(first.read_bytes(), second.read_bytes())
            self.assertEqual(result_a["distribution_sha256"], result_b["distribution_sha256"])
            original_bytes = first.read_bytes()
            with self.assertRaisesRegex(DistributionError, "refusing to overwrite"):
                build_distribution(UF_ROOT, first, "a" * 40)
            self.assertEqual(first.read_bytes(), original_bytes)
            self.assertEqual(result_a["result"], "PASS")
            self.assertEqual(result_a["file_count"], 3)
            self.assertEqual(result_a["trust_status"], "REQUIRES_OUT_OF_BAND_SHA256_PIN")
            with __import__("zipfile").ZipFile(first, "r") as archive:
                self.assertEqual(len(archive.namelist()), 4)
                self.assertEqual(archive.testzip(), None)
                manifest = json.loads(archive.read("uf-g23-validator/DISTRIBUTION-MANIFEST.json"))
                self.assertEqual(manifest["source_commit"], "a" * 40)
                self.assertEqual(manifest["private_keys_included"], False)
                self.assertEqual(manifest["candidate_code_included"], False)
                self.assertEqual(manifest["trust_status"], "REQUIRES_OUT_OF_BAND_SHA256_PIN")
                self.assertEqual(
                    {item["path"] for item in manifest["files"]},
                    {"tools/validate_uf_g23_release.py", "tools/sign_uf_g23_report.py", "tools/uf_kms_rsa_signing.py"},
                )

    def test_g23_validator_distribution_rejects_symlinked_source(self):
        with tempfile.TemporaryDirectory(prefix="uf-g23-validator-symlink-") as directory:
            root = Path(directory)
            (root / "tools").mkdir()
            outside = root / "outside.py"
            outside.write_text("not trusted", encoding="utf-8")
            (root / "tools" / "validate_uf_g23_release.py").symlink_to(outside)
            (root / "tools" / "sign_uf_g23_report.py").write_text("# signer", encoding="utf-8")
            with self.assertRaisesRegex(DistributionError, "symlink"):
                build_distribution(root, root / "distribution.zip", "a" * 40)
            with self.assertRaisesRegex(DistributionError, "source commit"):
                build_distribution(UF_ROOT, root / "invalid-commit.zip", "not-a-git-sha")


if __name__ == "__main__":
    unittest.main()
