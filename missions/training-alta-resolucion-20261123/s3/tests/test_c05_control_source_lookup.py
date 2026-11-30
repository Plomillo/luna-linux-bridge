from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path

SCRIPT = Path(__file__).parents[1] / "scripts" / "build_c05_executable_plans.py"
SPEC = spec_from_file_location("build_c05_executable_plans_control_lookup", SCRIPT)
assert SPEC is not None and SPEC.loader is not None
COMPILER = module_from_spec(SPEC)
SPEC.loader.exec_module(COMPILER)


def test_control_catalog_lookup_accepts_python_whitespace_variants():
    lines = [
        '_add("MGL5-INF-0220","negative","d05_os_probe",{}, "expect")',
        '    _add( "MGL5-INF-0220" , "boundary" , "d05_os_probe", {}, "expect" )',
        '_add("MGL5-INF-0221", "negative", "d05_os_probe", {}, "expect")',
    ]
    assert COMPILER._find_control_catalog_line(lines, "MGL5-INF-0220", "negative") == 1
    assert COMPILER._find_control_catalog_line(lines, "MGL5-INF-0220", "boundary") == 2
    assert COMPILER._find_control_catalog_line(lines, "MGL5-INF-0220", "missing") is None
    dynamic = ['_add(case_id, kind, "d08_security_probe", arguments, expect)']
    assert COMPILER._find_control_catalog_line(dynamic, "MGL5-INF-0366", "negative", "d08_security_probe") == 1
