from __future__ import annotations

from metagente_luna_s3.d07_database_exec import database_probe
from metagente_luna_s3.d07_database_oracle import database_probe_oracle
from metagente_luna_s3.d07_advanced_exec import advanced_database_probe
from metagente_luna_s3.d07_advanced_oracle import advanced_database_oracle
from metagente_luna_s4.controls import CONTROLS, accepts, run_controls
from metagente_luna_s4.d07_database_batch import CASES
from metagente_luna_s4.independent_validator import _independent_control_accepts


def test_d07_database_family_has_eight_source_bound_normal_plans():
    assert {item["case_id"] for item in CASES if item["case_id"] in {\n        "MGL5-INF-0301", "MGL5-INF-0302", "MGL5-INF-0303", "MGL5-INF-0304",\n        "MGL5-INF-0305", "MGL5-INF-0306", "MGL5-INF-0307", "MGL5-INF-0309",\n    }} == {
        "MGL5-INF-0301", "MGL5-INF-0302", "MGL5-INF-0303", "MGL5-INF-0304",
        "MGL5-INF-0305", "MGL5-INF-0306", "MGL5-INF-0307", "MGL5-INF-0309",
    }
    for item in CASES:
        assert item["arguments"]["fixture"]["seed"] == int(item["case_id"][-4:])
        assert item["fixture_provenance"].startswith("SOURCE_AUTHORIZED_TYPED_FIXTURE")


def test_d07_database_normal_operations_match_independent_oracle_three_times():
    for item in CASES:
        arguments = item["arguments"]
        observations = [database_probe(**arguments) for _ in range(3)]
        assert observations[0] == observations[1] == observations[2], item["case_id"]
        assert database_probe_oracle(arguments, observations[0])["ok"] is True, item["case_id"]


def test_d07_database_negative_and_boundary_controls_are_distinct_and_adjudicated():
    rows = {row["case_id"]: row for row in run_controls()}
    for item in CASES:
        case_id = item["case_id"]
        controls = rows[case_id]["controls"]
        assert set(controls) == {"negative", "boundary"}
        assert controls["negative"]["accepted"] is True, case_id
        assert controls["boundary"]["accepted"] is True, case_id
        for kind in ("negative", "boundary"):
            expect = CONTROLS[case_id][kind]["expect"]
            assert accepts(expect, controls[kind]["observed"], controls[kind]["execution_status"]) is True
            assert _independent_control_accepts(expect, controls[kind]["observed"], controls[kind]["execution_status"]) is True
            assert _independent_control_accepts(expect, controls[kind]["observed"], "BLOCKED") is False


def test_d07_database_executor_rejects_unknown_case_and_wrong_seed():
    assert database_probe("MGL5-INF-0310", "normal", {"seed": 310})["rejected"] is True
    assert database_probe("MGL5-INF-0301", "normal", {"seed": 302})["rejected"] is True


def test_d07_advanced_query_index_and_transaction_cases_have_independent_oracles():
    advanced = [item for item in CASES if item["case_id"] in {
        f"MGL5-INF-{number:04d}" for number in range(310, 322)
    }]
    assert len(advanced) == 12
    for item in advanced:
        arguments = item["arguments"]
        observed = advanced_database_probe(**arguments)
        assert advanced_database_oracle(arguments, observed)["ok"] is True, item["case_id"]


def test_d07_advanced_negative_and_boundary_controls_are_independently_adjudicated():
    rows = {row["case_id"]: row for row in run_controls()}
    for number in range(310, 322):
        case_id = f"MGL5-INF-{number:04d}"
        controls = rows[case_id]["controls"]
        assert set(controls) == {"negative", "boundary"}
        for kind in ("negative", "boundary"):
            expect = CONTROLS[case_id][kind]["expect"]
            observed = controls[kind]["observed"]
            status = controls[kind]["execution_status"]
            assert controls[kind]["accepted"] is True, case_id
            assert _independent_control_accepts(expect, observed, status) is True, case_id
            assert _independent_control_accepts(expect, observed, "BLOCKED") is False, case_id
