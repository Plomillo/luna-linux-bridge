from metagente_luna_s3.d06_tcp_oracle import tcp_refused_oracle
from metagente_luna_s4 import controls
from metagente_luna_s4.d06_tcp_batch import CASES
from metagente_luna_s4.independent_validator import _independent_control_accepts
from metagente_luna_s4.runner import execute


def test_tcp_refused_three_stable_loopback_runs():
    assert len(CASES) == 1
    spec = CASES[0]
    snapshots = []
    for _ in range(3):
        result = execute(spec["capability_id"], spec["arguments"], spec["case_id"])
        assert result["result_status"] == "PASS", result
        assert result["oracle_result"]["ok"] is True
        assert result["observed"]["connect_error"] == "ECONNREFUSED"
        assert result["observed"]["loopback_only"] is True
        snapshots.append({k: result["observed"][k] for k in ("connected","connect_error","loopback_only","external_network_used","target")})
    assert snapshots[0] == snapshots[1] == snapshots[2]

def test_tcp_refused_negative_and_boundary_controls_are_independently_adjudicated():
    controls._build()
    for kind in ("negative", "boundary"):
        item = controls.CONTROLS["MGL5-INF-0265"][kind]
        result = execute(item["capability_id"], item["arguments"], "MGL5-INF-0265", run_kind=kind.upper(),
            control_metadata={"definition": f"{kind} TCP refusal control", "expected_behavior": item["expect"], "source": f"d06_tcp_batch.py:INF-0265:{kind}"})
        assert result["lifecycle_status"] == "EXECUTED"
        assert controls.accepts(item["expect"], result["observed"], result["lifecycle_status"])
        assert _independent_control_accepts(item["expect"], result["observed"], result["lifecycle_status"])

def test_tcp_oracle_rejects_non_loopback_and_identity_forgery():
    from metagente_luna_s3.d06_tcp_exec import tcp_refused_probe
    args = {"case_id":"MGL5-INF-0265","variant":"normal","fixture":{"timeout_seconds":0.2}}
    observed = tcp_refused_probe(**args)
    assert tcp_refused_oracle(args, observed)["ok"] is True
    assert tcp_refused_oracle(args, {**observed,"target":"198.51.100.1"})["ok"] is False
    assert tcp_refused_oracle(args, {**observed,"case_id":"MGL5-INF-0266"})["ok"] is False
