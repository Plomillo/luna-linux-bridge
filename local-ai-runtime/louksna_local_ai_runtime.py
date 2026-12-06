"""Local-only Qwen3-Omni -> Qwen4-35B-A3B handoff with Piper Spanish TTS.

Model servers are launched from explicit local executable/model paths and exposed
only on loopback. No hosted inference provider or download fallback is available.
"""
from __future__ import annotations
import json, os, socket, subprocess, time, urllib.error, urllib.request
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Sequence

class LocalRuntimeError(RuntimeError):
    pass

@dataclass(frozen=True)
class Engine:
    name: str
    executable: Path
    model: Path
    host: str
    port: int
    args: tuple[str, ...]

@dataclass(frozen=True)
class RuntimeConfig:
    omni: Engine
    qwen4: Engine
    piper: Path
    piper_model: Path
    piper_config: Path
    piper_gender: str
    memory_limit_bytes: int = 2 * 1024**3
    threads: int = 2

def _required_path(key: str, *, executable: bool = False) -> Path:
    raw = os.environ.get(key, "").strip()
    if not raw: raise LocalRuntimeError(f"CONFIG_MISSING:{key}")
    path = Path(raw).expanduser()
    if not path.is_absolute(): raise LocalRuntimeError(f"PATH_MUST_BE_ABSOLUTE:{key}")
    if not path.is_file(): raise LocalRuntimeError(f"FILE_NOT_FOUND:{key}")
    if executable and not os.access(path, os.X_OK): raise LocalRuntimeError(f"NOT_EXECUTABLE:{key}")
    return path.resolve(strict=True)

def _engine(prefix: str, name: str) -> Engine:
    executable = _required_path(f"LOUKSNA_{prefix}_BIN", executable=True)
    model = _required_path(f"LOUKSNA_{prefix}_MODEL")
    host = os.environ.get(f"LOUKSNA_{prefix}_HOST", "127.0.0.1")
    if host not in {"127.0.0.1", "::1", "localhost"}:
        raise LocalRuntimeError(f"NON_LOCAL_BIND_FORBIDDEN:{prefix}")
    try: port = int(os.environ.get(f"LOUKSNA_{prefix}_PORT", "8001" if prefix == "OMNI" else "8002"))
    except ValueError as exc: raise LocalRuntimeError(f"INVALID_PORT:{prefix}") from exc
    if not 1 <= port <= 65535: raise LocalRuntimeError(f"INVALID_PORT:{prefix}")
    try: args = json.loads(os.environ.get(f"LOUKSNA_{prefix}_ARGS_JSON", "[]"))
    except json.JSONDecodeError as exc: raise LocalRuntimeError(f"INVALID_ARGS_JSON:{prefix}") from exc
    if not isinstance(args, list) or any(not isinstance(v, str) for v in args):
        raise LocalRuntimeError(f"INVALID_ARGS_JSON:{prefix}")
    if not args:
        raise LocalRuntimeError(f"SERVER_ARGS_REQUIRED:{prefix}")
    return Engine(name, executable, model, host, port, tuple(args))

def load_config() -> RuntimeConfig:
    omni, qwen4 = _engine("OMNI", "Qwen3-Omni"), _engine("QWEN4", "Qwen4-35B-A3B")
    piper = _required_path("LOUKSNA_PIPER_BIN", executable=True)
    piper_model = _required_path("LOUKSNA_PIPER_MODEL")
    config_path = Path(os.environ.get("LOUKSNA_PIPER_CONFIG", str(piper_model) + ".json")).expanduser()
    if not config_path.is_absolute() or not config_path.is_file():
        raise LocalRuntimeError("PIPER_CONFIG_NOT_FOUND_OR_NOT_ABSOLUTE")
    if os.environ.get("LOUKSNA_PIPER_VOICE_GENDER", "").strip().lower() != "female":
        raise LocalRuntimeError("PIPER_VOICE_MUST_BE_EXPLICITLY_CONFIGURED_FEMALE")
    try: metadata = json.loads(config_path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError) as exc: raise LocalRuntimeError("PIPER_CONFIG_INVALID") from exc
    language = metadata.get("language", {})
    language_code = language.get("code", "") if isinstance(language, dict) else str(language)
    if not language_code.lower().startswith("es"):
        raise LocalRuntimeError("PIPER_VOICE_LANGUAGE_MUST_BE_SPANISH")
    gender = str(metadata.get("gender") or metadata.get("speaker_gender") or "").strip().lower()
    if gender != "female":
        raise LocalRuntimeError("PIPER_VOICE_GENDER_NOT_VERIFIED_FEMALE")
    return RuntimeConfig(omni, qwen4, piper, piper_model, config_path, "female")

def _url(engine: Engine) -> str:
    host = "[::1]" if engine.host == "::1" else engine.host
    return f"http://{host}:{engine.port}/v1/chat/completions"

def _post_json(url: str, payload: dict[str, Any], timeout: float = 180.0) -> dict[str, Any]:
    request = urllib.request.Request(url, data=json.dumps(payload, ensure_ascii=False).encode(),
        headers={"Content-Type": "application/json"}, method="POST")
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            if response.status < 200 or response.status >= 300: raise LocalRuntimeError(f"LOCAL_MODEL_HTTP_STATUS:{response.status}")
            result = json.loads(response.read().decode("utf-8"))
    except (urllib.error.URLError, TimeoutError, OSError) as exc: raise LocalRuntimeError(f"LOCAL_MODEL_UNAVAILABLE:{url}") from exc
    except (UnicodeError, json.JSONDecodeError) as exc: raise LocalRuntimeError("LOCAL_MODEL_RESPONSE_INVALID_JSON") from exc
    if not isinstance(result, dict): raise LocalRuntimeError("LOCAL_MODEL_RESPONSE_NOT_OBJECT")
    return result

def _assistant_text(response: dict[str, Any]) -> str:
    try: content = response["choices"][0]["message"]["content"]
    except (KeyError, IndexError, TypeError) as exc: raise LocalRuntimeError("LOCAL_MODEL_RESPONSE_MISSING_CONTENT") from exc
    if isinstance(content, str): text = content.strip()
    elif isinstance(content, list): text = "\n".join(str(p.get("text", "")) for p in content if isinstance(p, dict)).strip()
    else: text = ""
    if not text: raise LocalRuntimeError("LOCAL_MODEL_EMPTY_CONTENT")
    return text

class LocalModelRuntime:
    """Sequential model lifecycle: Omni conversation, Qwen4 execution, Piper speech."""
    def __init__(self, config: RuntimeConfig):
        self.config, self._processes = config, {}

    def _start(self, engine: Engine) -> None:
        current = self._processes.get(engine.name)
        if current is not None and current.poll() is None: return
        args = [str(engine.executable), *[v.format(model=str(engine.model), host=engine.host, port=str(engine.port)) for v in engine.args]]
        env = os.environ.copy()
        env.update({"OMP_NUM_THREADS": str(self.config.threads), "MKL_NUM_THREADS": str(self.config.threads),
                    "OPENBLAS_NUM_THREADS": str(self.config.threads), "TOKENIZERS_PARALLELISM": "false"})
        self._processes[engine.name] = subprocess.Popen(args, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL, env=env, close_fds=True)

    @staticmethod
    def _wait_local(engine: Engine, process: subprocess.Popen[bytes], timeout: float = 180.0) -> None:
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            if process.poll() is not None: raise LocalRuntimeError(f"MODEL_PROCESS_EXITED:{engine.name}:{process.returncode}")
            try:
                with socket.create_connection((engine.host, engine.port), timeout=0.5): return
            except OSError: time.sleep(0.25)
        raise LocalRuntimeError(f"MODEL_START_TIMEOUT:{engine.name}")

    def _stop(self, engine: Engine) -> None:
        process = self._processes.pop(engine.name, None)
        if process is not None and process.poll() is None:
            process.terminate()
            try: process.wait(timeout=10)
            except subprocess.TimeoutExpired: process.kill(); process.wait(timeout=5)

    def converse_and_handoff(self, messages: Sequence[dict[str, Any]], *, qwen4_task: str) -> str:
        if not messages or not qwen4_task.strip(): raise LocalRuntimeError("REQUEST_OR_QWEN4_TASK_EMPTY")
        omni, qwen4 = self.config.omni, self.config.qwen4
        try:
            self._start(omni); self._wait_local(omni, self._processes[omni.name])
            response = _post_json(_url(omni), {"model": str(omni.model), "messages": list(messages), "stream": False})
            context = _assistant_text(response)
        finally:
            self._stop(omni)
        self._start(qwen4); self._wait_local(qwen4, self._processes[qwen4.name])
        result = _post_json(_url(qwen4), {"model": str(qwen4.model), "stream": False, "messages": [
            {"role": "system", "content": "Eres el motor de ejecución local. Trabaja solo con el contexto y tarea transferidos."},
            {"role": "user", "content": json.dumps({"task": qwen4_task, "omni_context": context,
                "handoff": "OMNI_CONTEXT_RECEIVED_BY_QWEN4"}, ensure_ascii=False)}]})
        return _assistant_text(result)

    def speak_spanish_female(self, text: str, output_wav: Path) -> None:
        if not text.strip() or not output_wav.is_absolute(): raise LocalRuntimeError("PIPER_TEXT_OR_OUTPUT_PATH_INVALID")
        output_wav.parent.mkdir(parents=True, exist_ok=True)
        command = [str(self.config.piper), "--model", str(self.config.piper_model),
                   "--config", str(self.config.piper_config), "--output_file", str(output_wav)]
        try:
            subprocess.run(command, input=text, text=True, check=True, timeout=120,
                stdout=subprocess.DEVNULL, stderr=subprocess.PIPE,
                env={**os.environ, "OMP_NUM_THREADS": str(self.config.threads)})
        except (OSError, subprocess.SubprocessError) as exc: raise LocalRuntimeError("PIPER_SYNTHESIS_FAILED") from exc
        if not output_wav.is_file() or output_wav.stat().st_size <= 44: raise LocalRuntimeError("PIPER_OUTPUT_WAV_MISSING_OR_EMPTY")

    def close(self) -> None:
        self._stop(self.config.omni); self._stop(self.config.qwen4)


def discover_local_assets(search_roots: Sequence[Path] | None = None) -> dict[str, Any]:
    """Read-only inventory of existing local model executables and model folders."""
    import hashlib
    import os
    import shutil

    binary_names = ("vllm", "vllm-omni", "llama-server", "llama-cli", "ollama", "sglang", "piper", "whisper-cli")
    binaries = []
    seen_binary_paths = set()
    for name in binary_names:
        found = shutil.which(name)
        if found:
            path = Path(found).resolve(strict=True)
            digest = hashlib.sha256(path.read_bytes()).hexdigest() if path.stat().st_size <= 256 * 1024 * 1024 else None
            binaries.append({"name": name, "path": str(path), "bytes": path.stat().st_size, "sha256": digest})
            seen_binary_paths.add(str(path))

    if search_roots is None:
        home = Path.home()
        raw_roots = os.environ.get("LOUKSNA_MODEL_SEARCH_ROOTS", "")
        roots = [Path(item).expanduser() for item in raw_roots.split(os.pathsep) if item.strip()]
        if not roots:
            roots = [home / ".cache/huggingface/hub", home / ".local/share", home / "models",
                     home / "Proyectos", home / "Descargas", home / "Downloads", home / "bin",
                     Path("/opt/models"), Path("/usr/local/share/models")]
    else:
        roots = [Path(item).expanduser() for item in search_roots]

    omni_models, qwen4_models, piper_voices = [], [], []
    visited = 0
    max_directories = 20_000
    for root in roots:
        if not root.is_dir() or root.is_symlink():
            continue
        for current, dirs, files in os.walk(root, followlinks=False):
            base = Path(current)
            dirs[:] = [name for name in dirs if not (base / name).is_symlink()]
            visited += 1
            if visited > max_directories:
                break
            lower = str(base).lower()
            config_path = base / "config.json"
            config = {}
            if config_path.is_file() and not config_path.is_symlink() and config_path.stat().st_size <= 2_000_000:
                try:
                    config = json.loads(config_path.read_text(encoding="utf-8"))
                except (OSError, UnicodeError, json.JSONDecodeError):
                    config = {}
            model_type = str(config.get("model_type", "")).lower()
            identity = lower + " " + model_type
            weight_files = [name for name in files if name.lower().endswith((".safetensors", ".gguf", ".bin", ".pt"))]
            onnx_files = [name for name in files if name.lower().endswith(".onnx")]
            if ("qwen3-omni" in identity or "qwen3_omni" in identity) and weight_files:
                omni_models.append({"path": str(base.resolve()), "model_type": model_type,
                    "weight_files": [{"name": n, "bytes": (base/n).stat().st_size} for n in weight_files[:32]]})
            if ("qwen4-35b-a3b" in identity or "qwen4_35b_a3b" in identity or model_type == "qwen4") and weight_files:
                qwen4_models.append({"path": str(base.resolve()), "model_type": model_type,
                    "weight_files": [{"name": n, "bytes": (base/n).stat().st_size} for n in weight_files[:64]]})
            for name in onnx_files:
                if "es_" in name.lower() or "spanish" in name.lower() or "es_" in lower or "spanish" in lower:
                    config_file = base / (name + ".json")
                    voice_meta = {}
                    if config_file.is_file() and not config_file.is_symlink():
                        try: voice_meta = json.loads(config_file.read_text(encoding="utf-8"))
                        except (OSError, UnicodeError, json.JSONDecodeError): pass
                    piper_voices.append({"model": str((base/name).resolve()),
                        "config": str(config_file.resolve()) if config_file.is_file() else None,
                        "language": voice_meta.get("language", {}), "gender": voice_meta.get("gender") or voice_meta.get("speaker_gender"), "gender_status": "VERIFIED" if str(voice_meta.get("gender") or voice_meta.get("speaker_gender") or "").lower() == "female" else "UNVERIFIED"})
            for name in files:
                candidate = base / name
                if name in binary_names and candidate.is_file() and os.access(candidate, os.X_OK):
                    resolved = str(candidate.resolve())
                    if resolved not in seen_binary_paths:
                        stat = candidate.stat()
                        digest = hashlib.sha256(candidate.read_bytes()).hexdigest() if stat.st_size <= 256 * 1024 * 1024 else None
                        binaries.append({"name": name, "path": resolved, "bytes": stat.st_size, "sha256": digest})
                        seen_binary_paths.add(resolved)
        if visited > max_directories:
            break

    return {
        "schema": "LOUKSNA_LOCAL_MODEL_INVENTORY/1.0",
        "status": "INVENTORY_ONLY_NOT_EXECUTED",
        "inference_network_policy": "LOOPBACK_ONLY_NO_CLOUD_FALLBACK",
        "search_roots": [str(p.expanduser()) for p in roots],
        "directories_scanned": min(visited, max_directories),
        "scan_truncated": visited > max_directories,
        "binaries": binaries,
        "qwen3_omni_models": omni_models,
        "qwen4_35b_a3b_models": qwen4_models,
        "piper_spanish_voices": piper_voices,
        "hardware_observation": _hardware_observation(),
        "certification": "NOT_GRANTED",
    }


def _hardware_observation() -> dict[str, Any]:
    """Observe host limits without changing them or claiming enforcement."""
    import os
    total_ram = None
    try:
        for line in Path("/proc/meminfo").read_text(encoding="ascii").splitlines():
            if line.startswith("MemTotal:"):
                total_ram = int(line.split()[1]) * 1024
                break
    except (OSError, ValueError, IndexError):
        pass
    cgroup_limit = None
    cgroup_current = None
    for name, target in (("memory.max", "limit"), ("memory.current", "current")):
        try:
            value = Path("/sys/fs/cgroup", name).read_text(encoding="ascii").strip()
            if value != "max":
                if target == "limit": cgroup_limit = int(value)
                else: cgroup_current = int(value)
        except (OSError, ValueError):
            pass
    return {"logical_cpu_count": os.cpu_count(), "physical_ram_bytes": total_ram,
            "cgroup_v2_memory_limit_bytes": cgroup_limit,
            "cgroup_v2_memory_current_bytes": cgroup_current,
            "target_ram_limit_bytes": 2 * 1024**3, "target_threads": 2,
            "strict_resource_enforcement": False}
