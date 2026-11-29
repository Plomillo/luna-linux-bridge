import base64
import json
import hashlib
import importlib.util
import io
import zipfile
import zlib
import wave
import struct
import sys
import unittest
import os
import shutil
import subprocess
import tempfile
from unittest.mock import patch
from pathlib import Path

UF_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(UF_ROOT))

from runtime.engine_execution import EngineExecutionError, _verify_m17_report_signature, execute_engine
from runtime.independent_validation import _validate_newc
from tools.attest_independent_report import attest_report


def auth(engine, mission="UF-PROJ-9001"):
    return {"approved": True, "mission_id": mission, "engine_ids": [engine], "authorization_id": "TEST-AUTH-01"}


def independent_report(mission="UF-PROJ-9001", functional_result="PASS"):
    report = {
        "schema_version": "1.0",
        "mission_id": mission,
        "operation": "VERIFY_PYTHON_PRODUCT",
        "validator": "UF-INDEPENDENT-READBACK-V1",
        "validation_scope": "receipt and output readback",
        "result": "PASS",
        "functional_result": functional_result,
        "functional_receipt": {
            "path": "evidence/python-pipeline-receipt.json",
            "sha256": "a" * 64,
            "receipt_sha256": "b" * 64,
        },
        "checked_output_count": 1,
        "checked_outputs": [{
            "path": "artifacts/python-product.zip",
            "size_bytes": 12,
            "sha256": "c" * 64,
            "format_check": "BYTE_HASH_ONLY",
        }],
        "certification_status": "NOT_CERTIFIED",
        "attestation_status": "ATTESTED",
        "limitations": ["Internal readback only"],
    }
    canonical = json.dumps(report, sort_keys=True, ensure_ascii=False, separators=(",", ":"), allow_nan=False)
    report["report_sha256"] = hashlib.sha256(canonical.encode("utf-8")).hexdigest()
    return report


class EngineExecutionTests(unittest.TestCase):
    def setUp(self):
        verifier = patch("runtime.engine_execution._verify_m17_report_signature", return_value="TEST-KEY")
        verifier.start()
        self.addCleanup(verifier.stop)

    def test_m17_signature_verification_fails_closed_without_out_of_band_trust_store(self):
        report = {"report_signature": {
            "algorithm": "RSA-PKCS1v1_5-SHA256",
            "key_id": "independent-validator",
            "signature_base64": "AA==",
        }}
        with patch.dict(os.environ, {}, clear=True):
            with self.assertRaisesRegex(EngineExecutionError, "not configured out-of-band"):
                _verify_m17_report_signature(report)

    def test_m17_signature_verification_rejects_untrusted_signer(self):
        report = {"report_signature": {
            "algorithm": "RSA-PKCS1v1_5-SHA256",
            "key_id": "untrusted-validator",
            "signature_base64": "AA==",
        }}
        with patch.dict(os.environ, {"UF_M17_TRUSTED_RSA_KEYS": json.dumps({"trusted": {"n": "f" * 512, "e": 65537}})}):
            with self.assertRaisesRegex(EngineExecutionError, "not in the out-of-band trust store"):
                _verify_m17_report_signature(report)

    @unittest.skipUnless(shutil.which("openssl"), "OpenSSL CLI is required for RSA signature integration test")
    def test_m17_verifies_real_rsa_signature_and_detects_tampering(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            private_key = root / "private.pem"
            public_key = root / "public.pem"
            message_path = root / "report.json"
            signature_path = root / "report.sig"
            subprocess.run([
                "openssl", "genpkey", "-algorithm", "RSA", "-pkeyopt", "rsa_keygen_bits:2048",
                "-out", str(private_key),
            ], check=True, capture_output=True, timeout=20)
            private_key.chmod(0o600)
            subprocess.run([
                "openssl", "pkey", "-in", str(private_key), "-pubout", "-out", str(public_key),
            ], check=True, capture_output=True, timeout=20)
            modulus_output = subprocess.run([
                "openssl", "rsa", "-pubin", "-in", str(public_key), "-modulus", "-noout",
            ], check=True, capture_output=True, text=True, timeout=10).stdout.strip()
            modulus = modulus_output.partition("=")[2].lower()
            self.assertEqual(len(modulus), 512)
            report = {
                "schema_version": "1.0",
                "validator": "UF-INDEPENDENT-READBACK-V1",
                "result": "PASS",
                "certification_status": "NOT_CERTIFIED",
                "attestation_status": "UNATTESTED",
                "mission_id": "UF-PROJ-9001",
            }
            report_path = root / "independent-report.json"
            report_path.write_text(json.dumps(report), encoding="utf-8")
            attest_report(report_path, private_key, "ci-test-key")
            report = json.loads(report_path.read_text(encoding="utf-8"))
            self.assertEqual(report["attestation_status"], "ATTESTED")
            self.assertIn("report_signature", report)
            trust = {"ci-test-key": {"n": modulus, "e": 65537}}
            with patch.dict(os.environ, {"UF_M17_TRUSTED_RSA_KEYS": json.dumps(trust)}):
                self.assertEqual(_verify_m17_report_signature(report), "ci-test-key")
                m17_report = independent_report()
                m17_report["attestation_status"] = "UNATTESTED"
                m17_report.pop("report_sha256")
                report_path.write_text(json.dumps(m17_report), encoding="utf-8")
                attest_report(report_path, private_key, "ci-test-key")
                m17_report = json.loads(report_path.read_text(encoding="utf-8"))
                evidence_content = "independent acceptance evidence"
                with patch("runtime.engine_execution._verify_m17_report_signature", new=_verify_m17_report_signature):
                    gate = execute_engine("M17", "UF-PROJ-9001", {
                        "mission_id": "UF-PROJ-9001",
                        "claims": ["acceptance-suite-pass"],
                        "evidence": [{
                            "claim": "acceptance-suite-pass",
                            "content": evidence_content,
                            "sha256": hashlib.sha256(evidence_content.encode("utf-8")).hexdigest(),
                        }],
                        "independent_validation": m17_report,
                    }, auth("M17"))["result"]
                self.assertEqual(gate["certification_decision"], "ELIGIBLE_FOR_INDEPENDENT_REVIEW")
                self.assertTrue(gate["independent_validation_report_signature_verified"])
                self.assertEqual(gate["independent_validation_trusted_key_id"], "ci-test-key")
                report["mission_id"] = "UF-PROJ-9002"
                with self.assertRaisesRegex(EngineExecutionError, "signature verification failed"):
                    _verify_m17_report_signature(report)

    def test_m17_signature_verification_rejects_unsupported_algorithm(self):
        report = {"report_signature": {
            "algorithm": "SHA1",
            "key_id": "independent-validator",
            "signature_base64": "AA==",
        }}
        with self.assertRaisesRegex(EngineExecutionError, "algorithm is unsupported"):
            _verify_m17_report_signature(report)

    def test_m04_creates_deterministic_source_bundle_archive(self):
        result = execute_engine("M04", "UF-PROJ-9001", {"files": [{"path": "src/app.py", "content": "VALUE = 7\n"}]}, auth("M04"))["result"]
        archive = zipfile.ZipFile(io.BytesIO(base64.b64decode(result["bundle_base64"])))
        self.assertEqual(archive.namelist(), ["src/app.py"])
        self.assertTrue(result["source_bundle_created"])
        self.assertTrue(result["build_completed"])
        self.assertFalse(result["product_tests_executed"])
        self.assertEqual(result["acceptance_status"], "PENDING_ISOLATED_PRODUCT_ACCEPTANCE")

    def test_m08_trains_bounded_linear_regression(self):
        result = execute_engine("M08", "UF-PROJ-9001", {"training_data": [
            {"features": [0.0], "target": 1.0},
            {"features": [1.0], "target": 3.0},
            {"features": [2.0], "target": 5.0},
        ], "epochs": 300, "learning_rate": 0.05}, auth("M08"))["result"]
        self.assertTrue(result["training_performed"])
        self.assertAlmostEqual(result["model"]["weights"][0], 2.0, delta=0.1)
        self.assertAlmostEqual(result["model"]["bias"], 1.0, delta=0.1)

    def test_m25_transforms_ppm_pixels(self):
        raw = b"P6\n2 1\n255\n" + bytes([255, 0, 0, 0, 255, 0])
        result = execute_engine("M25", "UF-PROJ-9001", {"image_base64": base64.b64encode(raw).decode(), "transform": "flip_horizontal"}, auth("M25"))["result"]
        transformed = base64.b64decode(result["image_base64"])
        self.assertEqual(transformed[-6:], bytes([0, 255, 0, 255, 0, 0]))
        self.assertTrue(result["image_transformed"])

    def test_m26_normalizes_wav_peak(self):
        buffer = io.BytesIO()
        with wave.open(buffer, "wb") as wav:
            wav.setnchannels(1); wav.setsampwidth(2); wav.setframerate(8000); wav.writeframes(struct.pack("<hhhh", 0, 1000, -1000, 0))
        result = execute_engine("M26", "UF-PROJ-9001", {"wav_base64": base64.b64encode(buffer.getvalue()).decode(), "normalize_peak": True}, auth("M26"))["result"]
        normalized = base64.b64decode(result["normalized_wav_base64"])
        with wave.open(io.BytesIO(normalized), "rb") as wav:
            samples = [x[0] for x in struct.iter_unpack("<h", wav.readframes(wav.getnframes()))]
        self.assertGreater(max(abs(x) for x in samples), 30000)
        self.assertTrue(result["audio_transformed"])
        self.assertFalse(result["audio_rendered"])

    def test_m05_builds_deterministic_newc_initramfs_with_manifest(self):
        entries = [
            {"path": "init", "type": "file", "mode": 0o755,
             "content_base64": base64.b64encode(b"#!/bin/busybox\necho boot\n").decode()},
            {"path": "bin", "type": "directory", "mode": 0o755},
            {"path": "bin/busybox", "type": "file", "mode": 0o755,
             "content_base64": base64.b64encode(b"busybox").decode()},
        ]
        first = execute_engine("M05", "UF-PROJ-9001", {"operation": "BUILD_NEWC_INITRAMFS", "entries": entries}, auth("M05"))["result"]
        second = execute_engine("M05", "UF-PROJ-9001", {"operation": "BUILD_NEWC_INITRAMFS", "entries": entries}, auth("M05"))["result"]
        raw = base64.b64decode(first["image_base64"])
        self.assertEqual(raw[:6], b"070701")
        self.assertEqual(raw, base64.b64decode(second["image_base64"]))
        with tempfile.TemporaryDirectory() as directory:
            archive_path = Path(directory) / "initramfs.cpio"
            archive_path.write_bytes(raw)
            readback = _validate_newc(archive_path)
        self.assertTrue(readback["init_present"])
        self.assertTrue(readback["init_executable"])
        self.assertEqual(readback["entry_count"], 3)
        self.assertEqual(first["image_sha256"], hashlib.sha256(raw).hexdigest())
        self.assertEqual(first["entry_count"], 3)
        self.assertTrue(first["os_image_built"])
        self.assertFalse(first["bootability_verified"])
        self.assertEqual(first["manifest_sha256"], second["manifest_sha256"])

    def test_m05_newc_builder_rejects_missing_or_non_executable_init(self):
        with self.assertRaisesRegex(EngineExecutionError, "requires an executable"):
            execute_engine("M05", "UF-PROJ-9001", {
                "operation": "BUILD_NEWC_INITRAMFS",
                "entries": [{"path": "etc/config", "type": "file", "mode": 0o644,
                             "content_base64": base64.b64encode(b"x").decode()}],
            }, auth("M05"))
        with self.assertRaisesRegex(EngineExecutionError, "requires an executable"):
            execute_engine("M05", "UF-PROJ-9001", {
                "operation": "BUILD_NEWC_INITRAMFS",
                "entries": [{"path": "init", "type": "file", "mode": 0o644,
                             "content_base64": base64.b64encode(b"#!/bin/sh").decode()}],
            }, auth("M05"))

    def test_m05_newc_builder_rejects_traversal_and_duplicate_paths(self):
        valid_init = {"path": "init", "type": "file", "mode": 0o755,
                      "content_base64": base64.b64encode(b"#!/bin/sh").decode()}
        with self.assertRaisesRegex(EngineExecutionError, "safe, relative"):
            execute_engine("M05", "UF-PROJ-9001", {
                "operation": "BUILD_NEWC_INITRAMFS",
                "entries": [valid_init, {"path": "../escape", "type": "file", "mode": 0o644}],
            }, auth("M05"))
        with self.assertRaisesRegex(EngineExecutionError, "duplicate"):
            execute_engine("M05", "UF-PROJ-9001", {
                "operation": "BUILD_NEWC_INITRAMFS", "entries": [valid_init, valid_init],
            }, auth("M05"))

    def test_m05_inspects_squashfs_image_signature_and_hash(self):
        raw = b"hsqs" + b"\x00" * 32
        result = execute_engine("M05", "UF-PROJ-9001", {"image_base64": base64.b64encode(raw).decode(), "expected_format": "SQUASHFS"}, auth("M05"))["result"]
        self.assertEqual(result["image_validation"], "PASS")
        self.assertFalse(result["bootability_verified"])

    def test_m19_quantizes_numeric_tensor_and_applies_error_gate(self):
        result = execute_engine("M19", "UF-PROJ-9001", {"values": [-1.0, 0.0, 1.0], "max_abs_error": 0.01}, auth("M19"))["result"]
        self.assertEqual(result["quantized_values"], [-127, 0, 127])
        self.assertEqual(result["quality_gate"], "PASS")
        serialized = base64.b64decode(result["quantized_json_base64"])
        self.assertEqual(json.loads(serialized), result["quantized_values"])
        self.assertEqual(hashlib.sha256(serialized).hexdigest(), result["quantized_json_sha256"])

    def test_m19_rejects_extreme_numeric_values_without_overflow(self):
        for value in (10 ** 1000, 1e101):
            with self.assertRaisesRegex(EngineExecutionError, "bounded by 1e100"):
                execute_engine("M19", "UF-PROJ-9001", {"values": [value]}, auth("M19"))
        with self.assertRaisesRegex(EngineExecutionError, "max_abs_error"):
            execute_engine("M19", "UF-PROJ-9001", {"values": [1.0], "max_abs_error": 10 ** 1000}, auth("M19"))

    def test_m20_compresses_and_round_trips_bytes(self):
        raw = b"repeat-me" * 100
        result = execute_engine("M20", "UF-PROJ-9001", {"content_base64": base64.b64encode(raw).decode()}, auth("M20"))["result"]
        self.assertTrue(result["round_trip_integrity"])
        self.assertEqual(base64.b64decode(result["compressed_base64"]), zlib.compress(raw, 9))

    def test_m21_prunes_unreachable_components_but_retains_dependencies(self):
        result = execute_engine("M21", "UF-PROJ-9001", {"components": [{"id": "app", "depends_on": ["lib"]}, {"id": "lib", "depends_on": []}, {"id": "unused", "depends_on": []}], "roots": ["app"]}, auth("M21"))["result"]
        self.assertEqual(result["retained_components"], ["app", "lib"])
        self.assertEqual(result["pruned_components"], ["unused"])

    def test_m21_rejects_dependency_cycles_before_pruning(self):
        with self.assertRaisesRegex(EngineExecutionError, "contains a cycle"):
            execute_engine("M21", "UF-PROJ-9001", {
                "components": [
                    {"id": "a", "depends_on": ["b"]},
                    {"id": "b", "depends_on": ["a"]},
                ],
                "roots": ["a"],
            }, auth("M21"))

    def test_m21_cycle_detection_handles_dependency_chains_beyond_python_recursion_depth(self):
        components = [{"id": f"node-{i}", "depends_on": ([f"node-{i-1}"] if i else [])} for i in range(1200)]
        result = execute_engine("M21", "UF-PROJ-9001", {
            "components": components, "roots": ["node-1199"],
        }, auth("M21"))["result"]
        self.assertEqual(result["retained_count"], 1200)
        self.assertEqual(result["pruned_count"], 0)

    def test_m22_tokenizes_source_using_ordered_patterns(self):
        specs = [{"name": "NUMBER", "pattern": r"\d+"}, {"name": "PLUS", "pattern": r"\+"}, {"name": "WS", "pattern": r"\s+", "skip": True}]
        result = execute_engine("M22", "UF-PROJ-9001", {"source": "12 + 30", "token_specs": specs}, auth("M22"))["result"]
        self.assertEqual([x["type"] for x in result["tokens"]], ["NUMBER", "PLUS", "NUMBER"])

    def test_m22_rejects_quantified_alternation_groups(self):
        with self.assertRaisesRegex(EngineExecutionError, "unsafe or overly complex"):
            execute_engine("M22", "UF-PROJ-9001", {
                "source": "a" * 1000,
                "token_specs": [{"name": "AMBIGUOUS", "pattern": "(a|aa)+$"}],
            }, auth("M22"))

    def test_m22_rejects_excessive_quantifier_complexity(self):
        with self.assertRaisesRegex(EngineExecutionError, "unsafe or overly complex"):
            execute_engine("M22", "UF-PROJ-9001", {
                "source": "a",
                "token_specs": [{"name": "COMPLEX", "pattern": "a" + "?" * 33}],
            }, auth("M22"))

    def test_m23_compiles_and_executes_safe_arithmetic_bytecode(self):
        result = execute_engine("M23", "UF-PROJ-9001", {"expression": "(x + 2) * 3", "variables": {"x": 4}}, auth("M23"))["result"]
        self.assertEqual(result["result_value"], 18)
        self.assertTrue(result["execution_performed"])

    def test_m23_rejects_function_calls(self):
        with self.assertRaises(EngineExecutionError):
            execute_engine("M23", "UF-PROJ-9001", {"expression": "__import__('os')", "variables": {}}, auth("M23"))

    def test_m25_inspects_png_dimensions(self):
        ihdr = struct.pack(">II", 2, 3) + b"\x08\x02\x00\x00\x00"
        chunk = struct.pack(">I", 13) + b"IHDR" + ihdr + struct.pack(">I", zlib.crc32(b"IHDR" + ihdr) & 0xFFFFFFFF)
        raw = b"\x89PNG\r\n\x1a\n" + chunk
        result = execute_engine("M25", "UF-PROJ-9001", {"image_base64": base64.b64encode(raw).decode()}, auth("M25"))["result"]
        self.assertEqual((result["format"], result["width"], result["height"]), ("PNG", 2, 3))
        self.assertEqual(result["inspection_status"], "PASS")

    def test_m25_rejects_png_with_invalid_ihdr_crc(self):
        ihdr = struct.pack(">II", 2, 3) + b"\x08\x02\x00\x00\x00"
        chunk = struct.pack(">I", 13) + b"IHDR" + ihdr + b"\x00\x00\x00\x00"
        raw = b"\x89PNG\r\n\x1a\n" + chunk
        with self.assertRaisesRegex(EngineExecutionError, "IHDR CRC mismatch"):
            execute_engine("M25", "UF-PROJ-9001", {"image_base64": base64.b64encode(raw).decode()}, auth("M25"))

    def test_m26_analyzes_pcm_wav_samples(self):
        buffer = io.BytesIO()
        with wave.open(buffer, "wb") as wav:
            wav.setnchannels(1); wav.setsampwidth(2); wav.setframerate(8000); wav.writeframes(struct.pack("<hhhh", 0, 1000, -1000, 0))
        result = execute_engine("M26", "UF-PROJ-9001", {"wav_base64": base64.b64encode(buffer.getvalue()).decode()}, auth("M26"))["result"]
        self.assertEqual(result["frame_count"], 4)
        self.assertEqual(result["peak_amplitude"], 1000)

    def test_m26_rejects_riff_size_mismatch_and_truncated_chunk(self):
        buffer = io.BytesIO()
        with wave.open(buffer, "wb") as wav:
            wav.setnchannels(1); wav.setsampwidth(2); wav.setframerate(8000); wav.writeframes(struct.pack("<hh", 100, -100))
        valid = buffer.getvalue()
        bad_size = bytearray(valid); bad_size[4:8] = struct.pack("<I", len(valid))
        with self.assertRaisesRegex(EngineExecutionError, "RIFF declared size"):
            execute_engine("M26", "UF-PROJ-9001", {"wav_base64": base64.b64encode(bad_size).decode()}, auth("M26"))
        with self.assertRaises(EngineExecutionError):
            execute_engine("M26", "UF-PROJ-9001", {"wav_base64": base64.b64encode(valid[:-1]).decode()}, auth("M26"))

    def test_m27_validates_webm_ebml_doc_type_and_segment(self):
        ebml_header = bytes.fromhex("1a45dfa387428284") + b"webm"
        raw = ebml_header + bytes.fromhex("18538067ff")
        result = execute_engine("M27", "UF-PROJ-9001", {"video_base64": base64.b64encode(raw).decode()}, auth("M27"))["result"]
        self.assertTrue(result["container_header_valid"])
        self.assertEqual(result["doc_type"], "webm")
        bad = raw.replace(b"webm", b"mkv ")
        with self.assertRaisesRegex(EngineExecutionError, "document type"):
            execute_engine("M27", "UF-PROJ-9001", {"video_base64": base64.b64encode(bad).decode()}, auth("M27"))

    def test_m27_inspects_mp4_top_level_boxes(self):
        ftyp = struct.pack(">I", 12) + b"ftyp" + b"isom"
        moov = struct.pack(">I", 8) + b"moov"
        mdat = struct.pack(">I", 8) + b"mdat"
        raw = ftyp + moov + mdat
        result = execute_engine("M27", "UF-PROJ-9001", {"video_base64": base64.b64encode(raw).decode()}, auth("M27"))["result"]
        self.assertTrue(result["container_header_valid"])
        self.assertEqual(result["container"], "MP4")
    def test_m04_builds_manifest_and_compiles_python_sources(self):
        result = execute_engine("M04", "UF-PROJ-9001", {"files": [{"path": "src/app.py", "content": "VALUE = 7\n"}, {"path": "README.md", "content": "hello"}]}, auth("M04"))["result"]
        self.assertEqual(result["result"], "PASS")
        self.assertEqual(result["file_count"], 2)
        self.assertEqual(result["python_compile_count"], 1)
        self.assertEqual(len(result["manifest_sha256"]), 64)

    def test_m04_rejects_traversal_and_syntax_errors(self):
        for files in ([{"path": "../x.py", "content": "pass"}], [{"path": "bad.py", "content": "def nope(:"}]):
            with self.assertRaises(EngineExecutionError) if files[0]["path"].startswith("..") else self.subTest(files=files):
                if files[0]["path"].startswith(".."): execute_engine("M04", "UF-PROJ-9001", {"files": files}, auth("M04"))
                else: self.assertEqual(execute_engine("M04", "UF-PROJ-9001", {"files": files}, auth("M04"))["result"]["result"], "FAIL")

    def test_m06_verifies_model_artifact_hashes(self):
        raw = b"model-weights"
        result = execute_engine("M06", "UF-PROJ-9001", {"model_config": {"architecture": "test"}, "artifacts": [{"name": "weights.bin", "content_base64": base64.b64encode(raw).decode(), "sha256": hashlib.sha256(raw).hexdigest()}]}, auth("M06"))["result"]
        self.assertEqual(result["integrity_status"], "PASS")
        self.assertEqual(result["total_bytes"], len(raw))

    def test_m06_rejects_unsafe_artifact_paths(self):
        raw = b"weights"
        with self.assertRaisesRegex(EngineExecutionError, "safe, relative"):
            execute_engine("M06", "UF-PROJ-9001", {
                "model_config": {"architecture": "test"},
                "artifacts": [{"name": "../weights.bin", "content_base64": base64.b64encode(raw).decode(),
                               "sha256": hashlib.sha256(raw).hexdigest()}],
            }, auth("M06"))

    def test_m07_bounds_tool_policy_lists_and_name_lengths(self):
        with self.assertRaisesRegex(EngineExecutionError, "1..128"):
            execute_engine("M07", "UF-PROJ-9001", {
                "requested_tools": ["x" * 129], "allowlist": ["x" * 129],
            }, auth("M07"))
        with self.assertRaisesRegex(EngineExecutionError, "1..128"):
            execute_engine("M07", "UF-PROJ-9001", {
                "requested_tools": ["tool"] * 129, "allowlist": ["tool"],
            }, auth("M07"))

    def test_m08_computes_prediction_metrics(self):
        result = execute_engine("M08", "UF-PROJ-9001", {"y_true": [1, 0, 1, 1], "y_pred": [1, 0, 0, 1]}, auth("M08"))["result"]
        self.assertEqual(result["accuracy"], 0.75)
        self.assertAlmostEqual(result["per_class"][1]["f1"], 0.8)

    def test_m16_creates_deterministic_zip_package(self):
        files = [{"path": "a.txt", "content_base64": base64.b64encode(b"alpha").decode()}, {"path": "b.txt", "content_base64": base64.b64encode(b"beta").decode()}]
        first = execute_engine("M16", "UF-PROJ-9001", {"files": files}, auth("M16"))["result"]
        second = execute_engine("M16", "UF-PROJ-9001", {"files": files}, auth("M16"))["result"]
        self.assertEqual(first["package_sha256"], second["package_sha256"])
        self.assertEqual(zipfile.ZipFile(io.BytesIO(base64.b64decode(first["package_base64"]))).namelist(), ["a.txt", "b.txt"])

    def test_m24_maps_records_and_fails_closed_on_missing_fields(self):
        result = execute_engine("M24", "UF-PROJ-9001", {"records": [{"old": 1}], "field_mappings": {"old": "new"}}, auth("M24"))["result"]
        self.assertEqual(result["mapped_records"], [{"new": 1}])
        bad = execute_engine("M24", "UF-PROJ-9001", {"records": [{"other": 2}], "field_mappings": {"old": "new"}}, auth("M24"))["result"]
        self.assertEqual(bad["result"], "FAIL")
    def test_m01_normalizes_text_and_reports_deterministic_lexical_metrics(self):
        result = execute_engine("M01", "UF-PROJ-9001", {"request": "  Build   a SIMPLE tool.  "}, auth("M01"))["result"]
        self.assertEqual(result["normalized_request"], "Build a SIMPLE tool.")
        self.assertEqual(result["token_count"], 4)
        self.assertEqual(result["analysis_status"], "COMPLETED")
        self.assertFalse(result["intent_inferred"])

    def _m01_semantic_payload(self, embedding):
        encoder = {"model_id": "example/sentence-encoder", "revision": "a" * 40,
                   "artifact_sha256": "b" * 64, "dimension": 4, "normalization": "L2_UNIT"}
        encoder_hash = hashlib.sha256(json.dumps(encoder, sort_keys=True, ensure_ascii=False, separators=(",", ":"), allow_nan=False).encode()).hexdigest()
        prototypes = [
            {"prototype_id": "intent-create", "kind": "intent", "label": "CREATE",
             "embedding": [1.0, 0.0, 0.0, 0.0], "encoder_sha256": encoder_hash,
             "source_count": 8, "source_sha256": "c" * 64},
            {"prototype_id": "intent-validate", "kind": "intent", "label": "VALIDATE",
             "embedding": [0.0, 1.0, 0.0, 0.0], "encoder_sha256": encoder_hash,
             "source_count": 7, "source_sha256": "d" * 64},
            {"prototype_id": "family-software", "kind": "family", "label": "F02",
             "embedding": [1.0, 0.0, 0.0, 0.0], "encoder_sha256": encoder_hash,
             "source_count": 9, "source_sha256": "e" * 64},
            {"prototype_id": "family-os", "kind": "family", "label": "F01",
             "embedding": [0.0, 1.0, 0.0, 0.0], "encoder_sha256": encoder_hash,
             "source_count": 5, "source_sha256": "f" * 64},
        ]
        return {"operation": "CLASSIFY_EMBEDDING", "encoder": encoder,
                "request": {"text": "Necesito algo que funcione como producto ejecutable",
                            "embedding": embedding, "encoder_sha256": encoder_hash},
                "prototypes": prototypes, "decision_thresholds": {"min_similarity": 0.6, "min_margin": 0.1}}

    def test_m01_classifies_semantic_vectors_without_lexical_keyword_matching(self):
        result = execute_engine("M01", "UF-PROJ-9001",
                                self._m01_semantic_payload([0.99, 0.05, 0.0, 0.0]), auth("M01"))["result"]
        self.assertEqual(result["classification_status"], "CLASSIFIED")
        self.assertEqual(result["intent"]["selected_category"], "CREATE")
        self.assertEqual(result["family"]["selected_category"], "F02")
        self.assertTrue(result["semantic_vector_inference_performed"])
        self.assertFalse(result["encoder_inference_performed"])
        self.assertEqual(result["embedding_provenance"], "UPSTREAM_DECLARED_NOT_ATTESTED")
        self.assertEqual(result["certification_status"], "NOT_CERTIFIED")

    def test_m01_marks_close_semantic_categories_ambiguous_and_distant_unclassified(self):
        ambiguous = execute_engine("M01", "UF-PROJ-9001",
                                   self._m01_semantic_payload([0.70710678, 0.70710678, 0.0, 0.0]), auth("M01"))["result"]
        self.assertEqual(ambiguous["classification_status"], "AMBIGUOUS")
        distant = execute_engine("M01", "UF-PROJ-9001",
                                 self._m01_semantic_payload([0.0, 0.0, 0.70710678, 0.70710678]), auth("M01"))["result"]
        self.assertEqual(distant["classification_status"], "UNCLASSIFIED")

    def test_m01_rejects_mixed_encoder_or_invalid_semantic_vectors(self):
        payload = self._m01_semantic_payload([1.0, 0.0, 0.0, 0.0])
        payload["prototypes"][0]["encoder_sha256"] = "0" * 64
        with self.assertRaisesRegex(EngineExecutionError, "encoder"):
            execute_engine("M01", "UF-PROJ-9001", payload, auth("M01"))
        payload = self._m01_semantic_payload([1.0, 0.0, 0.0, 0.0])
        payload["request"]["embedding"] = [2.0, 0.0, 0.0, 0.0]
        with self.assertRaises(EngineExecutionError):
            execute_engine("M01", "UF-PROJ-9001", payload, auth("M01"))

    def _m01_training_payload(self):
        samples = [
            ("train-create-software-1", "create software program package source", "CREATE", "F02", "TRAIN"),
            ("train-create-software-2", "build software application program code", "CREATE", "F02", "TRAIN"),
            ("train-validate-software-1", "verify software package test results", "VALIDATE", "F02", "TRAIN"),
            ("train-validate-software-2", "test software application correctness", "VALIDATE", "F02", "TRAIN"),
            ("train-create-os-1", "create linux kernel boot image", "CREATE", "F01", "TRAIN"),
            ("train-create-os-2", "build operating system kernel image", "CREATE", "F01", "TRAIN"),
            ("train-validate-os-1", "verify linux kernel boot integrity", "VALIDATE", "F01", "TRAIN"),
            ("train-validate-os-2", "test operating system boot image", "VALIDATE", "F01", "TRAIN"),
            ("valid-create-software", "create software source package", "CREATE", "F02", "VALIDATION"),
            ("valid-check-software", "verify software application tests", "VALIDATE", "F02", "VALIDATION"),
            ("valid-create-os", "build linux kernel image", "CREATE", "F01", "VALIDATION"),
            ("valid-check-os", "verify operating system kernel", "VALIDATE", "F01", "VALIDATION"),
        ]
        return {
            "operation": "TRAIN_DISTRIBUTIONAL_ENCODER",
            "corpus": [
                {"sample_id": sample_id, "text": text, "intent": intent, "family": family, "split": split}
                for sample_id, text, intent, family, split in samples
            ],
            "training": {
                "dimension": 16, "window": 2, "epochs": 2, "min_count": 1,
                "negative_samples": 1, "learning_rate": 0.025, "seed": 42,
            },
        }

    def test_m01_trains_reproducible_distributional_encoder_and_classifies_text_locally(self):
        training = self._m01_training_payload()
        first = execute_engine("M01", "UF-PROJ-9001", training, auth("M01"))["result"]
        second = execute_engine("M01", "UF-PROJ-9001", training, auth("M01"))["result"]
        self.assertTrue(first["encoder_training_performed"])
        self.assertEqual(first["encoder_descriptor"]["model_id"], "uf/domain-word-encoder-sgns")
        self.assertEqual(first["model_artifact_sha256"], second["model_artifact_sha256"])
        self.assertEqual(first["encoder_sha256"], second["encoder_sha256"])
        self.assertGreater(first["training_metadata"]["pair_count"], 0)
        self.assertEqual(first["validation_metrics"]["sample_count"], 4)
        self.assertIn("joint_accuracy", first["validation_metrics"])
        classify = {
            "operation": "CLASSIFY_TEXT",
            "encoder_artifact_base64": first["model_artifact_base64"],
            "encoder_artifact_sha256": first["model_artifact_sha256"],
            "request_text": "create software program package source",
            "decision_thresholds": {"min_similarity": 0.0, "min_margin": 0.0},
        }
        result = execute_engine("M01", "UF-PROJ-9001", classify, auth("M01"))["result"]
        self.assertTrue(result["encoder_inference_performed"])
        self.assertEqual(result["embedding_provenance"], "LOCAL_MODEL_ARTIFACT_SHA256_VERIFIED")
        self.assertEqual(result["encoder_architecture"], "UF-DISTRIBUTIONAL-SGNS-V1")
        self.assertEqual(result["encoder_artifact_sha256"], first["model_artifact_sha256"])
        self.assertGreater(result["known_token_count"], 0)
        self.assertLess(result["out_of_vocabulary_ratio"], 1.0)
        self.assertEqual(result["classification_status"], "CLASSIFIED")
        self.assertEqual(result["intent"]["selected_category"], "CREATE")
        self.assertEqual(result["family"]["selected_category"], "F02")
        self.assertEqual(result["certification_status"], "NOT_CERTIFIED")
        self.assertEqual(result["training_evidence_provenance"], "IN_PROCESS_CORPUS_HASHED_NOT_INDEPENDENTLY_ATTESTED")
        self.assertEqual(result["model_validation_metrics_provenance"], "ARTIFACT_DECLARED_NOT_INDEPENDENTLY_RECOMPUTED")

    def test_m01_semantic_encoder_rejects_tampered_artifact_and_unseen_only_text(self):
        trained = execute_engine("M01", "UF-PROJ-9001", self._m01_training_payload(), auth("M01"))["result"]
        payload = {
            "operation": "CLASSIFY_TEXT",
            "encoder_artifact_base64": trained["model_artifact_base64"],
            "encoder_artifact_sha256": "0" * 64,
            "request_text": "create software package",
            "decision_thresholds": {"min_similarity": 0.1, "min_margin": 0.05},
        }
        with self.assertRaisesRegex(EngineExecutionError, "SHA-256"):
            execute_engine("M01", "UF-PROJ-9001", payload, auth("M01"))
        payload["encoder_artifact_sha256"] = trained["model_artifact_sha256"]
        payload["request_text"] = "qzxv blorf unmapped-token"
        result = execute_engine("M01", "UF-PROJ-9001", payload, auth("M01"))["result"]
        self.assertEqual(result["classification_status"], "UNCLASSIFIED")
        self.assertEqual(result["known_token_count"], 0)
        self.assertEqual(result["out_of_vocabulary_ratio"], 1.0)

    def test_m01_semantic_encoder_rejects_duplicate_keys_even_with_matching_digest(self):
        from runtime.semantic_encoder import SemanticEncoderError
        raw = b'{"schema_version":"1.0","schema_version":"1.0"}'
        payload = {
            "operation": "CLASSIFY_TEXT",
            "encoder_artifact_base64": base64.b64encode(raw).decode("ascii"),
            "encoder_artifact_sha256": hashlib.sha256(raw).hexdigest(),
            "request_text": "create software",
            "decision_thresholds": {"min_similarity": 0.1, "min_margin": 0.05},
        }
        with self.assertRaisesRegex(EngineExecutionError, "duplicate JSON keys"):
            execute_engine("M01", "UF-PROJ-9001", payload, auth("M01"))

    def test_m01_semantic_encoder_requires_held_out_validation_and_strict_sample_labels(self):
        payload = self._m01_training_payload()
        payload["corpus"] = [item for item in payload["corpus"] if item["split"] == "TRAIN"]
        with self.assertRaisesRegex(EngineExecutionError, "VALIDATION"):
            execute_engine("M01", "UF-PROJ-9001", payload, auth("M01"))
        payload = self._m01_training_payload()
        payload["corpus"][0]["family"] = ["F02"]
        with self.assertRaises(EngineExecutionError):
            execute_engine("M01", "UF-PROJ-9001", payload, auth("M01"))

    def _m02_complete_plan(self):
        return execute_engine("M02", "UF-PROJ-9001", {
            "objective": "Design; implement; verify", "constraints": ["network disabled", "reversible changes"],
            "deliverables": ["software bundle", "test report"],
            "acceptance_criteria": ["all tests pass", "outputs hash correctly"],
            "verification_methods": ["isolated acceptance suite"], "dependencies": ["CPython runtime"],
            "risks": ["resource exhaustion"], "milestones": ["build", "acceptance"],
        }, auth("M02"))["result"]

    def _m02_execution_receipt(self, plan):
        stdout, stderr = "Ran 2 tests\nOK\n", ""
        controls = {"network": "NONE", "root_filesystem": "READ_ONLY", "workspace_mount": "READ_ONLY",
                    "user": "65534:65534", "capabilities": "ALL_DROPPED", "no_new_privileges": True,
                    "pids_limit": 64, "memory_limit": "512m", "cpu_limit": 1,
                    "tmpfs": "/tmp 64m noexec,nosuid,nodev", "stdin": "DEVNULL", "environment_forwarding": "NONE"}
        runner = {"runner": "UF-DOCKER-ACCEPTANCE-V1",
                  "image": "ghcr.io/example/uf-acceptance@sha256:" + "a" * 64,
                  "result": "PASS", "exit_code": 0, "timed_out": False, "output_limited": False,
                  "stdout": stdout, "stderr": stderr,
                  "stdout_sha256": hashlib.sha256(stdout.encode()).hexdigest(),
                  "stderr_sha256": hashlib.sha256(stderr.encode()).hexdigest(),
                  "output_bytes": len(stdout.encode()) + len(stderr.encode()), "isolation_controls": controls}
        def evidence(value):
            return {"content": value, "sha256": hashlib.sha256(value.encode()).hexdigest()}
        outputs = []
        for index, item in enumerate(plan["delivery_plan"]["deliverables"], 1):
            content = f"deliverable-{index}".encode()
            outputs.append({"deliverable_id": item["deliverable_id"], "path": f"artifacts/output-{index}.bin",
                            "content_base64": base64.b64encode(content).decode(),
                            "sha256": hashlib.sha256(content).hexdigest()})
        start, finish = "2026-11-29T00:00:00Z", "2026-11-29T00:01:00Z"
        return {"schema_version": "1.0", "receipt_type": "UF-M02-EXECUTION-RESULT-V1",
                "mission_id": "UF-PROJ-9001", "authorization_id": "TEST-AUTH-01",
                "plan_sha256": plan["plan_sha256"], "execution_id": "RUN-2026-11-29-001",
                "result": "PASS", "started_at": start, "finished_at": finish, "runner": runner,
                "steps": [{"step_id": item["step_id"], "status": "PASS", "started_at": start,
                           "finished_at": finish, "evidence": evidence("step " + item["step_id"])}
                          for item in plan["work_breakdown"]["steps"]],
                "gate_results": [{"gate_id": item["gate_id"], "status": "PASS",
                                  "evidence": evidence("gate " + item["gate_id"])}
                                 for item in plan["work_breakdown"]["acceptance_gates"]],
                "acceptance_results": [{"criterion_id": item["criterion_id"], "status": "PASS",
                                        "evidence": evidence("criterion " + item["criterion_id"])}
                                       for item in plan["delivery_plan"]["acceptance_criteria"]],
                "outputs": outputs}

    def test_m02_builds_mission_bound_plan_with_complete_delivery_criteria(self):
        result = self._m02_complete_plan()
        self.assertEqual(result["step_count"], 3)
        self.assertEqual(result["gate_count"], 2)
        self.assertEqual(result["delivery_plan"]["plan_status"], "COMPLETE_DRAFT")
        self.assertFalse(result["execution_authorized"])
        unsigned = dict(result)
        digest = unsigned.pop("plan_sha256")
        self.assertEqual(hashlib.sha256(json.dumps(unsigned, sort_keys=True, ensure_ascii=False, separators=(",", ":"), allow_nan=False).encode()).hexdigest(), digest)

    def test_m02_validates_runner_results_steps_gates_criteria_and_real_output_bytes(self):
        plan = self._m02_complete_plan()
        receipt = self._m02_execution_receipt(plan)
        result = execute_engine("M02", "UF-PROJ-9001", {"operation": "VALIDATE_EXECUTION", "plan": plan, "execution_receipt": receipt}, auth("M02"))["result"]
        self.assertEqual(result["result"], "PASS")
        self.assertEqual(result["step_count"], 3)
        self.assertEqual(result["gates_passed"], 2)
        self.assertEqual(result["acceptance_criteria_passed"], 2)
        self.assertEqual(result["deliverable_count"], 2)
        self.assertTrue(result["runner_isolation_policy_verified"])
        self.assertEqual(result["execution_provenance"], "HASH_VERIFIED_UNATTESTED")
        self.assertEqual(result["certification_status"], "NOT_CERTIFIED")

    def test_m02_rejects_tampered_plan_and_mission_or_authorization_rebinding(self):
        plan = self._m02_complete_plan()
        receipt = self._m02_execution_receipt(plan)
        tampered = dict(plan)
        tampered["delivery_plan"] = dict(plan["delivery_plan"], risks=["silently changed"])
        with self.assertRaisesRegex(EngineExecutionError, "plan SHA-256"):
            execute_engine("M02", "UF-PROJ-9001", {"operation": "VALIDATE_EXECUTION", "plan": tampered, "execution_receipt": receipt}, auth("M02"))
        receipt["mission_id"] = "UF-PROJ-9002"
        with self.assertRaisesRegex(EngineExecutionError, "identity or plan binding"):
            execute_engine("M02", "UF-PROJ-9001", {"operation": "VALIDATE_EXECUTION", "plan": plan, "execution_receipt": receipt}, auth("M02"))
        receipt = self._m02_execution_receipt(plan)
        receipt["authorization_id"] = "OTHER-AUTH"
        with self.assertRaisesRegex(EngineExecutionError, "identity or plan binding"):
            execute_engine("M02", "UF-PROJ-9001", {"operation": "VALIDATE_EXECUTION", "plan": plan, "execution_receipt": receipt}, auth("M02"))

    def test_m02_rejects_missing_criteria_steps_and_deliverables(self):
        plan = self._m02_complete_plan()
        receipt = self._m02_execution_receipt(plan)
        receipt["acceptance_results"].pop()
        with self.assertRaisesRegex(EngineExecutionError, "cover every planned criterion"):
            execute_engine("M02", "UF-PROJ-9001", {"operation": "VALIDATE_EXECUTION", "plan": plan, "execution_receipt": receipt}, auth("M02"))
        receipt = self._m02_execution_receipt(plan)
        receipt["steps"].pop()
        with self.assertRaisesRegex(EngineExecutionError, "cover every planned step"):
            execute_engine("M02", "UF-PROJ-9001", {"operation": "VALIDATE_EXECUTION", "plan": plan, "execution_receipt": receipt}, auth("M02"))
        receipt = self._m02_execution_receipt(plan)
        receipt["outputs"].pop()
        with self.assertRaisesRegex(EngineExecutionError, "cover every planned deliverable"):
            execute_engine("M02", "UF-PROJ-9001", {"operation": "VALIDATE_EXECUTION", "plan": plan, "execution_receipt": receipt}, auth("M02"))

    def test_m02_rejects_mutated_outputs_and_weak_or_mutable_isolation(self):
        plan = self._m02_complete_plan()
        receipt = self._m02_execution_receipt(plan)
        receipt["outputs"][0]["content_base64"] = "YXR0YWNr"
        with self.assertRaisesRegex(EngineExecutionError, "output SHA-256"):
            execute_engine("M02", "UF-PROJ-9001", {"operation": "VALIDATE_EXECUTION", "plan": plan, "execution_receipt": receipt}, auth("M02"))
        receipt = self._m02_execution_receipt(plan)
        receipt["runner"]["image"] = "ghcr.io/example/uf-acceptance:latest"
        with self.assertRaisesRegex(EngineExecutionError, "digest-pinned"):
            execute_engine("M02", "UF-PROJ-9001", {"operation": "VALIDATE_EXECUTION", "plan": plan, "execution_receipt": receipt}, auth("M02"))
        receipt = self._m02_execution_receipt(plan)
        receipt["runner"]["isolation_controls"]["network"] = "HOST"
        with self.assertRaisesRegex(EngineExecutionError, "isolation controls"):
            execute_engine("M02", "UF-PROJ-9001", {"operation": "VALIDATE_EXECUTION", "plan": plan, "execution_receipt": receipt}, auth("M02"))

    def test_m02_returns_fail_for_execution_failures_instead_of_promoting_them(self):
        plan = self._m02_complete_plan()
        receipt = self._m02_execution_receipt(plan)
        receipt["result"] = "FAIL"
        receipt["runner"]["result"] = "FAIL"
        receipt["runner"]["exit_code"] = 1
        receipt["steps"][0]["status"] = "FAIL"
        result = execute_engine("M02", "UF-PROJ-9001", {"operation": "VALIDATE_EXECUTION", "plan": plan, "execution_receipt": receipt}, auth("M02"))["result"]
        self.assertEqual(result["result"], "FAIL")
        self.assertEqual(result["steps_passed"], 2)
        self.assertEqual(result["certification_status"], "NOT_CERTIFIED")


    def test_m07_denies_tools_by_default_and_honors_explicit_deny(self):
        result = execute_engine("M07", "UF-PROJ-9001", {"requested_tools": ["read", "shell", "network"], "allowlist": ["read", "shell"], "denied_tools": ["shell"]}, auth("M07"))["result"]
        self.assertEqual([x["decision"] for x in result["decisions"]], ["ALLOW", "DENY", "DENY"])
        self.assertFalse(result["tools_invoked"])

    def test_m11_checks_interface_version_compatibility(self):
        result = execute_engine("M11", "UF-PROJ-9001", {"components": [{"id": "provider", "provides": {"users": "v1"}}, {"id": "client", "requires": {"users": "v1", "orders": "v2"}}]}, auth("M11"))["result"]
        self.assertEqual(result["integration_status"], "BLOCKED")
        self.assertEqual(result["satisfied"], 1)
        self.assertEqual(result["unsatisfied"], 1)

    def test_m12_triages_logs_without_repairing(self):
        result = execute_engine("M12", "UF-PROJ-9001", {"observed_failure": "startup failed", "log_lines": ["boot", "ModuleNotFoundError: No module named xyz", "Permission denied"]}, auth("M12"))["result"]
        self.assertEqual(result["candidate_categories"], ["MISSING_DEPENDENCY", "PERMISSION_DENIED"])
        self.assertFalse(result["repair_applied"])

    def test_m13_detects_metric_regression_against_budget(self):
        result = execute_engine("M13", "UF-PROJ-9001", {"baseline_metrics": {"latency": 100, "size": 50}, "candidate_metrics": {"latency": 112, "size": 45}, "max_regression_percent": 5}, auth("M13"))["result"]
        self.assertEqual(result["regression_count"], 1)
        self.assertEqual(result["result"], "FAIL")

    def test_m13_respects_higher_is_better_metric_direction(self):
        result = execute_engine("M13", "UF-PROJ-9001", {
            "baseline_metrics": {"accuracy": 0.95, "latency_ms": 100},
            "candidate_metrics": {"accuracy": 0.90, "latency_ms": 90},
            "max_regression_percent": 2,
            "metric_directions": {"accuracy": "higher_is_better", "latency_ms": "lower_is_better"},
        }, auth("M13"))["result"]
        self.assertEqual(result["result"], "FAIL")
        self.assertEqual(result["metrics"][0]["status"], "REGRESSION")
        self.assertEqual(result["metrics"][1]["status"], "WITHIN_BUDGET")

    def test_m13_rejects_unknown_or_invalid_metric_directions(self):
        with self.assertRaisesRegex(EngineExecutionError, "metric_directions"):
            execute_engine("M13", "UF-PROJ-9001", {
                "baseline_metrics": {"latency": 10}, "candidate_metrics": {"latency": 11},
                "metric_directions": {"accuracy": "higher_is_better"},
            }, auth("M13"))
        with self.assertRaisesRegex(EngineExecutionError, "metric_directions"):
            execute_engine("M13", "UF-PROJ-9001", {
                "baseline_metrics": {"latency": 10}, "candidate_metrics": {"latency": 11},
                "metric_directions": {"latency": "faster_is_better"},
            }, auth("M13"))

    def test_m15_generates_heuristic_threat_candidates(self):
        result = execute_engine("M15", "UF-PROJ-9001", {"assets": ["public network endpoint with API token"], "trust_boundaries": ["internet"]}, auth("M15"))["result"]
        self.assertGreaterEqual(result["candidate_threat_count"], 2)
        self.assertTrue(result["security_review_required"])

    def test_m18_verifies_real_operational_lifecycle_ledger_and_surfaces_incomplete_traces(self):
        from runtime.telemetry import append_event, new_trace_id
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            trace = new_trace_id()
            common = {
                "mission_id": "UF-PROJ-9901", "operation": "VERIFY_PYTHON_PRODUCT",
                "authorization_id": "M18-LIVE-TEST", "trace_id": trace,
            }
            append_event(root, "pipeline.started", result="STARTED", **common)
            append_event(root, "pipeline.functional_completed", result="PASS", **common)
            append_event(root, "pipeline.readback_validated", result="PASS", **common)
            append_event(root, "pipeline.integrity_validated", result="PASS", **common)
            from runtime.telemetry import read_ledger
            events = read_ledger(root)
            report = execute_engine("M18", "UF-PROJ-9901", {
                "operation": "VERIFY_OPERATIONAL_LEDGER", "events": events,
            }, auth("M18", "UF-PROJ-9901"))["result"]
            self.assertEqual(report["verification_status"], "PASS")
            self.assertEqual(report["complete_trace_count"], 1)
            self.assertEqual(report["incomplete_trace_count"], 0)
            self.assertTrue(report["alerting_performed"])
            with self.assertRaisesRegex(EngineExecutionError, "SHA-256"):
                tampered = [dict(item) for item in events]
                tampered[1]["metadata"] = {"functional_receipt_sha256": "f" * 64}
                execute_engine("M18", "UF-PROJ-9901", {
                    "operation": "VERIFY_OPERATIONAL_LEDGER", "events": tampered,
                }, auth("M18", "UF-PROJ-9901"))
            incomplete = execute_engine("M18", "UF-PROJ-9901", {
                "operation": "VERIFY_OPERATIONAL_LEDGER", "events": events[:1],
            }, auth("M18", "UF-PROJ-9901"))["result"]
            self.assertEqual(incomplete["incomplete_trace_count"], 1)
            self.assertEqual(incomplete["operational_alerts"][0]["code"], "INCOMPLETE_PIPELINE_TRACE")

    def test_m18_aggregates_telemetry_events(self):
        result = execute_engine("M18", "UF-PROJ-9001", {"events": [{"name": "request", "severity": "INFO", "duration_ms": 10}, {"name": "request", "severity": "ERROR", "duration_ms": 30}]}, auth("M18"))["result"]
        self.assertEqual(result["counts_by_name"]["request"], 2)
        self.assertEqual(result["counts_by_severity"]["ERROR"], 1)
        self.assertEqual(result["duration_ms"]["max"], 30)
    def test_m03_resolves_dependency_graph_in_topological_order(self):
        result = execute_engine("M03", "UF-PROJ-9001", {"operation": "GRAPH_PREFLIGHT_ONLY", "components": [
            {"id": "app", "depends_on": ["api"]},
            {"id": "api", "depends_on": ["db"]},
            {"id": "db", "depends_on": []},
        ]}, auth("M03"))
        self.assertEqual(result["result"]["resolution_status"], "GRAPH_VALIDATED_ONLY")
        self.assertEqual(result["result"]["capability_status"], "NOT_EVALUATED")
        self.assertEqual(result["result"]["dependency_inventory"]["topological_order"], ["db", "api", "app"])
        self.assertEqual(result["result"]["dependency_inventory"]["component_count"], 3)

    def test_m03_rejects_unknown_dependencies_and_cycles(self):
        for components in ([{"id": "app", "depends_on": ["missing"]}],
                           [{"id": "a", "depends_on": ["b"]}, {"id": "b", "depends_on": ["a"]}]):
            with self.assertRaises(EngineExecutionError):
                execute_engine("M03", "UF-PROJ-9001", {"components": components}, auth("M03"))

    def test_m03_resolves_live_engine_capabilities_without_executing_components(self):
        authorization = {"approved": True, "mission_id": "UF-PROJ-9001",
                         "engine_ids": ["M03", "M10", "M16"], "authorization_id": "TEST-AUTH-02"}
        result = execute_engine("M03", "UF-PROJ-9001", {
            "operation": "RESOLVE_DEPENDENCIES",
            "components": [
                {"id": "compiler", "engine_id": "M10", "provides": {"python-bytecode": "1"},
                 "payload": {"sources": [{"path": "module.py", "content": "VALUE = 42\n"}]}},
                {"id": "package", "depends_on": ["compiler"], "engine_id": "M16",
                 "requires": {"python-bytecode": "1"},
                 "payload": {"files": [{"path": "module.pyc", "content_base64": ""}]},
                 "input_bindings": [{"from_component": "compiler",
                                     "source_path": "/result/artifacts/0/bytecode_base64",
                                     "target_path": "/files/0/content_base64"}]},
            ],
        }, authorization)["result"]
        self.assertEqual(result["resolution_status"], "RESOLVED")
        self.assertEqual(result["capability_status"], "SATISFIED")
        self.assertFalse(result["execution_performed"])
        self.assertEqual(result["runtime_capability_registry"]["registered_engine_count"], 27)
        self.assertEqual(result["runtime_capability_checks"][0]["status"], "SATISFIED")
        self.assertEqual(len(result["runtime_capability_registry"]["registry_sha256"]), 64)

    def test_m03_executes_dependency_graph_and_binds_real_outputs(self):
        authorization = {"approved": True, "mission_id": "UF-PROJ-9001",
                         "engine_ids": ["M03", "M10", "M16"], "authorization_id": "TEST-AUTH-01"}
        result = execute_engine("M03", "UF-PROJ-9001", {
            "operation": "EXECUTE_COMPONENT_GRAPH",
            "components": [
                {"id": "compiler", "depends_on": [], "engine_id": "M10",
                 "provides": {"python-bytecode": "1"},
                 "payload": {"sources": [{"path": "module.py", "content": "VALUE = 42\n"}]}},
                {"id": "package", "depends_on": ["compiler"], "engine_id": "M16",
                 "requires": {"python-bytecode": "1"},
                 "payload": {"files": [{"path": "module.pyc", "content_base64": ""}]},
                 "input_bindings": [{"from_component": "compiler",
                                     "source_path": "/result/artifacts/0/bytecode_base64",
                                     "target_path": "/files/0/content_base64"}]},
            ],
        }, authorization)["result"]
        self.assertEqual(result["result"], "PASS")
        self.assertEqual(result["execution_order"][0]["component_id"], "compiler")
        self.assertEqual(result["execution_order"][1]["component_id"], "package")
        self.assertTrue(result["component_receipts"]["package"]["result"]["package_sha256"])
        self.assertEqual(result["executed_component_count"], 2)
        self.assertEqual(result["certification_status"], "NOT_CERTIFIED")

    def test_m03_blocks_unsatisfied_capabilities_before_running_components(self):
        authorization = {"approved": True, "mission_id": "UF-PROJ-9001",
                         "engine_ids": ["M03", "M10"], "authorization_id": "TEST-AUTH-01"}
        result = execute_engine("M03", "UF-PROJ-9001", {
            "operation": "EXECUTE_COMPONENT_GRAPH",
            "components": [{"id": "compiler", "engine_id": "M10", "payload": {"sources": [
                {"path": "module.py", "content": "VALUE = 1\n"}]}},
                {"id": "consumer", "depends_on": ["compiler"], "requires": {"missing": "v1"},
                 "engine_id": "M10", "payload": {"sources": [{"path": "x.py", "content": "x=1"}]}}],
        }, authorization)["result"]
        self.assertEqual(result["resolution_status"], "BLOCKED")
        self.assertFalse(result["execution_performed"])
        self.assertIn(result["unresolved_capabilities"][0]["status"], {"UNSUPPORTED_REQUIRED_CAPABILITY", "UNSATISFIED"})

    def test_m03_rejects_bindings_from_non_ancestors_and_unapproved_engine(self):
        authorization = {"approved": True, "mission_id": "UF-PROJ-9001",
                         "engine_ids": ["M03", "M10", "M16"], "authorization_id": "TEST-AUTH-01"}
        components = [
            {"id": "compiler", "engine_id": "M10", "payload": {"sources": [{"path": "module.py", "content": "x=1"}]}},
            {"id": "unrelated", "engine_id": "M10", "payload": {"sources": [{"path": "other.py", "content": "y=2"}]}},
            {"id": "package", "depends_on": ["compiler"], "engine_id": "M16",
             "payload": {"files": [{"path": "module.pyc", "content_base64": ""}]},
             "input_bindings": [{"from_component": "unrelated", "source_path": "/result", "target_path": "/files/0/content_base64"}]},
        ]
        with self.assertRaisesRegex(EngineExecutionError, "dependency ancestor"):
            execute_engine("M03", "UF-PROJ-9001", {"operation": "EXECUTE_COMPONENT_GRAPH", "components": components}, authorization)
        authorization["engine_ids"].remove("M16")
        components[2]["input_bindings"] = []
        with self.assertRaisesRegex(EngineExecutionError, "does not cover component engine"):
            execute_engine("M03", "UF-PROJ-9001", {"operation": "EXECUTE_COMPONENT_GRAPH", "components": components}, authorization)

    def test_m03_aborts_downstream_components_after_real_execution_failure(self):
        authorization = {"approved": True, "mission_id": "UF-PROJ-9001",
                         "engine_ids": ["M03", "M10", "M16"], "authorization_id": "TEST-AUTH-01"}
        result = execute_engine("M03", "UF-PROJ-9001", {
            "operation": "EXECUTE_COMPONENT_GRAPH",
            "components": [
                {"id": "compiler", "engine_id": "M10",
                 "payload": {"sources": [{"path": "broken.py", "content": "def broken(:\n"}]}},
                {"id": "package", "depends_on": ["compiler"], "engine_id": "M16",
                 "payload": {"files": [{"path": "out.bin", "content_base64": "YQ=="}]}},
            ],
        }, authorization)["result"]
        self.assertEqual(result["result"], "FAIL")
        self.assertEqual(result["failed_component"], "compiler")
        self.assertEqual(result["executed_component_count"], 1)
        self.assertTrue(result["downstream_execution_aborted"])
        self.assertNotIn("package", result["component_receipts"])
    def test_m10_compiles_python_source_to_hash_based_bytecode(self):
        result = execute_engine("M10", "UF-PROJ-9001", {"sources": [{"path": "pkg/module.py", "content": "VALUE = 42\n"}]}, auth("M10"))
        data = result["result"]
        self.assertEqual(data["result"], "PASS")
        self.assertEqual(data["compiled_count"], 1)
        pyc = base64.b64decode(data["artifacts"][0]["bytecode_base64"], validate=True)
        self.assertEqual(pyc[:4], importlib.util.MAGIC_NUMBER)
        self.assertEqual(struct.unpack("<I", pyc[4:8])[0], 3)
        self.assertEqual(hashlib.sha256(pyc).hexdigest(), data["artifacts"][0]["bytecode_sha256"])
        self.assertFalse(data["execution_performed"])

    def test_m10_syntax_failure_discards_partial_artifacts(self):
        result = execute_engine("M10", "UF-PROJ-9001", {"sources": [{"path": "good.py", "content": "x=1\n"}, {"path": "bad.py", "content": "def broken(:\n"}]}, auth("M10"))
        self.assertEqual(result["result"]["result"], "FAIL")
        self.assertEqual(result["result"]["compiled_count"], 0)
        self.assertEqual(result["result"]["artifacts"], [])

    def test_m10_rejects_traversal_and_duplicate_paths(self):
        for sources in ([{"path": "../escape.py", "content": "pass\n"}], [{"path": "a.py", "content": "pass\n"}, {"path": "a.py", "content": "pass\n"}]):
            with self.assertRaises(EngineExecutionError):
                execute_engine("M10", "UF-PROJ-9001", {"sources": sources}, auth("M10"))

    def test_m10_rejects_oversized_source(self):
        with self.assertRaises(EngineExecutionError):
            execute_engine("M10", "UF-PROJ-9001", {"sources": [{"path": "large.py", "content": "x=1\n" * 20000}]}, auth("M10"))
    def test_m09_validates_real_records_and_returns_structured_results(self):
        result = execute_engine("M09", "UF-PROJ-9001", {
            "schema": {"type": "object", "required": ["id", "name"],
                       "properties": {"id": {"type": "integer"}, "name": {"type": "string", "minLength": 1}},
                       "additionalProperties": False},
            "records": [{"id": 1, "name": "Ada"}, {"id": "bad", "name": ""}],
        }, auth("M09"))
        self.assertEqual(result["result"]["record_count"], 2)
        self.assertEqual(result["result"]["invalid"], 1)
        self.assertEqual(result["result"]["result"], "FAIL")
        self.assertEqual(result["result"]["valid_records"], [{"id": 1, "name": "Ada"}])
        self.assertTrue(result["execution_authorized"])
        self.assertEqual(result["certification_status"], "NOT_CERTIFIED")
        self.assertEqual(len(result["receipt_sha256"]), 64)

    def test_m09_rejects_oversized_record_sets(self):
        with self.assertRaises(EngineExecutionError):
            execute_engine("M09", "UF-PROJ-9001", {"schema": {}, "records": [{}] * 10001}, auth("M09"))

    def test_m09_rejects_unsupported_schema_keywords_by_type(self):
        with self.assertRaises(EngineExecutionError):
            execute_engine("M09", "UF-PROJ-9001", {"schema": {"type": "not-a-type"}, "records": [{}]}, auth("M09"))

    def test_m09_rejects_silently_ignored_schema_constraints(self):
        with self.assertRaises(EngineExecutionError):
            execute_engine("M09", "UF-PROJ-9001", {"schema": {"type": "string", "pattern": "^[a-z]+$"}, "records": ["abc"]}, auth("M09"))

    def test_m09_rejects_non_finite_json_values(self):
        with self.assertRaises(EngineExecutionError):
            execute_engine("M09", "UF-PROJ-9001", {"schema": {}, "records": [float("nan")]}, auth("M09"))

    def test_m14_requires_evidence_for_every_acceptance_criterion(self):
        digest = hashlib.sha256(b"test-log").hexdigest()
        result = execute_engine("M14", "UF-PROJ-9001", {
            "acceptance_criteria": ["starts", "handles-invalid"],
            "test_results": [{"criterion": "starts", "status": "PASS", "evidence_content": "test-log", "evidence_sha256": digest}],
        }, auth("M14"))
        self.assertEqual(result["result"]["missing"], 1)
        self.assertEqual(result["result"]["result"], "FAIL")
        self.assertEqual(result["result"]["verification_matrix"][1]["status"], "MISSING")

    def test_m14_passes_only_when_all_criteria_have_valid_evidence(self):
        digest = hashlib.sha256(b"ok").hexdigest()
        result = execute_engine("M14", "UF-PROJ-9001", {
            "acceptance_criteria": ["starts"],
            "test_results": [{"criterion": "starts", "status": "PASS", "evidence_content": "ok", "evidence_sha256": digest}],
        }, auth("M14"))
        self.assertEqual(result["result"]["result"], "PASS")
        self.assertEqual(result["result"]["certification_status"], "NOT_CERTIFIED")

    def test_m14_rejects_evidence_digest_mismatch(self):
        with self.assertRaises(EngineExecutionError):
            execute_engine("M14", "UF-PROJ-9001", {
                "acceptance_criteria": ["starts"],
                "test_results": [{"criterion": "starts", "status": "PASS", "evidence_content": "real log", "evidence_sha256": "0" * 64}],
            }, auth("M14"))

    def test_m14_rejects_duplicate_or_unknown_criteria(self):
        with self.assertRaises(EngineExecutionError):
            execute_engine("M14", "UF-PROJ-9001", {
                "acceptance_criteria": ["starts"],
                "test_results": [
                    {"criterion": "starts", "status": "PASS", "evidence_content": "log-a", "evidence_sha256": "a" * 64},
                    {"criterion": "starts", "status": "PASS", "evidence_content": "log-b", "evidence_sha256": "b" * 64},
                ],
            }, auth("M14"))

    def test_m17_blocks_claims_without_evidence(self):
        result = execute_engine("M17", "UF-PROJ-9001", {
            "mission_id": "UF-PROJ-9001",
            "claims": ["reproducible"],
            "evidence": [],
            "independent_validation": independent_report(),
        }, auth("M17"))
        self.assertEqual(result["result"]["certification_decision"], "BLOCKED")
        self.assertEqual(result["result"]["certification_status"], "NOT_CERTIFIED")

    def test_m17_rejects_boolean_independent_validation_assertion(self):
        with self.assertRaisesRegex(EngineExecutionError, "complete independent-validation report"):
            execute_engine("M17", "UF-PROJ-9001", {
                "mission_id": "UF-PROJ-9001",
                "claims": ["tests-pass"],
                "evidence": [],
                "independent_validation": True,
            }, auth("M17"))

    def test_m17_rejects_evidence_digest_mismatch(self):
        with self.assertRaises(EngineExecutionError):
            execute_engine("M17", "UF-PROJ-9001", {
                "mission_id": "UF-PROJ-9001",
                "claims": ["tests-pass"],
                "evidence": [{"claim": "tests-pass", "content": "actual evidence", "sha256": "0" * 64}],
                "independent_validation": independent_report(),
            }, auth("M17"))

    def test_m17_rejects_empty_evidence_content(self):
        with self.assertRaisesRegex(EngineExecutionError, "non-empty bounded UTF-8 content"):
            execute_engine("M17", "UF-PROJ-9001", {
                "mission_id": "UF-PROJ-9001",
                "claims": ["tests-pass"],
                "evidence": [{
                    "claim": "tests-pass",
                    "content": "",
                    "sha256": hashlib.sha256(b"").hexdigest(),
                }],
                "independent_validation": independent_report(),
            }, auth("M17"))

    def test_m17_requires_matching_mission_and_valid_report_hash(self):
        with self.assertRaisesRegex(EngineExecutionError, "mission does not match"):
            execute_engine("M17", "UF-PROJ-9001", {
                "mission_id": "UF-PROJ-9001",
                "claims": ["tests-pass"],
                "evidence": [],
                "independent_validation": independent_report("UF-PROJ-9002"),
            }, auth("M17"))
        tampered = independent_report()
        tampered["operation"] = "ALTERED_OPERATION"
        with self.assertRaisesRegex(EngineExecutionError, "report SHA-256 does not verify"):
            execute_engine("M17", "UF-PROJ-9001", {
                "mission_id": "UF-PROJ-9001",
                "claims": ["tests-pass"],
                "evidence": [],
                "independent_validation": tampered,
            }, auth("M17"))

    def test_m17_rejects_receipt_path_traversal(self):
        report = independent_report()
        report["functional_receipt"]["path"] = "evidence/../../outside.json"
        report.pop("report_sha256")
        canonical = json.dumps(report, sort_keys=True, ensure_ascii=False, separators=(",", ":"), allow_nan=False)
        report["report_sha256"] = hashlib.sha256(canonical.encode("utf-8")).hexdigest()
        with self.assertRaisesRegex(EngineExecutionError, "safely scoped receipt/output evidence"):
            execute_engine("M17", "UF-PROJ-9001", {
                "mission_id": "UF-PROJ-9001",
                "claims": ["tests-pass"],
                "evidence": [],
                "independent_validation": report,
            }, auth("M17"))

    def test_m17_rejects_output_path_traversal_and_duplicate_paths(self):
        for paths in (
            ["artifacts/../../outside.zip"],
            ["artifacts/output.zip", "artifacts/output.zip"],
        ):
            report = independent_report()
            report["checked_outputs"] = [
                {"path": path, "size_bytes": 12, "sha256": "c" * 64, "format_check": "BYTE_HASH_ONLY"}
                for path in paths
            ]
            report["checked_output_count"] = len(paths)
            report.pop("report_sha256")
            canonical = json.dumps(report, sort_keys=True, ensure_ascii=False, separators=(",", ":"), allow_nan=False)
            report["report_sha256"] = hashlib.sha256(canonical.encode("utf-8")).hexdigest()
            with self.assertRaisesRegex(EngineExecutionError, "malformed, duplicated or outside artifacts"):
                execute_engine("M17", "UF-PROJ-9001", {
                    "mission_id": "UF-PROJ-9001",
                    "claims": ["tests-pass"],
                    "evidence": [],
                    "independent_validation": report,
                }, auth("M17"))

    def test_m17_rejects_unknown_report_schema(self):
        report = independent_report()
        report["schema_version"] = "9.9"
        report.pop("report_sha256")
        canonical = json.dumps(report, sort_keys=True, ensure_ascii=False, separators=(",", ":"), allow_nan=False)
        report["report_sha256"] = hashlib.sha256(canonical.encode("utf-8")).hexdigest()
        with self.assertRaisesRegex(EngineExecutionError, "schema_version must be 1.0"):
            execute_engine("M17", "UF-PROJ-9001", {
                "mission_id": "UF-PROJ-9001",
                "claims": ["tests-pass"],
                "evidence": [],
                "independent_validation": report,
            }, auth("M17"))

    def test_m17_rejects_unsigned_internal_readback_report(self):
        report = independent_report()
        report["attestation_status"] = "UNATTESTED"
        report.pop("report_sha256")
        canonical = json.dumps(report, sort_keys=True, ensure_ascii=False, separators=(",", ":"), allow_nan=False)
        report["report_sha256"] = hashlib.sha256(canonical.encode("utf-8")).hexdigest()
        with self.assertRaisesRegex(EngineExecutionError, "not marked ATTESTED"):
            execute_engine("M17", "UF-PROJ-9001", {
                "mission_id": "UF-PROJ-9001",
                "claims": ["tests-pass"],
                "evidence": [],
                "independent_validation": report,
            }, auth("M17"))

    def test_m17_only_marks_complete_evidence_and_verified_report_eligible_for_review(self):
        result = execute_engine("M17", "UF-PROJ-9001", {
            "mission_id": "UF-PROJ-9001",
            "claims": ["tests-pass"],
            "evidence": [{
                "claim": "tests-pass",
                "content": "tests passed",
                "sha256": hashlib.sha256(b"tests passed").hexdigest(),
            }],
            "independent_validation": independent_report(),
        }, auth("M17"))
        self.assertEqual(result["result"]["certification_decision"], "ELIGIBLE_FOR_INDEPENDENT_REVIEW")
        self.assertTrue(result["result"]["independent_validation_report_hash_verified"])
        self.assertTrue(result["result"]["independent_validation_report_signature_verified"])
        self.assertEqual(result["result"]["independent_validation_trusted_key_id"], "TEST-KEY")
        self.assertEqual(result["result"]["certification_status"], "NOT_CERTIFIED")


    def test_m17_blocks_independently_read_back_functional_failures(self):
        result = execute_engine("M17", "UF-PROJ-9001", {
            "mission_id": "UF-PROJ-9001",
            "claims": ["tests-pass"],
            "evidence": [{
                "claim": "tests-pass",
                "content": "evidence exists but functional result failed",
                "sha256": hashlib.sha256(b"evidence exists but functional result failed").hexdigest(),
            }],
            "independent_validation": independent_report(functional_result="FAIL"),
        }, auth("M17"))
        self.assertEqual(result["result"]["certification_decision"], "BLOCKED")
        self.assertFalse(result["result"]["functional_result"] == "PASS")


    def test_execution_rejects_malformed_engine_allowlist(self):
        malformed = {"approved": True, "mission_id": "UF-PROJ-9001", "engine_ids": [{}], "authorization_id": "TEST"}
        with self.assertRaises(EngineExecutionError):
            execute_engine("M09", "UF-PROJ-9001", {"schema": {}, "records": []}, malformed)

    def test_execution_requires_explicit_approval(self):
        with self.assertRaises(EngineExecutionError):
            execute_engine("M09", "UF-PROJ-9001", {"schema": {}, "records": []},
                           {"approved": False, "mission_id": "UF-PROJ-9001",
                            "engine_ids": ["M09"], "authorization_id": "TEST"})

    def test_execution_authorization_is_mission_and_engine_scoped(self):
        with self.assertRaises(EngineExecutionError):
            execute_engine("M09", "UF-PROJ-9001", {"schema": {}, "records": []}, auth("M09", "UF-PROJ-9002"))
        with self.assertRaises(EngineExecutionError):
            execute_engine("M09", "UF-PROJ-9001", {"schema": {}, "records": []}, auth("M14"))

    def test_unsupported_engine_execution_fails_closed(self):
        with self.assertRaises(EngineExecutionError):
            execute_engine("M04", "UF-PROJ-9001", {}, auth("M04"))

    def test_payload_must_be_json_object(self):
        with self.assertRaises(EngineExecutionError):
            execute_engine("M09", "UF-PROJ-9001", [], auth("M09"))



    def test_m05_recognizes_newc_initramfs_header(self):
        # M05 identifies format only; the F01 builder performs strict archive parsing.
        raw = b"070701" + b"0" * 104
        result = execute_engine(
            "M05", "UF-PROJ-9001",
            {"image_base64": base64.b64encode(raw).decode(), "expected_format": "NEWC_INITRAMFS"},
            auth("M05"),
        )["result"]
        self.assertEqual(result["detected_format"], "NEWC_INITRAMFS")
        self.assertEqual(result["image_validation"], "PASS")
        self.assertFalse(result["bootability_verified"])

    def test_m03_records_engine_input_rejection_and_aborts_downstream(self):
        mission = "UF-PROJ-9001"
        authorization = {
            "approved": True,
            "mission_id": mission,
            "engine_ids": ["M03", "M22", "M23", "M24"],
            "authorization_id": "TEST-M03-ENGINE-REJECTION",
        }
        components = [
            {
                "id": "lex",
                "engine_id": "M22",
                "provides": {"lexical-source": "1"},
                "payload": {
                    "source": "1/0",
                    "token_specs": [
                        {"name": "NUMBER", "pattern": r"\d+"},
                        {"name": "SLASH", "pattern": r"/"},
                    ],
                },
            },
            {
                "id": "evaluate",
                "depends_on": ["lex"],
                "engine_id": "M23",
                "requires": {"lexical-source": "1"},
                "payload": {"expression": None, "variables": {}},
                "input_bindings": [{
                    "from_component": "lex",
                    "source_path": "/result/source_text",
                    "target_path": "/expression",
                }],
            },
            {
                "id": "transform",
                "depends_on": ["evaluate"],
                "engine_id": "M24",
                "provides": {"transformed-artifact": "1"},
                "payload": {
                    "records": [{"value": 1}],
                    "field_mappings": {"value": "value"},
                },
            },
        ]
        result = execute_engine(
            "M03", mission,
            {"operation": "EXECUTE_COMPONENT_GRAPH", "components": components},
            authorization,
        )["result"]
        self.assertEqual(result["result"], "FAIL")
        self.assertEqual(result["failed_component"], "evaluate")
        self.assertTrue(result["downstream_execution_aborted"])
        self.assertEqual(result["component_receipts"]["evaluate"]["result"]["error_type"],
                         "ENGINE_EXECUTION_REJECTED")
        self.assertNotIn("transform", result["component_receipts"])

    def test_all_27_engine_adapters_reject_unauthorized_engine_scope(self):
        mission = "UF-PROJ-9001"
        denied = {
            "approved": True,
            "mission_id": mission,
            "engine_ids": ["M99"],
            "authorization_id": "TEST-ALL-ENGINE-DENY",
        }
        for number in range(1, 28):
            engine_id = f"M{number:02d}"
            with self.subTest(engine_id=engine_id):
                with self.assertRaises(EngineExecutionError):
                    execute_engine(engine_id, mission, {}, denied)

    def test_all_27_engine_adapters_reject_non_finite_json_boundary(self):
        mission = "UF-PROJ-9001"
        for number in range(1, 28):
            engine_id = f"M{number:02d}"
            with self.subTest(engine_id=engine_id):
                with self.assertRaisesRegex(EngineExecutionError, "finite JSON"):
                    execute_engine(engine_id, mission, {"boundary_probe": float("nan")}, auth(engine_id))


if __name__ == "__main__":
    unittest.main()
