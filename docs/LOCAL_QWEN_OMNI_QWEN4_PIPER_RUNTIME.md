# Local Qwen3-Omni / Qwen4-35B-A3B / Piper runtime

This standalone integration reuses the already-installed Louksna local launchers and voice
bridge. It does not install, download, copy, relocate, replace, or cloud-host model assets.

## Existing local components

- \`~/.local/bin/luna-model-2g\`: existing Qwen4/Omni service lifecycle and shared resource group.
- \`~/.local/bin/luna-omni-voice\`: existing audio-to-voice bridge.
- \`~/.local/bin/luna-speak\`: existing Piper speech wrapper.
- \`~/.config/luna/voice.env\`: existing Spanish voice profile.
- Qwen4 model: \`Qwen4-35B-A3B-AD-IQ2-Quality.gguf\`.
- Omni model: \`Qwen3-Omni-30B-A3B-Instruct-Q4_K_M.gguf\`.
- Omni projector: \`mmproj-Qwen3-Omni-30B-A3B-Instruct-Q8_0.gguf\`.
- Piper voice: \`es_ES-sharvard-medium.onnx\`, female speaker ID \`1\`.

## Execution

The bridge must receive both handoff flags. The previous invocation omitted them, so the audio
request did not reach the Qwen4 task executor.

\`\`\`bash
~/.local/bin/luna-omni-voice \\
  --audio /absolute/path/input.wav \\
  --prompt "Responde en español a mi consulta oral." \\
  --execute-task \\
  --workspace /absolute/path/workspace
\`\`\`

The standalone CLI invokes that exact local bridge command, checks the model launcher's
read-only status before and after, and fails closed on an empty transcript/response.
Piper remains behind the installed voice wrapper; it is not launched as a competing model
server.

## Commands

- \`PYTHONPATH=local-ai-runtime python3 local-ai-runtime/cli.py discover\`
- \`PYTHONPATH=local-ai-runtime python3 local-ai-runtime/cli.py preflight\`
- \`PYTHONPATH=local-ai-runtime python3 local-ai-runtime/cli.py voice --audio /absolute/input.wav --workspace /absolute/workspace\`

The inventory inspects the installed launchers, exact GGUF filenames, Piper voice profile,
speaker map, cgroup telemetry, and launcher status. It does not start or stop model services.

## Resource boundary

The existing launcher owns the shared 2-GiB cgroup and its configured 8-thread model settings.
This integration deliberately does not override those settings or create a second resource
group. The inventory records observed cgroup telemetry; runtime certification still requires
evidence from the actual local host and a real end-to-end audio request.
