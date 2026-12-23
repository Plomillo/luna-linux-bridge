# OPENCODE MISSION — C05 FIRST, THEN C06–C26

## Workspace and branch lock
- Repository: `/home/diegoignacionorambuenamiranda/openhands-projects/luna-linux-bridge-c05-c26`
- Required branch: `work/c05-v4-d15-control-repair-20261202`.
- Continue from the branch's existing history and checkpoints. Do not create a replacement branch, reset, rebase, cherry-pick to a fresh branch, or discard prior evidence.
- The immutable 352-item source of truth is `missions/training-alta-resolucion-20261123/s3/reports/C05_PENDING_INDIVIDUAL_CASE_IDS_20261222_V3.json` (schema `c05.individual.pending.v3`; pending_count 352; original status NOT_RUN). Process its `records` in listed order, one case at a time. Current durable cursor: `C05_EXECUTION_PROGRESS_20261223.json`, next ID `MGL5-INF-0264`; `MGL5-INF-0239` has one terminal PASS with attempt evidence committed.

## C05 source authority (mandatory)
- Base C05 interpretation and execution decisions on repository-root `PROTODEFINITIVO.txt` and `PROGRAMA_DE_ENTRENAMIENTO_DE_ALTA_RESOLUCION.txt`.
- NEVER open, read, search, index, summarize, or otherwise inspect any file named `programa de entrenamiento.txt` (any capitalization/path variant). It is prohibited even if an allowed document references it.
- Do not replace, infer, or silently amend the two allowed source documents. Preserve original case IDs, operation text, PASS criteria, oracle requirements, and source line/hash provenance.

## Execution order
1. Finish C05's 352 pending individual cases before starting C06 or any later condition. Do not interleave C06–C26.
2. For each ID, first verify whether exactly one executable source-bound plan exists. The baseline currently compiles 649/1000 authored specs, but only 1/352 IDs in the pending population has a compiled plan; 351/352 are missing. This is an implementation backlog, not a reason to skip them.
3. If the current ID lacks a plan, create the missing case-specific implementation on this same branch using only the two allowed source documents and validated repository patterns: typed fixture and frozen hash; narrowly confined executor; independent oracle (never the producer); explicit negative and boundary controls; registry/schema; per-case batch/plan builder registration; unit and adversarial tests. Preserve source excerpt, line range, source blob and hashes. Do not copy another case's semantics or claim a plan exists because a neighbor's code exists. Compile and assert exactly one plan for the current ID before dispatch.
4. Once the plan exists and its tests pass, update `C05_SINGLE_CASE_DISPATCH.json` to the current ID and dispatch it through `.github/workflows/c05-individual-case.yml`. Wait for that workflow, verify all run and control evidence independently, archive hashes and receipt, update the append-only cursor, then proceed to the next ID.
5. Use the restricted container workflow. Do not substitute local subprocess tests, dry-runs, aggregate population runs, generated coverage matrices, or a 521-case subset for an individual execution.
6. Preserve every attempt and its evidence. A retry must be a new attempt; never overwrite or erase the original failure. Store the immutable evidence, report, ledger, evidence index, hashes, workflow URL/run ID, and append-only receipt as in the existing 0467/0468 examples.
7. Continue to the next ID only after the previous case has an authentic terminal result and its evidence has been persisted. If the workflow did not execute the operation (NOT_RUN, rejected preflight, missing plan, infrastructure failure), diagnose and repair that blocker before advancing. Actual FAIL/INCONCLUSIVE outcomes must be recorded honestly and never represented as PASS.
8. Never mark a case PASS from workflow conclusion alone. Require the case report, contract checks, normal repetitions, negative and boundary controls, independent oracle, and verified evidence hashes.
9. Never issue C05 certification or increment the C05 checkpoint merely because cases were dispatched or individual workflows ended. Apply the criteria in `PROTODEFINITIVO.txt` and preserve independent validation.
10. Only after all 352 IDs have authentic individual terminal records, all evidence is persisted, C05's acceptance criteria/checkpoint are genuinely met, and independent validation passes may the agent advance to C06.

## Operational constraints
- OpenCode is the orchestrator for reasoning, diagnosis, source-bound repairs, evidence review, and continuity. GitHub Actions is the restricted case execution environment.
- One case per dispatch; no parallel cases. Do not cancel an in-flight case, duplicate a dispatch, or dispatch a second case while the prior run is active.
- Do not use Qwen4. Do not silently fall back to a free-tier model with usage limits or to an unauthenticated provider. No artificial turn quota or fixed small batch cap; preserve durable checkpoints and resume from the exact next unresolved case.
- The supervisor cursor is `C05_EXECUTION_PROGRESS_20261223.json`. Never read/use the legacy `C05_C26_TASK_QUEUE.jsonl`, `C05_C26_EXECUTION_STATE.json`, `COUNTER.json` or `CHECKPOINTS.json` to choose the next case; those belong to the rejected previous flow.
- Do not claim that OpenCode is executing unless an OpenCode process, model response, and durable work/evidence are actually observed.
- Do not report certification unless source-defined evidence and validation support it.
