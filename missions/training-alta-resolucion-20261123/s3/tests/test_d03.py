from __future__ import annotations

from metagente_luna_s3.registry import EXECUTORS, ORACLES
from metagente_luna_s4.controls import CONTROLS, _build, accepts
from metagente_luna_s4.d03_batch import CASES
from metagente_luna_s4.runner import execute


def test_d03_normal_plans_match_independent_oracles_three_times():
    for spec in CASES:
        runs = [
            execute(spec["capability_id"], spec["arguments"], spec["case_id"])
            for _ in range(3)
        ]
        assert all(row["execution_status"] == "EXECUTED" for row in runs), (spec["case_id"], runs)
        assert runs[0]["observed"] == runs[1]["observed"] == runs[2]["observed"]
        assert all(row["oracle_result"]["ok"] is True for row in runs)


def test_d03_negative_and_boundary_controls_are_distinct_and_adjudicated():
    _build()
    for spec in CASES:
        controls = CONTROLS[spec["case_id"]]
        assert set(controls) == {"negative", "boundary"}
        assert controls["negative"]["arguments"] != controls["boundary"]["arguments"]
        for kind, item in controls.items():
            result = execute(
                item["capability_id"], item["arguments"], spec["case_id"],
                run_kind=kind.upper(),
                control_metadata={
                    "definition": f"{kind} control {item['expect']}",
                    "expected_behavior": f"accepts({item['expect']!r}, observed, lifecycle_status)",
                    "source": f"d03_batch.py:{spec['case_id']}:{kind}",
                },
            )
            assert result["execution_status"] in {"EXECUTED", "FAIL"}
            assert accepts(item["expect"], result["observed"], result["lifecycle_status"]), (
                spec["case_id"], kind, result
            )


def test_d03_registry_has_distinct_producer_and_oracle_modules():
    for spec in CASES:
        capability = spec["capability_id"]
        assert capability in EXECUTORS
        assert capability in ORACLES
        assert EXECUTORS[capability].__module__ != ORACLES[capability].__module__



def test_d03_engineering_cases_have_three_normal_runs_and_independent_controls():
    from metagente_luna_s4.d03_engineering_batch import CASES as ENGINEERING
    from metagente_luna_s4.independent_validator import _independent_control_accepts

    _build()
    assert len(ENGINEERING) == 19
    for spec in ENGINEERING:
        normal_runs = [
            execute(spec["capability_id"], spec["arguments"], spec["case_id"])
            for _ in range(3)
        ]
        assert all(row["execution_status"] == "EXECUTED" for row in normal_runs), (spec["case_id"], normal_runs)
        assert normal_runs[0]["observed"] == normal_runs[1]["observed"] == normal_runs[2]["observed"]
        assert all(row["oracle_result"]["ok"] is True for row in normal_runs), (spec["case_id"], normal_runs)
        controls = CONTROLS[spec["case_id"]]
        assert set(controls) == {"negative", "boundary"}
        assert controls["negative"]["arguments"] != spec["arguments"]
        assert controls["boundary"]["arguments"] != spec["arguments"]
        assert controls["negative"]["arguments"] != controls["boundary"]["arguments"]
        for kind, item in controls.items():
            run = execute(
                item["capability_id"], item["arguments"], spec["case_id"],
                run_kind=kind.upper(),
                control_metadata={
                    "definition": f"{kind} control {item['expect']}",
                    "expected_behavior": f"independent control expectation {item['expect']}",
                    "source": f"d03_engineering_batch.py:{spec['case_id']}:{kind}",
                },
            )
            assert run["execution_status"] in {"EXECUTED", "FAIL"}
            assert accepts(item["expect"], run["observed"], run["lifecycle_status"]), (spec["case_id"], kind, run)
            assert _independent_control_accepts(item["expect"], run["observed"], run["lifecycle_status"]), (
                spec["case_id"], kind, run
            )


def test_d03_engineering_registry_separates_producers_and_oracles():
    from metagente_luna_s3.registry import EXECUTORS, ORACLES
    from metagente_luna_s4.d03_engineering_batch import CASES as ENGINEERING

    for spec in ENGINEERING:
        capability = spec["capability_id"]
        assert capability in EXECUTORS
        assert capability in ORACLES
        assert EXECUTORS[capability].__module__ != ORACLES[capability].__module__


def test_d03_concurrency_and_fuzz_cases_preserve_source_counts_and_determinism():
    from metagente_luna_s3.d03_engineering_exec import (\n        deadlock_probe,\n        fuzz_parser,\n        producer_consumer,\n        race_counter,\n    )

    race = race_counter(8, 100, 100)
    assert race["all_exact"] is True
    assert race["totals"] == [800] * 100

    deadlock = deadlock_probe(0.02)
    assert deadlock["cycle_detected"] is True
    assert deadlock["timeout_prevented_permanent_wait"] is True
    assert sorted(deadlock["thread_outcomes"]) == ["thread-A:timeout", "thread-B:timeout"]

    queue_result = producer_consumer(10000, 1)
    assert queue_result["consumed"] == 10000
    assert queue_result["lost"] == queue_result["duplicates"] == 0

    first = fuzz_parser(10000, 148)
    second = fuzz_parser(10000, 148)
    assert first == second
    assert first["crashes"] == 0
