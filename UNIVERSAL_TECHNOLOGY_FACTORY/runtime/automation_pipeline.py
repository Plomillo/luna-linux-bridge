"""F11 event-driven declarative automation with bounded built-in engine actions."""
from __future__ import annotations

import hashlib
import json
import os
import re
import tempfile
from pathlib import Path
from typing import Any

from runtime.engine_execution import execute_engine, EngineExecutionError


class AutomationPipelineError(ValueError):
    """Raised when an automation event, workflow or authorization is invalid."""


_TOOL_ENGINES = {
    "automation.evaluate_math": "M23",
    "automation.validate_data": "M09",
    "automation.aggregate_events": "M18",
    "automation.map_records": "M24",
    "automation.compress": "M20",
}
_ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,63}\Z")


def _canonical(value: Any) -> bytes:
    return json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(",", ":"), allow_nan=False).encode("utf-8")


def _unique_object(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise AutomationPipelineError(f"duplicate JSON object key: {key}")
        result[key] = value
    return result


def _atomic_write(path: Path, data: bytes) -> None:
    cursor = path.parent
    while cursor != cursor.parent:
        if cursor.exists() and cursor.is_symlink():
            raise AutomationPipelineError(f"refusing symlinked output directory: {cursor}")
        if (cursor / "project.manifest.json").is_file():
            break
        cursor = cursor.parent
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.is_symlink():
        raise AutomationPipelineError(f"refusing to replace symbolic link: {path}")
    fd, temporary = tempfile.mkstemp(prefix=".uf-automation-", dir=path.parent)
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


def _read_path(value: Any, path: str) -> Any:
    current = value
    for segment in path.split("."):
        if not isinstance(current, dict) or segment not in current:
            raise AutomationPipelineError(f"event path {path!r} does not resolve")
        current = current[segment]
    return current


def _resolve(value: Any, event: dict[str, Any], outputs: dict[str, dict[str, Any]],
             dependencies: set[str], step_id: str) -> Any:
    if isinstance(value, list):
        return [_resolve(item, event, outputs, dependencies, step_id) for item in value]
    if isinstance(value, dict):
        if set(value) == {"$event"}:
            ref = value["$event"]
            if not isinstance(ref, str) or not ref:
                raise AutomationPipelineError(f"{step_id}: $event reference must be a non-empty path")
            return _read_path(event, ref)
        if set(value) == {"$ref"}:
            ref = value["$ref"]
            if not isinstance(ref, str) or "." not in ref:
                raise AutomationPipelineError(f"{step_id}: $ref must be step_id.output_field")
            source_id, *parts = ref.split(".")
            if source_id not in dependencies or source_id not in outputs:
                raise AutomationPipelineError(f"{step_id}: referenced step must be a completed direct dependency")
            result: Any = outputs[source_id]
            for part in parts:
                if not isinstance(result, dict) or part not in result:
                    raise AutomationPipelineError(f"{step_id}: unresolved step output reference {ref!r}")
                result = result[part]
            return result
        if "$event" in value or "$ref" in value:
            raise AutomationPipelineError(f"{step_id}: reference objects must contain exactly one reserved key")
        return {key: _resolve(item, event, outputs, dependencies, step_id) for key, item in value.items()}
    return value


def run_automation(workspace: Path, workflow_path: Path, authorization: dict[str, Any]) -> dict[str, Any]:
    """Evaluate one event against one rule, apply M07 policy, run a bounded DAG and deduplicate successes.

    Idempotency is sequential and local to this workspace. This is not a distributed queue,
    webhook service, scheduler or cross-process exactly-once execution system.
    """
    root = workspace.expanduser().resolve()
    manifest_path = root / "project.manifest.json"
    if not root.is_dir() or not manifest_path.is_file() or manifest_path.is_symlink():
        raise AutomationPipelineError("F11 workspace or regular project manifest is missing")
    try:
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise AutomationPipelineError("F11 project manifest is unreadable") from exc
    if (not isinstance(manifest, dict) or manifest.get("factory_adapter") != "family-template-v1"
            or manifest.get("product_families") != ["F11"] or manifest.get("execution_authorized") is not False):
        raise AutomationPipelineError("automation runtime requires an execution-locked F11 workspace")

    source = workflow_path.expanduser()
    if source.is_symlink() or not source.is_file():
        raise AutomationPipelineError("automation workflow must be a regular non-symlink file")
    raw = source.read_bytes()
    if not raw or len(raw) > 2_000_000:
        raise AutomationPipelineError("automation workflow must contain 1..2 MB")
    try:
        spec = json.loads(raw.decode("utf-8"), object_pairs_hook=_unique_object,
                          parse_constant=lambda value: (_ for _ in ()).throw(AutomationPipelineError(f"non-finite JSON value: {value}")))
    except (UnicodeError, json.JSONDecodeError) as exc:
        raise AutomationPipelineError("automation workflow must be strict UTF-8 JSON") from exc
    if not isinstance(spec, dict) or set(spec) != {"event", "tool_allowlist", "denied_tools", "rules"}:
        raise AutomationPipelineError("workflow must contain exactly event, tool_allowlist, denied_tools and rules")
    event = spec["event"]
    if (not isinstance(event, dict) or set(event) != {"event_id", "event_type", "payload"}
            or not isinstance(event["event_id"], str) or not _ID.fullmatch(event["event_id"])
            or not isinstance(event["event_type"], str) or not _ID.fullmatch(event["event_type"])
            or not isinstance(event["payload"], dict)):
        raise AutomationPipelineError("event must contain a safe event_id, event_type and object payload")
    event_id = event["event_id"]
    if not isinstance(spec["tool_allowlist"], list) or any(not isinstance(item, str) or item not in _TOOL_ENGINES for item in spec["tool_allowlist"]):
        raise AutomationPipelineError("tool_allowlist must contain registered automation tools only")
    if len(set(spec["tool_allowlist"])) != len(spec["tool_allowlist"]):
        raise AutomationPipelineError("tool_allowlist contains duplicates")
    if not isinstance(spec["denied_tools"], list) or any(not isinstance(item, str) or item not in _TOOL_ENGINES for item in spec["denied_tools"]):
        raise AutomationPipelineError("denied_tools must contain registered automation tools only")
    if len(set(spec["denied_tools"])) != len(spec["denied_tools"]):
        raise AutomationPipelineError("denied_tools contains duplicates")
    rules = spec["rules"]
    if not isinstance(rules, list) or not 1 <= len(rules) <= 128:
        raise AutomationPipelineError("rules must contain 1..128 entries")

    ledger_path = root / "state" / "automation-event-ledger.json"
    ledger = {"schema_version": "1.0", "processed_events": {}}
    if ledger_path.exists():
        if ledger_path.is_symlink() or not ledger_path.is_file():
            raise AutomationPipelineError("automation event ledger is unsafe")
        try:
            ledger = json.loads(ledger_path.read_text(encoding="utf-8"), object_pairs_hook=_unique_object)
        except (OSError, UnicodeError, json.JSONDecodeError) as exc:
            raise AutomationPipelineError("automation event ledger is unreadable") from exc
        if not isinstance(ledger, dict) or ledger.get("schema_version") != "1.0" or not isinstance(ledger.get("processed_events"), dict):
            raise AutomationPipelineError("automation event ledger schema is invalid")
    if event_id in ledger["processed_events"]:
        duplicate = {
            "schema_version": "1.0", "mission_id": manifest["project_id"],
            "operation": "F11_EVENT_AUTOMATION", "event_id": event_id,
            "authorization_id": authorization["authorization_id"],
            "result": "DUPLICATE_SKIPPED", "previous_execution": ledger["processed_events"][event_id],
            "steps_executed": 0, "idempotency": "LOCAL_SEQUENTIAL_LEDGER",
            "limitations": ["The event was previously processed; no workflow step was executed."],
        }
        duplicate["receipt_sha256"] = hashlib.sha256(_canonical(duplicate)).hexdigest()
        _atomic_write(root / "evidence" / "automation-run-receipt.json", json.dumps(duplicate, ensure_ascii=False, indent=2).encode("utf-8") + b"\n")
        return duplicate

    rule_matches = []
    for index, rule in enumerate(rules):
        if not isinstance(rule, dict) or set(rule) != {"id", "event_type", "conditions", "steps"}:
            raise AutomationPipelineError(f"rules[{index}] has an invalid shape")
        if not isinstance(rule["id"], str) or not _ID.fullmatch(rule["id"]):
            raise AutomationPipelineError(f"rules[{index}].id is invalid")
        if rule["event_type"] != event["event_type"]:
            continue
        conditions = rule["conditions"]
        if not isinstance(conditions, list) or len(conditions) > 64:
            raise AutomationPipelineError(f"rule {rule['id']} conditions must be an array up to 64")
        matched = True
        for condition in conditions:
            if not isinstance(condition, dict) or set(condition) != {"path", "equals"} or not isinstance(condition["path"], str) or not condition["path"]:
                raise AutomationPipelineError(f"rule {rule['id']} has an invalid event condition")
            actual = _read_path(event, condition["path"])
            if actual != condition["equals"]:
                matched = False
                break
        if matched:
            rule_matches.append(rule)
    if len(rule_matches) != 1:
        raise AutomationPipelineError("event must match exactly one automation rule; zero or ambiguous matches are fail-closed")
    selected = rule_matches[0]
    steps = selected["steps"]
    if not isinstance(steps, list) or not 1 <= len(steps) <= 64:
        raise AutomationPipelineError("selected rule must contain 1..64 steps")
    by_id = {}
    for index, step in enumerate(steps):
        if not isinstance(step, dict) or set(step) - {"id", "tool", "input", "depends_on"}:
            raise AutomationPipelineError(f"rule step {index} has an invalid shape")
        step_id, tool, payload = step.get("id"), step.get("tool"), step.get("input")
        dependencies = step.get("depends_on", [])
        if not isinstance(step_id, str) or not _ID.fullmatch(step_id) or step_id in by_id:
            raise AutomationPipelineError(f"rule step {index} ID must be unique and safe")
        if not isinstance(tool, str) or tool not in _TOOL_ENGINES or tool not in spec["tool_allowlist"]:
            raise AutomationPipelineError(f"step {step_id} requests a non-allowlisted or unregistered tool")
        if not isinstance(payload, dict) or not isinstance(dependencies, list) or any(not isinstance(dep, str) for dep in dependencies):
            raise AutomationPipelineError(f"step {step_id} input/dependencies are invalid")
        if len(set(dependencies)) != len(dependencies):
            raise AutomationPipelineError(f"step {step_id} has duplicate dependencies")
        by_id[step_id] = {"id": step_id, "tool": tool, "input": payload, "depends_on": dependencies}
    requested_tools = sorted({item["tool"] for item in by_id.values()})
    required_engines = sorted({"M03", "M07"} | {_TOOL_ENGINES[item] for item in requested_tools})
    mission_id = manifest.get("project_id")
    expected_auth = {"approved", "mission_id", "operation", "engine_ids", "authorization_id"}
    if (not isinstance(authorization, dict) or set(authorization) != expected_auth
            or authorization.get("approved") is not True
            or authorization.get("mission_id") != mission_id
            or authorization.get("operation") != "RUN_AUTOMATION"
            or authorization.get("engine_ids") != required_engines
            or not isinstance(authorization.get("authorization_id"), str)
            or not authorization["authorization_id"].strip()
            or len(authorization["authorization_id"]) > 128):
        raise AutomationPipelineError("authorization must exactly bind RUN_AUTOMATION to the engines used")

    engine_auth = {
        "approved": True, "mission_id": mission_id, "engine_ids": required_engines,
        "authorization_id": authorization["authorization_id"],
    }
    try:
        policy_receipt = execute_engine("M07", mission_id, {
            "requested_tools": requested_tools,
            "allowlist": spec["tool_allowlist"],
            "denied_tools": spec["denied_tools"],
        }, engine_auth)
        graph_receipt = execute_engine("M03", mission_id, {
            "components": [
                {"id": item["id"], "depends_on": item["depends_on"], "provides": {}, "requires": {}}
                for item in by_id.values()
            ]
        }, engine_auth)
    except EngineExecutionError as exc:
        raise AutomationPipelineError(f"automation policy/dependency preflight failed: {exc}") from exc

    policy = policy_receipt["result"]
    graph = graph_receipt["result"]
    if policy["denied_count"]:
        result = {
            "schema_version": "1.0", "mission_id": mission_id,
            "operation": "F11_EVENT_AUTOMATION", "event_id": event_id,
            "rule_id": selected["id"], "result": "BLOCKED",
            "policy_decisions": policy["decisions"],
            "policy_engine_receipt_sha256": policy_receipt["receipt_sha256"],
            "dependency_engine_receipt_sha256": graph_receipt["receipt_sha256"],
            "steps_executed": 0, "idempotency": "NOT_RECORDED",
        }
        result["receipt_sha256"] = hashlib.sha256(_canonical(result)).hexdigest()
        _atomic_write(root / "evidence" / "automation-run-receipt.json", json.dumps(result, ensure_ascii=False, indent=2).encode("utf-8") + b"\n")
        return result

    outputs = {}
    step_records = []
    engine_receipts = []
    failure = None
    for step_id in graph["dependency_inventory"]["topological_order"]:
        step = by_id[step_id]
        payload = _resolve(step["input"], event, outputs, set(step["depends_on"]), step_id)
        engine_id = _TOOL_ENGINES[step["tool"]]
        try:
            engine_receipt = execute_engine(engine_id, mission_id, payload, engine_auth)
        except EngineExecutionError as exc:
            failure = {"step_id": step_id, "tool": step["tool"], "error": str(exc)}
            step_records.append({"step_id": step_id, "tool": step["tool"], "result": "FAIL", "error": str(exc)})
            break
        outputs[step_id] = engine_receipt["result"]
        engine_receipts.append({"step_id": step_id, "engine_id": engine_id, "receipt_sha256": engine_receipt["receipt_sha256"]})
        step_records.append({
            "step_id": step_id, "tool": step["tool"], "result": "PASS",
            "output_sha256": hashlib.sha256(_canonical(engine_receipt["result"])).hexdigest(),
        })
    success = failure is None and len(outputs) == len(steps)
    result = {
        "schema_version": "1.0", "mission_id": mission_id,
        "operation": "F11_EVENT_AUTOMATION", "event_id": event_id,
        "rule_id": selected["id"], "workflow_sha256": hashlib.sha256(raw).hexdigest(),
        "authorization_id": authorization["authorization_id"],
        "result": "PASS" if success else "FAIL",
        "policy_decisions": policy["decisions"],
        "policy_engine_receipt_sha256": policy_receipt["receipt_sha256"],
        "dependency_engine_receipt_sha256": graph_receipt["receipt_sha256"],
        "dependency_order": graph["dependency_inventory"]["topological_order"],
        "step_results": step_records, "engine_receipts": engine_receipts,
        "outputs": outputs if success else {}, "failure": failure,
        "steps_executed": len(engine_receipts),
        "idempotency": "LOCAL_SEQUENTIAL_LEDGER",
        "limitations": [
            "This command processes one supplied event; no webhook listener, scheduler or distributed queue is present.",
            "Only registered in-process UF engine tools can execute; external effects and arbitrary commands are unavailable.",
            "The event ledger is local and sequential; no cross-process/distributed exactly-once guarantee is claimed.",
            "Failed or policy-blocked runs are not marked processed and may be retried after correction.",
        ],
    }
    result["receipt_sha256"] = hashlib.sha256(_canonical(result)).hexdigest()
    artifact_path = root / "artifacts" / "automation" / "execution-run.json"
    artifact_bytes = json.dumps(result, ensure_ascii=False, indent=2).encode("utf-8") + b"\n"
    _atomic_write(artifact_path, artifact_bytes)
    result["artifact"] = {
        "path": "artifacts/automation/execution-run.json",
        "size_bytes": len(artifact_bytes),
        "sha256": hashlib.sha256(artifact_bytes).hexdigest(),
    }
    # Recompute over the complete receipt, excluding the previous pre-artifact digest.
    result.pop("receipt_sha256", None)
    result["receipt_sha256"] = hashlib.sha256(_canonical(result)).hexdigest()
    if success:
        processed = dict(ledger["processed_events"])
        processed[event_id] = {
            "result": result["result"],
            "rule_id": selected["id"],
            "receipt_sha256": result["receipt_sha256"],
        }
        if len(processed) > 10_000:
            raise AutomationPipelineError("automation event ledger has reached its 10000-event bound")
        ledger["processed_events"] = processed
        _atomic_write(ledger_path, json.dumps(ledger, ensure_ascii=False, sort_keys=True, indent=2).encode("utf-8") + b"\n")
    _atomic_write(root / "evidence" / "automation-run-receipt.json", json.dumps(result, ensure_ascii=False, indent=2).encode("utf-8") + b"\n")
    return result
