from pathlib import Path
from condition_adapters_c06_c26 import _adjudicate_condition

def test_c06_receipt_has_exact_acceptance_gate_criterion():
    receipt = _adjudicate_condition("C06", Path("/var/lib/custosz/reports/C06_EXECUTION_20261227_V3"))
    criteria = receipt["criteria_results"]
    assert receipt["verdict"] == "PASS"
    assert len(criteria) == 1
    assert criteria[0]["criterion_id"].startswith("CONTRACT_ACCEPTANCE:")
    assert criteria[0]["verdict"] == "PASS"
