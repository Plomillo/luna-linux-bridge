from __future__ import annotations

from metagente_luna_s4 import controls
from metagente_luna_s4.d06_http_batch import CASES
from metagente_luna_s4.independent_validator import _independent_control_accepts
from metagente_luna_s4.runner import execute


def test_http_normal_cases_have_three_stable_loopback_runs():
    assert len(CASES) == 9
    stable_fields = (
        "status", "body_hex", "parsed_json", "contract_ok",
        "resource_count", "resources", "statuses", "final_value", "version",
        "write_requests", "redirect_chain", "redirect_hops", "cycle_detected",
        "final_status", "decompressed_hex", "decompress_ok", "accept_encoding_sent", "first_status",
        "second_status", "cached_body_reused", "reused_body_hex", "range_header", "body_length",
        "expected_body_hex", "decoded", "chunked_header", "three_chunks_fixture", "chunk_sizes", "trailers", "framing_valid", "declared_length", "actual_length", "length_mismatch",
    )
    for spec in CASES:
        snapshots = []
        for _ in range(3):
            result = execute(spec["capability_id"], spec["arguments"], spec["case_id"])
            assert result["result_status"] == "PASS", (spec["case_id"], result)
            assert result["oracle_result"]["ok"] is True, (spec["case_id"], result["oracle_result"])
            assert result["observed"]["loopback_only"] is True
            assert result["observed"]["external_network_used"] is False
            snapshots.append({key: result["observed"].get(key) for key in stable_fields})
        assert snapshots[0] == snapshots[1] == snapshots[2], (spec["case_id"], snapshots)


def test_http_negative_and_boundary_controls_have_two_adjudicators():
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
                    "definition": f"{kind.upper()} HTTP source control",
                    "expected_behavior": item["expect"],
                    "source": f"d06_http_batch.py:{case_id}:{kind}",
                },
            )
            assert result["result_status"] == "PASS", (case_id, kind, result)
            assert controls.accepts(item["expect"], result["observed"], result["lifecycle_status"])
            assert _independent_control_accepts(item["expect"], result["observed"], result["lifecycle_status"])


def test_http_oracle_rejects_external_network_claim_and_wrong_case():
    from metagente_luna_s3.d06_http_exec import http_probe
    from metagente_luna_s3.d06_http_oracle import http_probe_oracle

    arguments = {
        "case_id": "MGL5-INF-0272",
        "variant": "normal",
        "fixture": {"timeout_seconds": 2.0},
    }
    observed = http_probe(**arguments)
    assert http_probe_oracle(arguments, observed)["ok"] is True
    assert http_probe_oracle(arguments, {**observed, "external_network_used": True})["ok"] is False
    assert http_probe_oracle(arguments, {**observed, "case_id": "MGL5-INF-0273"})["ok"] is False
def test_http_capability_schema_accepts_all_nine_materialized_cases():
    import re

    from metagente_luna_s3.registry import REGISTRY

    pattern = REGISTRY["d06_http_probe"].input_schema["properties"]["case_id"]["pattern"]
    accepted = {case_id for case_id in (
        "MGL5-INF-0272", "MGL5-INF-0273", "MGL5-INF-0274",
        "MGL5-INF-0275", "MGL5-INF-0276", "MGL5-INF-0277",
        "MGL5-INF-0278", "MGL5-INF-0279", "MGL5-INF-0280",
    ) if re.fullmatch(pattern, case_id)}
    assert accepted == {spec["case_id"] for spec in CASES}

def test_http_independent_adjudicator_does_not_reuse_primary_oracle(monkeypatch):
    from metagente_luna_s3 import d06_http_oracle

    controls._build()
    case_id = "MGL5-INF-0272"
    item = controls.CONTROLS[case_id]["negative"]
    result = execute(
        item["capability_id"],
        item["arguments"],
        case_id,
        run_kind="NEGATIVE",
        control_metadata={"definition": "independence regression", "expected_behavior": item["expect"], "source": "test"},
    )
    monkeypatch.setattr(d06_http_oracle, "http_probe_oracle", lambda *_args: {"ok": False})
    assert _independent_control_accepts(item["expect"], result["observed"], result["lifecycle_status"]) is True

