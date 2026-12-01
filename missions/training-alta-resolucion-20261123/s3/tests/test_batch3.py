from metagente_luna_s4.batch3 import run_all


def test_third_batch_meets_the_stated_results():
    rows = run_all()
    assert len(rows) == 15
    assert {row["execution_status"] for row in rows} == {"CRITERION_MET"}
    by_id = {row["case_id"]: row["observed"] for row in rows}
    assert by_id["MGL5-INF-0107"]["duplicates"] == [1, 2]
    assert by_id["MGL5-INF-0112"]["inorder"] == [1, 3, 6, 8, 10, 14]
    assert by_id["MGL5-INF-0125"]["value"] == 14
    assert by_id["MGL5-INF-0155"]["value"] == 9


def test_arithmetic_parser_rejects_malformed_syntax_and_consumes_all_tokens():
    from metagente_luna_s3.batch3_exec import arithmetic
    from metagente_luna_s3.batch3_oracle import stated_value

    valid = ["2+3*4", "(1+2)*3", "2*3+4"]
    expected = [14, 9, 10]
    for expression, value in zip(valid, expected, strict=True):
        observed = arithmetic(expression)
        assert observed == {"rejected": False, "value": value, "expression": expression}
        assert stated_value({"expression": expression}, observed)["ok"] is True

    invalid = ["2+*3", "(1+2*3", "2*3+", "2+3*4)", "2x+3", ""]
    for expression in invalid:
        observed = arithmetic(expression)
        assert observed["rejected"] is True
        assert observed["reason"] == "invalid expression"
        assert stated_value({"expression": expression}, observed)["ok"] is True
    assert by_id["MGL5-INF-0202"]["exit_code"] == 7
    assert by_id["MGL5-INF-0202"]["pid"] > 0
    assert by_id["MGL5-INF-0254"] == {"network": "192.0.2.128", "broadcast": "192.0.2.191"}
    assert by_id["MGL5-INF-0255"]["prefix"] == "2001:db8:abcd:12::/64"
    assert by_id["MGL5-INF-0608"]["norm"] == 13
    assert by_id["MGL5-INF-0763"]["value"] == 0.8
