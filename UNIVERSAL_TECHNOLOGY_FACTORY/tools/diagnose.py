#!/usr/bin/env python3
"""Evidence-preserving log triage for UF. Read-only: never executes or edits targets."""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Iterable

PATTERNS: tuple[tuple[str, str, str], ...] = (
    ("python_traceback", "critical", r"^Traceback \(most recent call last\):"),
    ("fatal_exception", "critical", r"\b(segmentation fault|segfault|core dumped|fatal error|panic: )"),
    ("out_of_memory", "critical", r"\b(out of memory|oom-kill|killed process \d+|cannot allocate memory)\b"),
    ("test_failure", "error", r"\b(FAILED|FAILURES!|ERROR:|AssertionError|assertion failed)\b"),
    ("compile_error", "error", r"\b(error:|fatal error:|undefined reference|unresolved external|linker command failed)\b"),
    ("runtime_exception", "error", r"\b(exception|uncaught|unhandled rejection|runtimeerror|typeerror|valueerror|keyerror|indexerror)\b"),
    ("missing_dependency", "error", r"(ModuleNotFoundError|ImportError|No module named|command not found|cannot find -l)"),
    ("permission", "error", r"(Permission denied|EACCES|EPERM|Operation not permitted)"),
    ("network", "warning", r"(Connection refused|Connection timed out|Temporary failure in name resolution|Name or service not known|TLS handshake)"),
    ("resource_warning", "warning", r"\b(warning:|deprecated|resource temporarily unavailable)\b"),
)
SECRET_PATTERNS = (
    re.compile(r"(?i)(authorization\s*:\s*bearer\s+)[^\s]+"),
    re.compile(r"(?i)((?:api[_-]?key|token|password|secret)\s*[=:]\s*)[^\s,;]+"),
)


@dataclass(frozen=True)
class Finding:
    category: str
    severity: str
    source: str
    line: int
    evidence: str
    fingerprint: str
    hypothesis: str
    next_check: str


HINTS = {
    "python_traceback": ("Python exception propagated through the recorded call stack.", "Inspect the final exception line and the first project-owned frame; reproduce with the same input."),
    "fatal_exception": ("Process-level crash or fatal runtime condition.", "Preserve core dump and runtime/build metadata; reproduce under a debugger or sanitizer."),
    "out_of_memory": ("Memory exhaustion or allocator failure.", "Compare peak RSS/VRAM and limits; inspect allocation growth before increasing limits."),
    "test_failure": ("A test assertion or test case failed.", "Run the single failing test with verbose output; compare expected and actual values."),
    "compile_error": ("Compiler or linker rejected source or symbols.", "Capture compiler version, full command, target triple and the first diagnostic."),
    "runtime_exception": ("Unhandled application/runtime exception.", "Trace the originating frame and validate inputs, state and dependency versions."),
    "missing_dependency": ("Required module, library or executable was not found.", "Check environment, package lock, PATH and target architecture."),
    "permission": ("Filesystem or process permission denied an operation.", "Check effective user, ownership, mode bits, mount flags and sandbox policy."),
    "network": ("Network connection, DNS or TLS operation failed.", "Check endpoint, DNS, route, proxy, certificate chain and service health."),
    "resource_warning": ("Warning or resource pressure may precede a failure.", "Determine whether the warning correlates with the failing timestamp and workload."),
}


def redact(line: str) -> str:
    for pattern in SECRET_PATTERNS:
        line = pattern.sub(r"\1[REDACTED]", line)
    return line[:1000]


def classify(line: str) -> tuple[str, str] | None:
    for category, severity, pattern in PATTERNS:
        if re.search(pattern, line, re.IGNORECASE):
            return category, severity
    return None


def fingerprint(category: str, evidence: str) -> str:
    normalized = re.sub(r"0x[0-9a-fA-F]+|\b\d+\b", "#", evidence.lower())
    return hashlib.sha256(f"{category}:{normalized}".encode()).hexdigest()[:16]


def analyze_text(text: str, source: str = "<memory>") -> list[Finding]:
    findings: list[Finding] = []
    lines = text.splitlines()
    traceback_active = False
    for number, raw in enumerate(lines, 1):
        line = redact(raw.strip())
        if not line:
            continue
        if line.startswith("Traceback (most recent call last):"):
            traceback_active = True
            continue
        if traceback_active and (raw[:1].isspace() or line.startswith("File ")):
            continue
        if traceback_active and re.match(r"^[A-Za-z_][\w.]*(: .+)?$", line):
            match = ("python_traceback", "critical")
            traceback_active = False
        else:
            match = classify(line)
        if match is None:
            continue
        category, severity = match
        hypothesis, next_check = HINTS[category]
        findings.append(Finding(
            category=category, severity=severity, source=source, line=number,
            evidence=line, fingerprint=fingerprint(category, line),
            hypothesis=hypothesis, next_check=next_check,
        ))
    unique: dict[str, Finding] = {}
    for finding in findings:
        unique.setdefault(finding.fingerprint, finding)
    return list(unique.values())


def analyze_files(paths: Iterable[Path]) -> tuple[list[Finding], list[str]]:
    findings: list[Finding] = []
    errors: list[str] = []
    for path in paths:
        try:
            data = path.read_text(encoding="utf-8", errors="replace")
        except OSError as exc:
            errors.append(f"{path}: {exc}")
            continue
        findings.extend(analyze_text(data, str(path)))
    return findings, errors


def report(findings: list[Finding], errors: list[str]) -> dict:
    counts = {level: sum(f.severity == level for f in findings) for level in ("critical", "error", "warning")}
    return {
        "schema_version": "1.0", "tool": "UF diagnostic triage", "mode": "read_only",
        "summary": {"findings": len(findings), "by_severity": counts, "input_errors": len(errors)},
        "findings": [asdict(item) for item in findings], "input_errors": errors,
        "limitations": [
            "Heuristic log triage; findings are hypotheses, not proven root causes.",
            "No target code is executed, modified, repaired or certified.",
            "A clean report does not prove the absence of defects."
        ],
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("logs", nargs="+", type=Path, help="Text logs, test output or compiler output")
    parser.add_argument("--json", dest="json_path", type=Path, help="Write machine-readable report to this path")
    args = parser.parse_args(argv)
    findings, errors = analyze_files(args.logs)
    result = report(findings, errors)
    rendered = json.dumps(result, indent=2, ensure_ascii=False)
    if args.json_path:
        try:
            args.json_path.write_text(rendered + "\n", encoding="utf-8")
        except OSError as exc:
            print(f"Cannot write report: {exc}", file=sys.stderr)
            return 2
    print(f"UF DIAGNOSTIC: {len(findings)} finding(s); critical={result['summary']['by_severity']['critical']}, error={result['summary']['by_severity']['error']}, warning={result['summary']['by_severity']['warning']}")
    for item in findings:
        print(f"[{item.severity.upper()}] {item.source}:{item.line} {item.category}: {item.evidence}")
        print(f"  Hypothesis: {item.hypothesis}")
        print(f"  Next check: {item.next_check}")
    for error in errors:
        print(f"[INPUT ERROR] {error}")
    if args.json_path:
        print(f"JSON report: {args.json_path}")
    return 2 if errors else 0


if __name__ == "__main__":
    raise SystemExit(main())
