"""F07 bounded arithmetic-language toolchain backed by M22 and M23."""
from __future__ import annotations

import hashlib
import json
import os
import tempfile
from pathlib import Path
from typing import Any


class LanguagePipelineError(ValueError):
    """Raised when a language project, program or authorization is invalid."""


def _canonical(value: Any) -> bytes:
    return json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(",", ":"), allow_nan=False).encode("utf-8")


def _atomic_write(path: Path, data: bytes) -> None:
    cursor = path.parent
    while cursor != cursor.parent:
        if cursor.exists() and cursor.is_symlink():
            raise LanguagePipelineError(f"refusing symlinked output directory: {cursor}")
        if (cursor / "project.manifest.json").is_file():
            break
        cursor = cursor.parent
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.is_symlink():
        raise LanguagePipelineError(f"refusing to replace symbolic link: {path}")
    fd, temporary = tempfile.mkstemp(prefix=".uf-language-", dir=path.parent)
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


def compile_arithmetic_program(workspace: Path, program_path: Path, authorization: dict[str, Any]) -> dict[str, Any]:
    """Lex and evaluate a bounded list of arithmetic expressions without arbitrary code execution."""
    root = workspace.expanduser().resolve()
    manifest_path = root / "project.manifest.json"
    if not root.is_dir() or not manifest_path.is_file() or manifest_path.is_symlink():
        raise LanguagePipelineError("F07 workspace or regular project manifest is missing")
    try:
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise LanguagePipelineError("project manifest is unreadable") from exc
    if (not isinstance(manifest, dict) or manifest.get("factory_adapter") != "family-template-v1"
            or manifest.get("product_families") != ["F07"] or manifest.get("execution_authorized") is not False):
        raise LanguagePipelineError("toolchain requires an execution-locked F07 workspace")
    mission_id = manifest.get("project_id")
    expected = {"approved", "mission_id", "operation", "engine_ids", "authorization_id"}
    if (not isinstance(authorization, dict) or set(authorization) != expected
            or authorization.get("approved") is not True
            or authorization.get("mission_id") != mission_id
            or authorization.get("operation") != "COMPILE_EVALUATE_PROGRAM"
            or authorization.get("engine_ids") != ["M22", "M23"]
            or not isinstance(authorization.get("authorization_id"), str)
            or not authorization["authorization_id"].strip()
            or len(authorization["authorization_id"]) > 128):
        raise LanguagePipelineError("authorization must bind COMPILE_EVALUATE_PROGRAM to M22 and M23")

    source = program_path.expanduser()
    if source.is_symlink() or not source.is_file():
        raise LanguagePipelineError("program input must be a regular non-symlink file")
    raw = source.read_bytes()
    if not raw or len(raw) > 1_000_000:
        raise LanguagePipelineError("program input must contain 1..1,000,000 bytes")
    try:
        program = json.loads(raw.decode("utf-8"))
    except (UnicodeError, json.JSONDecodeError) as exc:
        raise LanguagePipelineError("program must be strict UTF-8 JSON") from exc
    if not isinstance(program, dict) or set(program) - {"variables", "expressions"}:
        raise LanguagePipelineError("program must contain only variables and expressions")
    variables = program.get("variables", {})
    expressions = program.get("expressions")
    if not isinstance(variables, dict) or not isinstance(expressions, list) or not 1 <= len(expressions) <= 256:
        raise LanguagePipelineError("program requires a variables object and 1..256 expressions")
    if sum(len(x.encode("utf-8")) for x in expressions if isinstance(x, str)) > 100_000:
        raise LanguagePipelineError("total expression text exceeds 100 KB")
    if any(not isinstance(expression, str) or not expression.strip() or len(expression) > 4096 for expression in expressions):
        raise LanguagePipelineError("each expression must be a non-empty string up to 4096 characters")

    from runtime.engine_execution import execute_engine, EngineExecutionError
    engine_auth = {
        "approved": True, "mission_id": mission_id,
        "engine_ids": ["M22", "M23"],
        "authorization_id": authorization["authorization_id"],
    }
    token_specs = [
        {"name": "POWER", "pattern": r"\*\*"},
        {"name": "NUMBER", "pattern": r"(?:\d+(?:\.\d*)?|\.\d+)"},
        {"name": "IDENTIFIER", "pattern": r"[A-Za-z_][A-Za-z0-9_]*"},
        {"name": "OPERATOR", "pattern": r"[+\-*/()%]"},
        {"name": "WHITESPACE", "pattern": r"\s+", "skip": True},
    ]
    compiled = []
    lexical_receipts = []
    execution_receipts = []
    for index, expression in enumerate(expressions):
        try:
            lexical = execute_engine("M22", mission_id, {"source": expression, "token_specs": token_specs}, engine_auth)
            evaluated = execute_engine("M23", mission_id, {"expression": expression, "variables": variables}, engine_auth)
        except EngineExecutionError as exc:
            raise LanguagePipelineError(f"expression {index} rejected by M22/M23: {exc}") from exc
        lexical_receipts.append(lexical["receipt_sha256"])
        execution_receipts.append(evaluated["receipt_sha256"])
        compiled.append({
            "index": index,
            "source": expression,
            "tokens": lexical["result"]["tokens"],
            "bytecode": evaluated["result"]["bytecode"],
            "value": evaluated["result"]["result_value"],
            "expression_sha256": evaluated["result"]["expression_sha256"],
        })

    artifact = {
        "schema_version": "1.0",
        "language": "UF-Arithmetic-1",
        "mission_id": mission_id,
        "variables": variables,
        "expressions": compiled,
        "execution_model": "M22 lexical analysis + M23 restricted arithmetic bytecode",
        "arbitrary_code_execution": False,
    }
    artifact_bytes = json.dumps(artifact, ensure_ascii=False, sort_keys=True, indent=2, allow_nan=False).encode("utf-8") + b"\n"
    artifact_path = root / "artifacts" / "language" / "compiled-program.json"
    _atomic_write(artifact_path, artifact_bytes)
    receipt = {
        "schema_version": "1.0",
        "mission_id": mission_id,
        "operation": "F07_ARITHMETIC_LANGUAGE_COMPILE_EVALUATE",
        "authorization_id": authorization["authorization_id"],
        "result": "PASS",
        "source_sha256": hashlib.sha256(raw).hexdigest(),
        "lexical_engine_receipts": lexical_receipts,
        "execution_engine_receipts": execution_receipts,
        "expression_count": len(compiled),
        "artifact": {
            "path": "artifacts/language/compiled-program.json",
            "size_bytes": len(artifact_bytes),
            "sha256": hashlib.sha256(artifact_bytes).hexdigest(),
        },
        "limitations": [
            "UF-Arithmetic-1 supports arithmetic expressions, numeric variables and the operators implemented by M23 only.",
            "No declarations, functions, types, modules, I/O, control flow or general-purpose language runtime are implemented.",
            "The toolchain does not execute arbitrary source code and does not certify a general-purpose programming language.",
        ],
    }
    receipt["receipt_sha256"] = hashlib.sha256(_canonical(receipt)).hexdigest()
    _atomic_write(root / "evidence" / "language-pipeline-receipt.json", json.dumps(receipt, ensure_ascii=False, indent=2, allow_nan=False).encode("utf-8") + b"\n")
    return receipt
