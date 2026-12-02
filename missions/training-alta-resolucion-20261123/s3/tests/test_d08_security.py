from __future__ import annotations

from copy import deepcopy

from metagente_luna_s3.d08_security_exec import security_probe
from metagente_luna_s3.d08_security_oracle import security_probe_oracle
from metagente_luna_s4 import controls
from metagente_luna_s4.d08_batch import CASES
from metagente_luna_s4.independent_validator import _independent_control_accepts
from metagente_luna_s4.runner import execute


def test_d08_security_cases_have_independent_normal_oracles():
    assert len(CASES) == 28
    assert len({row["case_id"] for row in CASES}) == 28
    for spec in CASES:
        args = spec["arguments"]
        observed = security_probe(**args)
        repeated = security_probe(**args)
        if spec["case_id"] == "MGL5-INF-0366":
            stable_keys = set(observed) - {"encrypted_application_data_hex"}
            assert {key: observed[key] for key in stable_keys} == {key: repeated[key] for key in stable_keys}
            assert observed["encrypted_application_data_hex"] != args["fixture"]["payload_hex"]
            assert repeated["encrypted_application_data_hex"] != args["fixture"]["payload_hex"]
        else:
            assert observed == repeated, spec["case_id"]
        assert security_probe_oracle(args, observed)["ok"] is True, spec["case_id"]
        if spec["case_id"] == "MGL5-INF-0370":
            assert observed["verification_output"] in {
                "certificate verified", "certificate verification failed"
            }
            assert "/tmp/" not in observed["verification_output"]
        if spec["case_id"] == "MGL5-INF-0372":
            assert observed["signature_valid"] is True
            assert observed["altered_bytes_rejected"] is True


def test_d08_oracle_rejects_tampered_observations():
    for spec in CASES:
        args = spec["arguments"]
        observed = security_probe(**args)
        forged = deepcopy(observed)
        forged["case_id"] = "MGL5-INF-0000"
        assert security_probe_oracle(args, forged)["ok"] is False, spec["case_id"]


def test_d08_negative_and_boundary_controls_pass_both_adjudicators():
    controls._build()
    for spec in CASES:
        case_id = spec["case_id"]
        for kind in ("negative", "boundary"):
            item = controls.CONTROLS[case_id][kind]
            result = execute(
                item["capability_id"], item["arguments"], case_id,
                run_kind=kind.upper(),
                control_metadata={
                    "definition": f"{kind} D08 security control",
                    "expected_behavior": item["expect"],
                    "source": f"d08_batch.py:{case_id}:{kind}",
                },
            )
            assert controls.accepts(item["expect"], result["observed"], result["lifecycle_status"]), (case_id, kind, result)
            assert _independent_control_accepts(item["expect"], result["observed"], result["lifecycle_status"]), (case_id, kind, result)


def test_d08_0372_ed25519_accepts_one_byte_boundary_and_rejects_tampering():
    arguments = {
        "case_id": "MGL5-INF-0372",
        "variant": "boundary",
        "fixture": {"payload_hex": "00"},
    }
    observed = security_probe(**arguments)
    assert observed["crypto_backend"] == "cryptography-Ed25519"
    assert observed["variant"] == "boundary"
    assert observed["signature_valid"] is True
    assert observed["altered_bytes_rejected"] is True
    assert observed["private_key_exposed"] is False
    assert security_probe_oracle(arguments, observed)["ok"] is True
