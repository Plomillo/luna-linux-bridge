# Qwen3-Omni → Qwen4 persistent Core handoff

## Scope of the first proof

Only this sequence is in scope:

1. Confirm both models are unloaded.
2. Start Qwen3-Omni and ask it to prepare a typed programming task packet.
3. Persist the packet and its hash in the Core queue/checkpoint store.
4. Stop Qwen3-Omni and verify its process is gone.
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
`stop`, `start qwen3-omni`, and `start qwen4` commands. It discovers the listening port
from the running llama.cpp process command line and uses the local OpenAI-compatible
`/v1/chat/completions` endpoint. It does not start a second server or create another cgroup.

Exact model identities:
- Qwen3-Omni model: `Qwen3-Omni-30B-A3B-Instruct-Q4_K_M.gguf`
- Qwen4: `Qwen4-35B-A3B-AD-IQ2-Quality.gguf`
- Qwen3-Omni projector: `mmproj-Qwen3-Omni-30B-A3B-Instruct-Q8_0.gguf`

The existing launcher remains responsible for model paths, lazy tensor loading, context/batch
settings, and the shared CPU resource group, including the existing two-CPU-thread configuration.
The Core does not change those settings or the original GGUFs.

## Shared memory enforcement

While each model is active, the Core reads the model process cgroup from
`/proc/<pid>/cgroup` and samples `memory.current` during each inference (250 ms interval), recording
peak aggregate usage, configured limit, sample count, and inference duration. It fails closed if
the model process cannot be located, if the cgroup limit is absent or exceeds 2 GiB, if
usage exceeds 2 GiB, or if model processes are not in one shared cgroup.

The sequence is deliberately serial: Qwen3-Omni is stopped before Qwen4 is started. No separate
2-GiB allowance is assigned to either model.

## Persistence and recovery

Core state is stored in SQLite at `~/.local/state/louksna-core/queue.sqlite3` with WAL
and FULL synchronous durability. Each transition is appended to the event journal.
Packet, acknowledgement, result, and final receipt JSON files are written atomically under
`~/.local/state/louksna-core/evidence/`.

Inspect a task after process restart without loading either model:

```bash
PYTHONPATH=local-ai-runtime python3 local-ai-runtime/qwen3_omni_qwen4_core.py recover --task-id TASK_UUID
```

Resume from a persisted Qwen3-Omni packet or Qwen4 acknowledgement/patch checkpoint. This skips Omni
and continues Qwen4 execution; patch application is idempotent if the process stopped after
applying the patch but before recording the final checkpoint:

```bash
PYTHONPATH=local-ai-runtime python3 local-ai-runtime/qwen3_omni_qwen4_core.py resume \
  --task-id TASK_UUID --workspace /absolute/path/to/existing/git/worktree
```

Execute:

```bash
PYTHONPATH=local-ai-runtime python3 local-ai-runtime/qwen3_omni_qwen4_core.py run \
  --request "Describe the concrete programming task" \
  --workspace /absolute/path/to/existing/git/worktree
```

## Evidence boundary

Hosted tests verify queue durability, checkpoint recovery, acknowledgement rejection,
patch validation/application, and fail-closed transitions. They do not simulate model
inference as proof of physical inference. A real host run must still produce a PASS receipt
with the exact Qwen3-Omni and Qwen4 model identities, both shared-cgroup peak-memory measurements and timings, the Qwen4 acknowledgement, patch
hashes, and confirmed unload. Certification remains NOT_GRANTED until that evidence exists.

## Authenticated GitHub audit

The local GitHub audit uses the existing GitHub CLI authentication session through
`gh auth token --hostname github.com`. The token is held only in process memory and
is never written to the checkpoint ledger or emitted in logs. Requests fail closed if
the configured `gh auth` session is unavailable; there is no unauthenticated fallback.

On the reference Debian host, the existing authenticated session belongs to the root
account. The audit therefore runs as a root-owned system oneshot/timer while retaining
its hash-chained ledger in the user's existing
`~/.local/state/luna/github-agent/checkpoints.jsonl` directory. The service uses the
existing root `GH_CONFIG_DIR`; it does not copy, regenerate, or expose credentials.
Checkpoint ownership is returned to the normal user after each append. The former
user-level timer is disabled to avoid unauthenticated duplicate executions; the
system timer retains the 3-minute boot delay and 15-minute interval.

The audit remains read-only: repository/PR/issue/Actions inspection only. GitHub
writes, dispatch, PR creation, merge, clone and shell execution remain disabled.
The system service's last verified execution returned exit status 0, and the
checkpoint chain advanced from 93 to 95 records without changing the existing
credential files.

## Canonical model identity and progress observation

Qwen3-Omni is the installed GGUF model identified above. It is not a separately-created
agent. The deployment has one Qwen3-Omni model service (`luna-model-qwen3-omni.service`);
there is no `omni-progress` model profile or second progress agent. The Core observer
reads Qwen4 queue/slot state without modifying the queue or issuing inference. A temporary
Qwen3-Omni progress response may be started only when the shared 2-GiB cgroup has the
configured minimum free headroom; otherwise the request fails closed and the read-only
Core snapshot remains available.

The shared `MemoryMax=2G` is the hard ceiling, with swap disabled. It is not a usage
target, reservation, or minimum working set. The current deployment files set
`MemoryHigh=1G` per model as a soft reclaim/pressure threshold and `MemoryHigh=2G`
on the shared slice. These values may be tuned below 1 GiB (including 500 MiB) when
measured inference remains functional and the resulting latency, memory headroom, and
OOM counters are acceptable. Actual consumption may be lower; the runtime records
observed peak memory and never attempts to fill the 2-GiB allowance. The only
non-negotiable memory limit is the shared 2-GiB hard ceiling.
