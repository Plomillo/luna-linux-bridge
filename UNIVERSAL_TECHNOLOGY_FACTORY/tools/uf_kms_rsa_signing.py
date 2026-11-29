"""AWS KMS RSA-PKCS1v1.5 signing adapter for UF authority jobs.

Private key material never leaves KMS. Callers receive only public RSA numbers
and the detached signature. AWS credentials must be obtained through GitHub
OIDC in a protected GitHub Environment before calling this module.
"""
from __future__ import annotations

import base64
import hashlib
import json
import re
import subprocess
import tempfile
from pathlib import Path
from typing import Any


class KmsSigningError(RuntimeError):
    """Raised when KMS metadata, signing, or signature readback is invalid."""


def _aws_json(arguments: list[str]) -> dict[str, Any]:
    result = subprocess.run(
        ["aws", *arguments, "--output", "json"],
        check=True, capture_output=True, text=True, timeout=30,
    )
    value = json.loads(result.stdout)
    if not isinstance(value, dict):
        raise KmsSigningError("AWS CLI returned a non-object response")
    return value


def _public_numbers(public_der: bytes) -> tuple[str, int, Path]:
    with tempfile.TemporaryDirectory(prefix="uf-kms-public-") as directory:
        der_path = Path(directory) / "kms-public.der"
        pem_path = Path(directory) / "kms-public.pem"
        der_path.write_bytes(public_der)
        subprocess.run(
            ["openssl", "pkey", "-pubin", "-inform", "DER", "-in", str(der_path),
             "-out", str(pem_path)],
            check=True, capture_output=True, timeout=15,
        )
        modulus_result = subprocess.run(
            ["openssl", "rsa", "-pubin", "-in", str(pem_path), "-noout", "-modulus"],
            check=True, capture_output=True, text=True, timeout=15,
        )
        match = re.search(r"Modulus=([0-9A-Fa-f]+)", modulus_result.stdout)
        detail = subprocess.run(
            ["openssl", "rsa", "-pubin", "-in", str(pem_path), "-text", "-noout"],
            check=True, capture_output=True, text=True, timeout=15,
        )
        exponent_match = re.search(r"publicExponent:\\s*(\\d+)", detail.stdout)
        if not match or not exponent_match:
            raise KmsSigningError("KMS public key is not a readable RSA key")
        modulus = match.group(1).lower().lstrip("0")
        exponent = int(exponent_match.group(1))
        bits = int(modulus, 16).bit_length()
        if not 2048 <= bits <= 8192 or exponent < 3 or exponent % 2 == 0:
            raise KmsSigningError("KMS RSA key must be 2048..8192 bits with an odd exponent >= 3")
        # The temporary PEM is consumed by the verification function before
        # this context exits; return only the public numbers here.
        return modulus, exponent, pem_path


def kms_public_key(key_id: str) -> tuple[dict[str, Any], bytes]:
    if not key_id or len(key_id) > 2048:
        raise KmsSigningError("KMS key identifier is missing or invalid")
    metadata = _aws_json(["kms", "describe-key", "--key-id", key_id]).get("KeyMetadata", {})
    if (metadata.get("KeyUsage") != "SIGN_VERIFY"
            or metadata.get("KeySpec") not in {"RSA_2048", "RSA_3072", "RSA_4096"}
            or metadata.get("KeyState") != "Enabled"
            or "RSASSA_PKCS1_V1_5_SHA_256" not in metadata.get("SigningAlgorithms", [])):
        raise KmsSigningError("KMS key must be enabled RSA SIGN_VERIFY with RSASSA_PKCS1_V1_5_SHA_256")
    response = _aws_json(["kms", "get-public-key", "--key-id", key_id])
    encoded = response.get("PublicKey")
    if not isinstance(encoded, str):
        raise KmsSigningError("KMS did not return a public key")
    try:
        der = base64.b64decode(encoded, validate=True)
    except (ValueError, TypeError) as exc:
        raise KmsSigningError("KMS public key is not valid base64") from exc
    modulus, exponent, _ = _public_numbers(der)
    return {"n": modulus, "e": exponent}, der


def sign_with_kms(message: bytes, key_id: str) -> tuple[dict[str, Any], bytes]:
    public_key, public_der = kms_public_key(key_id)
    digest = hashlib.sha256(message).digest()
    with tempfile.TemporaryDirectory(prefix="uf-kms-sign-") as directory:
        root = Path(directory)
        digest_path = root / "message.sha256"
        public_der_path = root / "public.der"
        public_pem_path = root / "public.pem"
        signature_path = root / "signature.bin"
        message_path = root / "message.bin"
        digest_path.write_bytes(digest)
        public_der_path.write_bytes(public_der)
        message_path.write_bytes(message)
        subprocess.run(
            ["openssl", "pkey", "-pubin", "-inform", "DER", "-in", str(public_der_path),
             "-out", str(public_pem_path)],
            check=True, capture_output=True, timeout=15,
        )
        response = _aws_json([
            "kms", "sign", "--key-id", key_id, "--message",
            f"fileb://{digest_path}", "--message-type", "DIGEST",
            "--signing-algorithm", "RSASSA_PKCS1_V1_5_SHA_256",
        ])
        encoded = response.get("Signature")
        if not isinstance(encoded, str):
            raise KmsSigningError("KMS did not return a signature")
        try:
            signature = base64.b64decode(encoded, validate=True)
        except (ValueError, TypeError) as exc:
            raise KmsSigningError("KMS signature is not valid base64") from exc
        signature_path.write_bytes(signature)
        verified = subprocess.run(
            ["openssl", "dgst", "-sha256", "-verify", str(public_pem_path),
             "-signature", str(signature_path), str(message_path)],
            check=True, capture_output=True, text=True, timeout=15,
        )
        if "Verified OK" not in verified.stdout:
            raise KmsSigningError("KMS signature did not verify against the returned public key")
    return public_key, signature
