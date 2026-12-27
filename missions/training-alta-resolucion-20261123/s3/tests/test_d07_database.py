from __future__ import annotations
# ruff: noqa: I001

from metagente_luna_s3.d07_advanced_exec import advanced_database_probe
from metagente_luna_s3.d07_advanced_oracle import advanced_database_oracle
from metagente_luna_s3.d07_storage_exec import storage_probe
from metagente_luna_s3.d07_storage_oracle import storage_oracle
from metagente_luna_s3.d07_database_exec import database_probe
from metagente_luna_s3.d07_database_oracle import database_probe_oracle
from metagente_luna_s4.controls import CONTROLS, _build as build_controls, accepts
from metagente_luna_s4.runner import execute
from metagente_luna_s4.d07_database_batch import CASES
from metagente_luna_s4.independent_validator import _independent_control_accepts


_BASE_IDS = {
    "MGL5-INF-0301", "MGL5-INF-0302", "MGL5-INF-0303", "MGL5-INF-0304",
    "MGL5-INF-0305", "MGL5-INF-0306", "MGL5-INF-0307", "MGL5-INF-0309",
}
_ADVANCED_IDS = {f"MGL5-INF-{number:04d}" for number in range(310, 322)}
_STORAGE_IDS = {"MGL5-INF-0322", "MGL5-INF-0323", "MGL5-INF-0324", "MGL5-INF-0325", "MGL5-INF-0326", "MGL5-INF-0327", "MGL5-INF-0328", "MGL5-INF-0329", "MGL5-INF-0330", "MGL5-INF-0335", "MGL5-INF-0339"}
_BASE_CASES = [item for item in CASES if item["case_id"] in _BASE_IDS]
_ADVANCED_CASES = [item for item in CASES if item["case_id"] in _ADVANCED_IDS]
_STORAGE_CASES = [item for item in CASES if item["case_id"] in _STORAGE_IDS]



def _run_d07_controls(case_ids: set[str]) -> dict:
    build_controls()
    rows = {}
    for case_id in case_ids:
        record = {"controls": {}}
        for kind, item in CONTROLS[case_id].items():
            metadata = {
                "definition": f"{kind.upper()} control {item['expect']}",
                "expected_behavior": f"accepts({item['expect']!r}, observed, lifecycle_status) is true",
                "source": f"{__file__}:{case_id}:{kind}",
            }
            result = execute(
                item["capability_id"], item["arguments"], case_id,
                run_kind=kind.upper(), control_metadata=metadata,
            )
            record["controls"][kind] = {
                "execution_status": result["execution_status"],
                "observed": result["observed"],
                "accepted": accepts(item["expect"], result["observed"], result["lifecycle_status"]),
            }
        rows[case_id] = record
    return rows


def test_d07_database_family_has_eight_source_bound_normal_plans():
    assert {item["case_id"] for item in _BASE_CASES} == _BASE_IDS
    for item in _BASE_CASES:
        assert item["arguments"]["fixture"]["seed"] == int(item["case_id"][-4:])
        assert item["fixture_provenance"].startswith("SOURCE_AUTHORIZED_TYPED_FIXTURE")


def test_d07_database_normal_operations_match_independent_oracle_three_times():
    for item in _BASE_CASES:
        arguments = item["arguments"]
        observations = [database_probe(**arguments) for _ in range(3)]
        assert observations[0] == observations[1] == observations[2], item["case_id"]
        assert database_probe_oracle(arguments, observations[0])["ok"] is True, item["case_id"]


def test_d07_database_negative_and_boundary_controls_are_distinct_and_adjudicated():
    rows = _run_d07_controls(_BASE_IDS)
    for item in _BASE_CASES:
        case_id = item["case_id"]
        controls = rows[case_id]["controls"]
        assert set(controls) == {"negative", "boundary"}
        assert controls["negative"]["accepted"] is True, case_id
        assert controls["boundary"]["accepted"] is True, case_id
        for kind in ("negative", "boundary"):
            expect = CONTROLS[case_id][kind]["expect"]
            observed = controls[kind]["observed"]
            status = controls[kind]["execution_status"]
            assert accepts(expect, observed, status) is True
            assert _independent_control_accepts(expect, observed, status) is True
            assert _independent_control_accepts(expect, observed, "BLOCKED") is False


def test_d07_database_executor_rejects_unknown_case_and_wrong_seed():
    assert database_probe("MGL5-INF-0999", "normal", {"seed": 999})["rejected"] is True
    assert database_probe("MGL5-INF-0301", "normal", {"seed": 302})["rejected"] is True


def test_d07_advanced_family_has_twelve_source_bound_normal_plans():
    assert {item["case_id"] for item in _ADVANCED_CASES} == _ADVANCED_IDS
    for item in _ADVANCED_CASES:
        assert item["arguments"]["fixture"]["seed"] == int(item["case_id"][-4:])
        assert item["fixture_provenance"].startswith("SOURCE_")


def test_d07_advanced_query_index_and_transaction_cases_match_independent_oracles():
    for item in _ADVANCED_CASES:
        arguments = item["arguments"]
        observed = advanced_database_probe(**arguments)
        assert advanced_database_oracle(arguments, observed)["ok"] is True, item["case_id"]


def test_d07_advanced_negative_and_boundary_controls_are_independently_adjudicated():
    rows = _run_d07_controls(_ADVANCED_IDS)
    for item in _ADVANCED_CASES:
        case_id = item["case_id"]
        controls = rows[case_id]["controls"]
        assert set(controls) == {"negative", "boundary"}
        for kind in ("negative", "boundary"):
            expect = CONTROLS[case_id][kind]["expect"]
            observed = controls[kind]["observed"]
            status = controls[kind]["execution_status"]
            assert controls[kind]["accepted"] is True, case_id
            assert _independent_control_accepts(expect, observed, status) is True, case_id
            assert _independent_control_accepts(expect, observed, "BLOCKED") is False, case_id



def test_d07_storage_plans_are_source_bound_and_deterministic():
    assert {item["case_id"] for item in _STORAGE_CASES} == _STORAGE_IDS
    for item in _STORAGE_CASES:
        arguments = item["arguments"]
        first = storage_probe(**arguments)
        second = storage_probe(**arguments)
        assert first == second, item["case_id"]
        assert storage_oracle(arguments, first)["ok"] is True, item["case_id"]


def test_d07_storage_negative_and_boundary_controls_are_independently_adjudicated():
    rows = _run_d07_controls(_STORAGE_IDS)
    for item in _STORAGE_CASES:
        case_id = item["case_id"]
        controls = rows[case_id]["controls"]
        assert set(controls) == {"negative", "boundary"}
        for kind in ("negative", "boundary"):
            expect = CONTROLS[case_id][kind]["expect"]
            observed = controls[kind]["observed"]
            status = controls[kind]["execution_status"]
            assert controls[kind]["accepted"] is True, case_id
            assert accepts(expect, observed, status) is True
            assert _independent_control_accepts(expect, observed, status) is True
            assert _independent_control_accepts(expect, observed, "BLOCKED") is False


def test_d07_storage_executor_rejects_wrong_seed_and_unknown_case():
    assert storage_probe("MGL5-INF-0335", "normal", {"seed": 325})["rejected"] is True
    assert storage_probe("MGL5-INF-0999", "normal", {"seed": 999})["rejected"] is True



def test_d07_independent_adjudicator_does_not_reuse_primary_oracles(monkeypatch):
    from metagente_luna_s3 import d07_advanced_oracle, d07_database_oracle, d07_storage_oracle

    build_controls()
    samples = (
        ("MGL5-INF-0301", "d07-db-0301-negative", d07_database_oracle, "database_probe_oracle"),
        ("MGL5-INF-0310", "d07-adv-0310-negative", d07_advanced_oracle, "advanced_database_oracle"),
        ("MGL5-INF-0322", "d07-store-0322-negative", d07_storage_oracle, "storage_oracle"),
    )
    completed = []
    for case_id, expect, _module, _name in samples:
        item = CONTROLS[case_id]["negative"]
        result = execute(
            item["capability_id"],
            item["arguments"],
            case_id,
            run_kind="NEGATIVE",
            control_metadata={"definition": "independence regression", "expected_behavior": expect, "source": "test"},
        )
        completed.append((expect, result["observed"], result["lifecycle_status"]))
    for _case_id, _expect, module, name in samples:
        monkeypatch.setattr(module, name, lambda *_args: {"ok": False})
    for expect, observed, status in completed:
        assert _independent_control_accepts(expect, observed, status) is True

def test_d07_mvcc_single_row_boundary_and_independent_control_recomputation(monkeypatch):
    from metagente_luna_s3 import d07_storage_oracle
    from metagente_luna_s3.d07_storage_exec import storage_probe

    normal = storage_probe(
        "MGL5-INF-0327", "normal", {"seed": 327, "rows": [10, 20]}
    )
    negative = storage_probe(
        "MGL5-INF-0327", "negative", {"seed": 327, "rows": [10, 20]}
    )
    boundary = storage_probe(
        "MGL5-INF-0327", "boundary", {"seed": 327, "rows": [0]}
    )
    assert normal["before"] == normal["snapshot"] == [10, 20]
    assert normal["latest"] == [11, 21]
    assert negative["before"] == [10, 20]
    assert negative["snapshot"] == negative["latest"] == [11, 21]
    assert negative["snapshot_stable"] is False
    assert boundary["before"] == boundary["snapshot"] == [0]
    assert boundary["latest"] == [1]
    assert boundary["snapshot_stable"] is True
    assert boundary["latest_committed"] is True

    assert d07_storage_oracle.storage_oracle(
        {"case_id": "MGL5-INF-0327", "variant": "boundary", "fixture": {"seed": 327, "rows": [0]}},
        boundary,
    )["ok"] is True
    expect = "d07-store-0327-boundary"
    assert accepts(expect, boundary, "EXECUTED") is True
    assert _independent_control_accepts(expect, boundary, "EXECUTED") is True

    # The evidence validator must not reuse the primary storage oracle.
    monkeypatch.setattr(
        d07_storage_oracle,
        "storage_oracle",
        lambda *_args, **_kwargs: (_ for _ in ()).throw(AssertionError("shared oracle dependency")),
    )
    assert _independent_control_accepts(expect, boundary, "EXECUTED") is True
    assert _independent_control_accepts(
        expect, {**boundary, "latest_committed": False}, "EXECUTED"
    ) is False



def test_d07_reversible_migration_normal_negative_and_empty_boundary():
    from metagente_luna_s3.d07_storage_exec import storage_probe
    from metagente_luna_s3.d07_storage_oracle import storage_oracle
    from metagente_luna_s4.independent_validator import _independent_control_accepts

    variants = {
        "normal": {"seed": 330, "migration": "add_then_drop", "column": "lifecycle"},
        "negative": {"seed": 330},
        "boundary": {"seed": 330},
    }
    for variant, fixture in variants.items():
        args = {"case_id": "MGL5-INF-0330", "variant": variant, "fixture": fixture}
        observed = storage_probe(args["case_id"], variant, fixture)
        assert storage_oracle(args, observed)["ok"] is True
        if variant != "normal":
            expect = f"d07-store-0330-{variant}"
            assert accepts(expect, observed, "EXECUTED") is True
            assert _independent_control_accepts(expect, observed, "EXECUTED") is True
