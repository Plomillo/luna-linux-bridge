"""Isolated SSH-signed Git commit fixture for MGL5-INF-0467."""
from __future__ import annotations

import hashlib
import os
import shutil
import subprocess
import tempfile
from pathlib import Path


CASE_ID = "MGL5-INF-0467"
EXPECTED_EMAIL = "c05-fixture@example.invalid"
README = b"MGL5-INF-0467\n"


def _run(root: Path, env: dict[str, str], *args: str, timeout: int = 15) -> subprocess.CompletedProcess:
    return subprocess.run(
        ["git", *args], cwd=root, env=env, stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=timeout, check=False,
    )


def _public_key(ssh_keygen: str, private_path: Path) -> str:
    result = subprocess.run(
        [ssh_keygen, "-y", "-f", str(private_path)],
        stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
        timeout=10, check=False,
    )
    if result.returncode:
        raise RuntimeError("ssh-keygen could not derive a public key")
    return result.stdout.decode("utf-8").strip()


def _git_object_oid(kind: str, payload: bytes) -> str:
    header = f"{kind} {len(payload)}\0".encode("ascii")
    return hashlib.sha1(header + payload).hexdigest()


def _extract_signature(commit_object: bytes) -> tuple[bytes, bytes, bytes]:
    if b"\n\n" not in commit_object:
        raise ValueError("commit object lacks header/body separator")
    header, body = commit_object.split(b"\n\n", 1)
    lines = header.split(b"\n")
    unsigned_lines: list[bytes] = []
    signature_lines: list[bytes] = []
    found = False
    i = 0
    while i < len(lines):
        line = lines[i]
        if line.startswith(b"gpgsig "):
            if found:
                raise ValueError("multiple gpgsig headers")
            found = True
            signature_lines.append(line[len(b"gpgsig "):])
            i += 1
            while i < len(lines) and lines[i].startswith(b" "):
                signature_lines.append(lines[i][1:])
                i += 1
            continue
        unsigned_lines.append(line)
        i += 1
    if not found:
        return b"", b"\n".join(unsigned_lines) + b"\n\n" + body, body
    signature = b"\n".join(signature_lines) + b"\n"
    payload = b"\n".join(unsigned_lines) + b"\n\n" + body
    return signature, payload, body


def git_sign_probe(arguments: dict) -> dict:
    if not isinstance(arguments, dict):
        return {"case_id": CASE_ID, "variant": None, "accepted": False, "reason": "arguments-invalid"}
    case_id = arguments.get("case_id")
    variant = arguments.get("variant")
    fixture = arguments.get("fixture")
    if case_id != CASE_ID or variant not in {"normal", "negative", "boundary"} or not isinstance(fixture, dict):
        return {"case_id": CASE_ID, "variant": variant, "accepted": False, "reason": "case-or-variant-invalid"}
    if (
        fixture.get("seed") != 467
        or fixture.get("signer_email") != EXPECTED_EMAIL
        or not isinstance(fixture.get("message"), str)
        or not fixture["message"]
        or not isinstance(fixture.get("authorized_signing_key_pem"), str)
        or not fixture["authorized_signing_key_pem"].startswith("-----BEGIN OPENSSH PRIVATE KEY-----")
        or not isinstance(fixture.get("signing_key_pem"), str)
        or not fixture["signing_key_pem"].startswith("-----BEGIN OPENSSH PRIVATE KEY-----")
    ):
        return {"case_id": CASE_ID, "variant": variant, "accepted": False, "reason": "typed-test-key-fixture-invalid"}

    git = shutil.which("git")
    ssh_keygen = shutil.which("ssh-keygen")
    if not git or not ssh_keygen:
        return {"case_id": CASE_ID, "variant": variant, "accepted": False, "reason": "git-or-ssh-keygen-unavailable"}

    with tempfile.TemporaryDirectory(prefix="c05-git-sign-") as temporary:
        root = Path(temporary)
        repo = root / "repo"
        home = root / "home"
        repo.mkdir()
        home.mkdir()
        signing_key = root / "signing_key"
        authorized_key = root / "authorized_key"
        allowed_signers = root / "allowed_signers"
        signing_key.write_text(fixture["signing_key_pem"], encoding="utf-8")
        authorized_key.write_text(fixture["authorized_signing_key_pem"], encoding="utf-8")
        signing_key.chmod(0o600)
        authorized_key.chmod(0o600)

        signing_public = _public_key(ssh_keygen, signing_key)
        authorized_public = _public_key(ssh_keygen, authorized_key)
        allowed_key_parts = authorized_public.split()
        if len(allowed_key_parts) < 2 or allowed_key_parts[0] != "ssh-ed25519":
            return {"case_id": CASE_ID, "variant": variant, "accepted": False, "reason": "authorized-public-key-invalid"}
        allowed_signers.write_text(
            f'{EXPECTED_EMAIL} namespaces="git" {allowed_key_parts[0]} {allowed_key_parts[1]}\n',
            encoding="utf-8",
        )

        env = os.environ.copy()
        env.update({
            "HOME": str(home),
            "GIT_CONFIG_NOSYSTEM": "1",
            "GIT_CONFIG_GLOBAL": os.devnull,
            "GIT_TERMINAL_PROMPT": "0",
            "GIT_AUTHOR_NAME": "C05 Fixture",
            "GIT_AUTHOR_EMAIL": EXPECTED_EMAIL,
            "GIT_COMMITTER_NAME": "C05 Fixture",
            "GIT_COMMITTER_EMAIL": EXPECTED_EMAIL,
            "GIT_AUTHOR_DATE": "2000-01-01T00:00:00+0000",
            "GIT_COMMITTER_DATE": "2000-01-01T00:00:00+0000",
            "LC_ALL": "C",
        })

        def git(*args: str) -> subprocess.CompletedProcess:
            return _run(repo, env, *args)

        init = git("init", "-q", "-b", "main")
        if init.returncode:
            raise RuntimeError("git init failed")
        configs = (
            ("config", "user.name", "C05 Fixture"),
            ("config", "user.email", EXPECTED_EMAIL),
            ("config", "gpg.format", "ssh"),
            ("config", "user.signingkey", str(signing_key)),
            ("config", "gpg.ssh.allowedSignersFile", str(allowed_signers)),
            ("config", "commit.gpgsign", "true"),
        )
        for config in configs:
            result = git(*config)
            if result.returncode:
                raise RuntimeError("git signing configuration failed")

        (repo / "README.md").write_bytes(README)
        add = git("add", "--", "README.md")
        if add.returncode:
            raise RuntimeError("git add failed")
        commit = git("commit", "-q", "-S", "-m", fixture["message"])
        if commit.returncode:
            raise RuntimeError("git signed commit failed")
        head = git("rev-parse", "--verify", "HEAD")
        raw = git("cat-file", "commit", "HEAD")
        tree_oid = git("rev-parse", "HEAD^{tree}")
        tree_raw = git("cat-file", "tree", "HEAD^{tree}")
        blob_oid = git("rev-parse", "HEAD:README.md")
        blob_raw = git("cat-file", "blob", "HEAD:README.md")
        verify = git("verify-commit", "HEAD")
        status = git("status", "--porcelain")
        if any(x.returncode for x in (head, raw, tree_oid, tree_raw, blob_oid, blob_raw, status)):
            raise RuntimeError("Git plumbing inspection failed")

        commit_object = raw.stdout
        signature, unsigned_payload, body = _extract_signature(commit_object)
        if not signature.startswith(b"-----BEGIN SSH SIGNATURE-----") or not signature.rstrip().endswith(b"-----END SSH SIGNATURE-----"):
            raise RuntimeError("signed commit did not contain an SSH signature header")
        if _git_object_oid("commit", commit_object) != head.stdout.decode().strip():
            raise RuntimeError("commit object hash mismatch")
        if _git_object_oid("tree", tree_raw.stdout) != tree_oid.stdout.decode().strip():
            raise RuntimeError("tree object hash mismatch")
        if _git_object_oid("blob", blob_raw.stdout) != blob_oid.stdout.decode().strip():
            raise RuntimeError("blob object hash mismatch")

        committer_line = next((line for line in commit_object.splitlines() if line.startswith(b"committer ")), b"").decode("utf-8", "replace")
        author_line = next((line for line in commit_object.splitlines() if line.startswith(b"author ")), b"").decode("utf-8", "replace")
        message = body.decode("utf-8", "replace").rstrip("\n")
        expected_valid = variant != "negative"
        signature_verified = verify.returncode == 0
        if signature_verified is not expected_valid:
            raise RuntimeError("Git verify-commit result disagrees with the fixture variant")

        return {
            "case_id": CASE_ID,
            "variant": variant,
            "accepted": True,
            "reason": None,
            "external_network_used": False,
            "repo_initialized": True,
            "commit_created": True,
            "head_oid": head.stdout.decode().strip(),
            "commit_oid": _git_object_oid("commit", commit_object),
            "commit_object_hex": commit_object.hex(),
            "tree_oid": tree_oid.stdout.decode().strip(),
            "tree_object_hex": tree_raw.stdout.hex(),
            "blob_oid": blob_oid.stdout.decode().strip(),
            "blob_object_hex": blob_raw.stdout.hex(),
            "readme_hex": blob_raw.stdout.hex(),
            "author_line": author_line,
            "committer_line": committer_line,
            "committer_email": EXPECTED_EMAIL,
            "commit_identity_email": EXPECTED_EMAIL,
            "allowed_signers_identity": EXPECTED_EMAIL,
            "signer_identity": EXPECTED_EMAIL if signature_verified else None,
            "message_observed": message,
            "signature_present": True,
            "signature_text": signature.decode("ascii"),
            "signature_sha256": hashlib.sha256(signature).hexdigest(),
            "unsigned_payload_hex": unsigned_payload.hex(),
            "unsigned_payload_sha256": hashlib.sha256(unsigned_payload).hexdigest(),
            "authorized_public_key": authorized_public,
            "signing_public_key": signing_public,
            "authorized_public_key_sha256": hashlib.sha256(authorized_public.encode()).hexdigest(),
            "signing_public_key_sha256": hashlib.sha256(signing_public.encode()).hexdigest(),
            "allowed_signers_identity": EXPECTED_EMAIL,
            "allowed_signers_sha256": hashlib.sha256(allowed_signers.read_bytes()).hexdigest(),
            "git_verify_exit_code": verify.returncode,
            "git_verify_stderr": verify.stderr.decode("utf-8", "replace"),
            "signature_verified": signature_verified,
            "worktree_clean": status.stdout == b"",
            "status_porcelain": status.stdout.decode("utf-8", "replace"),
            "fixture_sha256": hashlib.sha256(README).hexdigest(),
        }
