#!/usr/bin/env python3
"""G23 external signer for a previously read-back UF report.

This tool must run only in the independent validator's controlled environment.
Never place its private key in the UF producer workflow or candidate repository.
"""
from __future__ import annotations
import argparse, base64, hashlib, json, os, re, subprocess, tempfile
from pathlib import Path
from typing import Any

try:
    from tools.uf_kms_rsa_signing import sign_with_kms
except ModuleNotFoundError:  # standalone validator distribution
    from uf_kms_rsa_signing import sign_with_kms


def reject_symlink_components(path: Path, label: str) -> Path:
    """Reject symlinks in the supplied path and every existing parent."""
    absolute = Path(os.path.abspath(path))
    for component in (absolute, *absolute.parents):
        if component.is_symlink():
            raise ValueError(f"{label} contains a symlink path component: {component}")
    return absolute


def canonical(value: Any) -> bytes:
    return json.dumps(value, sort_keys=True, ensure_ascii=False,
                      separators=(",", ":"), allow_nan=False).encode("utf-8")


def strict_object(pairs):
    out = {}
    for key, value in pairs:
        if key in out:
            raise ValueError(f"duplicate JSON key: {key}")
        out[key] = value
    return out


def load_report(path: Path) -> dict:
    path = reject_symlink_components(path, "G23 report")
    if not path.is_file():
        raise ValueError("G23 report path must be a regular non-symlink file")
    value = json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=strict_object)
    if not isinstance(value, dict):
        raise ValueError("G23 report root must be an object")
    if value.get("schema_version") != "1.0" or value.get("validator") != "UF-INDEPENDENT-READBACK-V1":
        raise ValueError("G23 report schema or validator identity is unsupported")
    if value.get("result") != "PASS" or value.get("functional_result") != "PASS":
        raise ValueError("G23 report is not a complete PASS")
    if value.get("attestation_status") != "UNATTESTED":
        raise ValueError("G23 report must be UNATTESTED before external signing")
    if value.get("certification_status") != "NOT_CERTIFIED":
        raise ValueError("G23 readback cannot claim product certification")
    if value.get("candidate_code_executed") is not False or value.get("write_access_to_candidate") is not False:
        raise ValueError("G23 evaluator must be read-only and must not execute candidate code")
    if not value.get("distinct_evaluator_identity"):
        raise ValueError("G23 report must identify a distinct evaluator")
    if not re.fullmatch(r"[0-9a-f]{40}", str(value.get("candidate_commit", ""))):
        raise ValueError("G23 report candidate commit is malformed")
    if not re.fullmatch(r"[0-9a-f]{64}", str(value.get("validator_trust_root_sha", ""))):
        raise ValueError("G23 validator trust-root digest is malformed")
    if not isinstance(value.get("checked_outputs"), list) or len(value["checked_outputs"]) < 2:
        raise ValueError("G23 checked-output readback is incomplete")
    old_hash = value.get("report_sha256")
    unhashed = dict(value)
    unhashed.pop("report_sha256", None)
    unhashed.pop("report_signature", None)
    expected = hashlib.sha256(canonical(unhashed)).hexdigest()
    if old_hash != expected:
        raise ValueError("unsigned G23 report hash does not verify")
    return value


def run_openssl(args: list[str]) -> str:
    result = subprocess.run(args, check=True, capture_output=True, text=True, timeout=15)
    return result.stdout + result.stderr


def extract_public_key(private_key: Path) -> tuple[str, int]:
    private_key = reject_symlink_components(private_key, "G23 private key")
    if not private_key.is_file():
        raise ValueError("G23 private key must be a regular non-symlink file")
    if os.name != "nt" and private_key.stat().st_mode & 0o077:
        raise ValueError("G23 private key permissions must be owner-only (0600)")
    modulus_output = run_openssl(["openssl", "rsa", "-in", str(private_key), "-noout", "-modulus"])
    match = re.search(r"Modulus=([0-9A-Fa-f]+)", modulus_output)
    if not match:
        raise ValueError("OpenSSL did not expose an RSA modulus")
    modulus_hex = match.group(1).lower().lstrip("0")
    detail = run_openssl(["openssl", "rsa", "-in", str(private_key), "-text", "-noout"])
    exponent_match = re.search(r"publicExponent:\s*(\d+)", detail)
    if not exponent_match:
        raise ValueError("OpenSSL did not expose the RSA public exponent")
    exponent = int(exponent_match.group(1))
    modulus_bits = int(modulus_hex, 16).bit_length()
    if not 2048 <= modulus_bits <= 8192 or exponent < 3 or exponent % 2 == 0:
        raise ValueError("G23 RSA key must be 2048..8192 bits with an odd exponent >= 3")
    return modulus_hex, exponent


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--report", type=Path, required=True)
    signing = parser.add_mutually_exclusive_group(required=True)
    signing.add_argument("--private-key", type=Path)
    signing.add_argument("--kms-key-id")
    parser.add_argument("--key-id", required=True)
    parser.add_argument("--signed-report-out", type=Path, required=True)
    parser.add_argument("--m17-trust-store-out", type=Path, required=True)
    args = parser.parse_args()
    if not re.fullmatch(r"[A-Za-z0-9._-]{1,128}", args.key_id):
        raise SystemExit("key-id must use 1..128 ASCII letters, digits, dot, underscore or hyphen")

    args.report = reject_symlink_components(args.report, "G23 report")
    if args.private_key is not None:
        args.private_key = reject_symlink_components(args.private_key, "G23 private key")
    args.signed_report_out = reject_symlink_components(args.signed_report_out, "G23 signed report output")
    args.m17_trust_store_out = reject_symlink_components(args.m17_trust_store_out, "G23 trust-store output")
    if args.signed_report_out == args.m17_trust_store_out:
        raise SystemExit("G23 signed report and trust-store outputs must be distinct paths")
    report = load_report(args.report)
    if args.kms_key_id:
        report["attestation_status"] = "ATTESTED"
        report.pop("report_sha256", None)
        report.pop("report_signature", None)
        report["report_sha256"] = hashlib.sha256(canonical(report)).hexdigest()
        public_key, kms_signature = sign_with_kms(canonical(report), args.kms_key_id)
        modulus_hex, exponent = public_key["n"], public_key["e"]
    else:
        modulus_hex, exponent = extract_public_key(args.private_key)
    report["attestation_status"] = "ATTESTED"
    report.pop("report_sha256", None)
    report.pop("report_signature", None)
    report["report_sha256"] = hashlib.sha256(canonical(report)).hexdigest()

    if args.kms_key_id:
        signature = kms_signature
    else:
        with tempfile.TemporaryDirectory(prefix="uf-g23-sign-") as temporary:
            root = Path(temporary)
            message = root / "report.json"
            signature_path = root / "report.sig"
            message.write_bytes(canonical(report))
            subprocess.run(
                ["openssl", "dgst", "-sha256", "-sign", str(args.private_key),
                 "-out", str(signature_path), str(message)],
                check=True, capture_output=True, timeout=30,
            )
            signature = signature_path.read_bytes()
    report["report_signature"] = {
        "algorithm": "RSA-PKCS1v1_5-SHA256",
        "key_id": args.key_id,
        "signature_base64": base64.b64encode(signature).decode("ascii"),
    }
    args.signed_report_out.parent.mkdir(parents=True, exist_ok=True)
    args.signed_report_out.write_text(
        json.dumps(report, sort_keys=True, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    trust = {args.key_id: {"n": modulus_hex, "e": exponent}}
    args.m17_trust_store_out.parent.mkdir(parents=True, exist_ok=True)
    args.m17_trust_store_out.write_text(
        json.dumps(trust, sort_keys=True, separators=(",", ":")) + "\n", encoding="utf-8"
    )
    print(json.dumps({
        "result": "PASS",
        "attestation_status": report["attestation_status"],
        "candidate_commit": report["candidate_commit"],
        "key_id": args.key_id,
        "rsa_modulus_bits": int(modulus_hex, 16).bit_length(),
        "report_sha256": report["report_sha256"],
        "signed_report": str(args.signed_report_out),
        "m17_trust_store": str(args.m17_trust_store_out),
        "private_key_persisted": False,
        "certification_status": "NOT_CERTIFIED",
    }, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
