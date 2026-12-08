#!/usr/bin/env python3
"""Luna local task runtime: durable queue, Qwen4 receipt, bounded tools and audit ledger."""
from __future__ import annotations
import argparse, hashlib, importlib.util, json, os, re, shutil, subprocess, sys, tempfile, threading, time, urllib.error, urllib.request
try:
    import fcntl
except ImportError:
    fcntl = None
from pathlib import Path
from urllib.parse import urlencode

HOME = Path.home().resolve()
ROOT = Path(__file__).resolve().parent
STATE = ROOT / "state"
QUEUE = STATE / "queue"
LEDGER = STATE / "events.jsonl"
MODEL = os.environ.get("LUNA_QWEN4_ENDPOINT", "http://127.0.0.1:9931").rstrip("/")
KNOWLEDGE_SOURCE = Path(__file__).resolve().parents[1] / "knowledge" / "luna_knowledge.py"
_knowledge_spec = importlib.util.spec_from_file_location("luna_knowledge_runtime", KNOWLEDGE_SOURCE)
knowledge = importlib.util.module_from_spec(_knowledge_spec)
_knowledge_spec.loader.exec_module(knowledge)
MAX_ROUNDS = int(os.environ.get("LUNA_QWEN4_MAX_ROUNDS", "48"))
if not 1 <= MAX_ROUNDS <= 100:
    raise RuntimeError("LUNA_QWEN4_MAX_ROUNDS must be between 1 and 100")
MAX_FILE = 256_000
MAX_READ_CHUNK = 12_000
MAX_OBSERVATION_LEDGER = 128 * 1024 * 1024
BLOCKED = {"Louksna.md", "LEEME.txt"}
BLOCKED_PARTS = {"CUSTOSZ", "custosz", ".git", ".ssh", ".gnupg", ".aws", "secrets", ".secrets"}
SENSITIVE_NAMES = {".env", ".env.local", ".env.production", ".npmrc", ".pypirc", ".netrc", "id_rsa", "id_ed25519", "credentials.json", "token.json"}
SENSITIVE_EXTENSIONS = {".pem", ".key", ".p12", ".pfx", ".jks"}
EXTENSIONS = {".py", ".toml", ".yaml", ".yml", ".json", ".jsonl", ".csv", ".xml", ".md", ".txt", ".rst", ".sh", ".service", ".ini", ".cfg", ".html", ".css", ".js", ".ts", ".patch", ".diff"}
ALLOWED_FILENAMES = {".gitignore", ".gitattributes", "Dockerfile", "Makefile", "Justfile", "LICENSE"}

def canonical(value):
    return json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(",", ":"), allow_nan=False).encode()

def digest(value):
    return hashlib.sha256(value if isinstance(value, bytes) else canonical(value)).hexdigest()

def lock_fd(fd, blocking=True):
    if fcntl is not None:
        fcntl.flock(fd, fcntl.LOCK_EX | (0 if blocking else fcntl.LOCK_NB))
    else:
        import msvcrt
        os.lseek(fd, 0, os.SEEK_SET)
        try:
            msvcrt.locking(fd, msvcrt.LK_LOCK if blocking else msvcrt.LK_NBLCK, 1)
        except OSError as exc:
            if not blocking: raise BlockingIOError(str(exc)) from exc
            raise

def unlock_fd(fd):
    if fcntl is not None:
        fcntl.flock(fd, fcntl.LOCK_UN)
    else:
        import msvcrt
        os.lseek(fd, 0, os.SEEK_SET)
        msvcrt.locking(fd, msvcrt.LK_UNLCK, 1)

def secure_mode(fd, mode=0o600):
    if hasattr(os, "fchmod"): os.fchmod(fd, mode)

def secure_state():
    STATE.mkdir(parents=True, exist_ok=True, mode=0o700)
    QUEUE.mkdir(parents=True, exist_ok=True, mode=0o700)
    for p in (STATE, QUEUE):
        if p.is_symlink() or not p.is_dir(): raise RuntimeError(f"unsafe state path: {p}")
        os.chmod(p, 0o700)

def event(kind, data):
    secure_state()
    fd = os.open(LEDGER, os.O_CREAT | os.O_RDWR | os.O_APPEND | getattr(os, "O_NOFOLLOW", 0), 0o600)
    try:
        lock_fd(fd, True)
        os.lseek(fd, 0, os.SEEK_SET); raw = b""
        while True:
            chunk = os.read(fd, 65536)
            if not chunk: break
            raw += chunk
        previous = "0" * 64
        for line in raw.splitlines():
            item = json.loads(line); claimed = item.pop("sha256", None)
            if item.get("previous") != previous or claimed != digest(item):
                raise RuntimeError("event ledger integrity failure")
            previous = claimed
        rec = {"schema":"luna.task.event.v1", "at":time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
               "kind":kind, "previous":previous, "data":data}
        rec["sha256"] = digest(rec)
        os.lseek(fd, 0, os.SEEK_END); os.write(fd, canonical(rec) + b"\n"); os.fsync(fd)
        return rec
    finally: os.close(fd)

def safe_workspace(value):
    p = Path(value).expanduser()
    if not p.is_absolute(): raise ValueError("workspace must be an absolute path")
    p = p.resolve(strict=True)
    if not p.is_dir() or p == HOME or HOME not in p.parents:
        raise ValueError("workspace must be an existing directory below the user's home")
    if any(x in BLOCKED_PARTS for x in p.parts): raise ValueError("workspace is excluded")
    return p

def task_path(task_id):
    if not task_id or any(c not in "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789-_" for c in task_id):
        raise ValueError("invalid task id")
    return QUEUE / f"{task_id}.json"

def accept(task_id):
    task = load_task(task_id)
    if task["state"] != "QUEUED": raise RuntimeError("only QUEUED tasks can be accepted")
    authorization = {"by":"LOCAL_OPERATOR", "authorized_at":time.time(),
                     "task_sha256":digest({"task_id":task_id,"workspace":task["workspace"],"objective":task["objective"]})}
    task["state"]="AUTHORIZED"; task["authorization"]=authorization; task["receipt"]=None
    save_task(task); event("TASK_AUTHORIZED", {"task_id":task_id,"authorization":authorization})
    return task

def load_task(task_id):
    p = task_path(task_id)
    if p.is_symlink() or not p.is_file(): raise FileNotFoundError(task_id)
    return json.loads(p.read_text())

def save_task(task):
    secure_state()
    p = task_path(task["task_id"])
    fd, tmp = tempfile.mkstemp(prefix=".task-", dir=QUEUE)
    try:
        secure_mode(fd, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(task, f, ensure_ascii=False, sort_keys=True); f.flush(); os.fsync(f.fileno())
        os.replace(tmp, p)
    finally:
        if os.path.exists(tmp): os.unlink(tmp)

def git_environment():
    env=os.environ.copy()
    for key in list(env):
        if key.startswith("GIT_"): env.pop(key,None)
    env["GIT_TERMINAL_PROMPT"]="0"
    env["GIT_OPTIONAL_LOCKS"]="0"
    return env


def git_exec(root, arguments, timeout=45, check=True):
    p=subprocess.run(["git","-C",str(root),*arguments],cwd=str(root),stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True,timeout=timeout,env=git_environment())
    if check and p.returncode:
        raise RuntimeError("git "+ " ".join(arguments[:3]) + f" failed ({p.returncode}): " + p.stdout[-2500:])
    return p


def configured_github_repository():
    value=os.environ.get("LUNA_GITHUB_REPOSITORY")
    if not value:
        config=HOME/".config/luna/voice.env"
        if config.is_file() and not config.is_symlink():
            for line in config.read_text(encoding="utf-8").splitlines():
                if line.strip().startswith("LUNA_GITHUB_REPOSITORY="):
                    value=line.split("=",1)[1].strip().strip(chr(34)).strip(chr(39))
                    break
    value=value or "Plomillo/luna-linux-bridge"
    if not re.fullmatch(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+",value):
        raise RuntimeError("LUNA_GITHUB_REPOSITORY must be owner/repository")
    return value


def github_repo_identity(root):
    git_marker=root/".git"
    if git_marker.is_symlink(): raise RuntimeError("Git metadata symlink rejected")
    if not git_marker.exists(): return None
    top=git_exec(root,["rev-parse","--show-toplevel"]).stdout.strip()
    if Path(top).resolve()!=root.resolve():
        raise RuntimeError("Git workspace must be the repository root")
    remote=git_exec(root,["remote","get-url","origin"]).stdout.strip()
    normalized=remote.replace("git@github.com:","https://github.com/").removesuffix(".git").rstrip("/")
    expected=configured_github_repository()
    if normalized.casefold()!=("https://github.com/"+expected).casefold():
        raise RuntimeError("Git workspace origin does not match the authorized repository")
    return expected


def prepare_github_branch(root, task_id):
    repository=github_repo_identity(root)
    if repository is None: return None
    status=git_exec(root,["status","--porcelain","--untracked-files=all"]).stdout
    if status.strip():
        raise RuntimeError("GitHub workspace manager is not clean; refusing to create a task worktree")
    git_exec(root,["fetch","--no-tags","origin","main"],timeout=180)
    branch="luna/qwen4/"+task_id
    target=(root.parent/"worktrees"/task_id).resolve()
    if target.exists() or target.is_symlink():
        raise RuntimeError("task worktree path already exists or is unsafe")
    target.parent.mkdir(parents=True,exist_ok=True,mode=0o700)
    git_exec(root,["worktree","add","-b",branch,str(target),"origin/main"],timeout=240)
    base_sha=git_exec(target,["rev-parse","HEAD"]).stdout.strip()
    event("GITHUB_TASK_BRANCH_PREPARED",{"task_id":task_id,"repository":repository,"branch":branch,"base":"main","base_sha":base_sha,"workspace":str(target)})
    return {"repository":repository,"branch":branch,"base":"main","base_sha":base_sha,"workspace":str(target)}


def validate_repo_path(root, rel, must_exist=True):
    path=checked_path(root,rel,must_exist=must_exist)
    if path.name in BLOCKED or path.name in SENSITIVE_NAMES or path.suffix.lower() in SENSITIVE_EXTENSIONS:
        raise ValueError("protected or sensitive repository path")
    if any(part in BLOCKED_PARTS for part in Path(rel).parts):
        raise ValueError("protected repository path")
    if path.name.startswith(".env") and path.name not in (".env.example",".env.sample",".env.template"):
        raise ValueError("environment secrets are not accessible")
    return path


def require_qwen_branch(root):
    repository=github_repo_identity(root)
    if repository is None: raise RuntimeError("GitHub operation requires the configured repository workspace")
    branch=git_exec(root,["branch","--show-current"]).stdout.strip()
    if not branch.startswith("luna/qwen4/"):
        raise RuntimeError("Qwen4 Git writes are restricted to luna/qwen4/* branches")
    return repository,branch


def github_command(root, arguments, timeout=60):
    env=git_environment()
    p=subprocess.run(["gh",*arguments],cwd=str(root),stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True,timeout=timeout,env=env)
    if p.returncode:
        raise RuntimeError("GitHub CLI operation failed: "+p.stdout[-2500:])
    return p.stdout.strip()


def submit(workspace, objective):
    if not isinstance(objective, str) or not objective.strip() or len(objective) > 12000:
        raise ValueError("objective must contain 1..12000 characters")
    root = safe_workspace(workspace)
    task_id = time.strftime("%Y%m%dT%H%M%S", time.gmtime()) + "-" + os.urandom(4).hex()
    github = prepare_github_branch(root,task_id)
    task_root=Path(github["workspace"]) if github else root
    task = {"schema":"luna.task.v1", "task_id":task_id, "workspace":str(task_root), "objective":objective.strip(),
            "state":"QUEUED", "created_at":time.time(), "owner":"QWEN4", "receipt":None, "checkpoint":None,
            "result":None, "error":None, "github":github}
    save_task(task); event("TASK_QUEUED", {"task_id":task_id, "workspace":str(task_root), "objective_sha256":digest(objective.strip()),"github":github})
    return task

def checked_path(root, rel, must_exist=True):
    relp = Path(rel)
    if relp.is_absolute() or ".." in relp.parts or not relp.parts: raise ValueError("invalid relative path")
    cur = root
    for part in relp.parts:
        cur = cur / part
        if cur.is_symlink(): raise ValueError("symlink path rejected")
    if must_exist and not cur.exists(): raise FileNotFoundError(rel)
    resolved = cur.resolve(strict=must_exist)
    if root not in resolved.parents: raise ValueError("path escapes workspace")
    return resolved

def read_target(root, rel):
    p = checked_path(root, rel)
    if not p.is_file(): raise ValueError("read path is not a regular file")
    if p.name in BLOCKED or p.name in SENSITIVE_NAMES or p.suffix.lower() in SENSITIVE_EXTENSIONS or any(x in BLOCKED_PARTS for x in p.parts):
        raise ValueError("protected or sensitive path")
    if p.name.startswith(".env") and p.name not in (".env.example", ".env.sample", ".env.template"):
        raise ValueError("environment secrets are not accessible")
    if p.stat().st_size > MAX_FILE: raise ValueError("file exceeds 256 KiB")
    return p.read_text(encoding="utf-8", errors="replace")


def read_target_range(root, rel, *, start_line=None, end_line=None, offset=0, limit=MAX_READ_CHUNK):
    """Read a bounded file window; never return an unbounded file to the model."""
    if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= MAX_READ_CHUNK:
        raise ValueError(f"limit must be between 1 and {MAX_READ_CHUNK} bytes")
    if isinstance(offset, bool) or not isinstance(offset, int) or offset < 0:
        raise ValueError("offset must be a non-negative integer")
    if (start_line is None) != (end_line is None):
        raise ValueError("start_line and end_line must be supplied together")
    if start_line is not None:
        if any(isinstance(x, bool) or not isinstance(x, int) or x < 1 for x in (start_line, end_line)) or end_line < start_line:
            raise ValueError("invalid line range")
    path = checked_path(root, rel)
    if not path.is_file(): raise ValueError("read path is not a regular file")
    if path.name in BLOCKED or path.name in SENSITIVE_NAMES or path.suffix.lower() in SENSITIVE_EXTENSIONS or any(x in BLOCKED_PARTS for x in path.parts):
        raise ValueError("protected or sensitive path")
    if path.name.startswith(".env") and path.name not in (".env.example", ".env.sample", ".env.template"):
        raise ValueError("environment secrets are not accessible")
    size = path.stat().st_size
    if size > MAX_FILE: raise ValueError("file exceeds 256 KiB")
    raw = path.read_bytes()
    text = raw.decode("utf-8", errors="replace")
    if start_line is not None:
        lines = text.splitlines(keepends=True)
        selected = "".join(lines[start_line - 1:end_line])
        encoded = selected.encode("utf-8")
        truncated = len(encoded) > limit
        content = encoded[:limit].decode("utf-8", errors="ignore")
        first_line = start_line
        last_line = min(end_line, start_line + content.count("\n"))
        next_offset = None
    else:
        encoded = raw[offset:offset + limit]
        content = encoded.decode("utf-8", errors="replace")
        truncated = offset + len(encoded) < size
        first_line = text.count("\n", 0, offset) + 1
        last_line = first_line + content.count("\n")
        next_offset = offset + len(encoded) if truncated else None
    return {"path": rel, "content": content, "total_bytes": size, "file_sha256": hashlib.sha256(raw).hexdigest(),
            "start_line": first_line, "end_line": last_line, "offset": offset if start_line is None else None,
            "next_offset": next_offset, "truncated": truncated}



def list_target(root, rel, limit=100, recursive=False):
    if not isinstance(rel, str) or not rel.strip():
        raise ValueError("directory path required")
    if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= 200:
        raise ValueError("limit must be between 1 and 200")
    if not isinstance(recursive, bool):
        raise ValueError("recursive must be a boolean")
    base = root if rel in (".", "./") else checked_path(root, rel, must_exist=True)
    if not base.is_dir():
        raise ValueError("list_files path must be a directory")
    iterator = base.rglob("*") if recursive else base.iterdir()
    entries = []
    for item in sorted(iterator, key=lambda value: value.as_posix()):
        if item.is_symlink():
            continue
        relative = item.relative_to(root).as_posix()
        parts = Path(relative).parts
        if any(part in BLOCKED_PARTS for part in parts):
            continue
        if item.name in BLOCKED or item.name in SENSITIVE_NAMES or item.suffix.lower() in SENSITIVE_EXTENSIONS:
            continue
        if item.is_dir():
            entry = {"path": relative, "type": "directory"}
        elif item.is_file():
            entry = {"path": relative, "type": "file", "bytes": item.stat().st_size}
        else:
            continue
        entries.append(entry)
        if len(entries) > limit:
            break
    truncated = len(entries) > limit
    return {"directory": rel, "entries": entries[:limit], "count": min(len(entries), limit), "truncated": truncated}


def verify_event_ledger(task_id=None):
    """Read-only, fail-closed verification of the complete append-only event chain."""
    if STATE.is_symlink() or QUEUE.is_symlink() or LEDGER.is_symlink() or not STATE.is_dir() or not QUEUE.is_dir() or not LEDGER.is_file():
        raise RuntimeError("event ledger or parent state path missing/unsafe")
    flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0)
    fd = os.open(LEDGER, flags)
    try:
        if fcntl is not None:
            fcntl.flock(fd, fcntl.LOCK_SH)
        else:
            import msvcrt
            msvcrt.locking(fd, msvcrt.LK_RLCK, 1)
        st = os.fstat(fd)
        if not __import__("stat").S_ISREG(st.st_mode) or st.st_size > MAX_OBSERVATION_LEDGER:
            raise RuntimeError("event ledger is not a regular file or exceeds observation limit")
        chunks=[]; total=0
        while True:
            chunk=os.read(fd, 1024 * 1024)
            if not chunk: break
            total += len(chunk)
            if total > MAX_OBSERVATION_LEDGER: raise RuntimeError("event ledger exceeds observation limit")
            chunks.append(chunk)
        raw=b"".join(chunks)
    finally:
        try:
            if fcntl is not None:
                fcntl.flock(fd, fcntl.LOCK_UN)
            else:
                import msvcrt
                msvcrt.locking(fd, msvcrt.LK_UNLCK, 1)
        finally:
            os.close(fd)
    previous="0" * 64
    count=0
    latest=None
    if raw and not raw.endswith(b"\n"):
        raise RuntimeError("event ledger has an incomplete trailing record")
    for number, line in enumerate(raw.splitlines(), 1):
        if not line: raise RuntimeError(f"event ledger contains an empty record at line {number}")
        try: item=json.loads(line)
        except Exception as exc: raise RuntimeError(f"event ledger JSON failure at line {number}") from exc
        if not isinstance(item, dict) or item.get("schema") != "luna.task.event.v1":
            raise RuntimeError(f"event ledger schema failure at line {number}")
        claimed=item.get("sha256")
        body={k:v for k,v in item.items() if k != "sha256"}
        if item.get("previous") != previous or not isinstance(claimed, str) or claimed != digest(body):
            raise RuntimeError(f"event ledger hash-chain failure at line {number}")
        if not isinstance(item.get("kind"), str) or not isinstance(item.get("data"), dict):
            raise RuntimeError(f"event ledger record shape failure at line {number}")
        previous=claimed
        count += 1
        if item["kind"] == "QWEN4_INFERENCE_PROGRESS" and (task_id is None or item["data"].get("task_id") == task_id):
            latest={"at":item.get("at"), "data":item["data"], "sha256":claimed}
    return {"integrity":"VALID", "event_count":count, "head_sha256":previous, "latest_progress":latest}


def status_with_observation(task_id):
    task=load_task(task_id)
    ledger=verify_event_ledger(task_id)
    sample=ledger["latest_progress"]
    percent=None
    percent_reason="NO_INFERENCE_SAMPLE" if sample is None else "TOTAL_PROMPT_TOKEN_COUNT_NOT_REPORTED"
    if sample is not None:
        data=sample["data"]
        total=data.get("n_prompt_tokens_total")
        processed=data.get("n_prompt_tokens_processed")
        cached=data.get("n_prompt_tokens_cache", 0)
        if total is None:
            # llama.cpp /slots grows n_prompt_tokens as decoded tokens are appended.
            # Derive the original input length only when the decoded counter is present.
            prompt_positions=data.get("n_prompt_tokens")
            decoded=data.get("n_decoded")
            if (isinstance(prompt_positions, int) and not isinstance(prompt_positions, bool)
                    and isinstance(decoded, int) and not isinstance(decoded, bool)
                    and prompt_positions >= 0 and decoded >= 0 and prompt_positions >= decoded):
                total=prompt_positions-decoded+1
        if isinstance(total, int) and not isinstance(total, bool) and total > 0:
            valid_processed=(isinstance(processed, int) and not isinstance(processed, bool)
                and isinstance(cached, int) and not isinstance(cached, bool)
                and processed >= 0 and cached >= 0 and processed + cached <= total)
            if valid_processed:
                percent=round((processed + cached) * 100 / total, 2)
                percent_reason=None
            else:
                percent_reason="INVALID_PROMPT_TOKEN_COUNTERS"
    task["progress_observation"]={"ledger_integrity":ledger["integrity"], "ledger_event_count":ledger["event_count"],
        "ledger_head_sha256":ledger["head_sha256"], "latest_inference_sample":sample,
        "prompt_prefill_percent":percent, "prompt_prefill_percent_reason":percent_reason,
        "scope":"PROMPT_PREFILL_ONLY_NOT_TASK_COMPLETION"}
    return task


def write_target(root, rel, content):
    relp = Path(rel)
    if relp.is_absolute() or ".." in relp.parts or not relp.parts: raise ValueError("invalid relative path")
    if relp.name in BLOCKED or relp.name in SENSITIVE_NAMES or relp.suffix.lower() in SENSITIVE_EXTENSIONS or any(x in BLOCKED_PARTS for x in relp.parts):
        raise ValueError("protected or sensitive path")
    if relp.name.startswith(".env") and relp.name not in (".env.example", ".env.sample", ".env.template"):
        raise ValueError("environment secrets are not writable")
    if relp.suffix.lower() not in EXTENSIONS and relp.name not in ALLOWED_FILENAMES: raise ValueError("file extension not allowlisted")
    p = root / relp
    cur = root
    for part in relp.parts[:-1]:
        cur = cur / part
        if cur.is_symlink(): raise ValueError("symlink path rejected")
    p.parent.mkdir(parents=True, exist_ok=True)
    p = checked_path(root, rel, must_exist=False)
    if p.exists() and not p.is_file(): raise ValueError("target is not a regular file")
    if p.exists() and p.read_text(encoding="utf-8", errors="replace") == content:
        return {"path":rel, "sha256":digest(content), "unchanged":True, "backup":None}
    if len(content.encode()) > MAX_FILE: raise ValueError("file exceeds 256 KiB")
    backup = None
    if p.exists():
        backup_dir = STATE / "backups" / task_context["task_id"]
        backup_dir.mkdir(parents=True, exist_ok=True, mode=0o700)
        backup = backup_dir / (rel.replace("/", "__") + "." + str(int(time.time() * 1000)) + ".bak")
        shutil.copy2(p, backup)
    fd, tmp = tempfile.mkstemp(prefix=".luna-write-", dir=p.parent)
    try:
        secure_mode(fd, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as f: f.write(content); f.flush(); os.fsync(f.fileno())
        os.replace(tmp, p)
    finally:
        if os.path.exists(tmp): os.unlink(tmp)
    event("FILE_WRITTEN", {"task_id":task_context["task_id"], "path":rel, "sha256":digest(content), "backup":str(backup) if backup else None})
    return {"path":rel, "sha256":digest(content), "backup":str(backup) if backup else None}

def run_checks(root, profile, paths=None):
    paths = paths or []
    if not isinstance(paths, list) or any(not isinstance(x, str) for x in paths): raise ValueError("paths must be strings")
    safe = []
    for rel in paths:
        p = checked_path(root, rel)
        if not p.is_file(): raise ValueError("check path is not a regular file")
        safe.append(str(p))
    if profile == "git-diff-check": cmd = ["git", "-C", str(root), "diff", "--check"]
    elif profile == "git-status": cmd = ["git", "-C", str(root), "status", "--short"]
    elif profile == "python-compile" and safe: cmd = [sys.executable, "-m", "py_compile", *safe]
    elif profile == "unittest": cmd = [sys.executable, "-m", "unittest", "discover", "-s", "tests", "-v"]
    elif profile == "unittest-discover": cmd = [sys.executable, "-m", "unittest", "discover", "-s", ".", "-p", "test_*.py", "-v"]
    elif profile == "pytest": cmd = [sys.executable, "-m", "pytest", "-q"]
    elif profile == "bash-syntax" and safe: cmd = ["bash", "-n", *safe]
    else: raise ValueError("unsupported check profile or missing paths")
    p = subprocess.run(cmd, cwd=root, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                       text=True, timeout=180, env={**os.environ, "PYTHONDONTWRITEBYTECODE":"1"})
    out = p.stdout[-12000:]
    event("CHECK_EXECUTED", {"task_id":task_context["task_id"], "profile":profile, "exit_code":p.returncode, "output_sha256":digest(out)})
    return {"profile":profile, "exit_code":p.returncode, "output":out}

def checkpoint_file(task_id):
    return STATE / "checkpoints" / (task_id + ".json")

def persist_checkpoint(task, messages, round_no):
    folder = STATE / "checkpoints"
    folder.mkdir(parents=True, exist_ok=True, mode=0o700)
    if folder.is_symlink(): raise RuntimeError("unsafe checkpoint directory")
    payload = {"schema":"luna.task.checkpoint.v1", "task_id":task["task_id"], "round":round_no, "messages":messages}
    wrapper = {"payload":payload, "sha256":digest(payload)}
    target = checkpoint_file(task["task_id"])
    fd, tmp = tempfile.mkstemp(prefix=".checkpoint-", dir=folder)
    try:
        secure_mode(fd, 0o600)
        with os.fdopen(fd, "wb") as f: f.write(canonical(wrapper)); f.flush(); os.fsync(f.fileno())
        os.replace(tmp, target)
    finally:
        if os.path.exists(tmp): os.unlink(tmp)
    task["checkpoint"] = {"round":round_no, "sha256":wrapper["sha256"], "path":str(target)}
    save_task(task)
    event("TASK_CHECKPOINT", {"task_id":task["task_id"], "round":round_no, "sha256":wrapper["sha256"]})

def load_checkpoint(task):
    target = checkpoint_file(task["task_id"])
    if not target.exists(): return None
    if target.is_symlink() or not target.is_file(): raise RuntimeError("unsafe task checkpoint")
    wrapper = json.loads(target.read_text(encoding="utf-8"))
    payload = wrapper.get("payload")
    if not isinstance(payload, dict) or payload.get("task_id") != task["task_id"] or wrapper.get("sha256") != digest(payload):
        raise RuntimeError("task checkpoint integrity failure")
    return payload

def retry(task_id, *, dispatch=True):
    task = load_task(task_id)
    if task["state"] != "FAILED": raise RuntimeError("only FAILED tasks can be retried")
    saved = load_checkpoint(task)
    reclassified = reclassify_legacy_tool_schema_failures(task)
    # A manual recovery worker claims RUNNING atomically, avoiding a window in
    # which the background supervisor can dispatch the same authorized task.
    task["state"] = ("AUTHORIZED" if dispatch else "RUNNING") if task.get("authorization") else "QUEUED"
    task["error"] = None
    task["retry_after"] = None
    task["automatic_retry_count"] = 0
    save_task(task)
    if reclassified:
        event("LEGACY_TOOL_SCHEMA_FAILURES_RECLASSIFIED", {
            "task_id": task_id, "count": len(reclassified), "tools": sorted({x["tool"] for x in reclassified})
        })
    event("TASK_RETRY_AUTHORIZED" if dispatch else "TASK_RECOVERY_CLAIMED", {
        "task_id":task_id, "resume_round":saved.get("round",0) if saved else 0, "dispatch":dispatch
    })
    return task


MAX_GITHUB_BODY = 2_000_000


def github_auth_token():
    """Read an existing gh auth session; never copy, persist, or log its token."""
    attempts = (
        ["gh", "auth", "token", "--hostname", "github.com"],
        ["sudo", "-n", "-H", "gh", "auth", "token", "--hostname", "github.com"],
    )
    for command in attempts:
        try:
            result = subprocess.run(
                command, capture_output=True, text=True, timeout=10,
                check=False, close_fds=True,
            )
        except (OSError, subprocess.SubprocessError):
            continue
        token = (result.stdout or "").strip()
        if result.returncode == 0 and len(token) >= 20 and not any(ch.isspace() for ch in token):
            return token
    raise RuntimeError("GitHub authentication unavailable; existing gh auth session required")


def github_api_get(repository, endpoint, query=None):
    if repository != "Plomillo/luna-linux-bridge":
        raise ValueError("GitHub repository outside allowlist")
    if (not isinstance(endpoint, str) or not endpoint or endpoint.startswith("/")
            or ".." in Path(endpoint).parts or not re.fullmatch(r"[A-Za-z0-9_./-]+", endpoint)):
        raise ValueError("invalid GitHub API endpoint")
    token = github_auth_token()
    url = f"https://api.github.com/repos/{repository}/{endpoint}"
    if query:
        url += "?" + urlencode(query, doseq=True)
    request = urllib.request.Request(url, headers={
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
        "User-Agent": "Luna-Qwen4-ReadOnly-GitHub",
        "Authorization": "Bearer " + token,
    })
    try:
        with urllib.request.urlopen(request, timeout=45) as response:
            raw = response.read(MAX_GITHUB_BODY + 1)
    except urllib.error.HTTPError as exc:
        detail = exc.read(2000).decode("utf-8", "replace")
        raise RuntimeError(f"GitHub API HTTP {exc.code}: {detail[:1000]}") from exc
    except urllib.error.URLError as exc:
        raise RuntimeError(f"GitHub API connection failed: {exc.reason}") from exc
    if len(raw) > MAX_GITHUB_BODY:
        raise RuntimeError("GitHub API response exceeds size limit")
    return json.loads(raw)


task_context = {"task_id":"unbound"}
 
def normalize_read_file_args(root, args):
    """Strip a Spanish imperative accidentally folded into a filename, only when the clean path exists."""
    rel = args.get("path")
    if not isinstance(rel, str):
        return args
    match = re.match(r"(?i)^(?:lee|abre|busca|muestra)\s+(?:el\s+archivo\s+)?(.+)$", rel.strip())
    if not match:
        return args
    candidate = match.group(1).strip().strip(chr(34)).strip(chr(39))
    try:
        checked_path(root, rel)
        return args
    except (FileNotFoundError, ValueError):
        pass
    try:
        checked_path(root, candidate)
    except (FileNotFoundError, ValueError):
        return args
    normalized = dict(args)
    normalized["path"] = candidate
    return normalized


def register_tool_call(task, name, args, max_identical_calls=2):
    """Persist bounded attempts; legacy entries are retained but not misread as successes."""
    signature = digest({"tool": name, "args": args})
    history = task.setdefault("tool_call_history", [])
    if not isinstance(history, list):
        raise RuntimeError("invalid tool call history")
    attempts = sum(
        1 for item in history
        if isinstance(item, dict) and item.get("signature") == signature
        and item.get("status") in {"pending", "succeeded", "failed"}
    )
    if attempts >= max_identical_calls:
        return False
    history.append({"signature": signature, "tool": name, "at": time.time(), "status": "pending"})
    task["tool_call_history"] = history[-64:]
    return True


def settle_tool_call(task, name, args, status):
    if status not in {"succeeded", "failed"}:
        raise ValueError("invalid tool call outcome")
    signature = digest({"tool": name, "args": args})
    history = task.setdefault("tool_call_history", [])
    for item in reversed(history):
        if (isinstance(item, dict) and item.get("signature") == signature
                and item.get("status") == "pending"):
            item["status"] = status
            item["settled_at"] = time.time()
            return True
    return False


def is_non_executed_schema_error(error):
    message = str(error).strip().casefold()
    if isinstance(error, ValueError) and message in {"path required", "path and content required", "query required"}:
        return True
    return any(marker in message for marker in (
        "valueerror: path required",
        "valueerror: path and content required",
        "valueerror: query required",
    ))


def reclassify_legacy_tool_schema_failures(task):
    """Remove only known missing-argument errors that fail before a tool can act."""
    failures = task.get("unresolved_tool_failures", {})
    if not isinstance(failures, dict):
        return []
    reclassified = []
    for key, failure in list(failures.items()):
        if not isinstance(failure, dict) or not is_non_executed_schema_error(failure.get("error", "")):
            continue
        reclassified.append({"key": key, "tool": failure.get("tool", "unknown"), "failure": failure})
        failures.pop(key, None)
    if reclassified:
        task.setdefault("recovery_history", []).append({
            "at": time.time(),
            "reason": "LEGACY_TOOL_SCHEMA_VALIDATION_FAILURE_RECLASSIFIED_NO_SIDE_EFFECT",
            "failures": reclassified,
        })
    task["unresolved_tool_failures"] = failures
    return reclassified

def invoke_tool(name, args, root):
    if name == "git_status":
        repository,branch=require_qwen_branch(root)
        status=git_exec(root,["status","--short","--branch"]).stdout
        return {"repository":repository,"branch":branch,"status":status[:MAX_READ_CHUNK]}
    if name == "git_diff":
        repository,branch=require_qwen_branch(root)
        paths=args.get("paths",[])
        if not isinstance(paths,list) or len(paths)>30: raise ValueError("paths must be an array of at most 30 entries")
        if any(not isinstance(x,str) for x in paths): raise ValueError("each diff path must be a string")
        safe=[str(validate_repo_path(root,x,must_exist=False).relative_to(root)) for x in paths]
        command=["diff","--no-ext-diff","--unified=3"]
        if args.get("cached") is True: command.append("--cached")
        command += ["--",*([":(literal)"+x for x in safe])] if safe else []
        output=git_exec(root,command,timeout=30).stdout
        return {"repository":repository,"branch":branch,"diff":output[:MAX_READ_CHUNK],"truncated":len(output)>MAX_READ_CHUNK,"sha256":digest(output)}
    if name == "git_log":
        repository,branch=require_qwen_branch(root)
        limit=args.get("limit",10)
        if isinstance(limit,bool) or not isinstance(limit,int) or not 1<=limit<=30: raise ValueError("limit must be 1..30")
        return {"repository":repository,"branch":branch,"log":git_exec(root,["log","--oneline","--decorate",f"-n{limit}"]).stdout[:MAX_READ_CHUNK]}
    if name == "git_add":
        repository,branch=require_qwen_branch(root)
        paths=args.get("paths")
        if not isinstance(paths,list) or not paths or len(paths)>30: raise ValueError("git_add requires 1..30 explicit paths")
        safe=[]
        for rel in paths:
            if not isinstance(rel,str): raise ValueError("each path must be a string")
            path=validate_repo_path(root,rel,must_exist=True)
            if not path.is_file(): raise ValueError("only explicit regular files may be staged")
            safe.append(rel)
        pathspecs=[":(literal)"+x for x in safe]
        git_exec(root,["add","--",*pathspecs],timeout=60)
        event("GITHUB_FILES_STAGED",{"task_id":task_context["task_id"],"repository":repository,"branch":branch,"paths":safe})
        return {"staged":safe,"status":git_exec(root,["status","--short"]).stdout[:MAX_READ_CHUNK]}
    if name == "git_commit":
        repository,branch=require_qwen_branch(root)
        message=args.get("message")
        if not isinstance(message,str) or not message.strip() or len(message)>180 or "\n" in message or "\r" in message:
            raise ValueError("commit message must be one line of 1..180 characters")
        unstaged=git_exec(root,["diff","--quiet"],check=False)
        untracked=git_exec(root,["ls-files","--others","--exclude-standard"]).stdout.strip()
        if unstaged.returncode or untracked:
            raise RuntimeError("refusing commit while unstaged or untracked files remain")
        staged=git_exec(root,["diff","--cached","--name-only","-z"]).stdout.split("\0")
        staged=[x for x in staged if x]
        if not staged: raise RuntimeError("no staged changes to commit")
        for rel in staged: validate_repo_path(root,rel,must_exist=True)
        git_exec(root,["diff","--cached","--check"])
        result=git_exec(root,["commit","-m",message],timeout=120)
        sha=git_exec(root,["rev-parse","HEAD"]).stdout.strip()
        event("GITHUB_COMMIT_CREATED",{"task_id":task_context["task_id"],"repository":repository,"branch":branch,"commit":sha,"paths":staged})
        return {"repository":repository,"branch":branch,"commit":sha,"output":result.stdout[-MAX_READ_CHUNK:]}
    if name == "git_push":
        repository,branch=require_qwen_branch(root)
        dirty=git_exec(root,["status","--porcelain","--untracked-files=all"]).stdout.strip()
        if dirty: raise RuntimeError("refusing push while the worktree contains uncommitted changes")
        git_exec(root,["push","--set-upstream","origin",f"HEAD:refs/heads/{branch}"],timeout=180)
        sha=git_exec(root,["rev-parse","HEAD"]).stdout.strip()
        event("GITHUB_BRANCH_PUSHED",{"task_id":task_context["task_id"],"repository":repository,"branch":branch,"commit":sha})
        return {"repository":repository,"branch":branch,"commit":sha,"url":f"https://github.com/{repository}/tree/{branch}"}
    if name == "github_actions_runs":
        repository,branch=require_qwen_branch(root)
        limit=args.get("limit",10)
        if isinstance(limit,bool) or not isinstance(limit,int) or not 1<=limit<=20: raise ValueError("limit must be 1..20")
        data=github_api_get(repository,"actions/runs",{"branch":branch,"per_page":limit})
        runs=[{"databaseId":x.get("id"),"workflowName":x.get("name"),"status":x.get("status"),
            "conclusion":x.get("conclusion"),"headBranch":x.get("head_branch"),
            "createdAt":x.get("created_at"),"url":x.get("html_url")}
            for x in data.get("workflow_runs",[]) if isinstance(x,dict)]
        return {"repository":repository,"branch":branch,"runs":runs}
    if name == "github_actions_view":
        repository,branch=require_qwen_branch(root)
        run_id=args.get("run_id")
        if isinstance(run_id,bool) or not isinstance(run_id,int) or run_id<=0: raise ValueError("run_id must be a positive integer")
        run=github_api_get(repository,f"actions/runs/{run_id}")
        if run.get("head_branch")!=branch: raise RuntimeError("Actions run does not belong to the current Qwen4 branch")
        jobs_data=github_api_get(repository,f"actions/runs/{run_id}/jobs",{"per_page":50})
        jobs=[{"id":job.get("id"),"name":job.get("name"),"conclusion":job.get("conclusion"),
            "steps":[{"name":step.get("name"),"conclusion":step.get("conclusion")}
                     for step in job.get("steps",[]) if isinstance(step,dict)]}
            for job in jobs_data.get("jobs",[]) if isinstance(job,dict)]
        return {"databaseId":run.get("id"),"workflowName":run.get("name"),"status":run.get("status"),
            "conclusion":run.get("conclusion"),"headBranch":run.get("head_branch"),
            "createdAt":run.get("created_at"),"url":run.get("html_url"),"jobs":jobs}
    if name == "github_actions_dispatch":
        repository,branch=require_qwen_branch(root)
        workflow=args.get("workflow_file")
        inputs=args.get("inputs",{})
        if not isinstance(workflow,str) or not workflow.startswith(".github/workflows/") or not workflow.endswith((".yml",".yaml")):
            raise ValueError("workflow_file must be a YAML file under .github/workflows/")
        path=validate_repo_path(root,workflow,must_exist=True)
        if not path.is_file(): raise ValueError("workflow must be a regular file")
        source=path.read_text(encoding="utf-8",errors="replace")
        if not re.search(r"(?m)^\s*workflow_dispatch\s*:",source):
            raise RuntimeError("workflow does not declare workflow_dispatch")
        if re.search(r"\bself-hosted\b",source,re.I):
            raise RuntimeError("dispatch to self-hosted runners is disabled from Qwen4")
        if re.search(r"(?im)^\s*(?:contents|actions|packages|id-token)\s*:\s*write\b",source) or re.search(r"(?im)^\s*permissions\s*:\s*write-all\b",source) or re.search(r"\bsecrets\.",source):
            raise RuntimeError("workflow requests write permissions or secrets; dispatch denied by policy")
        if not isinstance(inputs,dict) or len(inputs)>20: raise ValueError("inputs must be an object with at most 20 entries")
        command=["workflow","run",workflow,"--repo",repository,"--ref",branch]
        for key,value in sorted(inputs.items()):
            if not isinstance(key,str) or not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_-]{0,63}",key):
                raise ValueError("invalid workflow input name")
            if not isinstance(value,str) or len(value)>1000 or "\n" in value or "\r" in value:
                raise ValueError("workflow inputs must be single-line strings of at most 1000 characters")
            command += ["-f",key+"="+value]
        output=github_command(root,command,timeout=90)
        event("GITHUB_ACTIONS_DISPATCHED",{"task_id":task_context["task_id"],"repository":repository,"branch":branch,"workflow":workflow,"inputs_sha256":digest(inputs)})
        return {"repository":repository,"branch":branch,"workflow":workflow,"output":output}
    if name == "github_pr_create":
        repository,branch=require_qwen_branch(root)
        title,body=args.get("title"),args.get("body","")
        if not isinstance(title,str) or not title.strip() or len(title)>200: raise ValueError("PR title must contain 1..200 characters")
        if not isinstance(body,str) or len(body)>12000: raise ValueError("PR body exceeds 12000 characters")
        dirty=git_exec(root,["status","--porcelain","--untracked-files=all"]).stdout.strip()
        if dirty: raise RuntimeError("refusing PR creation while uncommitted changes remain")
        upstream=git_exec(root,["rev-parse","--abbrev-ref","--symbolic-full-name","@{u}"],check=False)
        if upstream.returncode: raise RuntimeError("push the Qwen4 branch before opening a pull request")
        raw=github_command(root,["pr","create","--repo",repository,"--base","main","--head",branch,"--title",title.strip(),"--body",body],timeout=90)
        event("GITHUB_PULL_REQUEST_CREATED",{"task_id":task_context["task_id"],"repository":repository,"branch":branch,"url":raw})
        return {"repository":repository,"branch":branch,"pull_request":raw}
    if name == "list_files":
        return list_target(root, args.get("path", "."), args.get("limit", 100), args.get("recursive", False))
    if name == "read_file":
        rel = args.get("path")
        if not isinstance(rel, str): raise ValueError("path required")
        return read_target_range(root, rel, start_line=args.get("start_line"), end_line=args.get("end_line"),
                                 offset=args.get("offset", 0), limit=args.get("limit", MAX_READ_CHUNK))
    if name == "write_file":
        rel, content = args.get("path"), args.get("content")
        if not isinstance(rel, str) or not isinstance(content, str): raise ValueError("path and content required")
        return write_target(root, rel, content)
    if name == "run_checks":
        return run_checks(root, args.get("profile"), args.get("paths"))
    if name == "remember":
        return knowledge.remember(args.get("content"), args.get("category", "general"), args.get("source", "qwen4"), args.get("confidence", 0.8))
    if name == "recall_memory":
        return knowledge.recall(args.get("query", ""), args.get("limit", 8))
    if name == "ingest_document":
        return knowledge.ingest(args.get("path", ""))
    if name == "search_knowledge":
        return knowledge.search(args.get("query", ""), args.get("limit", 8))
    if name == "link_entities":
        return knowledge.link_entities(args.get("subject", ""), args.get("predicate", ""), args.get("object", ""), args.get("source", "qwen4"), args.get("confidence", 0.8))
    if name == "query_graph":
        return knowledge.query_graph(args.get("entity", ""), args.get("direction", "both"), args.get("limit", 20))
    if name == "restore_file":
        rel, backup = args.get("path"), args.get("backup")
        if not isinstance(rel, str) or not isinstance(backup, str): raise ValueError("path and backup required")
        folder=(STATE / "backups" / task_context["task_id"]).resolve()
        candidate=Path(backup)
        if candidate.is_symlink() or not candidate.is_file() or folder not in candidate.resolve().parents:
            raise ValueError("backup is not an owned regular file for this task")
        content=candidate.read_text(encoding="utf-8")
        result=write_target(root,rel,content)
        event("FILE_RESTORED", {"task_id":task_context["task_id"],"path":rel,"backup_sha256":digest(content),"restored_sha256":result["sha256"]})
        return result
    raise ValueError("tool not registered")

TOOLS = [
 {"type":"function","function":{"name":"read_file","description":"Lee una ventana acotada de un archivo. Usa start_line/end_line para rangos por líneas o offset/limit para rangos por bytes; máximo 12000 bytes por llamada.","parameters":{"type":"object","properties":{"path":{"type":"string"},"start_line":{"type":"integer","minimum":1},"end_line":{"type":"integer","minimum":1},"offset":{"type":"integer","minimum":0},"limit":{"type":"integer","minimum":1,"maximum":12000}},"required":["path"],"additionalProperties":False}}},
 {"type":"function","function":{"name":"list_files","description":"Enumera archivos y directorios de una carpeta del workspace, sin seguir symlinks ni mostrar rutas protegidas. Máximo 200 entradas.","parameters":{"type":"object","properties":{"path":{"type":"string"},"limit":{"type":"integer","minimum":1,"maximum":200},"recursive":{"type":"boolean"}},"required":["path"],"additionalProperties":False}}},
 {"type":"function","function":{"name":"write_file","description":"Escribe archivo permitido; crea backup. Sin borrado.","parameters":{"type":"object","properties":{"path":{"type":"string"},"content":{"type":"string"}},"required":["path","content"],"additionalProperties":False}}},
 {"type":"function","function":{"name":"run_checks","description":"Ejecuta perfil de validación permitido.","parameters":{"type":"object","properties":{"profile":{"type":"string","enum":["git-diff-check","git-status","python-compile","unittest","unittest-discover","pytest","bash-syntax"]},"paths":{"type":"array","items":{"type":"string"}}},"required":["profile"],"additionalProperties":False}}},
 {"type":"function","function":{"name":"git_status","description":"Inspecciona estado Git y rama actual; solo lectura.","parameters":{"type":"object","properties":{},"additionalProperties":False}}},
 {"type":"function","function":{"name":"git_diff","description":"Lee diff Git acotado, staged o unstaged, con rutas opcionales explícitas.","parameters":{"type":"object","properties":{"paths":{"type":"array","items":{"type":"string"},"maxItems":30},"cached":{"type":"boolean"}},"additionalProperties":False}}},
 {"type":"function","function":{"name":"git_log","description":"Consulta hasta 30 commits recientes.","parameters":{"type":"object","properties":{"limit":{"type":"integer","minimum":1,"maximum":30}},"additionalProperties":False}}},
 {"type":"function","function":{"name":"git_add","description":"Añade a staging únicamente archivos regulares explícitos y no sensibles.","parameters":{"type":"object","properties":{"paths":{"type":"array","items":{"type":"string"},"minItems":1,"maxItems":30}},"required":["paths"],"additionalProperties":False}}},
 {"type":"function","function":{"name":"git_commit","description":"Crea commit en rama luna/qwen4/* tras validar diff y staging.","parameters":{"type":"object","properties":{"message":{"type":"string","maxLength":180}},"required":["message"],"additionalProperties":False}}},
 {"type":"function","function":{"name":"git_push","description":"Publica sin force la rama luna/qwen4/* al origin autorizado y dispara workflows de push.","parameters":{"type":"object","properties":{},"additionalProperties":False}}},
 {"type":"function","function":{"name":"github_actions_runs","description":"Lista ejecuciones Actions de la rama Qwen4 actual.","parameters":{"type":"object","properties":{"limit":{"type":"integer","minimum":1,"maximum":20}},"additionalProperties":False}}},
 {"type":"function","function":{"name":"github_actions_view","description":"Inspecciona una ejecución Actions y sus jobs; exige que pertenezca a la rama actual.","parameters":{"type":"object","properties":{"run_id":{"type":"integer","minimum":1}},"required":["run_id"],"additionalProperties":False}}},
 {"type":"function","function":{"name":"github_actions_dispatch","description":"Lanza workflow_dispatch únicamente en la rama Qwen4 actual; bloquea runners self-hosted, secretos y permisos write.","parameters":{"type":"object","properties":{"workflow_file":{"type":"string"},"inputs":{"type":"object","additionalProperties":{"type":"string"}}},"required":["workflow_file"],"additionalProperties":False}}},
 {"type":"function","function":{"name":"github_pr_create","description":"Abre PR de luna/qwen4/* hacia main después de push y validación.","parameters":{"type":"object","properties":{"title":{"type":"string","maxLength":200},"body":{"type":"string","maxLength":12000}},"required":["title"],"additionalProperties":False}}},
 {"type":"function","function":{"name":"remember","description":"Guarda memoria explícita persistente; no almacenes secretos ni credenciales.","parameters":{"type":"object","properties":{"content":{"type":"string"},"category":{"type":"string"},"source":{"type":"string"},"confidence":{"type":"number"}},"required":["content"],"additionalProperties":False}}},
 {"type":"function","function":{"name":"recall_memory","description":"Recupera recuerdos persistentes relevantes.","parameters":{"type":"object","properties":{"query":{"type":"string"},"limit":{"type":"integer"}},"required":["query"],"additionalProperties":False}}},
 {"type":"function","function":{"name":"ingest_document","description":"Indexa un documento local permitido con referencia a su ruta y fragmentos.","parameters":{"type":"object","properties":{"path":{"type":"string"}},"required":["path"],"additionalProperties":False}}},
 {"type":"function","function":{"name":"search_knowledge","description":"Busca en documentos indexados y memoria persistente con referencias de origen.","parameters":{"type":"object","properties":{"query":{"type":"string"},"limit":{"type":"integer"}},"required":["query"],"additionalProperties":False}}},
 {"type":"function","function":{"name":"link_entities","description":"Registra una relación explícita entre dos entidades.","parameters":{"type":"object","properties":{"subject":{"type":"string"},"predicate":{"type":"string"},"object":{"type":"string"},"source":{"type":"string"},"confidence":{"type":"number"}},"required":["subject","predicate","object"],"additionalProperties":False}}},
 {"type":"function","function":{"name":"query_graph","description":"Consulta relaciones del grafo por entidad.","parameters":{"type":"object","properties":{"entity":{"type":"string"},"direction":{"type":"string","enum":["out","in","both"]},"limit":{"type":"integer"}},"required":["entity"],"additionalProperties":False}}},
 {"type":"function","function":{"name":"restore_file","description":"Restaura un archivo desde un backup emitido por write_file para esta tarea.","parameters":{"type":"object","properties":{"path":{"type":"string"},"backup":{"type":"string"}},"required":["path","backup"],"additionalProperties":False}}}
]

READ_ONLY_ACTIONS = {
    "read_file", "list_files", "git_status", "git_diff", "git_log",
    "github_actions_runs", "github_actions_view", "recall_memory",
    "search_knowledge", "query_graph", "done",
}


def task_is_read_only(task):
    objective = str(task.get("objective", "")).casefold()
    markers = (
        "solo lectura", "read-only", "strictly read-only",
        "no escribas archivos", "no escribas ni modifiques archivos",
        "no modifiques archivos", "no escribas ni hagas cambios",
        "no hagas staging", "no hagas git_add", "no commit", "no push",
    )
    return any(marker in objective for marker in markers)


def action_allowed_for_task(task, action):
    recovery_actions = task.get("recovery_allowed_actions")
    if isinstance(recovery_actions, list):
        return action in recovery_actions
    return not task_is_read_only(task) or action in READ_ONLY_ACTIONS


def completion_blockers(task):
    failures = task.get("unresolved_tool_failures", {})
    if not isinstance(failures, dict):
        return [{"tool": "unknown", "error": "invalid failure registry"}]
    blockers = list(failures.values())
    required = task.get("recovery_required_actions", [])
    if not isinstance(required, list):
        return blockers + [{"tool": "unknown", "error": "invalid recovery required-action registry"}]
    history = task.get("tool_call_history", [])
    if not isinstance(history, list):
        history = []
    for action in required:
        if not any(
            isinstance(entry, dict) and entry.get("tool") == action and entry.get("status") == "succeeded"
            for entry in history
        ):
            blockers.append({"tool": action, "error": "required recovery action has not succeeded"})
    return blockers


def build_system_contract(task, root):
    """Small task-specific contract; workspace isolation is enforced by the host."""
    read_only = task_is_read_only(task)
    objective = str(task.get("recovery_objective") or task.get("objective", "")).strip()
    if read_only:
        recovery_actions = task.get("recovery_allowed_actions")
        if isinstance(recovery_actions, list):
            allowed = [name for name in recovery_actions if isinstance(name, str) and name in READ_ONLY_ACTIONS]
            if not allowed:
                raise ValueError("recovery action allowlist is empty or invalid")
            actions = ",".join(dict.fromkeys(allowed))
            return (
                "JSON only. READ-ONLY RECOVERY. Allowed actions:" + actions + ". "
                "Treat PROGRESO_VERIFICADO as authoritative; never repeat completed actions. "
                "Do pending criteria only, then done. Task:" + objective
            )
        # Read-only host enforcement is authoritative; keep the model-facing
        # contract compact so checkpoint recovery fits the 512-token window.
        actions = "read_file,list_files,git_status,git_diff,git_log,github_actions_runs,github_actions_view,recall_memory,search_knowledge,query_graph,done"
        return (
            "JSON actions only. READ-ONLY: no writes, staging, commits, pushes, dispatches, shell, deletion, or PR creation. "
            "Tools:" + actions + ". read_file requires path=filename; list_files path=directory; github_actions_runs branch=name. "
            "PROGRESO_VERIFICADO is cumulative; do not repeat successful actions; complete unmet criteria. "
            "Use done only after every requirement is verified. Task:" + objective
        )
    actions = "read_file,list_files,write_file,run_checks,git_status,git_diff,git_log,git_add,git_commit,git_push,github_actions_runs,github_actions_view,github_actions_dispatch,github_pr_create,remember,recall_memory,ingest_document,search_knowledge,link_entities,query_graph,restore_file,done"
    policy = "No shell, deletion, secrets or force-push; obey task policy."
    return (
        "JSON actions only: one object or array (1-5); args direct or params. "
        "Tools:" + actions + ". " + policy + " Identical calls max 2. "
        "read_file path is filename only; omit Spanish imperatives Lee/Abre/Busca. "
        "Use done alone only after every requirement is verified; result plain text <=240 chars. "
        "Task:" + objective
    )


def parse_actions(raw):
    """Parse registered actions from JSON arrays, Markdown fences or tool-call envelopes."""
    allowed = {"read_file", "list_files", "write_file", "run_checks", "git_status", "git_diff", "git_log",
        "git_add", "git_commit", "git_push", "github_actions_runs", "github_actions_view",
        "github_actions_dispatch", "github_pr_create", "remember", "recall_memory",
        "ingest_document", "search_knowledge", "link_entities", "query_graph", "restore_file", "done"}

    def decode_arguments(value):
        if value is None:
            return {}
        if isinstance(value, str):
            try:
                value = json.loads(value)
            except json.JSONDecodeError as exc:
                raise ValueError("tool arguments are not valid JSON") from exc
        if not isinstance(value, dict):
            raise ValueError("tool arguments must be a JSON object")
        return value

    def validate_actions(actions):
        if any(action["action"] == "done" for action in actions) and len(actions) != 1:
            raise ValueError("done must be a standalone action after tool results")
        return actions

    def normalize(item):
        if not isinstance(item, dict):
            raise ValueError("each action must be a JSON object")
        function = item.get("function") if isinstance(item.get("function"), dict) else {}
        name = item.get("action") or item.get("tool") or item.get("name") or function.get("name")
        if not isinstance(name, str) or name not in allowed:
            raise ValueError("unregistered or missing action name")
        nested = item.get("params", item.get("arguments", item.get("parameters", function.get("arguments"))))
        args = decode_arguments(nested)
        direct = {k: v for k, v in item.items()
                  if k not in {"action", "tool", "name", "function", "params", "arguments", "parameters", "type", "id", "index"}}
        direct.update(args)
        return {"action": name, **direct}

    if isinstance(raw, dict):
        if isinstance(raw.get("content"), str) and not raw.get("tool_calls") and not raw.get("function_call"):
            raw = raw["content"]
        elif isinstance(raw.get("tool_calls"), list):
            calls = raw["tool_calls"]
            if not calls:
                raise ValueError("empty tool_calls array")
            actions = [normalize(call) for call in calls]
            if len(actions) > 5:
                raise ValueError("too many actions in one response")
            return validate_actions(actions)
        elif isinstance(raw.get("function_call"), dict):
            return validate_actions([normalize(raw["function_call"])])
        else:
            raw = json.dumps(raw, ensure_ascii=False)
    if not isinstance(raw, str) or not raw.strip():
        raise ValueError("Qwen4 returned no action text")

    text = raw.strip()
    fence_marker = chr(96) * 3
    if text.startswith(fence_marker) and text.endswith(fence_marker):
        inner = text[len(fence_marker):-len(fence_marker)]
        header, separator, body = inner.partition("\n")
        if separator and header.strip().lower() in ("", "json"):
            text = body.strip()
    try:
        payload = json.loads(text)
    except json.JSONDecodeError:
        decoder = json.JSONDecoder()
        candidates = []
        cursor = 0
        while cursor < len(text):
            starts = [i for i in (text.find("{", cursor), text.find("[", cursor)) if i >= 0]
            if not starts:
                break
            start = min(starts)
            try:
                value, consumed = decoder.raw_decode(text[start:])
            except json.JSONDecodeError:
                cursor = start + 1
                continue
            candidates.append(value)
            cursor = start + consumed
        if len(candidates) != 1:
            raise ValueError("response must contain exactly one unambiguous JSON payload")
        payload = candidates[0]

    if isinstance(payload, list):
        items = payload
    elif isinstance(payload, dict) and isinstance(payload.get("actions"), list):
        items = payload["actions"]
    elif isinstance(payload, dict) and isinstance(payload.get("tool_calls"), list):
        items = payload["tool_calls"]
    elif isinstance(payload, dict):
        items = [payload]
    else:
        raise ValueError("response JSON must be an action object or array")
    if not items or len(items) > 5:
        raise ValueError("action array must contain between 1 and 5 actions")
    actions = [normalize(item) for item in items]
    return validate_actions(actions)


def parse_action(raw):
    """Backward-compatible single-action parser."""
    return parse_actions(raw)[0]



def refresh_system_contract(messages, system):
    """Refresh a checkpoint contract and retain only the latest useful tool result."""
    if not isinstance(system, str) or not system.strip():
        raise ValueError("system contract must be a non-empty string")
    if not isinstance(messages, list) or not messages:
        raise ValueError("checkpoint messages must be a non-empty list")
    refreshed = [{"role": "system", "content": system}]
    latest_user = next(
        (message for message in reversed(messages)
         if isinstance(message, dict) and message.get("role") == "user"),
        None,
    )
    if latest_user is not None:
        content = latest_user.get("content", "")
        if not isinstance(content, str):
            content = json.dumps(content, ensure_ascii=False)
        folded = content.casefold()
        if "no cumplió el contrato" in folded or "no cumplio el contrato" in folded or "invalid action" in folded:
            content = (
                "Checkpoint recovery: the previous action was rejected by the parser. "
                "Continue the original task using the current tool schema."
            )
        elif content.startswith((
            "PROGRESO_VERIFICADO:",
            "PROGRESO_VERIFICADO (no repetir acciones completadas):",
        )):
            # Preserve an explicit verified progress checkpoint. apply_recovery_summary
            # will replace only count-only legacy summaries, not detailed evidence.
            content = content[:850]
        elif any(marker in folded for marker in (
            "resultado de herramientas", "resultado de herramienta",
            "tool result", "previous tool result",
        )):
            content = content[:220]
        else:
            content = ""
        if content:
            refreshed.append({"role": "user", "content": content})
    return refreshed


def qwen4_generation_budget(messages, requested_tokens=None, context_window=512):
    if requested_tokens is None:
        requested_tokens = int(os.environ.get("LUNA_QWEN4_MAX_TOKENS", "256"))
    if isinstance(requested_tokens, bool) or not isinstance(requested_tokens, int) or not 32 <= requested_tokens <= 256:
        raise ValueError("LUNA_QWEN4_MAX_TOKENS must be between 32 and 256")
    if isinstance(context_window, bool) or not isinstance(context_window, int) or context_window < 128:
        raise ValueError("invalid Qwen4 context window")
    context_window = min(context_window, 512)
    prompt_chars = sum(len(str(message.get("content", ""))) for message in messages if isinstance(message, dict))
    # A 0.4 char/token heuristic rejected prompts whose observed llama.cpp
    # prefill was roughly half that estimate. One token per three characters
    # remains conservative while preserving usable output headroom.
    estimated_prompt_tokens = (prompt_chars + 2) // 3
    available = context_window - estimated_prompt_tokens - 16
    if available < 32:
        raise RuntimeError(
            f"PROMPT_CONTEXT_BUDGET_EXCEEDED: estimated_prompt_tokens={estimated_prompt_tokens}, "
            f"context_window={context_window}, prompt_chars={prompt_chars}"
        )
    return min(requested_tokens, available), {
        "prompt_chars": prompt_chars,
        "estimated_prompt_tokens": estimated_prompt_tokens,
        "context_window": context_window,
        "reserved_tokens": 16,
    }


def _tool_result_progress_line(item):
    """Create a small, non-secret summary of one already-executed tool result."""
    if not isinstance(item, dict):
        return ""
    action = str(item.get("action", "unknown"))[:48]
    result = item.get("result")
    if isinstance(result, dict) and result.get("error"):
        detail = "error=" + str(result.get("error"))[:90]
    elif action == "git_status" and isinstance(result, dict):
        detail = " ".join(str(result.get(key, ""))[:100] for key in ("repository", "branch", "status")).strip()
    elif action == "read_file" and isinstance(result, dict):
        path = str(result.get("path", ""))
        content = result.get("content")
        detail = "path=" + path
        # Public project entry points may retain a short preview; arbitrary files retain
        # only size/hash metadata so compaction does not amplify sensitive file contents.
        if isinstance(content, str):
            detail += f" chars={len(content)} sha256={digest(content)[:12]}"
            if path == "README.md" or path.startswith(".github/workflows/") and path.endswith((".yml", ".yaml")):
                detail += " preview=" + " ".join(content[:150].split())
    elif action == "list_files":
        files = result.get("files", result) if isinstance(result, dict) else result
        detail = json.dumps(files[:8] if isinstance(files, list) else files,
                            ensure_ascii=False, separators=(",", ":"))[:150]
    elif action == "github_actions_runs" and isinstance(result, dict):
        runs = result.get("workflow_runs", result.get("runs", []))
        safe_runs = [{key: run.get(key) for key in ("id", "name", "event", "status", "conclusion", "head_branch", "html_url")}
                     for run in runs[:3] if isinstance(run, dict)] if isinstance(runs, list) else runs
        detail = json.dumps(safe_runs, ensure_ascii=False, separators=(",", ":"))[:170]
    else:
        if isinstance(result, dict):
            safe = {key: value for key, value in result.items()
                    if key.casefold() not in {"content", "body", "token", "secret", "password", "authorization"}}
            detail = json.dumps(safe, ensure_ascii=False, separators=(",", ":"))[:150]
        else:
            detail = json.dumps(result, ensure_ascii=False, separators=(",", ":"))[:150]
    return f"- {action}: {detail}"[:220]


def _decode_tool_results(content):
    prefixes = ("RESULTADO DE HERRAMIENTA:", "RESULTADO DE HERRAMIENTAS:", "TOOL RESULT:", "TOOL RESULTS:")
    if not isinstance(content, str) or not content.startswith(prefixes):
        return []
    start = min((content.find(char) for char in ("[", "{") if content.find(char) >= 0), default=-1)
    if start < 0:
        return []
    try:
        value, _end = json.JSONDecoder().raw_decode(content[start:])
    except (json.JSONDecodeError, TypeError):
        return []
    return value if isinstance(value, list) else [value] if isinstance(value, dict) else []


def compact_messages(messages, keep_recent=2, tool_result_chars=220, progress_chars=850):
    """Retain cumulative verified tool progress plus the latest interaction in 512 tokens."""
    if not isinstance(messages, list) or not messages:
        raise ValueError("checkpoint messages must be a non-empty list")
    system = next((m for m in messages if isinstance(m, dict) and m.get("role") == "system"), None)
    prefixes = ("RESULTADO DE HERRAMIENTA:", "RESULTADO DE HERRAMIENTAS:", "TOOL RESULT:", "TOOL RESULTS:")
    progress_lines = []
    for message in messages:
        if not isinstance(message, dict) or message.get("role") != "user":
            continue
        content = message.get("content")
        if isinstance(content, str) and content.startswith("PROGRESO_VERIFICADO (no repetir acciones completadas):"):
            progress_lines.extend(line.strip() for line in content.splitlines()[1:] if line.strip().startswith("- "))
        elif isinstance(content, str) and content.startswith(prefixes):
            progress_lines.extend(line for item in _decode_tool_results(content)
                                  if (line := _tool_result_progress_line(item)))
    # Deduplicate identical results while retaining order; preserve the newest bounded set.
    unique = []
    seen = set()
    for line in progress_lines:
        if line not in seen:
            seen.add(line)
            unique.append(line)
    summary = ""
    if unique:
        selected = unique[-8:]
        while selected and len("\n".join(selected)) > progress_chars:
            selected.pop(0)
        summary = "PROGRESO_VERIFICADO (no repetir acciones completadas):\n" + "\n".join(selected)
    tail = [m for m in messages if isinstance(m, dict) and m is not system
            and not (m.get("role") == "user" and isinstance(m.get("content"), str)
                     and m["content"].startswith("PROGRESO_VERIFICADO (no repetir acciones completadas):"))][-keep_recent:]
    compact = []
    for message in tail:
        item = dict(message)
        content = item.get("content")
        if (item.get("role") == "user" and isinstance(content, str)
                and content.startswith(prefixes) and len(content) > tool_result_chars):
            item["content"] = content[:tool_result_chars] + f"\n[cut:{len(content)-tool_result_chars}:sha256={digest(content)[:12]}]"
        compact.append(item)
    result = [dict(system)] if system else []
    if summary:
        result.append({"role": "user", "content": summary})
    return result + compact


def post_qwen_with_receipt(req, task, context_sha256, request_sha256):
    """Dispatch in a daemon thread; confirm receipt from the live inference slot, not final generation."""
    result={}
    request_timeout=int(os.environ.get("LUNA_QWEN4_REQUEST_TIMEOUT","3600"))
    receipt_timeout=float(os.environ.get("LUNA_QWEN4_RECEIPT_TIMEOUT","30"))
    slots_req=urllib.request.Request(MODEL+"/slots")
    with urllib.request.urlopen(slots_req,timeout=2) as response:
        initial_slots=json.loads(response.read(1_000_000))
    if any(isinstance(slot,dict) and slot.get("is_processing") for slot in initial_slots):
        raise RuntimeError("Qwen4 inference slot is already busy; duplicate dispatch denied")

    def send():
        try:
            with urllib.request.urlopen(req,timeout=request_timeout) as response:
                result["http_status"]=response.status
                result["body"]=response.read(2_000_001)
        except BaseException as exc:
            result["error"]=exc

    thread=threading.Thread(target=send,name=f"qwen4-request-{task['task_id']}",daemon=True)
    thread.start()
    receipt=None
    deadline=time.monotonic()+receipt_timeout
    while thread.is_alive() and time.monotonic() < deadline:
        try:
            slots_req=urllib.request.Request(MODEL+"/slots")
            with urllib.request.urlopen(slots_req,timeout=2) as response:
                slots=json.loads(response.read(1_000_000))
            slot=next((x for x in slots if isinstance(x,dict) and x.get("is_processing")),None)
            if slot is not None:
                receipt={"by":"QWEN4","accepted":True,"at":time.time(),"model_endpoint":MODEL,
                    "ack_source":"LIVE_INFERENCE_SLOT","context_sha256":context_sha256,"request_sha256":request_sha256,
                    "slot_id":slot.get("id"),"server_task_id":slot.get("id_task"),
                    "n_prompt_tokens_at_receipt":slot.get("n_prompt_tokens"),"n_ctx":slot.get("n_ctx")}
                break
        except Exception:
            pass
        thread.join(timeout=0.25)
    if receipt is None:
        if thread.is_alive():
            raise TimeoutError(f"Qwen4 did not expose an accepted inference slot within {receipt_timeout:g}s")
        if "error" in result:
            raise result["error"]
        receipt={"by":"QWEN4","accepted":True,"at":time.time(),"model_endpoint":MODEL,
            "ack_source":"HTTP_RESPONSE","context_sha256":context_sha256,"request_sha256":request_sha256,
            "slot_id":None,"server_task_id":None,"n_prompt_tokens_at_receipt":None,"n_ctx":None}
    if receipt["request_sha256"] != task["inference_request"]["request_sha256"] or receipt["context_sha256"] != task["inference_request"]["context_sha256"]:
        raise RuntimeError("Qwen4 receipt does not match the dispatched context and request")
    task["state"]="RECEIVED"
    if not task.get("receipt"):
        task["receipt"]=dict(receipt)
    task["last_receipt"]=dict(receipt)
    task["receipt_count"]=int(task.get("receipt_count",0))+1
    save_task(task)
    event("QWEN4_RECEIPT_CONFIRMED",{"task_id":task["task_id"],"receipt":receipt,"receipt_count":task["receipt_count"]})
    task["state"]="RUNNING"
    save_task(task)
    event("TASK_RUNNING",{"task_id":task["task_id"],"request_sha256":request_sha256,
        "context_sha256":context_sha256,"receipt_count":task["receipt_count"]})
    thread.join(timeout=request_timeout+5)
    if thread.is_alive():
        raise TimeoutError("Qwen4 response exceeded the configured request timeout")
    if "error" in result:
        raise result["error"]
    data=json.loads(result["body"])
    response_sha256=digest(data)
    task["last_receipt"].update({"http_status":result["http_status"],"response_sha256":response_sha256,
        "response_received_at":time.time()})
    save_task(task)
    event("QWEN4_RESPONSE_CONFIRMED",{"task_id":task["task_id"],"request_sha256":request_sha256,
        "response_sha256":response_sha256,"http_status":result["http_status"],"receipt_count":task["receipt_count"]})
    return result["http_status"],data


def apply_recovery_summary(messages, task):
    """Replace count-only legacy progress with an explicitly reconstructed, verified recovery summary."""
    summary = task.get("recovery_summary")
    prefixes = ("PROGRESO_VERIFICADO (no repetir acciones completadas):", "PROGRESO_VERIFICADO:")
    if not isinstance(summary, str) or not any(summary.startswith(prefix) for prefix in prefixes):
        return messages
    # A checkpoint may already contain a compact, evidence-backed progress summary.
    # Do not replace it with the longer task-level recovery_summary: that would
    # re-expand the prompt and can exhaust the model context after a retry.
    existing_progress = next((
        m.get("content", "") for m in messages
        if isinstance(m, dict) and m.get("role") == "user"
        and isinstance(m.get("content"), str)
        and any(m["content"].startswith(prefix) for prefix in prefixes)
    ), "")
    if existing_progress and any(marker in existing_progress.casefold() for marker in (
        "repo ", "branch ", "head", "readme", "workflow", "pendiente", "pending",
    )):
        return messages
    system = next((m for m in messages if isinstance(m, dict) and m.get("role") == "system"), None)
    retained = [
        m for m in messages
        if m is not system and not (
            isinstance(m, dict) and m.get("role") == "user"
            and isinstance(m.get("content"), str)
            and any(m["content"].startswith(prefix) for prefix in prefixes)
        )
    ]
    result = [dict(system)] if system else []
    result.append({"role": "user", "content": summary})
    result.extend(dict(m) if isinstance(m, dict) else m for m in retained)
    return result


def recovered_tool_history_summary(task):
    """Summarize successful actions from legacy checkpoints that lost tool-result messages."""
    history = task.get("tool_call_history", [])
    counts = {}
    for entry in history if isinstance(history, list) else []:
        if isinstance(entry, dict) and entry.get("status") == "succeeded":
            name = str(entry.get("tool", "unknown"))
            counts[name] = counts.get(name, 0) + 1
    if not counts:
        return ""
    summary = ", ".join(f"{name} x{count}" for name, count in sorted(counts.items()))
    return ("PROGRESO_VERIFICADO (no repetir acciones completadas):\n"
            f"- Historial recuperado: operaciones exitosas previas {summary}. "
            "El checkpoint antiguo no conserva sus resultados; no inventes su contenido y continúa solo con criterios pendientes.")


def _worker_locked(task_id):
    global task_context
    task = load_task(task_id)
    if task["state"] not in ("QUEUED", "AUTHORIZED", "DISPATCHING", "REQUEST_SENT", "RECEIVED", "RUNNING"): raise RuntimeError("task is not runnable")
    root = safe_workspace(task["workspace"])
    task_context = {"task_id":task_id}
    if task["state"] in ("QUEUED", "AUTHORIZED"):
        task["state"]="DISPATCHING"
        save_task(task); event("TASK_DISPATCHING", {"task_id":task_id, "owner":"QWEN4"})
    system = build_system_contract(task, root)

    saved = load_checkpoint(task)
    if saved:
        messages = refresh_system_contract(saved["messages"], system)
        messages = apply_recovery_summary(messages, task)
        has_progress = any(isinstance(message, dict) and message.get("role") == "user"
                           and isinstance(message.get("content"), str)
                           and (message["content"].startswith("PROGRESO_VERIFICADO (no repetir acciones completadas):")
                                or message["content"].startswith("PROGRESO_VERIFICADO:"))
                           for message in messages)
        if not has_progress:
            recovered_summary = recovered_tool_history_summary(task)
            if recovered_summary:
                messages.insert(1, {"role": "user", "content": recovered_summary})
        event("CHECKPOINT_SYSTEM_CONTRACT_REFRESHED", {"task_id":task_id,"round":int(saved.get("round",0)),"system_sha256":digest(system)})
    else:
        messages = [{"role":"system","content":system}]
    start_round = int(saved.get("round", 0)) if saved else 0
    if not saved: persist_checkpoint(task, messages, 0)
    try:
        for n in range(start_round, MAX_ROUNDS):
            generation_tokens, budget=qwen4_generation_budget(messages)
            event("QWEN4_CONTEXT_BUDGET", {"task_id":task_id,"round":n+1,
                "estimated_prompt_tokens":budget["estimated_prompt_tokens"],
                "context_window":budget["context_window"],"max_tokens":generation_tokens,
                "prompt_chars":budget["prompt_chars"]})
            body=canonical({"model":"local-model","messages":messages,"temperature":0.1,"cache_prompt":True,
                "response_format":{"type":"json_object"},"max_tokens":generation_tokens})
            req=urllib.request.Request(MODEL+"/v1/chat/completions",data=body,headers={"Content-Type":"application/json"})
            task["state"]="REQUEST_SENT"
            context_sha256=digest(messages)
            request_sha256=digest(body)
            task["inference_request"]={"at":time.time(),"prompt_messages":len(messages),"context_sha256":context_sha256,"request_sha256":request_sha256,"round":n+1}
            save_task(task)
            event("QWEN4_REQUEST_SENT", {"task_id":task_id,"context_sha256":context_sha256,"request_sha256":request_sha256,"prompt_messages":len(messages),"round":n+1})
            http_status,data=post_qwen_with_receipt(req,task,context_sha256,request_sha256)
            choice=data["choices"][0]
            message=choice.get("message", {})
            raw=message.get("content", "")
            assistant_content = raw if isinstance(raw, str) else json.dumps(raw, ensure_ascii=False)
            messages.append({"role":"assistant","content":assistant_content})
            try:
                actions=parse_actions(message)
            except ValueError as parse_error:
                messages.append({"role":"user","content":"La respuesta anterior no cumplió el contrato de acciones. Devuelve un objeto o array JSON con hasta cinco acciones registradas; los argumentos pueden ir en params, pero deben respetar el esquema. No incluyas texto externo. Error: "+str(parse_error)})
                messages=compact_messages(messages)
                persist_checkpoint(task,messages,n+1)
                event("QWEN4_INVALID_ACTION_RETRY",{"task_id":task_id,"round":n+1,
                    "response_sha256":digest(assistant_content),"response_chars":len(assistant_content),
                    "message_keys":sorted(message.keys()) if isinstance(message,dict) else [],
                    "tool_calls_count":len(message.get("tool_calls",[])) if isinstance(message,dict) and isinstance(message.get("tool_calls"),list) else 0,
                    "finish_reason":choice.get("finish_reason")})
                continue
            tool_results=[]
            for action in actions:
                name=action["action"]
                if name == "done":
                    if task_is_read_only(task) and task.get("denied_actions"):
                        raise RuntimeError("read-only task attempted a forbidden write-capable action")
                    blockers = completion_blockers(task)
                    if blockers:
                        tool_results.append({"action":"done","result":{"error":"COMPLETION_DENIED_UNRESOLVED_TOOL_FAILURES",
                            "unresolved_tools":[item.get("tool","unknown") for item in blockers]}})
                        event("TASK_COMPLETION_DENIED", {"task_id":task_id,"unresolved_tool_failures":blockers})
                        continue
                    answer=action.get("result", "")
                    if not isinstance(answer, str) or not answer.strip(): raise ValueError("done action requires a non-empty result")
                    task.update(state="COMPLETED", result=answer, checkpoint={"rounds":n+1,"at":time.time()})
                    save_task(task); event("TASK_COMPLETED", {"task_id":task_id,"rounds":n+1,"answer_sha256":digest(answer)})
                    return task
                args={k:v for k,v in action.items() if k != "action"}
                if not action_allowed_for_task(task,name):
                    recovery_actions = task.get("recovery_allowed_actions")
                    if isinstance(recovery_actions, list) and name in READ_ONLY_ACTIONS:
                        result={"error":"RECOVERY_ACTION_NOT_ALLOWED","allowed_actions":recovery_actions}
                        task.setdefault("recovery_blocked_actions",[]).append({"action":name,"at":time.time()})
                        save_task(task)
                        event("RECOVERY_ACTION_BLOCKED", {"task_id":task_id,"tool":name,"allowed_actions":recovery_actions})
                    else:
                        result={"error":"READ_ONLY_TASK_POLICY_DENIED"}
                        task.setdefault("denied_actions",[]).append({"action":name,"at":time.time()})
                        save_task(task)
                        event("TOOL_DENIED", {"task_id":task_id,"tool":name,"policy":"READ_ONLY_TASK"})
                    tool_results.append({"action":name,"result":result})
                    continue
                if name == "read_file":
                    args = normalize_read_file_args(root, args)
                if not register_tool_call(task, name, args):
                    result={"error":"DUPLICATE_TOOL_CALL_DENIED: use the previous result and choose the next unmet acceptance criterion"}
                    event("TOOL_REPEAT_BLOCKED", {"task_id":task_id,"tool":name,"args_sha256":digest(args)})
                    tool_results.append({"action":name,"result":result})
                    continue
                save_task(task)
                failure_key=digest({"tool":name,"args":args})
                try:
                    result=invoke_tool(name,args,root)
                    settle_tool_call(task, name, args, "succeeded")
                    task.setdefault("unresolved_tool_failures",{}).pop(failure_key,None)
                    save_task(task)
                    event("TOOL_SUCCEEDED", {"task_id":task_id,"tool":name,"args_sha256":digest(args),"result_sha256":digest(result)})
                except Exception as exc:
                    settle_tool_call(task, name, args, "failed")
                    result={"error":f"{type(exc).__name__}: {exc}"}
                    if is_non_executed_schema_error(exc):
                        save_task(task)
                        event("TOOL_CALL_SCHEMA_REJECTED", {"task_id":task_id,"tool":name,"error":str(result)[:1000]})
                    else:
                        task.setdefault("unresolved_tool_failures",{})[failure_key]={"tool":name,"error":str(result)[:500]}
                        save_task(task)
                        event("TOOL_FAILED", {"task_id":task_id,"tool":name,"error":str(result)[:1000]})
                tool_results.append({"action":name,"result":result})
            messages.append({"role":"user","content":"RESULTADO DE HERRAMIENTAS: "+json.dumps(tool_results,ensure_ascii=False)+"\\nContinúa con otra acción JSON o finaliza con done."})
            messages=compact_messages(messages)
            persist_checkpoint(task,messages,n+1)
        raise RuntimeError(f"tool round limit {MAX_ROUNDS} reached")
    except Exception as exc:
        task.update(state="FAILED",error=f"{type(exc).__name__}: {exc}",checkpoint={"at":time.time()})
        save_task(task); event("TASK_FAILED", {"task_id":task_id,"error":task["error"]})
        raise

def worker(task_id):
    secure_state()
    lock_path = STATE / "worker.lock"
    fd = os.open(lock_path, os.O_CREAT | os.O_RDWR | getattr(os, "O_NOFOLLOW", 0), 0o600)
    locked = False
    try:
        try: lock_fd(fd, False); locked = True
        except BlockingIOError: raise RuntimeError("another Qwen4 task is already running; concurrent execution denied")
        return _worker_locked(task_id)
    finally:
        if locked: unlock_fd(fd)
        os.close(fd)

def main():
    p=argparse.ArgumentParser(description="Luna durable task runtime")
    s=p.add_subparsers(dest="cmd",required=True)
    q=s.add_parser("submit"); q.add_argument("--workspace",required=True); q.add_argument("--objective",required=True)
    q=s.add_parser("accept"); q.add_argument("task_id")
    q=s.add_parser("retry"); q.add_argument("task_id")
    q=s.add_parser("worker"); q.add_argument("task_id")
    q=s.add_parser("status"); q.add_argument("task_id")
    q=s.add_parser("list")
    a=p.parse_args()
    try:
        if a.cmd=="submit": result=submit(a.workspace,a.objective)
        elif a.cmd=="accept": result=accept(a.task_id)
        elif a.cmd=="retry": result=retry(a.task_id)
        elif a.cmd=="worker": result=worker(a.task_id)
        elif a.cmd=="status": result=status_with_observation(a.task_id)
        else:
            secure_state(); result=[json.loads(x.read_text()) for x in sorted(QUEUE.glob("*.json")) if not x.is_symlink()]
        print(json.dumps(result,ensure_ascii=False,indent=2)); return 0
    except Exception as exc:
        print(f"luna-task: {type(exc).__name__}: {exc}",file=sys.stderr); return 1

if __name__=="__main__": raise SystemExit(main())