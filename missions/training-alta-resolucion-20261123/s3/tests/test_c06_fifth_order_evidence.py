from condition_adapters_c06_c26 import _validate_c06_fifth_order_evidence

def test_c06_fifth_order_evidence_is_material_and_independently_reproducible():
    result = _validate_c06_fifth_order_evidence()
    assert result['verdict'] == 'PASS'
    assert result['case_count'] == 50
    assert result['attempt_count'] == 250
    assert result['evidence_file_count'] > 0
    assert all(x['verdict'] == 'PASS' for x in result['claims'].values())
