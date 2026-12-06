# Qwen3-Omni → Qwen4 persistent Core handoff

## Scope of the first proof

Only this sequence is in scope:

1. Confirm both models are unloaded.
2. Start Qwen3-Omni and ask it to prepare a typed programming task packet.
3. Persist the packet and its hash in the Core queue/checkpoint store.
4. Stop Omni and verify its process is gone.
5. Start Qwen4 inside the same existing model cgroup.
6. Require Qwen4 to acknowledge the exact task ID and confirm receipt and understanding.
7. Persist the acknowledgement before execution.
8. Ask Qwen4 for a minimal unified diff, validate it with `git apply --check`, and apply it to the supplied workspace.
9. Execute the packet's allowlisted verification commands (or `git diff --check` by default); fail closed on any nonzero result.
10. Persist the execution result, verification output, patch hash, workspace diff hash, and state transitions.
11. Stop the model service, verify no target model process remains, and confirm cgroup memory is released (or the empty transient cgroup is removed).

No Piper, Cajita, progress polling, long-running autonomy, other domains, model downloads,
package installation, cloud inference, cloud fallback, GGUF copy, GGUF rewrite, or GGUF relocation.

## Existing local assets and launcher

The Core calls the already-installed `~/.local/bin/luna-model-2g` using its existing
`stop`, `start omni`, and `start qwen4` commands. It discovers the listening port
from the running llama.cpp process command line and uses the local OpenAI-compatible
`/v1/chat/completions` endpoint. It does not start a second server or create another cgroup.

Exact model identities:
- Omni: `Qwen3-Omni-30B-A3B-Instruct-Q4_K_M.gguf`
- Qwen4: `Qwen4-35B-A3B-AD-IQ2-Quality.gguf`
- Omni projector: `mmproj-Qwen3-Omni-30B-A3B-Instruct-Q8_0.gguf`

The existing launcher remains responsible for model paths, lazy tensor loading, context/batch
settings, and the shared CPU resource group, including the existing two-CPU-thread configuration.
The Core does not change those settings or the original GGUFs.

## Shared memory enforcement

While each model is active, the Core reads the model process cgroup from
`/proc/<pid>/cgroup` and samples `memory.current` during each inference (250 ms interval), recording
peak aggregate usage, configured limit, sample count, and inference duration. It fails closed if
the model process cannot be located, if the cgroup limit is absent or exceeds 2 GiB, if
usage exceeds 2 GiB, or if model processes are not in one shared cgroup.

The sequence is deliberately serial: Omni is stopped before Qwen4 is started. No separate
2-GiB allowance is assigned to either model.

## Persistence and recovery

Core state is stored in SQLite at `~/.local/state/louksna-core/queue.sqlite3` with WAL
and FULL synchronous durability. Each transition is appended to the event journal.
Packet, acknowledgement, result, and final receipt JSON files are written atomically under
`~/.local/state/louksna-core/evidence/`.

Inspect a task after process restart without loading either model:

```bash
PYTHONPATH=local-ai-runtime python3 local-ai-runtime/omni_qwen4_core.py recover --task-id TASK_UUID
```

Resume from a persisted Omni packet or Qwen4 acknowledgement/patch checkpoint. This skips Omni
and continues Qwen4 execution; patch application is idempotent if the process stopped after
applying the patch but before recording the final checkpoint:

```bash
PYTHONPATH=local-ai-runtime python3 local-ai-runtime/omni_qwen4_core.py resume \\
  --task-id TASK_UUID --workspace /absolute/path/to/existing/git/worktree
```

Execute:

```bash
PYTHONPATH=local-ai-runtime python3 local-ai-runtime/omni_qwen4_core.py run \
  --request "Describe the concrete programming task" \
  --workspace /absolute/path/to/existing/git/worktree
```

## Evidence boundary

Hosted tests verify queue durability, checkpoint recovery, acknowledgement rejection,
patch validation/application, and fail-closed transitions. They do not simulate model
inference as proof of physical inference. A real host run must still produce a PASS receipt
with both model identities, both shared-cgroup peak-memory measurements and timings, the Qwen4 acknowledgement, patch
hashes, and confirmed unload. Certification remains NOT_GRANTED until that evidence exists.
