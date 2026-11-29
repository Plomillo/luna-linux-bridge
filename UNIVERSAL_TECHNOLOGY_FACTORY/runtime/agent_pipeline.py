"""F04 deterministic, policy-gated agent workflow runtime.

This runtime executes only explicitly registered in-process UF engine tools.
It does not invoke external tools, shell commands, networks, LLMs or arbitrary code.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import tempfile
from pathlib import Path
from typing import Any

from runtime.engine_execution import execute_engine, EngineExecutionError


class AgentPipelineError(ValueError):
    """Raised when an agent workflow or its authorization is invalid."""


_TOOL_ENGINES = {
    "math.evaluate": "M23",
    "text.tokenize": "M22",
    "data.validate": "M09",
    "graph.resolve": "M03",
    "contract.check": "M11",
    "logs.triage": "M12",
}
_TOOL_ID = re.compile(r"[a-z][a-z0-9_.-]{1,63}\Z")


def _canonical(value: Any) -> bytes:
    return json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(",", ":"), allow_nan=False).encode("utf-8")


def _atomic_write(path: Path, data: bytes) -> None:
    cursor = path.parent
    while cursor != cursor.parent:
        if cursor.exists() and cursor.is_symlink():
            raise AgentPipelineError(f"refusing symlinked output directory: {cursor}")
        if (cursor / "project.manifest.json").is_file():
            break
        cursor = cursor.parent
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.is_symlink():
        raise AgentPipelineError(f"refusing to replace symbolic link: {path}")
    fd, temporary = tempfile.mkstemp(prefix=".uf-agent-", dir=path.parent)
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


def _resolve_references(value: Any, outputs: dict[str, dict[str, Any]], dependencies: set[str], step_id: str) -> Any:
    if isinstance(value, list):
        return [_resolve_references(item, outputs, dependencies, step_id) for item in value]
    if isinstance(value, dict):
        if set(value) == {"$ref"}:
            reference = value["$ref"]
            if not isinstance(reference, str) or "." not in reference:
                raise AgentPipelineError(f"{step_id}: reference must be step_id.output_field")
            source_id, *path = reference.split(".")
            if source_id not in dependencies:
                raise AgentPipelineError(f"{step_id}: referenced step {source_id!r} must be a declared direct dependency")
            if source_id not in outputs:
                raise AgentPipelineError(f"{step_id}: referenced step {source_id!r} has not completed")
            result: Any = outputs[source_id]
            for segment in path:
                if not isinstance(result, dict) or segment not in result:
                    raise AgentPipelineError(f"{step_id}: reference {reference!r} does not resolve")
                result = result[segment]
            return result
        if "$ref" in value:
            raise AgentPipelineError(f"{step_id}: $ref objects must contain exactly one key")
        return {key: _resolve_references(item, outputs, dependencies, step_id) for key, item in value.items()}
    return value


def run_agent_workflow(workspace: Path, workflow_path: Path, authorization: dict[str, Any]) -> dict[str, Any]:
    """Apply M07 default-deny policy, resolve dependencies, execute built-in tools and record output."""
    root = workspace.expanduser().resolve()
    manifest_path = root / "project.manifest.json"
    if not root.is_dir() or not manifest_path.is_file() or manifest_path.is_symlink():
        raise AgentPipelineError("F04 workspace or regular project manifest is missing")
    try:
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise AgentPipelineError("F04 project manifest is unreadable") from exc
    if (not isinstance(manifest, dict) or manifest.get("factory_adapter") != "family-template-v1"
            or manifest.get("product_families") != ["F04"] or manifest.get("execution_authorized") is not False):
        raise AgentPipelineError("agent runtime requires an execution-locked F04 workspace")
    mission_id = manifest.get("project_id")

    source = workflow_path.expanduser()
    if source.is_symlink() or not source.is_file():
        raise AgentPipelineError("agent workflow must be a regular non-symlink file")
    raw = source.read_bytes()
    if not raw or len(raw) > 1_000_000:
        raise AgentPipelineError("agent workflow must contain 1..1,000,000 bytes")
    try:
        workflow = json.loads(
            raw.decode("utf-8"),
            object_pairs_hook=lambda pairs: _reject_duplicate_keys(pairs),
            parse_constant=lambda value: (_ for _ in ()).throw(AgentPipelineError(f"non-finite JSON value: {value}")),
        )
    except (UnicodeError, json.JSONDecodeError) as exc:
        raise AgentPipelineError("agent workflow must be strict UTF-8 JSON") from exc
    if not isinstance(workflow, dict) or set(workflow) != {"tool_allowlist", "denied_tools", "steps"}:
        raise AgentPipelineError("workflow must contain exactly tool_allowlist, denied_tools and steps")
    allowlist, denied, steps = workflow["tool_allowlist"], workflow["denied_tools"], workflow["steps"]
    for label, items in (("tool_allowlist", allowlist), ("denied_tools", denied)):
        if not isinstance(items, list) or any(not isinstance(item, str) or not _TOOL_ID.fullmatch(item) for item in items):
            raise AgentPipelineError(f"{label} must be an array of registered tool identifiers")
        if len(set(items)) != len(items):
            raise AgentPipelineError(f"{label} contains duplicate entries")
        if any(item not in _TOOL_ENGINES for item in items):
            raise AgentPipelineError(f"{label} contains a tool that is not in the built-in registry")
    if not isinstance(steps, list) or not 1 <= len(steps) <= 64:
        raise AgentPipelineError("steps must contain 1..64 workflow steps")
    by_id: dict[str, dict[str, Any]] = {}
    for index, step in enumerate(steps):
        if not isinstance(step, dict) or set(step) - {"id", "tool", "input", "depends_on"}:
            raise AgentPipelineError(f"steps[{index}] has an invalid shape")
        step_id, tool, payload = step.get("id"), step.get("tool"), step.get("input")
        dependencies = step.get("depends_on", [])
        if not isinstance(step_id, str) or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,63}", step_id):
            raise AgentPipelineError(f"steps[{index}].id is invalid")
        if step_id in by_id:
            raise AgentPipelineError(f"duplicate step id: {step_id}")
        if not isinstance(tool, str) or tool not in _TOOL_ENGINES:
            raise AgentPipelineError(f"step {step_id} requests an unregistered tool")
        if not isinstance(payload, dict):
            raise AgentPipelineError(f"step {step_id} input must be an object")
        if not isinstance(dependencies, list) or any(not isinstance(dep, str) or not dep for dep in dependencies):
            raise AgentPipelineError(f"step {step_id} depends_on must be an array of step IDs")
        if len(set(dependencies)) != len(dependencies):
            raise AgentPipelineError(f"step {step_id} contains duplicate dependencies")
        by_id[step_id] = {"id": step_id, "tool": tool, "input": payload, "depends_on": dependencies}
    requested_tools = sorted({step["tool"] for step in by_id.values()})
    if any(tool not in allowlist for tool in requested_tools):
        raise AgentPipelineError("every requested tool must be explicitly present in tool_allowlist")
    required_engines = sorted({"M03", "M07"} | {_TOOL_ENGINES[tool] for tool in requested_tools})
    expected_auth = {"approved", "mission_id", "operation", "engine_ids", "authorization_id"}
    if (not isinstance(authorization, dict) or set(authorization) != expected_auth
            or authorization.get("approved") is not True
            or authorization.get("mission_id") != mission_id
            or authorization.get("operation") != "RUN_AGENT_WORKFLOW"
            or authorization.get("engine_ids") != required_engines
            or not isinstance(authorization.get("authorization_id"), str)
            or not authorization["authorization_id"].strip()
            or len(authorization["authorization_id"]) > 128):
        raise AgentPipelineError("authorization must exactly bind RUN_AGENT_WORKFLOW to the required engine set")

    engine_auth = {
        "approved": True, "mission_id": mission_id,
        "engine_ids": required_engines, "authorization_id": authorization["authorization_id"],
    }
    try:
        policy_receipt = execute_engine("M07", mission_id, {
            "requested_tools": requested_tools,
            "allowlist": allowlist,
            "denied_tools": denied,
        }, engine_auth)
        graph_receipt = execute_engine("M03", mission_id, {
            "components": [
                {"id": item["id"], "depends_on": item["depends_on"], "provides": {}, "requires": {}}
                for item in by_id.values()
            ]
        }, engine_auth)
    except EngineExecutionError as exc:
        raise AgentPipelineError(f"agent policy or dependency preflight failed: {exc}") from exc

    policy = policy_receipt["result"]
    graph = graph_receipt["result"]
    if policy["denied_count"]:
        receipt = {
            "schema_version": "1.0", "mission_id": mission_id,
            "operation": "F04_AGENT_WORKFLOW", "authorization_id": authorization["authorization_id"],
            "result": "BLOCKED", "policy_decisions": policy["decisions"],
            "policy_engine_receipt_sha256": policy_receipt["receipt_sha256"],
            "dependency_engine_receipt_sha256": graph_receipt["receipt_sha256"],
            "steps_executed": 0, "tool_invocation_boundary": "BUILT_IN_UF_ENGINES_ONLY",
            "limitations": ["M07 denied one or more requested tools; no workflow step was executed."],
        }
        receipt["receipt_sha256"] = hashlib.sha256(_canonical(receipt)).hexdigest()
        _atomic_write(root / "evidence" / "agent-run-receipt.json", json.dumps(receipt, ensure_ascii=False, indent=2).encode("utf-8") + b"\n")
        return receipt

    outputs: dict[str, dict[str, Any]] = {}
    step_records = []
    engine_receipts = []
    failure = None
    for step_id in graph["dependency_inventory"]["topological_order"]:
        step = by_id[step_id]
        resolved_input = _resolve_references(step["input"], outputs, set(step["depends_on"]), step_id)
        engine_id = _TOOL_ENGINES[step["tool"]]
        try:
            execution_receipt = execute_engine(engine_id, mission_id, resolved_input, engine_auth)
        except EngineExecutionError as exc:
            failure = {"step_id": step_id, "tool": step["tool"], "error": str(exc)}
            step_records.append({"step_id": step_id, "tool": step["tool"], "result": "FAIL", "error": str(exc)})
            break
        outputs[step_id] = execution_receipt["result"]
        engine_receipts.append({"step_id": step_id, "engine_id": engine_id, "receipt_sha256": execution_receipt["receipt_sha256"]})
        step_records.append({
            "step_id": step_id, "tool": step["tool"], "engine_id": engine_id,
            "result": "PASS", "output_sha256": hashlib.sha256(_canonical(execution_receipt["result"])).hexdigest(),
        })

    successful = failure is None and len(outputs) == len(steps)
    result = {
        "schema_version": "1.0",
        "mission_id": mission_id,
        "workflow_id": hashlib.sha256(raw).hexdigest()[:16],
        "operation": "F04_AGENT_WORKFLOW",
        "authorization_id": authorization["authorization_id"],
        "result": "PASS" if successful else "FAIL",
        "tool_invocation_boundary": "BUILT_IN_UF_ENGINES_ONLY",
        "policy_decisions": policy["decisions"],
        "policy_engine_receipt_sha256": policy_receipt["receipt_sha256"],
        "dependency_engine_receipt_sha256": graph_receipt["receipt_sha256"],
        "dependency_order": graph["dependency_inventory"]["topological_order"],
        "step_results": step_records,
        "engine_receipts": engine_receipts,
        "outputs": outputs if successful else {},
        "failure": failure,
        "steps_executed": len(engine_receipts),
        "limitations": [
            "This is a deterministic, declarative agent workflow, not an LLM-driven autonomous agent.",
            "Only built-in in-process UF engines are callable; no shell, network, external APIs or arbitrary code tools are available.",
            "Step outputs can be referenced only from declared direct dependencies.",
            "This receipt does not certify task correctness, safety or independent agent quality.",
        ],
    }
    artifact_path = root / "artifacts" / "agent" / "agent-run.json"
    artifact_bytes = json.dumps(result, ensure_ascii=False, indent=2).encode("utf-8") + b"\\n"
    _atomic_write(artifact_path, artifact_bytes)
    result["artifact"] = {
        "path": "artifacts/agent/agent-run.json",
        "size_bytes": len(artifact_bytes),
        "sha256": hashlib.sha256(artifact_bytes).hexdigest(),
    }
    result["receipt_sha256"] = hashlib.sha256(_canonical(result)).hexdigest()
    _atomic_write(root / "evidence" / "agent-run-receipt.json", json.dumps(result, ensure_ascii=False, indent=2).encode("utf-8") + b"\\n")
    return result


def _reject_duplicate_keys(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise AgentPipelineError(f"duplicate JSON object key: {key}")
        result[key] = value
    return result
