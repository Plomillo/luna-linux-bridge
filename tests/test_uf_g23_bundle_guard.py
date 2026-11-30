from __future__ import annotations

import re
import textwrap
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
WORKFLOW = ROOT / ".github" / "workflows" / "uf-independent-certification.yml"


def test_g23_bundle_unpack_heredoc_compiles_and_rejects_backslash_paths():
    source = WORKFLOW.read_text(encoding="utf-8")
    start = source.index("- name: Safely unpack the evidence bundle as data")
    end = source.index("- name: Bind candidate to the completed producer run", start)
    section = source[start:end]
    match = re.search(r"<<'PY'\n(?P<script>.*?)\n\s+PY(?:\n|$)", section, re.DOTALL)
    assert match is not None, "G23 bundle-unpack Python heredoc must exist"

    script = textwrap.dedent(match.group("script"))
    compile(script, "g23_bundle_unpack.py", "exec")
    assert "chr(92) in item.filename" in script
