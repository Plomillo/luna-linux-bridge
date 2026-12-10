from metagente_luna_s3.d08_policy_oracle import policy_probe_oracle
from metagente_luna_s4 import controls
from metagente_luna_s4.d08_policy_batch import CASES
from metagente_luna_s4.independent_validator import _independent_control_accepts
from metagente_luna_s4.runner import execute

_IDS = (379, 380, 384, 385, 388, 393, 396, 398)


def test_eight_policy_cases_have_stable_normal_results():
    assert len(CASES) == 8
    assert [item["case_id"] for item in CASES] == [f"MGL5-INF-{number:04d}" for number in _IDS]
    for spec in CASES:
        snapshots = []
        for _ in range(3):
            result = execute(spec["capability_id"], spec["arguments"], spec["case_id"])
            assert result["result_status"] == "PASS", result
            assert result["oracle_result"]["ok"] is True
            assert result["observed"]["network_used"] is False
            assert result["observed"]["sleep_used"] is False
            snapshots.append(result["observed"])
        assert snapshots[0] == snapshots[1] == snapshots[2]
        assert policy_probe_oracle(spec["arguments"], snapshots[0])["ok"] is True


def test_policy_negative_and_boundary_controls_are_independently_adjudicated():
    controls._build()
    for spec in CASES:
        case_id = spec["case_id"]
        for kind in ("negative", "boundary"):
            item = controls.CONTROLS[case_id][kind]
            assert item["arguments"] != spec["arguments"]
            result = execute(
                item["capability_id"],
                item["arguments"],
                case_id,
                run_kind=kind.upper(),
                control_metadata={
                    "definition": f"{kind} policy control",
                    "expected_behavior": item["expect"],
                    "source": f"d08_policy_batch.py:{case_id}:{kind}",
                },
            )
            assert result["lifecycle_status"] == "EXECUTED", result
            assert result["oracle_result"]["ok"] is True
            assert controls.accepts(item["expect"], result["observed"], result["lifecycle_status"])
            assert _independent_control_accepts(item["expect"], result["observed"], result["lifecycle_status"])
            assert controls.accepts(item["expect"], result["observed"], "NOT_RUN") is False
