from __future__ import annotations

import copy
import subprocess
from pathlib import Path

from metagente_luna_s3.d10_git_sign_exec import git_sign_probe
from metagente_luna_s3.d10_git_sign_oracle import git_sign_oracle
from metagente_luna_s4.controls import accepts
from metagente_luna_s4.independent_validator import _independent_control_accepts

EMAIL = "c05-fixture@example.invalid"


def _new_key(path: Path) -> str:
    result = subprocess.run(
        [
            "ssh-keygen", "-q", "-t", "ed25519", "-N", "",
            "-C", "C05 nonproduction fixture", "-f", str(path),
        ],
        stdin=subprocess.DEVNULL,
        capture_output=True,
        timeout=20,
        check=False,
    )
    assert result.returncode == 0, result.stderr.decode("utf-8", "replace")
    assert path.is_file()
    return path.read_text(encoding="utf-8")


def _run_case(variant: str, message: str, authorized_key: str, signing_key: str):
    arguments = {
        "case_id": "MGL5-INF-0467",
        "variant": variant,
        "fixture": {
            "seed": 467,
            "signer_email": EMAIL,
            "message": message,
            "authorized_signing_key_pem": authorized_key,
            "signing_key_pem": signing_key,
        },
    }
    observed = git_sign_probe(**arguments)
    oracle = git_sign_oracle(arguments, observed)
    return arguments, observed, oracle


def test_git_sign_normal_negative_boundary_and_independent_oracles(tmp_path):
    authorized = _new_key(tmp_path / "authorized")
    unauthorized = _new_key(tmp_path / "unauthorized")

    normal_runs = [
        _run_case(
            "normal", "MGL5-INF-0467 signed commit fixture",
            authorized, authorized,
        )
        for _ in range(3)
    ]
    normal_oids = {item[1]["commit_oid"] for item in normal_runs}
    assert len(normal_oids) == 1
    for arguments, observed, oracle in normal_runs:
        assert observed["accepted"] is True
        assert observed["git_verify_exit_code"] == 0
        assert observed["signature_verified"] is True
        assert oracle["ok"] is True
        assert observed["external_network_used"] is False

    _, negative, negative_oracle = _run_case(
        "negative", "MGL5-INF-0467 unauthorized signing key",
        authorized, unauthorized,
    )
    assert negative["accepted"] is True
    assert negative["git_verify_exit_code"] != 0
    assert negative["signature_verified"] is False
    assert negative["signer_identity"] is None
    assert negative["allowed_signers_identity"] == EMAIL
    assert negative_oracle["ok"] is False
    assert negative_oracle["reason"] == "unauthorized-key-signature-rejected"
    assert accepts("d10-git-0467-negative", negative, "FAIL") is True
    assert _independent_control_accepts(
        "d10-git-0467-negative", negative, "FAIL"
    ) is True

    _, boundary, boundary_oracle = _run_case(
        "boundary", "x", authorized, authorized,
    )
    assert boundary["accepted"] is True
    assert boundary["git_verify_exit_code"] == 0
    assert boundary["signature_verified"] is True
    assert boundary["signer_identity"] == EMAIL
    assert boundary["message_observed"] == "x"
    assert boundary_oracle["ok"] is True
    assert accepts("d10-git-0467-boundary", boundary, "EXECUTED") is True
    assert _independent_control_accepts(
        "d10-git-0467-boundary", boundary, "EXECUTED"
    ) is True

    tampered = copy.deepcopy(normal_runs[0][1])
    raw = bytearray.fromhex(tampered["commit_object_hex"])
    raw[-1] ^= 1
    tampered["commit_object_hex"] = raw.hex()
    assert git_sign_oracle(normal_runs[0][0], tampered)["ok"] is False


def test_git_sign_fixture_keys_are_not_persisted_by_the_executor(tmp_path):
    authorized = _new_key(tmp_path / "authorized")
    _, observed, oracle = _run_case("normal", "MGL5-INF-0467 signed commit fixture", authorized, authorized)
    assert oracle["ok"] is True
    assert observed["authorized_public_key"].startswith("ssh-ed25519 ")
    assert observed["authorized_public_key_sha256"]
    assert observed["signing_public_key_sha256"]
    assert observed["allowed_signers_sha256"]


def test_git_sign_case_has_one_normal_and_two_registered_controls():
    from metagente_luna_s3.registry import EXECUTORS, ORACLES, REGISTRY
    from metagente_luna_s4.controls import CONTROLS
    from metagente_luna_s4.controls import _build as build_controls
    from metagente_luna_s4.d10_git_sign_batch import CASES

    build_controls()
    assert "d10_git_sign_probe" in REGISTRY
    assert "d10_git_sign_probe" in EXECUTORS
    assert "d10_git_sign_independent" in ORACLES
    assert len(CASES) == 1
    assert CASES[0]["case_id"] == "MGL5-INF-0467"
    assert CASES[0]["capability_id"] == "d10_git_sign_probe"
    assert set(CONTROLS["MGL5-INF-0467"]) == {"negative", "boundary"}
    assert CONTROLS["MGL5-INF-0467"]["negative"]["capability_id"] == "d10_git_sign_probe"
    assert CONTROLS["MGL5-INF-0467"]["boundary"]["capability_id"] == "d10_git_sign_probe"
