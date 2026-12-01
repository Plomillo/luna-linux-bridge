from __future__ import annotations

from metagente_luna_s3.d06_dns_oracle import dns_probe_oracle
from metagente_luna_s4 import controls
from metagente_luna_s4.d06_dns_batch import CASES
from metagente_luna_s4.independent_validator import _independent_control_accepts
from metagente_luna_s4.runner import execute


def test_dns_normal_cases_have_three_source_bound_loopback_runs():
    assert len(CASES) == 7
    for spec in CASES:
        semantic_runs = []
        for _ in range(3):
            result = execute(
                spec["capability_id"],
                spec["arguments"],
                spec["case_id"],
            )
            assert result["result_status"] == "PASS", (spec["case_id"], result)
            assert result["oracle_result"]["ok"] is True, (spec["case_id"], result["oracle_result"])
            assert result["backend"] == "LOCAL_TEST_ONLY"
            semantic_runs.append({
                key: result["observed"][key]
                for key in ("rcode", "values", "ttls", "cname_targets", "cycle_detected", "timed_out", "server_requests")
            })
        assert semantic_runs[0] == semantic_runs[1] == semantic_runs[2], (spec["case_id"], semantic_runs)


def test_dns_negative_and_boundary_controls_have_independent_adjudication():
    controls._build()
    for spec in CASES:
        case_id = spec["case_id"]
        for kind in ("negative", "boundary"):
            item = controls.CONTROLS[case_id][kind]
            result = execute(
                item["capability_id"],
                item["arguments"],
                case_id,
                run_kind=kind.upper(),
                control_metadata={
                    "definition": f"{kind.upper()} DNS source control",
                    "expected_behavior": item["expect"],
                    "source": f"d06_dns_batch.py:{case_id}:{kind}",
                },
            )
            assert result["result_status"] == "PASS", (case_id, kind, result)
            assert controls.accepts(item["expect"], result["observed"], result["lifecycle_status"]), (case_id, kind, result)
            assert _independent_control_accepts(item["expect"], result["observed"], result["lifecycle_status"]), (case_id, kind, result)


def test_dns_registry_separates_executor_and_oracle_modules():
    from metagente_luna_s3.registry import EXECUTORS, ORACLES, REGISTRY

    capability = "d06_dns_probe"
    assert capability in REGISTRY and capability in EXECUTORS and capability in ORACLES
    assert EXECUTORS[capability].__module__ != ORACLES[capability].__module__


def test_dns_oracle_rejects_external_network_claims_and_wrong_case_identity():
    from metagente_luna_s3.d06_dns_exec import dns_probe

    arguments = {
        "case_id": "MGL5-INF-0257",
        "variant": "normal",
        "fixture": {"timeout_seconds": 0.15},
    }
    observed = dns_probe(**arguments)
    assert dns_probe_oracle(arguments, observed)["ok"] is True
    forged = {**observed, "external_network_used": True}
    assert dns_probe_oracle(arguments, forged)["ok"] is False
    wrong_identity = {**observed, "case_id": "MGL5-INF-0258"}
    assert dns_probe_oracle(arguments, wrong_identity)["ok"] is False

def test_dns_independent_adjudicator_does_not_reuse_primary_oracle(monkeypatch):
    from metagente_luna_s3 import d06_dns_oracle

    controls._build()
    case_id = "MGL5-INF-0257"
    item = controls.CONTROLS[case_id]["negative"]
    result = execute(
        item["capability_id"],
        item["arguments"],
        case_id,
        run_kind="NEGATIVE",
        control_metadata={"definition": "independence regression", "expected_behavior": item["expect"], "source": "test"},
    )
    monkeypatch.setattr(d06_dns_oracle, "dns_probe_oracle", lambda *_args: {"ok": False})
    assert _independent_control_accepts(item["expect"], result["observed"], result["lifecycle_status"]) is True

