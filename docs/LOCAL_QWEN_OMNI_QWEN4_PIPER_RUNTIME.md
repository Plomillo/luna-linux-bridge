# Local Qwen3-Omni / Qwen4-35B-A3B / Piper runtime

This is a standalone local runtime, independent of the application's existing routing and orchestration components.
It has no QwenCloud endpoint, API-key fallback, hosted inference, model download,
package installation, or model-weight copy.

## Lifecycle
1. Start the preinstalled Qwen3-Omni engine on loopback.
2. Submit the conversation payload and capture its response.
3. Stop Omni before starting Qwen4-35B-A3B.
4. Deliver the task and Omni context to Qwen4.
5. Synthesize Qwen4's response locally with Piper.
6. Stop both model processes.

## Configuration
- `LOUKSNA_OMNI_BIN`, `LOUKSNA_OMNI_MODEL`, optional `LOUKSNA_OMNI_ARGS_JSON`
- `LOUKSNA_QWEN4_BIN`, `LOUKSNA_QWEN4_MODEL`, optional `LOUKSNA_QWEN4_ARGS_JSON`
- `LOUKSNA_PIPER_BIN`, `LOUKSNA_PIPER_MODEL`, optional `LOUKSNA_PIPER_CONFIG`
- `LOUKSNA_PIPER_VOICE_GENDER=female`

The model servers must expose OpenAI-compatible `/v1/chat/completions` endpoints and bind
only to loopback. The current adapter does not yet establish compatibility with every
multimodal payload or serving backend. It must not be represented as full audio/video/image
coverage until tested against the actual installed backend.

Piper language metadata must declare Spanish. A gender environment flag is not proof of
voice gender: the inventory reports `VERIFIED` only if the voice metadata itself explicitly
declares female; otherwise it reports `UNVERIFIED` and the voice must not be certified female.

## Commands
Run from the repository root:
- `PYTHONPATH=local-ai-runtime python3 local-ai-runtime/cli.py discover`
- `PYTHONPATH=local-ai-runtime python3 local-ai-runtime/cli.py preflight`
- `PYTHONPATH=local-ai-runtime python3 local-ai-runtime/cli.py run --request-json /absolute/request.json --output-wav /absolute/response.wav`

The request JSON contains exactly `messages` and `task`. The runtime records the output
WAV hash. It does not upload model weights, audio, prompts, or inference to a cloud service.

## Resource boundary
Thread-pool environment variables are set to two. This does not establish a strict combined
2 GiB memory ceiling. The inventory observes host RAM and cgroup v2 values without changing
them. Strict enforcement requires a measured cgroup/systemd limit around the whole runtime
process group. No enforcement is claimed here.

A successful smoke run proves only the tested process/backend path. It does not certify
transcription quality, voice gender, all multimodal inputs, or independent validation.
