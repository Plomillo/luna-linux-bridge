"""End-to-end tests for the real standalone CLI path across UF engines M01-M27."""
import base64
import contextlib
import hashlib
import io
import json
import os
import shutil
import struct
import subprocess
import tempfile
from pathlib import Path
import wave
import unittest
from unittest.mock import patch

from UNIVERSAL_TECHNOLOGY_FACTORY.runtime import engine_cli
from UNIVERSAL_TECHNOLOGY_FACTORY.tools.attest_independent_report import attest_report


MISSION = "UF-PROJ-9001"


def _wav_payload():
    buffer = io.BytesIO()
    with wave.open(buffer, "wb") as wav:
        wav.setnchannels(1)
        wav.setsampwidth(2)
        wav.setframerate(8000)
        wav.writeframes(struct.pack("<hhhh", 0, 1000, -1000, 0))
    return {"wav_base64": base64.b64encode(buffer.getvalue()).decode("ascii")}


def _independent_report():
    report = {
        "schema_version": "1.0",
        "mission_id": MISSION,
        "operation": "VERIFY_PYTHON_PRODUCT",
        "validator": "UF-INDEPENDENT-READBACK-V1",
        "validation_scope": "CLI fail-closed boundary test",
        "result": "PASS",
        "functional_result": "PASS",
        "functional_receipt": {
            "path": "evidence/functional-receipt.json",
            "sha256": "a" * 64,
            "receipt_sha256": "b" * 64,
        },
        "checked_output_count": 1,
        "checked_outputs": [{
            "path": "artifacts/product.bin",
            "size_bytes": 1,
            "sha256": "c" * 64,
            "format_check": "BYTE_HASH_ONLY",
        }],
        "certification_status": "NOT_CERTIFIED",
        "attestation_status": "UNATTESTED",
    }
    canonical = json.dumps(report, sort_keys=True, ensure_ascii=False, separators=(",", ":"), allow_nan=False)
    report["report_sha256"] = hashlib.sha256(canonical.encode("utf-8")).hexdigest()
    return report


def _requests():
    ppm = b"P6\n1 1\n255\n" + bytes((12, 34, 56))
    webm = bytes.fromhex("1a45dfa387428284") + b"webm" + bytes.fromhex("18538067ff")
    return {
        "M01": {"request": "Build a software application and validate its output."},
        "M02": {"objective": "Design; implement; verify", "constraints": ["bounded input"]},
        "M03": {"operation": "GRAPH_PREFLIGHT_ONLY", "components": [
            {"id": "app", "depends_on": ["lib"]}, {"id": "lib", "depends_on": []}]},
        "M04": {"files": [{"path": "src/app.py", "content": "VALUE = 7\n"}]},
        "M05": {"image_base64": base64.b64encode(b"hsqs" + b"\x00" * 32).decode("ascii"),
                "expected_format": "SQUASHFS"},
        "M06": {"model_config": {"architecture": "test"}, "artifacts": [{
            "name": "weights.bin", "content_base64": base64.b64encode(b"weights").decode("ascii"),
            "sha256": hashlib.sha256(b"weights").hexdigest()}]},
        "M07": {"requested_tools": ["read"], "allowlist": ["read"]},
        "M08": {"y_true": [1, 0, 1], "y_pred": [1, 0, 0]},
        "M09": {"schema": {"type": "object", "required": ["id"],
                           "properties": {"id": {"type": "integer"}},
                           "additionalProperties": False}, "records": [{"id": 1}]},
        "M10": {"sources": [{"path": "module.py", "content": "VALUE = 42\n"}]},
        "M11": {"components": [{"id": "provider", "provides": {"users": "v1"}},
                               {"id": "client", "requires": {"users": "v1"}}]},
        "M12": {"observed_failure": "startup failed", "log_lines": ["boot", "Permission denied"]},
        "M13": {"baseline_metrics": {"latency": 100}, "candidate_metrics": {"latency": 101},
                "max_regression_percent": 5},
        "M14": {"acceptance_criteria": ["starts"], "test_results": [{
            "criterion": "starts", "status": "PASS", "evidence_content": "ok",
            "evidence_sha256": hashlib.sha256(b"ok").hexdigest()}]},
        "M15": {"assets": ["public API endpoint"], "trust_boundaries": ["internet"]},
        "M16": {"files": [{"path": "readme.txt",
                            "content_base64": base64.b64encode(b"UF").decode("ascii")}]},
        "M17": {"mission_id": MISSION, "claims": ["independent-validation"],
                "evidence": [], "independent_validation": _independent_report()},
        "M18": {"events": [{"name": "cli", "severity": "INFO", "duration_ms": 1}]},
        "M19": {"values": [-1.0, 0.0, 1.0], "max_abs_error": 0.01},
        "M20": {"content_base64": base64.b64encode(b"repeat" * 20).decode("ascii")},
        "M21": {"components": [{"id": "app", "depends_on": ["lib"]},
                               {"id": "lib", "depends_on": []},
                               {"id": "unused", "depends_on": []}], "roots": ["app"]},
        "M22": {"source": "12 + 30", "token_specs": [
            {"name": "NUMBER", "pattern": r"\d+"}, {"name": "PLUS", "pattern": r"\+"},
            {"name": "WS", "pattern": r"\s+", "skip": True}]},
        "M23": {"expression": "(x + 2) * 3", "variables": {"x": 4}},
        "M24": {"records": [{"old": 1}], "field_mappings": {"old": "new"}},
        "M25": {"image_base64": base64.b64encode(ppm).decode("ascii"),
                "transform": "flip_horizontal"},
        "M26": {**_wav_payload()},
        "M27": {"video_base64": base64.b64encode(webm).decode("ascii")},
    }


class StandaloneEngineCliAutonomyTests(unittest.TestCase):
    def test_real_cli_executes_each_registered_engine_without_mocking_adapter(self):
        requests = _requests()
        assert set(requests) == set(engine_cli.ENGINE_IDS)
        for engine_id in engine_cli.ENGINE_IDS:
            with contextlib.ExitStack() as stack:
                if engine_id != "M17":
                    stack.enter_context(patch("sys.stdin", io.StringIO(json.dumps({
                        "mission_id": MISSION,
                        "payload": requests[engine_id],
                        "authorization": {
                            "approved": True,
                            "mission_id": MISSION,
                            "engine_ids": [engine_id],
                            "authorization_id": "CLI-AUTONOMOUS-TEST",
                        },
                    }))))
                else:
                    stack.enter_context(patch("sys.stdin", io.StringIO(json.dumps({
                        "mission_id": MISSION,
                        "payload": requests[engine_id],
                        "authorization": {
                            "approved": True,
                            "mission_id": MISSION,
                            "engine_ids": [engine_id],
                            "authorization_id": "CLI-AUTONOMOUS-TEST",
                        },
                    }))))
                stdout, stderr = io.StringIO(), io.StringIO()
                stack.enter_context(contextlib.redirect_stdout(stdout))
                stack.enter_context(contextlib.redirect_stderr(stderr))
                stack.enter_context(patch.dict(os.environ, {}, clear=True))
                exit_code = engine_cli.main([engine_id])

            if engine_id == "M17":
                assert exit_code == 2, stderr.getvalue()
                error = json.loads(stderr.getvalue())
                assert error["status"] == "ERROR"
                assert "not marked ATTESTED" in error["error"]
                continue

            assert exit_code == 0, f"{engine_id}: {stderr.getvalue()}"
            receipt = json.loads(stdout.getvalue())
            assert receipt["engine_id"] == engine_id
            assert receipt["mission_id"] == MISSION
            assert receipt["execution_authorized"] is True
            assert receipt["execution_mode"] == "BOUNDED_IN_PROCESS_NO_SUBPROCESS"
            assert receipt["certification_status"] == "NOT_CERTIFIED"
            assert len(receipt["input_sha256"]) == 64
            assert len(receipt["receipt_sha256"]) == 64
            unsigned = dict(receipt)
            claimed = unsigned.pop("receipt_sha256")
            canonical = json.dumps(unsigned, sort_keys=True, ensure_ascii=False, separators=(",", ":"), allow_nan=False)
            assert hashlib.sha256(canonical.encode("utf-8")).hexdigest() == claimed


    def test_real_cli_rejects_wrong_engine_authorization_before_adapter_execution(self):
        request = {
            "mission_id": MISSION,
            "payload": {"expression": "1 + 1", "variables": {}},
            "authorization": {
                "approved": True,
                "mission_id": MISSION,
                "engine_ids": ["M22"],
                "authorization_id": "CLI-WRONG-ENGINE",
            },
        }
        stdout, stderr = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stderr), \
                patch("sys.stdin", io.StringIO(json.dumps(request))), \
                patch.dict(os.environ, {}, clear=True):
            exit_code = engine_cli.main(["M23"])
        assert exit_code == 2
        assert not stdout.getvalue()
        assert "does not explicitly cover this engine" in stderr.getvalue()


    @unittest.skipUnless(shutil.which("openssl"), "OpenSSL CLI is required for the M17 CLI signature test")
    def test_real_cli_executes_m17_with_out_of_band_ephemeral_test_signer(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            private_key = root / "private.pem"
            public_key = root / "public.pem"
            report_path = root / "independent-report.json"
            subprocess.run([
                "openssl", "genpkey", "-algorithm", "RSA", "-pkeyopt", "rsa_keygen_bits:2048",
                "-out", str(private_key),
            ], check=True, capture_output=True, timeout=20)
            private_key.chmod(0o600)
            subprocess.run([
                "openssl", "pkey", "-in", str(private_key), "-pubout", "-out", str(public_key),
            ], check=True, capture_output=True, timeout=10)
            modulus_output = subprocess.run([
                "openssl", "rsa", "-pubin", "-in", str(public_key), "-modulus", "-noout",
            ], check=True, capture_output=True, text=True, timeout=10).stdout.strip()
            modulus = modulus_output.partition("=")[2].lower()
            assert len(modulus) == 512

            report_path.write_text(json.dumps(_independent_report()), encoding="utf-8")
            attest_report(report_path, private_key, "ci-test-key")
            signed_report = json.loads(report_path.read_text(encoding="utf-8"))
            evidence_content = "CLI M17 integration test evidence"
            request = {
                "mission_id": MISSION,
                "payload": {
                    "mission_id": MISSION,
                    "claims": ["cli-m17-signature-verification"],
                    "evidence": [{
                        "claim": "cli-m17-signature-verification",
                        "content": evidence_content,
                        "sha256": hashlib.sha256(evidence_content.encode("utf-8")).hexdigest(),
                    }],
                    "independent_validation": signed_report,
                },
                "authorization": {
                    "approved": True,
                    "mission_id": MISSION,
                    "engine_ids": ["M17"],
                    "authorization_id": "CLI-M17-EPHEMERAL-TEST",
                },
            }
            trusted_keys = {"ci-test-key": {"n": modulus, "e": 65537}}
            stdout, stderr = io.StringIO(), io.StringIO()
            with contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stderr), \
                    patch("sys.stdin", io.StringIO(json.dumps(request))), \
                    patch.dict(os.environ, {"UF_M17_TRUSTED_RSA_KEYS": json.dumps(trusted_keys)}, clear=True):
                exit_code = engine_cli.main(["M17"])

        assert exit_code == 0, stderr.getvalue()
        receipt = json.loads(stdout.getvalue())
        assert receipt["engine_id"] == "M17"
        assert receipt["result"]["certification_decision"] == "ELIGIBLE_FOR_INDEPENDENT_REVIEW"
        assert receipt["result"]["independent_validation_report_signature_verified"] is True
        assert receipt["certification_status"] == "NOT_CERTIFIED"
