# V4 C05-C26 Mission Controller

## Authority and binding

- Parent mission: `UF-C05-C26-V4-20261130`.
- Source plan: `missions/training-alta-resolucion-20261123/s3/reports/C05_C26_UF_MASTER_EXECUTION_PLAN_V4_20261130.md`.
- The plan is bound by its exact SHA-256. Rebinding to different bytes is rejected.
- Persistent state is held in `state/UF-C05-C26-V4/mission-events.jsonl` and `mission-state.json`.
- The event journal is append-only and hash chained. The snapshot is atomically replaced and reconstructed from the journal.

## Anticipatory work versus condition execution

The mission workflow compiles all 22 V4 condition sections (C05-C26) into immutable, hash-bound packets. It then executes one preparation DAG per condition through the real UF M03 runtime, using M07 default-deny policy evaluation, M18 evidence/telemetry aggregation, and M14 packet-integrity validation.

These 22 DAGs are **preparation operations**, not execution of the conditions themselves. Their receipts are bound to the parent V4 mission and exact V4 plan hash. They validate packet integrity, M07 default-deny policy, M18 evidence provenance and M14 acceptance-evidence integrity. They do not yet execute the V4 M01→M02 condition-specific task decomposition; that remains a separate pending integration. They do not open condition gates or grant certification.

The mission controller records each packet compilation and each current-generation M03 preparation receipt as a task. An EXECUTE task is not schedulable until its corresponding preparation task is PASS.

## Sequential execution gates

- C01-C04 are reconciled against the existing forensic report; they are not silently rerun or promoted.
- C05 is eligible to open only when C01, C02, C03 and C04 each have hash-bound PASS evidence.
- C06 is eligible only after C05 reaches PASS; the same rule applies in order through C26.
- A condition reaches PASS only after its current-generation execution tasks pass, its state reaches AWAITING_VALIDATION, and a hash-bound validation checkpoint is recorded.
- C11-C26 retain the V4 C10 predecessor barrier.
- A BLOCKED task is local. PREFLIGHT/PREPARE tasks for independent conditions remain schedulable.
- Reopening a previously PASS condition increments its execution generation and cascades invalidation to downstream conditions. Historical PASS task events remain in the append-only journal.

## Recovery and idempotency

- Duplicate task registration is idempotent only when task identity, mode, dependencies, and generation match.
- A completed PASS task cannot be silently downgraded.
- RUNNING idempotent work is requeued after interruption. RUNNING non-idempotent work is moved to BLOCKED and requires reconciliation before retry.
- Journal integrity, plan binding, task dependencies, condition ordering, and predecessor gates are checked on load.
- The workflow commits the journal, snapshot, preparation receipts and independent validation report to the authorized working branch. Branch updates on this mission path re-run the controller; bot-authored persistence commits do not recursively trigger the workflow. It does not depend on conversation memory or temporary workflow artifacts for mission state.

## Current verified boundary

The V4 link validation covers the exact source-plan binding, 22 ordered condition packets, 22 M03 preparation DAG receipts, M07/M14/M18 results, the hash-chained persistent journal, and the C01-C04/C05-C26 fail-closed gates.

This does **not** certify C05 or any later condition. The historical C05 run #46523281622 executed 163 cases and left 837 NOT_RUN; it remains a failed/partial historical attempt. Its evidence is preserved and is not silently promoted to current C05 PASS. The C05 worker is gated by the persisted C01-C04 PASS state and now refuses to execute any Docker case unless the plan compiler has all 1,000 source-bound plans with both controls. This prevents rerunning the 163 historical cases as false progress while the 837-case plan gap remains.

The C06-C26 condition-execution workers are not yet registered as executable workflow adapters. Their preparation DAGs are complete, but no dispatcher may claim that condition work has executed until a real worker is implemented and validated for that condition. The mission controller will fail closed rather than dispatch a placeholder.
