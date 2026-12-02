from __future__ import annotations

from metagente_luna_s3.d14_adaptive_exec2 import EXECUTORS
from metagente_luna_s3.d14_adaptive_oracle2 import ORACLES
from metagente_luna_s3.registry import REGISTRY
from metagente_luna_s4.controls import CONTROLS, _build, accepts
from metagente_luna_s4.d14_adaptive_batch2 import CASES2
from metagente_luna_s4.independent_validator import _independent_control_accepts


def test_d14_second_ten_normal_plans_pass_independent_oracles():
    for spec in CASES2:
        result = EXECUTORS[spec["capability_id"]](**spec["arguments"])
        verdict = ORACLES[REGISTRY[spec["capability_id"]].oracle_id](spec["arguments"], result)
        assert verdict["ok"], (spec["case_id"], result, verdict)


def test_d14_second_ten_controls_are_accepted_by_both_adjudicators():
    _build()
    for spec in CASES2:
        for kind in ("negative", "boundary"):
            item = CONTROLS[spec["case_id"]][kind]
            result = EXECUTORS[item["capability_id"]](**item["arguments"])
            status = "FAIL" if result.get("rejected") else "EXECUTED"
            assert accepts(item["expect"], result, status), (spec["case_id"], kind, result)
            assert _independent_control_accepts(item["expect"], result, status), (spec["case_id"], kind, result)
