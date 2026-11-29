"""F09 bounded Python/configuration static security scan with SARIF evidence."""
from __future__ import annotations

import ast
import hashlib
import json
import os
import re
import tempfile
from pathlib import Path
from typing import Any


class SecurityPipelineError(ValueError):
    """Raised when a security scan request is invalid or outside its bounds."""


_EXTENSIONS = {".py", ".json", ".toml", ".yaml", ".yml", ".env", ".ini", ".cfg", ".conf", ".txt", ".md", ".sh", ".ps1"}
_RULES = {
    "UF001_DYNAMIC_EXECUTION": ("error", "Dynamic code execution primitive detected"),
    "UF002_SHELL_EXECUTION": ("error", "Shell or process execution primitive detected"),
    "UF003_UNSAFE_DESERIALIZATION": ("error", "Potentially unsafe deserialization primitive detected"),
    "UF004_HARDCODED_SECRET": ("error", "Potential hard-coded credential or private key detected"),
    "UF005_NETWORK_CALL": ("warning", "Direct network access primitive detected"),
    "UF006_PYTHON_SYNTAX": ("warning", "Python source could not be parsed"),
}


def _canonical(value: Any) -> bytes:
    return json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(",", ":"), allow_nan=False).encode("utf-8")


def _atomic_write(path: Path, data: bytes) -> None:
    cursor = path.parent
    while cursor != cursor.parent:
        if cursor.exists() and cursor.is_symlink():
            raise SecurityPipelineError(f"refusing symlinked output directory: {cursor}")
        if (cursor / "project.manifest.json").is_file():
            break
        cursor = cursor.parent
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.is_symlink():
        raise SecurityPipelineError(f"refusing to replace symbolic link: {path}")
    fd, temporary = tempfile.mkstemp(prefix=".uf-security-", dir=path.parent)
    try:
        with os.fdopen(fd, "wb") as stream:
            stream.write(data)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, path)
    except Exception:
        try:
            os.unlink(temporary)
        except FileNotFoundError:
            pass
        raise


def _call_name(node: ast.AST) -> str:
    parts = []
    while isinstance(node, ast.Attribute):
        parts.append(node.attr)
        node = node.value
    if isinstance(node, ast.Name):
        parts.append(node.id)
    return ".".join(reversed(parts))


def _scan_python(path: str, text: str) -> list[dict[str, Any]]:
    findings: list[dict[str, Any]] = []
    try:
        tree = ast.parse(text, filename=path)
    except SyntaxError as exc:
        findings.append({
            "ruleId": "UF006_PYTHON_SYNTAX", "level": "warning",
            "message": f"Python syntax error: {exc.msg}",
            "path": path, "line": int(exc.lineno or 1), "evidence_sha256": hashlib.sha256(text.encode("utf-8")).hexdigest(),
        })
        return findings
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call):
            continue
        name = _call_name(node.func)
        rule = None
        level = "warning"
        if name in {"eval", "exec", "compile", "__import__"}:
            rule, level = "UF001_DYNAMIC_EXECUTION", "error"
        elif name in {"os.system", "os.popen", "subprocess.run", "subprocess.call", "subprocess.Popen", "subprocess.check_call", "subprocess.check_output"}:
            rule, level = "UF002_SHELL_EXECUTION", "error"
            if any(keyword.arg == "shell" and isinstance(keyword.value, ast.Constant) and keyword.value.value is True for keyword in node.keywords):
                level = "error"
        elif name in {"pickle.load", "pickle.loads", "marshal.loads", "yaml.load"}:
            rule, level = "UF003_UNSAFE_DESERIALIZATION", "error"
        elif name in {"requests.get", "requests.post", "requests.put", "requests.request", "urllib.request.urlopen", "httpx.get", "httpx.post"}:
            rule, level = "UF005_NETWORK_CALL", "warning"
        if rule:
            findings.append({
                "ruleId": rule, "level": level,
                "message": f"{_RULES[rule][1]} ({name})",
                "path": path, "line": int(getattr(node, "lineno", 1)),
                "evidence_sha256": hashlib.sha256(name.encode("utf-8")).hexdigest(),
            })
    return findings


_SECRET_PATTERNS = [
    re.compile(r"(?i)(?:api[_-]?key|access[_-]?token|secret|password)\s*[:=]\s*['\"][^'\"\s]{8,}['\"]"),
    re.compile(r"\bAKIA[0-9A-Z]{16}\b"),
    re.compile(r"\bgh[pousr]_[A-Za-z0-9]{20,}\b"),
    re.compile(r"\bsk-[A-Za-z0-9]{24,}\b"),
    re.compile(r"-----BEGIN (?:RSA |EC )?PRIVATE KEY-----"),
    re.compile(r"(?i)\bBearer\s+[A-Za-z0-9._-]{16,}"),
]


def scan_f09_workspace(workspace: Path, source_root: Path, authorization: dict[str, Any]) -> dict[str, Any]:
    """Scan bounded source/configuration trees; no source code or binaries are executed."""
    root = workspace.expanduser().resolve()
    manifest_path = root / "project.manifest.json"
    if not root.is_dir() or not manifest_path.is_file() or manifest_path.is_symlink():
        raise SecurityPipelineError("F09 workspace or regular project manifest is missing")
    try:
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise SecurityPipelineError("F09 project manifest is unreadable") from exc
    if (not isinstance(manifest, dict) or manifest.get("factory_adapter") != "family-template-v1"
            or manifest.get("product_families") != ["F09"] or manifest.get("execution_authorized") is not False):
        raise SecurityPipelineError("scanner requires an execution-locked F09 workspace")
    mission_id = manifest.get("project_id")
    expected = {"approved", "mission_id", "operation", "engine_ids", "authorization_id"}
    if (not isinstance(authorization, dict) or set(authorization) != expected
            or authorization.get("approved") is not True
            or authorization.get("mission_id") != mission_id
            or authorization.get("operation") != "STATIC_SECURITY_SCAN"
            or authorization.get("engine_ids") != ["M15"]
            or not isinstance(authorization.get("authorization_id"), str)
            or not authorization["authorization_id"].strip()
            or len(authorization["authorization_id"]) > 128):
        raise SecurityPipelineError("authorization must bind STATIC_SECURITY_SCAN to M15 and this mission")

    requested_source = source_root.expanduser()
    if requested_source.is_symlink():
        raise SecurityPipelineError("scan source root must not be a symbolic link")
    source = requested_source.resolve()
    if not source.is_dir():
        raise SecurityPipelineError("scan source must be a directory")
    paths = sorted(source.rglob("*"), key=lambda item: item.as_posix())
    if any(item.is_symlink() for item in paths):
        raise SecurityPipelineError("symlinks are prohibited in scanned source trees")
    files = [item for item in paths if item.is_file() and item.suffix.lower() in _EXTENSIONS]
    if not files or len(files) > 200:
        raise SecurityPipelineError("scan requires 1..200 supported source/configuration files")
    total = sum(item.stat().st_size for item in files)
    if total > 10_000_000:
        raise SecurityPipelineError("scan input exceeds 10 MB")
    findings: list[dict[str, Any]] = []
    inventory = []
    for file_path in files:
        raw = file_path.read_bytes()
        try:
            text = raw.decode("utf-8")
        except UnicodeDecodeError:
            continue
        relative = file_path.relative_to(source).as_posix()
        digest = hashlib.sha256(raw).hexdigest()
        inventory.append({"path": relative, "size_bytes": len(raw), "sha256": digest})
        if file_path.suffix.lower() == ".py":
            findings.extend(_scan_python(relative, text))
        for line_number, line in enumerate(text.splitlines(), start=1):
            for pattern in _SECRET_PATTERNS:
                match = pattern.search(line)
                if match:
                    findings.append({
                        "ruleId": "UF004_HARDCODED_SECRET", "level": "error",
                        "message": "Potential credential matched; secret content is intentionally redacted",
                        "path": relative, "line": line_number,
                        "evidence_sha256": hashlib.sha256(match.group(0).encode("utf-8")).hexdigest(),
                    })
                    break

    from runtime.engine_execution import execute_engine, EngineExecutionError
    try:
        threat_receipt = execute_engine("M15", mission_id, {
            "assets": [item["path"] for item in inventory],
            "trust_boundaries": ["mission workspace", "user-supplied source tree", "external dependency and network boundary"],
        }, {
            "approved": True, "mission_id": mission_id, "engine_ids": ["M15"],
            "authorization_id": authorization["authorization_id"],
        })
    except EngineExecutionError as exc:
        raise SecurityPipelineError(f"M15 threat pre-screen failed: {exc}") from exc

    findings.sort(key=lambda item: (item["path"], item["line"], item["ruleId"]))
    results = []
    for item in findings:
        results.append({
            "ruleId": item["ruleId"],
            "level": item["level"],
            "message": {"text": item["message"]},
            "locations": [{
                "physicalLocation": {
                    "artifactLocation": {"uri": item["path"]},
                    "region": {"startLine": item["line"]},
                }
            }],
            "properties": {"evidence_sha256": item["evidence_sha256"]},
        })
    sarif = {
        "$schema": "https://json.schemastore.org/sarif-2.1.0.json",
        "version": "2.1.0",
        "runs": [{
            "tool": {"driver": {
                "name": "UF-F09-Static-Scanner",
                "rules": [{"id": rule_id, "shortDescription": {"text": detail[1]}} for rule_id, detail in sorted(_RULES.items())],
            }},
            "results": results,
        }],
    }
    severity_counts = {
        "error": sum(item["level"] == "error" for item in findings),
        "warning": sum(item["level"] == "warning" for item in findings),
    }
    sarif_bytes = json.dumps(sarif, ensure_ascii=False, sort_keys=True, indent=2).encode("utf-8") + b"\n"
    sarif_path = root / "artifacts" / "security" / "scan-results.sarif"
    _atomic_write(sarif_path, sarif_bytes)
    receipt = {
        "schema_version": "1.0",
        "mission_id": mission_id,
        "operation": "F09_STATIC_SECURITY_SCAN",
        "authorization_id": authorization["authorization_id"],
        "engine_id": "M15",
        "result": "PASS" if not findings else "REVIEW_REQUIRED",
        "files_scanned": len(inventory),
        "input_bytes": total,
        "source_inventory_sha256": hashlib.sha256(_canonical(inventory)).hexdigest(),
        "finding_count": len(findings),
        "severity_counts": severity_counts,
        "findings_sha256": hashlib.sha256(_canonical(findings)).hexdigest(),
        "threat_engine_receipt_sha256": threat_receipt["receipt_sha256"],
        "artifact": {"path": "artifacts/security/scan-results.sarif", "size_bytes": len(sarif_bytes), "sha256": hashlib.sha256(sarif_bytes).hexdigest()},
        "risk_acceptance": False,
        "limitations": [
            "This is bounded static heuristic analysis, not a complete SAST, DAST, dependency or malware scanner.",
            "Findings require human review; absence of findings does not prove absence of vulnerabilities.",
            "M15 output is a heuristic threat pre-screen, not risk acceptance.",
            "No source code is executed or modified.",
        ],
    }
    receipt["receipt_sha256"] = hashlib.sha256(_canonical(receipt)).hexdigest()
    _atomic_write(root / "evidence" / "security-scan-receipt.json", json.dumps(receipt, ensure_ascii=False, indent=2, allow_nan=False).encode("utf-8") + b"\n")
    return receipt
