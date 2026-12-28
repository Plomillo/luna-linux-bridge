from condition_adapters_c06_c26 import _acceptance_criteria

def test_c06_receipt_has_exact_acceptance_gate_criterion():
    condition, criteria = _acceptance_criteria("C06", "PASS")
    assert len(criteria) == 1
    assert criteria[0]["criterion_id"] == "CONTRACT_ACCEPTANCE:" + condition.acceptance_sha256
    assert criteria[0]["verdict"] == "PASS"
