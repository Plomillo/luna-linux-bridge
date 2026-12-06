# Local Qwen3-Omni / Qwen4-35B-A3B / Piper runtime

The adapter is local-only. It has no QwenCloud endpoint, API-key fallback, hosted inference,
model download, package installation, or model-weight copy.

## Lifecycle
1. Start Qwen3-Omni on loopback for the multimodal conversation.
2. Serialize the Omni result into an explicit handoff payload.
3. Stop Omni before starting Qwen4-35B-A3B.
4. Deliver the task and Omni context to Qwen4.
5. Synthesize Qwen4's response locally with Piper using a Spanish female voice.
6. Park both engines with `close()`.

The model servers must expose an OpenAI-compatible `/v1/chat/completions` endpoint.
Existing local executables and model files are selected by absolute paths; server argv
is configurable as JSON arrays with {model}, {host}, and {port} placeholders.

## Configuration
- `LOUKSNA_OMNI_BIN`, `LOUKSNA_OMNI_MODEL`, optional `LOUKSNA_OMNI_ARGS_JSON`
- `LOUKSNA_QWEN4_BIN`, `LOUKSNA_QWEN4_MODEL`, optional `LOUKSNA_QWEN4_ARGS_JSON`
- `LOUKSNA_PIPER_BIN`, `LOUKSNA_PIPER_MODEL`, optional `LOUKSNA_PIPER_CONFIG`
- `LOUKSNA_PIPER_VOICE_GENDER=female`

Both inference servers are restricted to 127.0.0.1, localhost or ::1. Piper's voice
metadata must declare a Spanish language code. Female selection is explicit and fail-closed.

## Resource and evidence boundary
The adapter sets OMP, MKL and OpenBLAS thread-pool limits to two for model processes and
Piper. This does not prove a strict combined 2 GiB resident-memory ceiling. Deployment
must additionally enforce and evidence a 2 GiB cgroup/systemd memory.max around the whole
runtime process group before claiming the RAM budget is enforced.

A successful request proves process and endpoint availability only. It does not certify
model quality, all multimodal input types, physical audio playback, or independent validation.

## Cajita router entrypoints

- `python cajita_router.py local-ai-discover` performs a read-only inventory of preinstalled inference executables, Qwen3-Omni/Qwen4 model folders and Spanish Piper voices. It records discovered paths and file sizes; it does not start, modify, install, or download anything.

The adapter is wired into `cajita_router.py` as two explicit commands:

- `python cajita_router.py local-ai-preflight` validates local executable/model paths and Piper Spanish voice metadata without starting model processes.
- `python cajita_router.py local-ai-run --request-json /absolute/request.json --output-wav /absolute/response.wav` performs the sequential local Omni → Qwen4 handoff and Piper synthesis. The request JSON has exactly `messages` and `task` fields. Multimodal message payloads are passed through to the local Qwen3-Omni endpoint.

The command emits a SHA-256 receipt for the generated WAV. It does not store the input request, transcript, or model response in the receipt.
