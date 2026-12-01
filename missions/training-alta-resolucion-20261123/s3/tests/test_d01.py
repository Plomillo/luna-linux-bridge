from metagente_luna_s3.evidence import verify_run, write_run
from metagente_luna_s4.d01_batch import assess_c05, run_all


def test_encoding_cases_meet_their_stated_criterion_on_three_runs():
    rows = run_all()
    assert len(rows) == 21
    assert {row["execution_status"] for row in rows} == {"CRITERION_MET"}
    by_id = {row["case_id"]: row["observed"] for row in rows}
    assert by_id["MGL5-INF-0001"]["recovered"] == "Luna-2026"
    assert by_id["MGL5-INF-0007"] == {"little_endian_hex": "0x04030201", "big_endian_hex": "0x01020304"}
    assert by_id["MGL5-INF-0010"]["signed"] == -1
    assert by_id["MGL5-INF-0011"]["bits_hex"] == "0x3fc00000"
    assert by_id["MGL5-INF-0013"] == {
        "is_nan": True, "equals_itself": False, "ordinary": False,
        "sign_negative": False, "serialization_rejected": True, "serialized": None,
    }
    assert by_id["MGL5-INF-0014"]["output_format"] == "inf -inf"
    assert by_id["MGL5-INF-0014"]["positive_is_infinite"] is True
    assert by_id["MGL5-INF-0014"]["negative_is_infinite"] is True
    assert by_id["MGL5-INF-0015"]["float32_bits_hex"] == "00000001"
    assert by_id["MGL5-INF-0015"]["is_subnormal"] is True
    assert all(row["fixture_provenance"] == "SYNTHETIC_MINIMAL" for row in rows if row["case_id"] in {"MGL5-INF-0013", "MGL5-INF-0014", "MGL5-INF-0015"})
    assert by_id["MGL5-INF-0048"]["digest_hex"] == "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad"
    gate = assess_c05(rows)
    assert gate["gate"] == "NOT_PASSED"
    assert gate["not_run"] == 979
    assert gate["counter"] == "4/26"


def test_ieee_capabilities_require_typed_value_kinds_and_fail_closed():
    from metagente_luna_s4.runner import execute

    invalid = [
        ("nan_policy", {}),
        ("nan_policy", {"value_kind": "ordinary"}),
        ("inf_policy", {"value_kind": "infinity"}),
        ("subnormal_f32", {"value_kind": "tiny"}),
    ]
    for capability, arguments in invalid:
        result = execute(capability, arguments, "MGL5-INF-0013")
        assert result["execution_status"] == "REJECTED"
        assert result["observed"] is None

    assert execute("nan_policy", {"value_kind": "finite"}, "MGL5-INF-0013")["oracle_result"]["ok"] is True
    assert execute("inf_policy", {"value_kind": "negative"}, "MGL5-INF-0014")["oracle_result"]["ok"] is True
    assert execute("subnormal_f32", {"value_kind": "smallest-normal"}, "MGL5-INF-0015")["oracle_result"]["ok"] is True


def test_one_encoding_result_is_stored_and_checked(tmp_path):
    row = next(item for item in run_all() if item["case_id"] == "MGL5-INF-0007")
    folder = write_run(tmp_path, "MGL5-INF-0007", "run-d01-r1", {
        "observed.json": row["observed"],
        "oracle.json": {"method": row["oracle_method"]},
        "result.json": {"execution_status": row["execution_status"], "c05_gate": "NOT_PASSED"},
    })
    assert verify_run(folder, tmp_path) == "EVIDENCE_VALIDATED"
