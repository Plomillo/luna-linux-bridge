"""Independent Git SSH-signature and Git object verification for MGL5-INF-0467."""
from __future__ import annotations

import hashlib
import shutil
import subprocess
import tempfile
from pathlib import Path


CASE_ID = "MGL5-INF-0467"
EMAIL = "c05-fixture@example.invalid"
README = b"MGL5-INF-0467\n"


def _git_oid(kind: str, payload: bytes) -> str:
    return hashlib.sha1(f"{kind} {len(payload)}\0".encode("ascii") + payload).hexdigest()


def _extract(commit: bytes) -> tuple[bytes, bytes, bytes, bytes]:
    if b"\n\n" not in commit:
        raise ValueError("commit header/body separator missing")
    header, body = commit.split(b"\n\n", 1)
    lines = header.split(b"\n")
    unsigned: list[bytes] = []
    signature: list[bytes] = []
    tree_oid = b""
    found = False
    i = 0
    while i < len(lines):
        line = lines[i]
        if line.startswith(b"tree "):
            tree_oid = line[5:]
        if line.startswith(b"gpgsig "):
            if found:
                raise ValueError("multiple signature headers")
            found = True
            signature.append(line[7:])
            i += 1
            while i < len(lines) and lines[i].startswith(b" "):
                signature.append(lines[i][1:])
                i += 1
            continue
        unsigned.append(line)
        i += 1
    if not found:
        raise ValueError("signature header missing")
    sig = b"\n".join(signature) + b"\n"
    payload = b"\n".join(unsigned) + b"\n\n" + body
    return sig, payload, body, tree_oid


def _ssh_verify(authorized_public_key: str, signature: bytes, payload: bytes, identity: str) -> tuple[int, str]:
    ssh_keygen = shutil.which("ssh-keygen")
    if not ssh_keygen:
        raise RuntimeError("ssh-keygen unavailable to independent oracle")
    parts = authorized_public_key.strip().split()
    if len(parts) < 2 or parts[0] != "ssh-ed25519":
        raise ValueError("authorized public key is not Ed25519")
    with tempfile.TemporaryDirectory(prefix="c05-git-oracle-") as temp:
        root = Path(temp)
        allowed = root / "allowed_signers"
        sigfile = root / "signature"
        allowed.write_text(
            f'{identity} namespaces="git" {parts[0]} {parts[1]}\n', encoding="utf-8"
        )
        sigfile.write_bytes(signature)
        result = subprocess.run(
            [
                ssh_keygen, "-Y", "verify", "-f", str(allowed), "-I", identity,
                "-n", "git", "-s", str(sigfile),
            ],
            input=payload,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            timeout=10,
            check=False,
        )
        return result.returncode, (result.stdout + result.stderr).decode("utf-8", "replace")


def git_sign_oracle(arguments: dict, observed: dict) -> dict:
    method = "Independent SHA-1 Git object reconstruction plus direct OpenSSH SSHSIG verification against the plan-bound authorized test key."
    if not isinstance(arguments, dict) or not isinstance(observed, dict):
        return {"ok": False, "method": method, "reason": "arguments-or-observed-invalid"}
    fixture = arguments.get("fixture")
    if (
        arguments.get("case_id") != CASE_ID
        or arguments.get("variant") not in {"normal", "negative", "boundary"}
        or not isinstance(fixture, dict)
        or fixture.get("seed") != 467
        or fixture.get("signer_email") != EMAIL
        or not isinstance(fixture.get("authorized_signing_key_pem"), str)
        or not isinstance(fixture.get("signing_key_pem"), str)
    ):
        return {"ok": False, "method": method, "reason": "source-bound-fixture-invalid"}

    variant = arguments["variant"]
    try:
        with tempfile.TemporaryDirectory(prefix="c05-git-oracle-key-") as temp:
            auth_key = Path(temp) / "authorized_key"
            auth_key.write_text(fixture["authorized_signing_key_pem"], encoding="utf-8")
            auth_key.chmod(0o600)
            ssh_keygen = shutil.which("ssh-keygen")
            if not ssh_keygen:
                return {"ok": False, "method": method, "reason": "ssh-keygen-unavailable"}
            key_result = subprocess.run(
                [ssh_keygen, "-y", "-f", str(auth_key)],
                stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=10, check=False,
            )
            if key_result.returncode:
                return {"ok": False, "method": method, "reason": "authorized-key-derivation-failed"}
            authorized_public = key_result.stdout.decode("utf-8").strip()
            if observed.get("authorized_public_key") != authorized_public:
                return {"ok": False, "method": method, "reason": "authorized-public-key-mismatch"}

        raw = bytes.fromhex(observed.get("commit_object_hex", ""))
        signature, payload, body, tree_oid = _extract(raw)
        commit_oid = _git_oid("commit", raw)
        if commit_oid != observed.get("commit_oid") or commit_oid != observed.get("head_oid"):
            return {"ok": False, "method": method, "reason": "commit-object-hash-mismatch"}
        if tree_oid.decode("ascii") != observed.get("tree_oid"):
            return {"ok": False, "method": method, "reason": "commit-tree-reference-mismatch"}
        tree = bytes.fromhex(observed.get("tree_object_hex", ""))
        if _git_oid("tree", tree) != tree_oid.decode("ascii"):
            return {"ok": False, "method": method, "reason": "tree-object-hash-mismatch"}
        blob = bytes.fromhex(observed.get("blob_object_hex", ""))
        if _git_oid("blob", blob) != observed.get("blob_oid") or blob != README:
            return {"ok": False, "method": method, "reason": "blob-object-hash-or-content-mismatch"}
        if observed.get("readme_hex") != blob.hex():
            return {"ok": False, "method": method, "reason": "readme-content-evidence-mismatch"}
        if not signature.startswith(b"-----BEGIN SSH SIGNATURE-----") or not signature.rstrip().endswith(b"-----END SSH SIGNATURE-----"):
            return {"ok": False, "method": method, "reason": "signature-armour-invalid"}
        if hashlib.sha256(signature).hexdigest() != observed.get("signature_sha256"):
            return {"ok": False, "method": method, "reason": "signature-hash-mismatch"}
        if hashlib.sha256(payload).hexdigest() != observed.get("unsigned_payload_sha256"):
            return {"ok": False, "method": method, "reason": "unsigned-payload-hash-mismatch"}
        if payload.hex() != observed.get("unsigned_payload_hex"):
            return {"ok": False, "method": method, "reason": "unsigned-payload-bytes-mismatch"}
        if hashlib.sha256(README).hexdigest() != observed.get("fixture_sha256"):
            return {"ok": False, "method": method, "reason": "fixture-content-hash-mismatch"}

        commit_message = body.decode("utf-8", "replace").rstrip("\n")
        if commit_message != fixture.get("message") or observed.get("message_observed") != commit_message:
            return {"ok": False, "method": method, "reason": "commit-message-mismatch"}
        committer = next((line for line in raw.splitlines() if line.startswith(b"committer ")), b"").decode("utf-8", "replace")
        author = next((line for line in raw.splitlines() if line.startswith(b"author ")), b"").decode("utf-8", "replace")
        if f"<{EMAIL}>" not in committer or f"<{EMAIL}>" not in author:
            return {"ok": False, "method": method, "reason": "configured-identity-mismatch"}
        if observed.get("external_network_used") is not False or observed.get("worktree_clean") is not True:
            return {"ok": False, "method": method, "reason": "isolation-or-cleanliness-violation"}

        verify_rc, verify_output = _ssh_verify(authorized_public, signature, payload, EMAIL)
        expected_valid = variant != "negative"
        independently_verified = verify_rc == 0
        if independently_verified is not expected_valid:
            return {
                "ok": False, "method": method, "reason": "independent-signature-verdict-mismatch",
                "independent_verify_exit_code": verify_rc, "independent_verify_output": verify_output,
            }
        git_verified = observed.get("git_verify_exit_code") == 0
        if git_verified is not independently_verified:
            return {"ok": False, "method": method, "reason": "git-and-independent-verifier-disagree",
                    "git_verify_exit_code": observed.get("git_verify_exit_code"),
                    "independent_verify_exit_code": verify_rc}
        expected_signer = EMAIL if independently_verified else None
        if observed.get("signer_identity") != expected_signer:
            return {"ok": False, "method": method, "reason": "verified-signer-identity-mismatch"}
        if observed.get("allowed_signers_identity") != EMAIL:
            return {"ok": False, "method": method, "reason": "allowed-signers-identity-mismatch"}
        if variant == "boundary" and commit_message != "x":
            return {"ok": False, "method": method, "reason": "boundary-message-not-minimal"}
        return {
            "ok": expected_valid,
            "method": method,
            "independent_signature_verified": independently_verified,
            "independent_verify_exit_code": verify_rc,
            "independent_verify_output": verify_output,
            "commit_oid": commit_oid,
            "tree_oid": tree_oid.decode("ascii"),
            "blob_oid": observed.get("blob_oid"),
            "signer_identity": EMAIL,
            "signature_sha256": hashlib.sha256(signature).hexdigest(),
            "reason": None if expected_valid else "unauthorized-key-signature-rejected",
        }
    except (ValueError, OSError, subprocess.SubprocessError) as exc:
        return {"ok": False, "method": method, "reason": f"ORACLE_EXCEPTION:{type(exc).__name__}:{exc}"}
