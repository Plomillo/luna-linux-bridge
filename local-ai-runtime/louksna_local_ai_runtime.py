"""Local voice bridge using the machine's preinstalled Louksna launchers.

No model process is replaced, copied, downloaded, or started directly by this module.
The installed luna-omni-voice bridge owns the Omni -> Qwen4 handoff and Piper path.
"""
from __future__ import annotations
import hashlib, json, os, re, shutil, subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Sequence

class LocalRuntimeError(RuntimeError):
    pass

@dataclass(frozen=True)
class RuntimeConfig:
    model_launcher: Path
    omni_voice: Path
    piper_speak: Path
    voice_env: Path
    timeout_seconds: int = 1800

def _executable(raw: str, key: str) -> Path:
    path = Path(raw).expanduser()
    if not path.is_absolute():
        raise LocalRuntimeError(f"PATH_MUST_BE_ABSOLUTE:{key}")
    if not path.is_file():
        raise LocalRuntimeError(f"EXECUTABLE_NOT_FOUND:{key}")
    if not os.access(path, os.X_OK):
        raise LocalRuntimeError(f"NOT_EXECUTABLE:{key}")
    return path.resolve(strict=True)

def load_config() -> RuntimeConfig:
    home = Path.home()
    launcher = _executable(os.environ.get("LOUKSNA_MODEL_LAUNCHER", str(home / ".local/bin/luna-model-2g")), "LOUKSNA_MODEL_LAUNCHER")
    omni = _executable(os.environ.get("LOUKSNA_OMNI_VOICE_BIN", str(home / ".local/bin/luna-omni-voice")), "LOUKSNA_OMNI_VOICE_BIN")
    speak = _executable(os.environ.get("LOUKSNA_PIPER_SPEAK_BIN", str(home / ".local/bin/luna-speak")), "LOUKSNA_PIPER_SPEAK_BIN")
    voice_env = Path(os.environ.get("LOUKSNA_VOICE_ENV", str(home / ".config/luna/voice.env"))).expanduser()
    if not voice_env.is_absolute() or not voice_env.is_file() or voice_env.is_symlink():
        raise LocalRuntimeError("VOICE_ENV_MISSING_OR_UNSAFE")
    return RuntimeConfig(launcher, omni, speak, voice_env)

def _parse_env(path: Path) -> dict[str, str]:
    values: dict[str, str] = {}
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        if line.startswith("export "):
            line = line[7:].strip()
        if "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip().strip("\"'").strip()
        if re.fullmatch(r"[A-Z][A-Z0-9_]*", key):
            values[key] = value
    return values

def _resolve_voice_asset(value: str, expected_name: str) -> Path:
    candidate = Path(value).expanduser()
    if candidate.is_absolute() and candidate.is_file() and not candidate.is_symlink():
        return candidate.resolve(strict=True)
    if Path(value).name != expected_name:
        raise LocalRuntimeError("PIPER_ASSET_NAME_MISMATCH:" + expected_name)
    home = Path.home()
    roots = [home / ".local/share", home / ".config/luna", home / "models",
             home / "Proyectos", home / "Downloads", home / "Descargas"]
    raw_roots = os.environ.get("LOUKSNA_MODEL_SEARCH_ROOTS", "")
    roots.extend(Path(item).expanduser() for item in raw_roots.split(os.pathsep) if item.strip())
    for root in roots:
        if not root.is_dir() or root.is_symlink():
            continue
        for current, dirs, files in os.walk(root, followlinks=False):
            base = Path(current)
            dirs[:] = [name for name in dirs if not (base / name).is_symlink()]
            if expected_name in files:
                found = base / expected_name
                if found.is_file() and not found.is_symlink():
                    return found.resolve(strict=True)
    raise LocalRuntimeError("PIPER_ASSET_NOT_FOUND:" + expected_name)

def _voice_contract(config: RuntimeConfig) -> dict[str, Any]:
    values = _parse_env(config.voice_env)
    model_value = values.get("PIPER_VOICE_MODEL", "")
    config_value = values.get("PIPER_VOICE_CONFIG", "")
    locale = values.get("PIPER_LOCALE", "")
    speaker = values.get("PIPER_SPEAKER_ID", "")
    model = _resolve_voice_asset(model_value, "es_ES-sharvard-medium.onnx")
    voice_config = _resolve_voice_asset(config_value, "es_ES-sharvard-medium.onnx.json")
    if locale != "es_ES":
        raise LocalRuntimeError("PIPER_LOCALE_MUST_BE_es_ES")
    if speaker != "1":
        raise LocalRuntimeError("PIPER_SPEAKER_ID_MUST_BE_FEMALE_1")
    try:
        metadata = json.loads(voice_config.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise LocalRuntimeError("PIPER_VOICE_METADATA_INVALID") from exc
    language = metadata.get("language", {})
    language_code = language.get("code", "") if isinstance(language, dict) else ""
    speaker_map = metadata.get("speaker_id_map", {})
    if language_code != "es_ES" or speaker_map.get("F") != 1:
        raise LocalRuntimeError("PIPER_FEMALE_SPANISH_SPEAKER_METADATA_MISMATCH")
    return {"model": str(model), "config": str(voice_config), "locale": locale,
            "speaker_id": 1, "speaker_label": "F", "voice_gender": "female",
            "sample_rate": metadata.get("audio", {}).get("sample_rate")}

def _run_status(config: RuntimeConfig) -> dict[str, Any]:
    try:
        result = subprocess.run([str(config.model_launcher), "status"], text=True,
            capture_output=True, timeout=20, check=False, close_fds=True)
    except (OSError, subprocess.SubprocessError) as exc:
        raise LocalRuntimeError("MODEL_LAUNCHER_STATUS_FAILED") from exc
    if result.returncode != 0:
        raise LocalRuntimeError("MODEL_LAUNCHER_STATUS_NONZERO")
    return {"returncode": result.returncode, "stdout": result.stdout[-12000:],
            "stderr": result.stderr[-4000:]}

def preflight() -> dict[str, Any]:
    config = load_config()
    voice = _voice_contract(config)
    status = _run_status(config)
    return {"status": "PREFLIGHT_PASS", "launcher": str(config.model_launcher),
            "omni_voice": str(config.omni_voice), "piper_speak": str(config.piper_speak),
            "voice_env": str(config.voice_env), "voice": voice,
            "model_launcher_status": status,
            "inference_network_policy": "LOCAL_ONLY_NO_CLOUD_FALLBACK",
            "resource_policy": "EXISTING_LAUNCHER_CGROUP_PRESERVED_NOT_RECONFIGURED"}

def run_voice_task(audio: Path, workspace: Path, prompt: str) -> dict[str, Any]:
    config = load_config()
    voice = _voice_contract(config)
    if not audio.is_absolute() or not audio.is_file() or audio.is_symlink():
        raise LocalRuntimeError("AUDIO_MUST_BE_EXISTING_ABSOLUTE_NON_SYMLINK_FILE")
    if not workspace.is_absolute() or not workspace.is_dir() or workspace.is_symlink():
        raise LocalRuntimeError("WORKSPACE_MUST_BE_EXISTING_ABSOLUTE_NON_SYMLINK_DIRECTORY")
    if not prompt.strip():
        raise LocalRuntimeError("PROMPT_EMPTY")
    status_before = _run_status(config)
    command = [str(config.omni_voice), "--audio", str(audio), "--prompt", prompt,
               "--execute-task", "--workspace", str(workspace)]
    try:
        result = subprocess.run(command, text=True, capture_output=True,
            timeout=config.timeout_seconds, check=False, close_fds=True)
    except subprocess.TimeoutExpired as exc:
        raise LocalRuntimeError("LOCAL_VOICE_TASK_TIMEOUT") from exc
    except OSError as exc:
        raise LocalRuntimeError("LOCAL_VOICE_BRIDGE_EXECUTION_FAILED") from exc
    if result.returncode != 0:
        detail = (result.stderr or result.stdout)[-2000:]
        raise LocalRuntimeError("LOCAL_VOICE_TASK_NONZERO:" + str(result.returncode) + ":" + detail)
    output = result.stdout.strip()
    if not output:
        raise LocalRuntimeError("LOCAL_OMNI_BRIDGE_RETURNED_EMPTY_TEXT")
    status_after = _run_status(config)
    audio_hash = hashlib.sha256(audio.read_bytes()).hexdigest()
    output_hash = hashlib.sha256(output.encode("utf-8")).hexdigest()
    return {"status": "LOCAL_VOICE_TASK_COMPLETED", "audio_sha256": audio_hash,
            "output_text_sha256": output_hash, "output_text": output,
            "command": ["luna-omni-voice", "--audio", "<input>", "--prompt", "<prompt>",
                        "--execute-task", "--workspace", "<workspace>"],
            "voice": voice, "model_launcher_status_before": status_before,
            "model_launcher_status_after": status_after,
            "handoff": "EXECUTE_TASK_AND_WORKSPACE_FLAGS_PRESENT",
            "inference_network_policy": "LOCAL_ONLY_NO_CLOUD_FALLBACK",
            "resource_policy": "EXISTING_SHARED_2_GIB_CGROUP_AND_8_THREAD_LAUNCHER_SETTINGS_NOT_OVERRIDDEN",
            "certification": "NOT_GRANTED"}

def _hardware_observation() -> dict[str, Any]:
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
            "expected_shared_memory_limit_bytes": 2147483648,
            "expected_launcher_threads": 8}

def discover_local_assets(search_roots: Sequence[Path] | None = None) -> dict[str, Any]:
    home = Path.home()
    if search_roots is None:
        raw_roots = os.environ.get("LOUKSNA_MODEL_SEARCH_ROOTS", "")
        roots = [Path(item).expanduser() for item in raw_roots.split(os.pathsep) if item.strip()]
        if not roots:
            roots = [home / ".cache/huggingface/hub", home / ".local/share", home / "models",
                     home / "Proyectos", home / "Descargas", home / "Downloads", home / "bin",
                     home / ".local/state", Path("/opt/models"), Path("/usr/local/share/models")]
    else:
        roots = [Path(item).expanduser() for item in search_roots]
    exact_models = {"Qwen4-35B-A3B-AD-IQ2-Quality.gguf": "qwen4_35b_a3b",
        "Qwen3-Omni-30B-A3B-Instruct-Q4_K_M.gguf": "qwen3_omni",
        "mmproj-Qwen3-Omni-30B-A3B-Instruct-Q8_0.gguf": "qwen3_omni_mmproj"}
    models, voices = [], []
    visited, max_directories = 0, 30000
    for root in roots:
        if not root.is_dir() or root.is_symlink():
            continue
        for current, dirs, files in os.walk(root, followlinks=False):
            base = Path(current)
            dirs[:] = [name for name in dirs if not (base / name).is_symlink()]
            visited += 1
            if visited > max_directories:
                break
            for name in files:
                candidate = base / name
                if name in exact_models and candidate.is_file() and not candidate.is_symlink():
                    models.append({"kind": exact_models[name], "path": str(candidate.resolve()),
                                   "bytes": candidate.stat().st_size})
                if name == "es_ES-sharvard-medium.onnx":
                    cfg = base / (name + ".json")
                    metadata = {}
                    if cfg.is_file() and not cfg.is_symlink():
                        try: metadata = json.loads(cfg.read_text(encoding="utf-8"))
                        except (OSError, UnicodeError, json.JSONDecodeError): pass
                    speaker_map = metadata.get("speaker_id_map", {})
                    voices.append({"model": str(candidate.resolve()),
                        "config": str(cfg.resolve()) if cfg.is_file() else None,
                        "locale": metadata.get("language", {}).get("code") if isinstance(metadata.get("language"), dict) else None,
                        "speaker_id_map": speaker_map,
                        "female_speaker_id": speaker_map.get("F"),
                        "female_speaker_verified": speaker_map.get("F") == 1})
        if visited > max_directories:
            break
    binaries = {}
    for key, path in {
        "model_launcher": home / ".local/bin/luna-model-2g",
        "omni_voice": home / ".local/bin/luna-omni-voice",
        "piper_speak": home / ".local/bin/luna-speak",
        "voice_env": home / ".config/luna/voice.env",
    }.items():
        binaries[key] = {"path": str(path), "exists": path.is_file(),
                         "executable": os.access(path, os.X_OK) if path.is_file() else False,
                         "sha256": hashlib.sha256(path.read_bytes()).hexdigest() if path.is_file() and path.stat().st_size <= 16 * 1024 * 1024 else None}
    launcher_status = None
    if binaries["model_launcher"]["executable"]:
        try:
            p = subprocess.run([str(home / ".local/bin/luna-model-2g"), "status"],
                text=True, capture_output=True, timeout=20, check=False, close_fds=True)
            launcher_status = {"returncode": p.returncode, "stdout": p.stdout[-12000:], "stderr": p.stderr[-4000:]}
        except (OSError, subprocess.SubprocessError) as exc:
            launcher_status = {"error": type(exc).__name__}
    voice_contract = None
    if binaries["voice_env"]["exists"]:
        try:
            values = _parse_env(home / ".config/luna/voice.env")
            voice_contract = {k: values.get(k) for k in ("PIPER_VOICE_MODEL","PIPER_VOICE_CONFIG","PIPER_SPEAKER_ID","PIPER_LOCALE")}
        except (OSError, UnicodeError):
            voice_contract = {"error": "VOICE_ENV_UNREADABLE"}
    return {"schema": "LOUKSNA_LOCAL_RUNTIME_INVENTORY/2.0",
        "status": "INVENTORY_ONLY_NOT_EXECUTED",
        "inference_network_policy": "LOCAL_ONLY_NO_CLOUD_FALLBACK",
        "search_roots": [str(p.expanduser()) for p in roots],
        "directories_scanned": min(visited, max_directories),
        "scan_truncated": visited > max_directories,
        "installed_model_files": models, "piper_voice_files": voices,
        "installed_launchers": binaries, "model_launcher_status": launcher_status,
        "piper_voice_contract": voice_contract, "hardware_observation": _hardware_observation(),
        "certification": "NOT_GRANTED"}
