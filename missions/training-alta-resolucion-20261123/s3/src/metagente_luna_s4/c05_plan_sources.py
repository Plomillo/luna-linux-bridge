"""Resolve literal or indexed source provenance for generated C05 controls."""
from __future__ import annotations

import re


def resolve_control_source(case_id: str, kind: str, lines: list[str]) -> dict:
    if kind not in {"negative", "boundary"}:
        raise ValueError(f"unsupported control kind: {kind}")
    literal = re.compile(
        rf"_add\(\s*['\"]{re.escape(case_id)}['\"]\s*,\s*['\"]{kind}['\"]\s*,"
    )
    for number, line in enumerate(lines, start=1):
        if literal.search(line):
            return {"source_kind": "EXPLICIT_ADD", "catalog_line": number}
    suffix = case_id[-4:]
    index_pattern = re.compile(
        rf"['\"]{re.escape(case_id)}:{kind}['\"]\s*:\s*['\"]d08-{suffix}-{kind}['\"]"
    )
    index_line = next((n for n, line in enumerate(lines, start=1) if index_pattern.search(line)), None)
    if index_line is None:
        raise ValueError(f"control source line missing: {case_id}:{kind}")
    branch_pattern = re.compile(rf"^\s*(?:if|elif)\s+case_id\s*==\s*['\"]{re.escape(case_id)}['\"]\s*:")
    branch_line = next((n for n, line in enumerate(lines, start=1) if branch_pattern.search(line)), None)
    generator_line = next((n for n, line in enumerate(lines, start=1) if line.strip() == "for spec in D08_SECURITY:"), None)
    emission_line = next((n for n, line in enumerate(lines, start=1) if line.strip() == 'for kind, data in (("negative", negative), ("boundary", boundary)):'), None)
    if None in (branch_line, generator_line, emission_line):
        raise ValueError(f"D08 generated-control provenance incomplete: {case_id}:{kind}")
    return {
        "source_kind": "D08_CONTROL_SOURCE_INDEX",
        "catalog_line": index_line,
        "case_branch_line": branch_line,
        "generator_line": generator_line,
        "emission_line": emission_line,
    }
