from metagente_luna_s3.batch4_exec import acf_series, confined, cosine_set, pearson, run_operation
from metagente_luna_s4.batch4 import PAIRS, run_all


def test_fourth_batch_meets_the_stated_results():
    rows = run_all()
    assert len(rows) == 9
    assert {row["execution_status"] for row in rows} == {"CRITERION_MET"}, [(row["case_id"], row["execution_status"], row.get("observed"), row.get("stderr")) for row in rows]
    by_id = {row["case_id"]: row["observed"] for row in rows}
    assert by_id["MGL5-INF-0142"]["blocked"] is True
    assert by_id["MGL5-INF-0142"]["bytes_read"] == 0
    assert by_id["MGL5-INF-0142"]["reason"] == "parent-segment"
    assert by_id["MGL5-INF-0411"] == {"rejected": False, "values": [1.0, 0.0, -1.0]}
    assert by_id["MGL5-INF-0555"]["completed"] == 100
    assert by_id["MGL5-INF-0555"]["ids"] == list(range(100))
    assert by_id["MGL5-INF-0561"]["statuses"].count(200) == 99
    assert by_id["MGL5-INF-0561"]["statuses"].count(500) == 1
    assert by_id["MGL5-INF-0620"]["method"] == "trapezoidal"
    assert by_id["MGL5-INF-0620"]["weights"] == [1, 2, 2, 2, 1]
    assert by_id["MGL5-INF-0621"]["method"] == "simpson"
    assert by_id["MGL5-INF-0621"]["weights"] == [1, 4, 2, 4, 1]
    assert abs(by_id["MGL5-INF-0626"]["value"] - 1) < 1e-9
    assert abs(by_id["MGL5-INF-0627"]["value"] + 1) < 1e-9
    assert by_id["MGL5-INF-0633"]["lags"][0] == 1
    assert len(by_id["MGL5-INF-0633"]["lags"]) == 4


def test_download_rules_do_not_open_an_outside_target():
    inside = confined("allowed.txt")
    assert inside["blocked"] is False and inside["bytes_read"] == len(b"payload")
    linked = confined("inside-link")
    assert linked["reason"] == "internal-link" and linked["bytes_read"] == len(b"payload")
    assert confined("escape")["reason"] == "symlink-escapes"
    assert confined("nest/out")["reason"] == "symlink-escapes"
    assert confined("/etc/passwd")["reason"] == "absolute-or-nul"
    assert confined("missing.txt")["reason"] == "missing"
    assert confined("escape")["bytes_read"] == 0


def test_failed_token_is_not_a_successful_operation():
    assert run_operation("bad")["ok"] is False
    assert pearson([1], [1])["error"] == "invalid-sample"
    assert pearson([1, 1], [2, 2])["error"] == "zero-variance"
    assert acf_series([1])["error"] == "too-short"
    assert acf_series([2, 2, 2])["error"] == "zero-variance"
    lags = acf_series([1, 2, 3, 4])["lags"]
    assert abs(lags[1] - 0.25) < 1e-9
    assert abs(lags[2] + 0.3) < 1e-9
    assert abs(lags[3] + 0.45) < 1e-9


def test_cosine_capability_rejects_zero_vectors_and_malformed_shapes_fail_closed():
    assert cosine_set([[[0, 0], [1, 0]]]) == {
        "rejected": True,
        "reason": "zero-vector",
    }
    assert cosine_set([[[1, 0], [1]]]) == {
        "rejected": True,
        "reason": "invalid-vector-shape",
    }
    assert cosine_set([[[True, 0], [1, 0]]]) == {
        "rejected": True,
        "reason": "invalid-vector-value",
    }
    assert cosine_set([[[float("nan"), 0], [1, 0]]]) == {
        "rejected": True,
        "reason": "invalid-vector-value",
    }


def test_cosine_control_expectations_are_adversarial_and_fail_closed():
    from metagente_luna_s4.controls import accepts

    opposite = {"rejected": False, "values": [-1.0]}
    orthogonal = {"rejected": False, "values": [0.0]}
    assert accepts("cosine-opposite", opposite, "EXECUTED") is True
    assert accepts("cosine-orthogonal", orthogonal, "EXECUTED") is True
    assert accepts("cosine-opposite", {"rejected": False, "values": [0.0]}, "EXECUTED") is False
    assert accepts("cosine-orthogonal", {"rejected": True, "values": [0.0]}, "EXECUTED") is False
    assert accepts("cosine-opposite", opposite, "BLOCKED") is False


def test_cosine_normal_oracle_rejects_incomplete_or_invalid_payloads():
    from metagente_luna_s3.batch4_oracle import axis_cosines

    observed = cosine_set(PAIRS)
    assert axis_cosines({"pairs": PAIRS}, observed)["ok"] is True
    assert axis_cosines(
        {"pairs": PAIRS}, {"rejected": False, "values": [1.0, 0.0]}
    )["ok"] is False
    assert axis_cosines(
        {"pairs": PAIRS}, {"rejected": True, "values": [1.0, 0.0, -1.0]}
    )["ok"] is False
    assert axis_cosines(
        {"pairs": PAIRS}, {"rejected": False, "values": [1.0, True, -1.0]}
    )["ok"] is False
