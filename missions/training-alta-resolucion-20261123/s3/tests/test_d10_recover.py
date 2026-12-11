from metagente_luna_s3.d10_recover_oracle import recover_probe_oracle
from metagente_luna_s4 import controls
from metagente_luna_s4.d10_recover_batch import BOUNDARY, CASES, NEGATIVE
from metagente_luna_s4.independent_validator import _independent_control_accepts
from metagente_luna_s4.runner import execute

_IDS = (459, 463, 464, 465, 466, 468, 469)


def test_seven_recover_cases_have_stable_normal_results():
    assert len(CASES) == 7
    assert [item["case_id"] for item in CASES] == [f"MGL5-INF-{number:04d}" for number in _IDS]
    for spec in CASES:
        snapshots = []
        for _ in range(3):
            result = execute(spec["capability_id"], spec["arguments"], spec["case_id"])
            assert result["result_status"] == "PASS", result
            assert result["oracle_result"]["ok"] is True
            assert result["observed"]["network_used"] is False
            assert result["observed"]["sleep_used"] is False
            assert result["observed"]["git_used"] is True
            snapshots.append(result["observed"])
        assert snapshots[0] == snapshots[1] == snapshots[2]
        assert recover_probe_oracle(spec["arguments"], snapshots[0])["ok"] is True


def test_recover_negative_and_boundary_controls_are_independently_adjudicated():
    controls._build()
    for spec in CASES:
        case_id = spec["case_id"]
        number = int(case_id.rsplit("-", 1)[-1])
        payload = {key: value for key, value in spec["arguments"]["fixture"].items() if key != "seed"}
        assert NEGATIVE[number] != payload
        assert BOUNDARY[number] != payload
        assert NEGATIVE[number] != BOUNDARY[number]
        for kind in ("negative", "boundary"):
            item = controls.CONTROLS[case_id][kind]
            assert item["arguments"] != spec["arguments"]
            result = execute(
                item["capability_id"],
                item["arguments"],
                case_id,
                run_kind=kind.upper(),
                control_metadata={
                    "definition": f"{kind} recover control",
                    "expected_behavior": item["expect"],
                    "source": f"d10_recover_batch.py:{case_id}:{kind}",
                },
            )
            assert result["lifecycle_status"] == "EXECUTED", result
            assert result["oracle_result"]["ok"] is True
            assert controls.accepts(item["expect"], result["observed"], result["lifecycle_status"])
            assert _independent_control_accepts(item["expect"], result["observed"], result["lifecycle_status"])
            assert controls.accepts(item["expect"], result["observed"], "NOT_RUN") is False
