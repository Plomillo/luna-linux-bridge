import json
import subprocess
import sys
from pathlib import Path


def test_teo_builder_denies_before_writing_dossiers():
    root = Path(__file__).resolve().parents[1]
    script = root / "scripts" / "build_c05_teo_dossiers.py"
    source = script.read_text(encoding="utf-8")
    assert "d11_orchestration" not in source
    assert "orchestration_probe" not in source
    before = {path.name for path in (root / "reports").glob("C05_TEO_DOSSIERS*")}
    completed = subprocess.run(
        [sys.executable, str(script)],
        check=False,
        capture_output=True,
        text=True,
    )
    assert completed.returncode == 2
    denial = json.loads(completed.stdout)
    assert denial["incident_id"] == "TEO-REMATERIALIZATION-20261202"
    assert denial["decision"] == "DENIED"
    assert denial["executor_invoked"] is False
    assert denial["dossiers_written"] is False
    assert denial["historical_mutation"] is False
    after = {path.name for path in (root / "reports").glob("C05_TEO_DOSSIERS*")}
    assert after == before
