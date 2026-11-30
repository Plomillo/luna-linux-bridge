from scripts.build_c05_executable_plans import _find_control_catalog_line


def test_control_catalog_lookup_accepts_python_whitespace_variants():
    lines = [
        '_add("MGL5-INF-0220","negative","d05_os_probe",{}, "expect")',
        '    _add( "MGL5-INF-0220" , "boundary" , "d05_os_probe", {}, "expect" )',
        '_add("MGL5-INF-0221", "negative", "d05_os_probe", {}, "expect")',
    ]
    assert _find_control_catalog_line(lines, "MGL5-INF-0220", "negative") == 1
    assert _find_control_catalog_line(lines, "MGL5-INF-0220", "boundary") == 2
    assert _find_control_catalog_line(lines, "MGL5-INF-0220", "missing") is None
