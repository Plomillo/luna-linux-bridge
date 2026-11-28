from metagente_luna_s3.evidence import verify_run, write_run
from metagente_luna_s4.d01_batch import assess_c05, run_all


def test_encoding_cases_meet_their_stated_criterion_on_three_runs():
    rows = run_all()
    assert len(rows) == 50
    assert {row["execution_status"] for row in rows} == {"CRITERION_MET"}
    by_id = {row["case_id"]: row["observed"] for row in rows}
    assert by_id["MGL5-INF-0001"]["recovered"] == "Luna-2026"
    assert by_id["MGL5-INF-0007"] == {"little_endian_hex": "0x04030201", "big_endian_hex": "0x01020304"}
    assert by_id["MGL5-INF-0010"]["signed"] == -1
    assert by_id["MGL5-INF-0011"]["bits_hex"] == "0x3fc00000"
    assert by_id["MGL5-INF-0030"]["same_expanded_name"] is True
    assert by_id["MGL5-INF-0034"]["schema_version"] == "1.1"
    assert by_id["MGL5-INF-0039"]["document"]["version"] == 2
    assert by_id["MGL5-INF-0040"]["unknown"] == {"extra": "future"}
    assert by_id["MGL5-INF-0019"]["preserved"] == "👨🏽‍🚀"
    assert by_id["MGL5-INF-0020"]["graphemes"] == 1
    assert by_id["MGL5-INF-0021"]["doubled_cr"] is False
    assert by_id["MGL5-INF-0022"]["cr_remaining"] is False
    assert by_id["MGL5-INF-0023"]["parsed"] == [["a,b", 'say "hello"'], ["x", "y"]]
    assert by_id["MGL5-INF-0024"]["records"] == 1
    assert by_id["MGL5-INF-0026"]["parsed"] == "ñandú"
    assert by_id["MGL5-INF-0027"]["duplicate_detected"] is True and by_id["MGL5-INF-0027"]["policy"] == "REJECT"
    assert by_id["MGL5-INF-0029"]["same"] is True
    assert by_id["MGL5-INF-0031"]["text"] == "<>&"
    assert by_id["MGL5-INF-0032"]["rejected"] is True
    assert by_id["MGL5-INF-0033"]["types"] == {"name": "str", "enabled": "bool", "count": "int", "items": "list"}
    assert by_id["MGL5-INF-0035"]["known_fields"] == {"1": 7} and by_id["MGL5-INF-0035"]["unknown_fields"] == [2]
    assert by_id["MGL5-INF-0036"]["length"] == 3
    assert by_id["MGL5-INF-0037"]["all_rejected"] is True
    assert by_id["MGL5-INF-0038"]["rejected"] is True
    assert [row["exact"] for row in by_id["MGL5-INF-0041"]["rows"]] == [True, False, False]
    assert by_id["MGL5-INF-0043"] == {"absent": True, "null": True, "empty": True}
    assert by_id["MGL5-INF-0044"]["match"] is True
    assert by_id["MGL5-INF-0045"]["corruption_detected"] is True
    assert by_id["MGL5-INF-0047"]["rejected"] is True
    assert by_id["MGL5-INF-0049"]["same_types"] is True
    assert by_id["MGL5-INF-0050"]["reproduced"] is True and by_id["MGL5-INF-0050"]["altered_changes"] is True
    assert by_id["MGL5-INF-0042"]["text"] == "0.10"
    assert by_id["MGL5-INF-0046"]["bytes_hex"] == "00ff"
    assert by_id["MGL5-INF-0048"]["digest_hex"] == "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad"
    gate = assess_c05(rows)
    assert gate["gate"] == "NOT_PASSED"
    assert gate["not_run"] == 950
    assert gate["counter"] == "4/26"


def test_one_encoding_result_is_stored_and_checked(tmp_path):
    row = next(item for item in run_all() if item["case_id"] == "MGL5-INF-0007")
    folder = write_run(tmp_path, "MGL5-INF-0007", "run-d01-r1", {
        "observed.json": row["observed"],
        "oracle.json": {"method": row["oracle_method"]},
        "result.json": {"execution_status": row["execution_status"], "c05_gate": "NOT_PASSED"},
    })
    assert verify_run(folder, tmp_path) == "EVIDENCE_VALIDATED"
