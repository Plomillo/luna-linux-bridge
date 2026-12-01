from __future__ import annotations

from metagente_luna_s3.d06_tls_exec import tls_probe
from metagente_luna_s3.d06_tls_oracle import tls_probe_oracle
from metagente_luna_s4 import controls
from metagente_luna_s4.d06_tls_batch import CASES
from metagente_luna_s4.independent_validator import _independent_control_accepts
from metagente_luna_s4.runner import execute


def test_tls_cases_have_three_stable_normal_runs_and_independent_certificate_oracles():
    assert [row["case_id"] for row in CASES] == [
        "MGL5-INF-0281",
        "MGL5-INF-0282",
        "MGL5-INF-0283",
        "MGL5-INF-0284",
        "MGL5-INF-0285",
    ]
    for spec in CASES:
        results = [
            execute(spec["capability_id"], spec["arguments"], spec["case_id"])
            for _ in range(3)
        ]
        assert all(row["result_status"] == "PASS" for row in results), results
        assert all(row["oracle_result"]["ok"] is True for row in results)
        snapshots = [row["observed"] for row in results]
        assert snapshots[0] == snapshots[1] == snapshots[2]


def test_tls_negative_and_boundary_controls_are_accepted_by_both_adjudicators():
    controls._build()
    for case in CASES:
        case_id = case["case_id"]
        for kind in ("negative", "boundary"):
            item = controls.CONTROLS[case_id][kind]
            result = execute(
                item["capability_id"],
                item["arguments"],
                case_id,
                run_kind=kind.upper(),
                control_metadata={
                    "definition": f"{kind} TLS certificate/protocol control",
                    "expected_behavior": item["expect"],
                    "source": f"d06_tls_batch.py:{case_id}:{kind}",
                },
            )
            assert result["result_status"] == "PASS", result
            assert controls.accepts(item["expect"], result["observed"], result["lifecycle_status"])
            assert _independent_control_accepts(
                item["expect"], result["observed"], result["lifecycle_status"]
            )


def test_tls_oracle_rejects_forged_loopback_identity_and_protocol_observation():
    arguments = {
        "fixture_id": "valid",
        "hostname": "localhost",
        "client_min_version": "TLS1.2",
        "client_max_version": "TLS1.3",
        "server_min_version": "TLS1.2",
        "server_max_version": "TLS1.2",
    }
    observed = tls_probe(**arguments)
    assert tls_probe_oracle(arguments, observed)["ok"] is True
    assert tls_probe_oracle(arguments, {**observed, "loopback_only": False})["ok"] is False
    assert tls_probe_oracle(arguments, {**observed, "negotiated_version": "TLSv1.3"})["ok"] is False

def test_tls_independent_adjudicator_does_not_reuse_primary_oracle(monkeypatch):
    from metagente_luna_s3 import d06_tls_oracle

    controls._build()
    case_id = "MGL5-INF-0281"
    item = controls.CONTROLS[case_id]["negative"]
    result = execute(
        item["capability_id"],
        item["arguments"],
        case_id,
        run_kind="NEGATIVE",
        control_metadata={"definition": "independence regression", "expected_behavior": item["expect"], "source": "test"},
    )
    monkeypatch.setattr(d06_tls_oracle, "tls_probe_oracle", lambda *_args: {"ok": False})
    assert _independent_control_accepts(item["expect"], result["observed"], result["lifecycle_status"]) is True

