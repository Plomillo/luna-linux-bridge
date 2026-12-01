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
        elif spec["case_id"] == "MGL5-INF-0372":
            # Ed25519 key generation is intentionally nondeterministic. The
            # independent oracle verifies each public-key/signature pair.
            stable_keys = set(observed) - {"public_key_pem", "signature_hex"}
            assert {key: observed[key] for key in stable_keys} == {key: repeated[key] for key in stable_keys}
            assert observed["signature_valid"] is True
            assert repeated["signature_valid"] is True
            assert observed["altered_bytes_rejected"] is True
            assert repeated["altered_bytes_rejected"] is True
        else:
            assert observed == repeated, spec["case_id"]
        assert security_probe_oracle(args, observed)["ok"] is True, spec["case_id"]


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

def test_d08_independent_adjudicator_does_not_reuse_primary_oracle(monkeypatch):
    from metagente_luna_s3 import d08_security_oracle

    controls._build()
    case_id = "MGL5-INF-0351"
    item = controls.CONTROLS[case_id]["negative"]
    result = execute(
        item["capability_id"],
        item["arguments"],
        case_id,
        run_kind="NEGATIVE",
        control_metadata={"definition": "independence regression", "expected_behavior": item["expect"], "source": "test"},
    )
    monkeypatch.setattr(d08_security_oracle, "security_probe_oracle", lambda *_args: {"ok": False})
    assert _independent_control_accepts(item["expect"], result["observed"], result["lifecycle_status"]) is True



def test_d08_0372_ed25519_empty_payload_boundary_is_supported():
    controls._build()
    item = controls.CONTROLS["MGL5-INF-0372"]["boundary"]
    assert item["arguments"]["fixture"]["payload_hex"] == ""
    result = execute(
        item["capability_id"],
        item["arguments"],
        "MGL5-INF-0372",
        run_kind="BOUNDARY",
        control_metadata={
            "definition": "empty-message Ed25519 boundary regression",
            "expected_behavior": item["expect"],
            "source": "controls.py:MGL5-INF-0372:boundary",
        },
    )
    assert result["lifecycle_status"] == "EXECUTED", result
    observed = result["observed"]
    assert observed["payload_sha256"] == "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"
    assert observed["signature_valid"] is True
    assert observed["altered_bytes_rejected"] is True
    assert controls.accepts(item["expect"], observed, result["lifecycle_status"])
    assert _independent_control_accepts(item["expect"], observed, result["lifecycle_status"])
