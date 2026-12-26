"""Persistent, sequential Qwen3-Omni -> Qwen4 handoff under one shared cgroup.

The Core owns durable task state. The Qwen3-Omni model only prepares a typed task packet; Qwen4
acknowledges that packet and emits a patch. Original GGUF files are never modified.
"""
from __future__ import annotations

import argparse
import fcntl
import hashlib
import json
import os
import re
import shlex
import sqlite3
import subprocess
import time
import urllib.error
import urllib.request
import uuid
from threading import Thread
from pathlib import Path
from typing import Any

QWEN3_OMNI_GGUF = "Qwen3-Omni-30B-A3B-Instruct-Q4_K_M.gguf"
QWEN4_GGUF = "Qwen4-35B-A3B-AD-IQ2-Quality.gguf"
QWEN3_OMNI_MMPROJ = "mmproj-Qwen3-Omni-30B-A3B-Instruct-Q8_0.gguf"
MAX_MEMORY = 2 * 1024**3  # Hard ceiling; never a target or reservation.
LAUNCHER = Path(os.environ.get("LOUKSNA_MODEL_LAUNCHER", "~/.local/bin/luna-model-2g")).expanduser()
CORE_HOME = Path(os.environ.get("LOUKSNA_CORE_HOME", "~/.local/state/louksna-core")).expanduser()
DB_PATH = CORE_HOME / "queue.sqlite3"
EVIDENCE = CORE_HOME / "evidence"
API_HOST = os.environ.get("LOUKSNA_LOCAL_API_HOST", "127.0.0.1")
START_TIMEOUT = int(os.environ.get("LOUKSNA_MODEL_START_TIMEOUT", "240"))
REQUEST_TIMEOUT = int(os.environ.get("LOUKSNA_MODEL_REQUEST_TIMEOUT", "900"))


class CoreError(RuntimeError):
    pass


def _acquire_model_operation_lock() -> int:
    """Serialize every Core model lifecycle operation across tasks and processes."""
    CORE_HOME.mkdir(parents=True, exist_ok=True, mode=0o700)
    if CORE_HOME.is_symlink() or not CORE_HOME.is_dir():
        raise CoreError("UNSAFE_CORE_HOME_FOR_MODEL_LOCK")
    os.chmod(CORE_HOME, 0o700)
    path = CORE_HOME / "model-operation.lock"
    if path.is_symlink():
        raise CoreError("MODEL_OPERATION_LOCK_SYMLINK_REJECTED")
    fd = os.open(path, os.O_CREAT | os.O_RDWR | getattr(os, "O_NOFOLLOW", 0), 0o600)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError as exc:
        os.close(fd)
        raise CoreError("MODEL_OPERATION_ALREADY_ACTIVE") from exc
    return fd


def _release_model_operation_lock(fd: int) -> None:
    try:
        fcntl.flock(fd, fcntl.LOCK_UN)
    finally:
        os.close(fd)


def _sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _atomic_json(path: Path, value: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    payload = json.dumps(value, ensure_ascii=False, sort_keys=True, indent=2).encode()
    with tmp.open("wb") as stream:
        stream.write(payload)
        stream.flush()
        os.fsync(stream.fileno())
    os.replace(tmp, path)


class TaskStore:
    """SQLite-backed durable queue with append-only state transitions."""

    def __init__(self, path: Path = DB_PATH):
        self.path = path
        path.parent.mkdir(parents=True, exist_ok=True)
        with self.connect() as db:
            db.executescript("""
                PRAGMA journal_mode=WAL;
                PRAGMA synchronous=FULL;
                CREATE TABLE IF NOT EXISTS tasks(
                    task_id TEXT PRIMARY KEY, state TEXT NOT NULL,
                    packet_json TEXT, ack_json TEXT, result_json TEXT,
                    created_at REAL NOT NULL, updated_at REAL NOT NULL
                );
                CREATE TABLE IF NOT EXISTS events(
                    seq INTEGER PRIMARY KEY AUTOINCREMENT, task_id TEXT NOT NULL,
                    state TEXT NOT NULL, payload_json TEXT NOT NULL, at REAL NOT NULL
                );
            """)

    def connect(self):
        db = sqlite3.connect(self.path, timeout=30)
        db.row_factory = sqlite3.Row
        return db

    def create(self, task_id: str, request: str) -> None:
        now = time.time()
        with self.connect() as db:
            db.execute("INSERT INTO tasks(task_id,state,created_at,updated_at) VALUES(?,?,?,?)",
                       (task_id, "RECEIVED", now, now))
            db.execute("INSERT INTO events(task_id,state,payload_json,at) VALUES(?,?,?,?)",
                       (task_id, "RECEIVED", json.dumps({"request": request}), now))

    def transition(self, task_id: str, state: str, field: str | None = None,
                   payload: dict[str, Any] | None = None) -> None:
        now = time.time()
        encoded = json.dumps(payload or {}, ensure_ascii=False, sort_keys=True)
        if field not in (None, "packet_json", "ack_json", "result_json"):
            raise CoreError("INVALID_STORE_FIELD")
        allowed = {
            "RECEIVED": {"QWEN3_OMNI_ACTIVE", "FAILED"},
            "QWEN3_OMNI_ACTIVE": {"PACKET_PERSISTED", "FAILED"},
            "PACKET_PERSISTED": {"QWEN4_ACTIVE", "FAILED"},
            "QWEN4_ACTIVE": {"QWEN4_ACTIVE", "QWEN4_ACK_PERSISTED", "PATCH_READY", "FAILED"},
            "QWEN4_ACK_PERSISTED": {"QWEN4_ACTIVE", "PATCH_READY", "FAILED"},
            "PATCH_READY": {"QWEN4_ACTIVE", "PATCH_APPLIED", "FAILED"},
            "PATCH_APPLIED": {"QWEN4_ACTIVE", "COMPLETED", "FAILED"},
            "FAILED": {"QWEN4_ACTIVE", "FAILED"},
            "COMPLETED": set(),
        }
        with self.connect() as db:
            row = db.execute(
                "SELECT state,packet_json,ack_json,result_json FROM tasks WHERE task_id=?",
                (task_id,),
            ).fetchone()
            if row is None:
                raise CoreError("TASK_NOT_FOUND")
            current = row["state"]
            if state not in allowed.get(current, set()):
                raise CoreError(f"INVALID_STATE_TRANSITION:{current}->{state}")
            if field and row[field] is not None:
                previous_checkpoint = json.loads(row[field])
                next_checkpoint = json.loads(encoded)
                if field == "result_json" and isinstance(previous_checkpoint, dict) and isinstance(next_checkpoint, dict):
                    # PATCH_READY -> PATCH_APPLIED enriches the same execution checkpoint.
                    # Existing keys are immutable; only additive evidence is accepted.
                    if any(next_checkpoint.get(key) != value for key, value in previous_checkpoint.items()):
                        raise CoreError("IMMUTABLE_CHECKPOINT_CONFLICT:" + field)
                elif row[field] != encoded:
                    raise CoreError("IMMUTABLE_CHECKPOINT_CONFLICT:" + field)
            if field:
                db.execute(f"UPDATE tasks SET state=?,{field}=?,updated_at=? WHERE task_id=?",
                           (state, encoded, now, task_id))
            else:
                db.execute("UPDATE tasks SET state=?,updated_at=? WHERE task_id=?",
                           (state, now, task_id))
            db.execute("INSERT INTO events(task_id,state,payload_json,at) VALUES(?,?,?,?)",
                       (task_id, state, encoded, now))

    def get(self, task_id: str) -> dict[str, Any]:
        with self.connect() as db:
            row = db.execute("SELECT * FROM tasks WHERE task_id=?", (task_id,)).fetchone()
            events = db.execute("SELECT state,payload_json,at FROM events WHERE task_id=? ORDER BY seq",
                                (task_id,)).fetchall()
        if row is None:
            raise CoreError("TASK_NOT_FOUND")
        item = dict(row)
        for key in ("packet_json", "ack_json", "result_json"):
            item[key.removesuffix("_json")] = json.loads(item[key]) if item[key] else None
        item["events"] = [{"state": e["state"], "payload": json.loads(e["payload_json"]),
                           "at": e["at"]} for e in events]
        return item


def _run_launcher(action: str, model: str | None = None) -> str:
    if not LAUNCHER.is_file() or not os.access(LAUNCHER, os.X_OK):
        raise CoreError("EXISTING_MODEL_LAUNCHER_NOT_EXECUTABLE")
    command = [str(LAUNCHER), action] + ([model] if model else [])
    try:
        proc = subprocess.run(command, text=True, capture_output=True, timeout=90,
                              check=False, close_fds=True)
    except (OSError, subprocess.SubprocessError) as exc:
        raise CoreError(f"LAUNCHER_{action.upper()}_FAILED:{type(exc).__name__}") from exc
    if proc.returncode:
        raise CoreError(f"LAUNCHER_{action.upper()}_NONZERO:{proc.returncode}:{(proc.stderr or proc.stdout)[-1500:]}")
    return (proc.stdout + "\n" + proc.stderr)[-5000:]


def _model_processes() -> list[tuple[int, list[str]]]:
    found = []
    proc_root = Path("/proc")
    for entry in proc_root.iterdir():
        if not entry.name.isdigit():
            continue
        try:
            raw = (entry / "cmdline").read_bytes()
            args = [part.decode(errors="replace") for part in raw.split(b"\0") if part]
        except (OSError, PermissionError):
            continue
        joined = " ".join(args)
        if "llama-server" in joined or "llama.cpp" in joined and "--port" in args:
            found.append((int(entry.name), args))
    return found


def _endpoint_for(model_filename: str) -> str | None:
    for _pid, args in _model_processes():
        joined = " ".join(args)
        if model_filename not in joined:
            continue
        port = None
        for i, arg in enumerate(args):
            if arg == "--port" and i + 1 < len(args):
                port = args[i + 1]
            elif arg.startswith("--port="):
                port = arg.split("=", 1)[1]
        if port and port.isdigit():
            return f"http://{API_HOST}:{port}"
    return None


def _wait_endpoint(model_filename: str) -> str:
    deadline = time.monotonic() + START_TIMEOUT
    while time.monotonic() < deadline:
        endpoint = _endpoint_for(model_filename)
        if endpoint:
            try:
                request = urllib.request.Request(endpoint + "/v1/models")
                with urllib.request.urlopen(request, timeout=3) as response:
                    if response.status == 200:
                        return endpoint
            except (OSError, urllib.error.URLError):
                pass
        time.sleep(2)
    raise CoreError("MODEL_API_NOT_READY_OR_PROCESS_NOT_DISCOVERABLE:" + model_filename)


def _chat(endpoint: str, system: str, user: str, json_mode: bool = True, max_tokens: int = 192) -> str:
    if isinstance(max_tokens, bool) or not isinstance(max_tokens, int) or not 1 <= max_tokens <= 512:
        raise CoreError("LOCAL_MODEL_MAX_TOKENS_OUT_OF_RANGE")
    body: dict[str, Any] = {
        "model": "local",
        "messages": [{"role": "system", "content": system},
                     {"role": "user", "content": user}],
        "temperature": 0.1,
        "max_tokens": max_tokens,
    }
    if json_mode:
        body["response_format"] = {"type": "json_object"}
    request = urllib.request.Request(endpoint + "/v1/chat/completions",
        data=json.dumps(body).encode(), headers={"Content-Type": "application/json"}, method="POST")
    try:
        with urllib.request.urlopen(request, timeout=REQUEST_TIMEOUT) as response:
            payload = json.loads(response.read())
    except (OSError, urllib.error.URLError, json.JSONDecodeError) as exc:
        raise CoreError("LOCAL_MODEL_INFERENCE_FAILED:" + type(exc).__name__) from exc
    try:
        content = payload["choices"][0]["message"]["content"]
    except (KeyError, IndexError, TypeError) as exc:
        raise CoreError("LOCAL_MODEL_RESPONSE_SCHEMA_INVALID") from exc
    if isinstance(content, list):
        content = "".join(str(x.get("text", "")) for x in content if isinstance(x, dict))
    if not isinstance(content, str) or not content.strip():
        raise CoreError("LOCAL_MODEL_RETURNED_EMPTY_CONTENT")
    return content.strip()


def _chat_observed(endpoint: str, system: str, user: str, model_filename: str,
                   max_tokens: int = 192) -> tuple[str, dict[str, Any]]:
    """Run one inference while sampling the shared cgroup's aggregate memory use."""
    samples: list[dict[str, Any]] = []
    output: dict[str, str] = {}
    errors: list[BaseException] = []
    started = time.monotonic()

    def invoke() -> None:
        try:
            output["content"] = _chat(endpoint, system, user, max_tokens=max_tokens)
        except BaseException as exc:
            errors.append(exc)

    initial = _verify_model_memory(model_filename)
    samples.append(initial)
    worker = Thread(target=invoke, name="louksna-local-inference", daemon=True)
    worker.start()
    while worker.is_alive():
        time.sleep(0.25)
        if worker.is_alive():
            samples.append(_verify_model_memory(model_filename))
    worker.join()
    final = _verify_model_memory(model_filename)
    samples.append(final)
    if errors:
        raise errors[0]
    peak = max(item["current_bytes"] for item in samples)
    return output["content"], {
        "model": model_filename,
        "sample_count": len(samples),
        "memory_current_peak_bytes": peak,
        "memory_limit_bytes": final["limit_bytes"],
        "memory_headroom_min_bytes": max(0, final["limit_bytes"] - peak),
        "memory_utilization_peak": round(peak / final["limit_bytes"], 6),
        "shared_cgroup_path": final["path"],
        "within_2_gib": peak <= MAX_MEMORY,
        "elapsed_seconds": round(time.monotonic() - started, 3),
        "samples": [{"current_bytes": item["current_bytes"], "path": item["path"]}
                    for item in samples],
    }


def _json_object(raw: str, label: str) -> dict[str, Any]:
    """Parse one unambiguous JSON object, allowing one Markdown JSON fence.

    A greedy brace regex can merge nested objects or accept unrelated output.
    """
    if not isinstance(raw, str) or not raw.strip():
        raise CoreError(label + "_NOT_JSON")
    text = raw.strip()
    fenced = re.fullmatch(
        r"\x60\x60\x60(?:json)?[ \t]*\r?\n(.*?)\r?\n\x60\x60\x60",
        text,
        flags=re.IGNORECASE | re.DOTALL,
    )
    if fenced:
        text = fenced.group(1).strip()
    try:
        value = json.loads(text)
    except json.JSONDecodeError:
        spans: list[tuple[int, int]] = []
        depth = 0
        start: int | None = None
        in_string = False
        escaped = False
        for index, char in enumerate(text):
            if in_string:
                if escaped:
                    escaped = False
                elif char == "\\":
                    escaped = True
                elif char == '"':
                    in_string = False
                continue
            if char == '"':
                in_string = True
            elif char == "{":
                if depth == 0:
                    start = index
                depth += 1
            elif char == "}":
                if depth == 0:
                    raise CoreError(label + "_NOT_JSON")
                depth -= 1
                if depth == 0 and start is not None:
                    spans.append((start, index + 1))
                    start = None
        if depth != 0 or in_string or len(spans) != 1:
            raise CoreError(label + ("_AMBIGUOUS_JSON" if len(spans) > 1 else "_NOT_JSON"))
        try:
            value = json.loads(text[spans[0][0]:spans[0][1]])
        except json.JSONDecodeError as exc:
            raise CoreError(label + "_NOT_JSON") from exc
    if not isinstance(value, dict):
        raise CoreError(label + "_NOT_OBJECT")
    return value

def _shared_model_slice(service_group: Path) -> Path:
    for candidate in (service_group, *service_group.parents):
        if candidate.name == "luna-models.slice":
            return candidate
    raise CoreError("MODEL_PROCESS_OUTSIDE_SHARED_LUNA_MODELS_SLICE")


def _cgroup_observation(pids: list[int], proc_root: Path = Path("/proc"),
                        cgroup_root: Path = Path("/sys/fs/cgroup")) -> dict[str, Any]:
    observations = []
    for pid in pids:
        try:
            lines = (proc_root / str(pid) / "cgroup").read_text().splitlines()
        except OSError:
            continue
        for line in lines:
            if line.startswith("0::"):
                rel = line[3:].lstrip("/")
                service_group = cgroup_root / rel
                try:
                    shared_group = _shared_model_slice(service_group)
                    limit_raw = (shared_group / "memory.max").read_text().strip()
                    current_raw = (shared_group / "memory.current").read_text().strip()
                    service_limit_raw = (service_group / "memory.max").read_text().strip()
                    limit = None if limit_raw == "max" else int(limit_raw)
                    service_limit = None if service_limit_raw == "max" else int(service_limit_raw)
                    current = int(current_raw)
                    observations.append({"path": str(shared_group), "service_path": str(service_group),
                                         "limit_bytes": limit, "service_limit_bytes": service_limit,
                                         "current_bytes": current})
                except (OSError, ValueError):
                    continue
    unique = {x["path"]: x for x in observations}
    if not unique:
        raise CoreError("MODEL_CGROUP_MEMORY_TELEMETRY_UNAVAILABLE")
    # Separate systemd service cgroups are valid only when they share the same capped model slice.
    if len(unique) != 1:
        raise CoreError("MODELS_NOT_IN_ONE_SHARED_LUNA_MODELS_SLICE")
    value = next(iter(unique.values()))
    if value["limit_bytes"] is None or value["limit_bytes"] > MAX_MEMORY:
        raise CoreError("SHARED_CGROUP_LIMIT_NOT_ENFORCED_AT_2_GIB")
    if value["service_limit_bytes"] is None or value["service_limit_bytes"] > MAX_MEMORY:
        raise CoreError("MODEL_SERVICE_CGROUP_LIMIT_EXCEEDS_2_GIB")
    if value["current_bytes"] > MAX_MEMORY:
        raise CoreError("SHARED_CGROUP_USAGE_EXCEEDS_2_GIB")
    return {**value, "within_2_gib": True,
            "headroom_bytes": max(0, value["limit_bytes"] - value["current_bytes"]),
            "utilization_fraction": round(value["current_bytes"] / value["limit_bytes"], 6),
            "service_cgroups": sorted({x["service_path"] for x in observations}),
            "model_pids": pids}


def _verify_model_memory(model_filename: str) -> dict[str, Any]:
    processes = _model_processes()
    selected = [(pid, args) for pid, args in processes if model_filename in " ".join(args)]
    if not selected:
        raise CoreError("MODEL_PROCESS_NOT_FOUND_FOR_MEMORY_ACCOUNTING:" + model_filename)
    return _cgroup_observation([pid for pid, _ in selected])


def _verify_models_unloaded(cgroup_path: str | None = None) -> dict[str, Any]:
    targets = (QWEN3_OMNI_GGUF, QWEN4_GGUF, QWEN3_OMNI_MMPROJ)
    remaining = [(pid, args) for pid, args in _model_processes()
                 if any(name in " ".join(args) for name in targets)]
    if remaining:
        raise CoreError("TARGET_MODEL_PROCESSES_REMAIN_AFTER_STOP")
    if not cgroup_path:
        raise CoreError("FINAL_SHARED_CGROUP_PATH_MISSING")
    group = Path(cgroup_path)
    if not group.exists():
        # systemd may remove an empty transient cgroup after the final process exits.
        return {"target_model_processes_remaining": 0, "cgroup_path": cgroup_path,
                "cgroup_removed_after_unload": True, "memory_current_after_unload_bytes": 0,
                "residual_memory_threshold_bytes": 64 * 1024**2, "memory_released": True}
    try:
        current = int((group / "memory.current").read_text().strip())
        stats = {}
        for line in (group / "memory.stat").read_text().splitlines():
            fields = line.split()
            if len(fields) == 2:
                stats[fields[0]] = int(fields[1])
        anon = stats["anon"]
        file_cache = stats["file"]
        file_mapped = stats["file_mapped"]
    except (OSError, ValueError, KeyError) as exc:
        raise CoreError("FINAL_CGROUP_MEMORY_TELEMETRY_UNAVAILABLE") from exc
    threshold = 64 * 1024**2
    if anon > threshold:
        raise CoreError("MODEL_ANONYMOUS_MEMORY_NOT_RELEASED_AFTER_STOP:" + str(anon))
    if file_mapped > threshold:
        raise CoreError("MODEL_FILE_MAPPING_REMAINS_AFTER_STOP:" + str(file_mapped))
    if current > MAX_MEMORY:
        raise CoreError("SHARED_CGROUP_USAGE_EXCEEDS_2_GIB_AFTER_STOP:" + str(current))
    return {"target_model_processes_remaining": 0, "cgroup_path": cgroup_path,
            "cgroup_removed_after_unload": False, "memory_current_after_unload_bytes": current,
            "anonymous_memory_after_unload_bytes": anon, "file_cache_after_unload_bytes": file_cache,
            "file_mapped_after_unload_bytes": file_mapped,
            "residual_memory_threshold_bytes": threshold,
            "file_cache_reclaimable": True, "memory_released": True,
            "memory_release_scope": "anonymous_and_mapped_inference_memory"}


def _run_verification(workspace: Path, commands: Any) -> list[dict[str, Any]]:
    if commands is None or commands == []:
        commands = ["git diff --check"]
    if not isinstance(commands, list) or len(commands) > 10:
        raise CoreError("VERIFICATION_COMMAND_LIST_INVALID")
    allowed = (
        ("git", "diff", "--check"),
        ("python", "-m", "unittest"),
        ("python3", "-m", "unittest"),
        ("python", "-m", "pytest"),
        ("python3", "-m", "pytest"),
        ("pytest",),
        ("python", "-m", "compileall"),
        ("python3", "-m", "compileall"),
    )
    receipts = []
    for raw in commands:
        if not isinstance(raw, str) or not raw.strip() or len(raw) > 500:
            raise CoreError("VERIFICATION_COMMAND_INVALID")
        argv = shlex.split(raw)
        if not argv or any(token in (";", "&&", "||", "|", ">", "<", "`", "$(") for token in argv):
            raise CoreError("VERIFICATION_COMMAND_UNSAFE")
        if not any(tuple(argv[:len(prefix)]) == prefix for prefix in allowed):
            raise CoreError("VERIFICATION_COMMAND_NOT_ALLOWLISTED:" + raw)
        try:
            proc = subprocess.run(argv, cwd=workspace, text=True, capture_output=True,
                                  timeout=300, check=False, close_fds=True)
        except (OSError, subprocess.SubprocessError) as exc:
            raise CoreError("VERIFICATION_EXECUTION_FAILED:" + type(exc).__name__) from exc
        item = {"argv": argv, "returncode": proc.returncode,
                "stdout": proc.stdout[-6000:], "stderr": proc.stderr[-6000:]}
        receipts.append(item)
        if proc.returncode != 0:
            raise CoreError("VERIFICATION_FAILED:" + raw + ":" + (proc.stderr or proc.stdout)[-1500:])
    return receipts


def _safe_patch(workspace: Path, patch: str) -> dict[str, Any]:
    if not workspace.is_absolute() or not workspace.is_dir() or workspace.is_symlink():
        raise CoreError("WORKSPACE_MUST_BE_EXISTING_ABSOLUTE_DIRECTORY")
    if not patch.startswith("diff --git ") and not patch.startswith("--- "):
        raise CoreError("QWEN4_DID_NOT_RETURN_UNIFIED_DIFF")
    check = subprocess.run(["git", "apply", "--check", "--whitespace=error", "-"],
                           cwd=workspace, input=patch, text=True, capture_output=True)
    already_applied = False
    if check.returncode:
        reverse = subprocess.run(["git", "apply", "--reverse", "--check", "--whitespace=error", "-"],
                                 cwd=workspace, input=patch, text=True, capture_output=True)
        if reverse.returncode:
            raise CoreError("PATCH_REJECTED:" + (check.stderr or check.stdout)[-2000:])
        already_applied = True
    if not already_applied:
        applied = subprocess.run(["git", "apply", "--whitespace=error", "-"],
                                 cwd=workspace, input=patch, text=True, capture_output=True)
        if applied.returncode:
            raise CoreError("PATCH_APPLY_FAILED:" + (applied.stderr or applied.stdout)[-2000:])
    diff = subprocess.run(["git", "diff", "--binary"], cwd=workspace,
                          text=False, capture_output=True, check=True).stdout
    return {"patch_sha256": _sha(patch.encode()), "workspace_diff_sha256": _sha(diff),
            "already_applied_on_recovery": already_applied,
            "changed_files": subprocess.run(["git", "diff", "--name-only"], cwd=workspace,
                text=True, capture_output=True, check=True).stdout.splitlines()}


def _validate_ack(task_id: str, packet: dict[str, Any], ack: dict[str, Any]) -> None:
    if ack.get("received") is not True or ack.get("understood") is not True:
        raise CoreError("QWEN4_RECEIPT_OR_UNDERSTANDING_NOT_CONFIRMED")
    if ack.get("task_id") != task_id:
        raise CoreError("QWEN4_ACK_TASK_ID_MISMATCH")
    if ack.get("objective") != packet["objective"]:
        raise CoreError("QWEN4_ACK_OBJECTIVE_MISMATCH")
    if ack.get("requirements_count") != len(packet["requirements"]):
        raise CoreError("QWEN4_ACK_REQUIREMENTS_COUNT_MISMATCH")
    if ack.get("acceptance_criteria_count") != len(packet["acceptance_criteria"]):
        raise CoreError("QWEN4_ACK_ACCEPTANCE_COUNT_MISMATCH")


def execute_handoff(request_text: str, workspace: Path, store: TaskStore | None = None) -> dict[str, Any]:
    """Run the single shared-budget Qwen3-Omni -> Core -> Qwen4 sequence."""
    if not request_text.strip():
        raise CoreError("TASK_REQUEST_EMPTY")
    store = store or TaskStore()
    task_id = str(uuid.uuid4())
    store.create(task_id, request_text)
    EVIDENCE.mkdir(parents=True, exist_ok=True)
    receipt: dict[str, Any] = {"schema": "LOUKSNA_QWEN3_OMNI_QWEN4_HANDOFF/1.0",
        "task_id": task_id, "models": {"qwen3_omni": QWEN3_OMNI_GGUF, "qwen4": QWEN4_GGUF},
        "shared_memory_limit_bytes": MAX_MEMORY, "events": []}
    lock_fd: int | None = None
    model_start_attempted = False
    try:
        lock_fd = _acquire_model_operation_lock()
        initial_residue = [(pid, args) for pid, args in _model_processes()
                           if any(name in " ".join(args) for name in (QWEN3_OMNI_GGUF, QWEN4_GGUF, QWEN3_OMNI_MMPROJ))]
        if initial_residue:
            raise CoreError("PREEXISTING_TARGET_MODEL_PROCESSES_REMAIN")
        _run_launcher("stop")
        if any(name in " ".join(args) for _pid, args in _model_processes()
               for name in (QWEN3_OMNI_GGUF, QWEN4_GGUF, QWEN3_OMNI_MMPROJ)):
            raise CoreError("TARGET_MODEL_PROCESS_APPEARED_DURING_INITIALIZATION")
        receipt["events"].append({"state": "INITIAL_UNLOADED", "launcher_status": "stop"})
        model_start_attempted = True
        _run_launcher("start", "qwen3-omni")
        qwen3_omni_endpoint = _wait_endpoint(QWEN3_OMNI_GGUF)
        qwen3_omni_memory = _verify_model_memory(QWEN3_OMNI_GGUF)
        store.transition(task_id, "QWEN3_OMNI_ACTIVE", payload={"endpoint": qwen3_omni_endpoint, "memory": qwen3_omni_memory})
        packet_raw, qwen3_omni_inference = _chat_observed(qwen3_omni_endpoint,
            "You are Qwen3-Omni (the installed Qwen3-Omni GGUF model, not a separate agent). Convert the user's request into a precise executable programming task packet. "
            "Return JSON only with task_id, objective, instructions, context, requirements, acceptance_criteria, "
            "verification_commands, and constraints. Do not claim work has been executed.",
            request_text, QWEN3_OMNI_GGUF, max_tokens=192)
        packet = _json_object(packet_raw, "QWEN3_OMNI_TASK_PACKET")
        required = ("objective", "instructions", "context", "requirements", "acceptance_criteria")
        if any(not packet.get(key) for key in required):
            raise CoreError("QWEN3_OMNI_TASK_PACKET_MISSING_REQUIRED_FIELDS")
        if (not isinstance(packet["instructions"], list) or
                not isinstance(packet["requirements"], list) or
                not isinstance(packet["acceptance_criteria"], list) or
                not isinstance(packet["context"], (str, list, dict))):
            raise CoreError("QWEN3_OMNI_TASK_PACKET_TYPE_CONTRACT_INVALID")
        if not packet["requirements"] or not packet["acceptance_criteria"]:
            raise CoreError("QWEN3_OMNI_TASK_PACKET_REQUIREMENTS_OR_ACCEPTANCE_EMPTY")
        packet["task_id"] = task_id
        packet["source_model"] = QWEN3_OMNI_GGUF
        packet["packet_sha256"] = _sha(json.dumps(packet, ensure_ascii=False, sort_keys=True).encode())
        _atomic_json(EVIDENCE / f"{task_id}.packet.json", packet)
        store.transition(task_id, "PACKET_PERSISTED", "packet_json", packet)
        receipt["events"].append({"state": "PACKET_PERSISTED", "packet_sha256": packet["packet_sha256"],
                                  "qwen3_omni_memory": qwen3_omni_memory, "qwen3_omni_inference": qwen3_omni_inference})
        _run_launcher("stop")
        model_start_attempted = False
        qwen3_omni_unload = _verify_models_unloaded(qwen3_omni_memory["path"])
        receipt["events"].append({"state": "QWEN3_OMNI_UNLOADED", **qwen3_omni_unload})
        model_start_attempted = True
        _run_launcher("start", "qwen4")
        if any(QWEN3_OMNI_GGUF in " ".join(args) or QWEN3_OMNI_MMPROJ in " ".join(args)
               for _pid, args in _model_processes()):
            raise CoreError("QWEN3_OMNI_PROCESS_STILL_ACTIVE_WHEN_QWEN4_STARTS")
        qwen_endpoint = _wait_endpoint(QWEN4_GGUF)
        qwen_memory = _verify_model_memory(QWEN4_GGUF)
        if (qwen3_omni_memory["path"] != qwen_memory["path"] or
                qwen3_omni_memory["limit_bytes"] != qwen_memory["limit_bytes"]):
            raise CoreError("QWEN3_OMNI_AND_QWEN4_NOT_IN_THE_SAME_SHARED_CGROUP")
        store.transition(task_id, "QWEN4_ACTIVE", payload={"endpoint": qwen_endpoint, "memory": qwen_memory})
        ack_raw, qwen4_ack_inference = _chat_observed(qwen_endpoint,
            "You are Qwen4, the persistent execution model. Read the task packet and confirm receipt. "
            "Return JSON only: {received:boolean, understood:boolean, task_id:string, objective:string, "
            "requirements_count:integer, acceptance_criteria_count:integer, blockers:array}. "
            "Do not claim execution yet.",
            json.dumps(packet, ensure_ascii=False, sort_keys=True), QWEN4_GGUF, max_tokens=96)
        ack = _json_object(ack_raw, "QWEN4_ACK")
        _validate_ack(task_id, packet, ack)
        _atomic_json(EVIDENCE / f"{task_id}.ack.json", ack)
        store.transition(task_id, "QWEN4_ACK_PERSISTED", "ack_json", ack)
        receipt["events"].append({"state": "QWEN4_ACK_PERSISTED", "ack_sha256": _sha(
            json.dumps(ack, sort_keys=True).encode()), "qwen4_memory": qwen_memory})
        execution_raw, qwen4_execution_inference = _chat_observed(qwen_endpoint,
            "Execute the programming task described in this packet. Return JSON only with "
            "status, summary, unified_diff, verification_plan, and risks. Produce a minimal git unified diff. "
            "Do not say completed unless the diff is included.",
            json.dumps(packet, ensure_ascii=False, sort_keys=True), QWEN4_GGUF, max_tokens=192)
        execution = _json_object(execution_raw, "QWEN4_EXECUTION")
        if execution.get("status") not in ("PATCH_READY", "COMPLETED") or not execution.get("unified_diff"):
            raise CoreError("QWEN4_EXECUTION_DID_NOT_PRODUCE_PATCH")
        store.transition(task_id, "PATCH_READY", "result_json",
                         {"execution": execution, "model": QWEN4_GGUF, "task_id": task_id})
        patch_result = _safe_patch(workspace, execution["unified_diff"])
        verification = _run_verification(workspace, packet.get("verification_commands"))
        result = {"execution": execution, "patch": patch_result, "verification": verification,
                  "model": QWEN4_GGUF, "task_id": task_id}
        _atomic_json(EVIDENCE / f"{task_id}.result.json", result)
        store.transition(task_id, "PATCH_APPLIED", "result_json", result)
        receipt["events"].append({"state": "PATCH_APPLIED", **patch_result})
        _run_launcher("stop")
        model_start_attempted = False
        unload = _verify_models_unloaded(qwen_memory["path"])
        receipt["events"].append({"state": "MODELS_UNLOADED", **unload})
        store.transition(task_id, "COMPLETED", payload={"models_unloaded": True, "unload": unload})
        receipt.update({"status": "PASS", "certification": "NOT_GRANTED",
                        "models_unloaded": True, "unload": unload,
                        "qwen3_omni_inference": qwen3_omni_inference,
                        "qwen4_ack_inference": qwen4_ack_inference,
                        "qwen4_execution_inference": qwen4_execution_inference,
                        "task_state": store.get(task_id)["state"]})
    except Exception as exc:
        if model_start_attempted:
            try:
                _run_launcher("stop")
                receipt["events"].append({"state": "FAIL_CLOSED_UNLOAD_ATTEMPTED"})
            except Exception as unload_exc:
                receipt["events"].append({"state": "UNLOAD_FAILED", "error": str(unload_exc)})
        try:
            store.transition(task_id, "FAILED", payload={"error": str(exc)})
        except Exception:
            pass
        receipt.update({"status": "FAIL_CLOSED", "certification": "NOT_GRANTED",
                        "error": str(exc), "task_state": store.get(task_id)["state"]})
    finally:
        if lock_fd is not None:
            _release_model_operation_lock(lock_fd)
    receipt["receipt_sha256"] = _sha(json.dumps(receipt, ensure_ascii=False, sort_keys=True).encode())
    _atomic_json(EVIDENCE / f"{task_id}.receipt.json", receipt)
    return receipt


def resume_task(task_id: str, workspace: Path, store: TaskStore | None = None) -> dict[str, Any]:
    """Resume from a durable Qwen3-Omni packet/ack/patch checkpoint without rerunning Qwen3-Omni."""
    store = store or TaskStore()
    task = store.get(task_id)
    if task["state"] == "COMPLETED":
        return {"status": "ALREADY_COMPLETED", "task": task, "certification": "NOT_GRANTED"}
    packet = task.get("packet")
    if not packet:
        raise CoreError("RECOVERY_CHECKPOINT_HAS_NO_QWEN3_OMNI_PACKET")
    qwen3_omni_event = next((event for event in task["events"]
                       if event["state"] == "QWEN3_OMNI_ACTIVE" and event["payload"].get("memory")), None)
    if not qwen3_omni_event:
        raise CoreError("RECOVERY_CHECKPOINT_HAS_NO_QWEN3_OMNI_CGROUP_EVIDENCE")
    qwen3_omni_memory = qwen3_omni_event["payload"]["memory"]
    EVIDENCE.mkdir(parents=True, exist_ok=True)
    receipt: dict[str, Any] = {"schema": "LOUKSNA_QWEN3_OMNI_QWEN4_RECOVERY/1.0",
        "task_id": task_id, "resumed_from_state": task["state"],
        "models": {"qwen3_omni": QWEN3_OMNI_GGUF, "qwen4": QWEN4_GGUF},
        "shared_memory_limit_bytes": MAX_MEMORY, "events": []}
    lock_fd = _acquire_model_operation_lock()
    model_start_attempted = False
    try:
        if not workspace.is_absolute() or not workspace.is_dir() or workspace.is_symlink():
            raise CoreError("WORKSPACE_MUST_BE_EXISTING_ABSOLUTE_DIRECTORY")
        active_targets = [(pid, args) for pid, args in _model_processes()
                          if any(name in " ".join(args) for name in (QWEN3_OMNI_GGUF, QWEN4_GGUF, QWEN3_OMNI_MMPROJ))]
        if active_targets:
            raise CoreError("PREEXISTING_TARGET_MODEL_PROCESSES_REMAIN_DURING_RECOVERY")
        _run_launcher("stop")
        qwen3_omni_unload = _verify_models_unloaded(qwen3_omni_memory["path"])
        receipt["events"].append({"state": "QWEN3_OMNI_UNLOADED_DURING_RECOVERY", **qwen3_omni_unload})
        model_start_attempted = True
        _run_launcher("start", "qwen4")
        if any(QWEN3_OMNI_GGUF in " ".join(args) or QWEN3_OMNI_MMPROJ in " ".join(args)
               for _pid, args in _model_processes()):
            raise CoreError("QWEN3_OMNI_PROCESS_STILL_ACTIVE_WHEN_QWEN4_RESUMES")
        endpoint = _wait_endpoint(QWEN4_GGUF)
        qwen_memory = _verify_model_memory(QWEN4_GGUF)
        if (qwen3_omni_memory["path"] != qwen_memory["path"] or
                qwen3_omni_memory["limit_bytes"] != qwen_memory["limit_bytes"]):
            raise CoreError("RECOVERED_QWEN4_NOT_IN_QWEN3_OMNI_SHARED_CGROUP")
        store.transition(task_id, "QWEN4_ACTIVE", payload={"endpoint": endpoint, "memory": qwen_memory})
        ack = task.get("ack")
        qwen4_ack_inference = None
        qwen4_execution_inference = None
        if not ack:
            ack_raw, qwen4_ack_inference = _chat_observed(endpoint,
                "You are Qwen4, the persistent execution model. Read the task packet and confirm receipt. "
                "Return JSON only: {received:boolean, understood:boolean, task_id:string, objective:string, "
                "requirements_count:integer, acceptance_criteria_count:integer, blockers:array}. "
                "Do not claim execution yet.",
                json.dumps(packet, ensure_ascii=False, sort_keys=True), QWEN4_GGUF, max_tokens=96)
            ack = _json_object(ack_raw, "QWEN4_ACK")
            _validate_ack(task_id, packet, ack)
            _atomic_json(EVIDENCE / f"{task_id}.ack.json", ack)
            store.transition(task_id, "QWEN4_ACK_PERSISTED", "ack_json", ack)
        else:
            _validate_ack(task_id, packet, ack)
        execution = (task.get("result") or {}).get("execution")
        if not execution:
            execution_raw, qwen4_execution_inference = _chat_observed(endpoint,
                "Execute the programming task described in this packet. Return JSON only with "
                "status, summary, unified_diff, verification_plan, and risks. Produce a minimal git unified diff. "
                "Do not say completed unless the diff is included.",
                json.dumps(packet, ensure_ascii=False, sort_keys=True), QWEN4_GGUF, max_tokens=192)
            execution = _json_object(execution_raw, "QWEN4_EXECUTION")
            if execution.get("status") not in ("PATCH_READY", "COMPLETED") or not execution.get("unified_diff"):
                raise CoreError("QWEN4_EXECUTION_DID_NOT_PRODUCE_PATCH")
            store.transition(task_id, "PATCH_READY", "result_json",
                             {"execution": execution, "model": QWEN4_GGUF, "task_id": task_id})
        patch_result = _safe_patch(workspace, execution["unified_diff"])
        verification = _run_verification(workspace, packet.get("verification_commands"))
        result = {"execution": execution, "patch": patch_result, "verification": verification,
                  "model": QWEN4_GGUF, "task_id": task_id}
        _atomic_json(EVIDENCE / f"{task_id}.result.json", result)
        store.transition(task_id, "PATCH_APPLIED", "result_json", result)
        _run_launcher("stop")
        model_start_attempted = False
        unload = _verify_models_unloaded(qwen_memory["path"])
        store.transition(task_id, "COMPLETED", payload={"models_unloaded": True, "unload": unload})
        receipt.update({"status": "PASS", "certification": "NOT_GRANTED",
                        "models_unloaded": True, "unload": unload,
                        "qwen4_memory": qwen_memory, "qwen4_ack_inference": qwen4_ack_inference,
                        "qwen4_execution_inference": qwen4_execution_inference,
                        "patch": patch_result, "verification": verification,
                        "task_state": store.get(task_id)["state"]})
    except Exception as exc:
        if model_start_attempted:
            try:
                _run_launcher("stop")
            except Exception:
                pass
        try:
            store.transition(task_id, "FAILED", payload={"recovery_error": str(exc)})
        except Exception:
            pass
        receipt.update({"status": "FAIL_CLOSED", "certification": "NOT_GRANTED",
                        "error": str(exc), "task_state": store.get(task_id)["state"]})
    finally:
        _release_model_operation_lock(lock_fd)
    receipt["receipt_sha256"] = _sha(json.dumps(receipt, ensure_ascii=False, sort_keys=True).encode())
    _atomic_json(EVIDENCE / f"{task_id}.recovery.json", receipt)
    return receipt


def recover(task_id: str, store: TaskStore | None = None) -> dict[str, Any]:
    """Read durable task/checkpoint state without waking either model."""
    return (store or TaskStore()).get(task_id)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Sequential Qwen3-Omni -> Qwen4 persistent Core")
    sub = parser.add_subparsers(dest="command", required=True)
    run = sub.add_parser("run")
    run.add_argument("--request", required=True)
    run.add_argument("--workspace", required=True)
    get = sub.add_parser("recover")
    get.add_argument("--task-id", required=True)
    resume = sub.add_parser("resume")
    resume.add_argument("--task-id", required=True)
    resume.add_argument("--workspace", required=True)
    args = parser.parse_args(argv)
    try:
        if args.command == "recover":
            print(json.dumps(recover(args.task_id), ensure_ascii=False, indent=2))
            return 0
        if args.command == "resume":
            receipt = resume_task(args.task_id, Path(args.workspace).expanduser().resolve())
            print(json.dumps(receipt, ensure_ascii=False, indent=2))
            return 0 if receipt["status"] in ("PASS", "ALREADY_COMPLETED") else 2
        receipt = execute_handoff(args.request, Path(args.workspace).expanduser().resolve())
        print(json.dumps(receipt, ensure_ascii=False, indent=2))
        return 0 if receipt["status"] == "PASS" else 2
    except (CoreError, OSError, ValueError) as exc:
        print(json.dumps({"status": "FAIL_CLOSED", "error": str(exc),
                          "certification": "NOT_GRANTED"}, ensure_ascii=False), flush=True)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
