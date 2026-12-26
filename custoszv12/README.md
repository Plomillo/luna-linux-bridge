# CUSTOSZ V12 — durable campaign orchestration

V12 is an additive layer over the exact CUSTOSZ V11 baseline. It does not modify the certified V11 package, V10 parent bytes, V11 source files, or V11 certificate scope.

## Components

1. CampaignController — transactional C01-C26 state machine, ordered dependencies, derived contiguous PASS counter, regression reopening.
2. ConditionRegistry — parses all 26 contract sections and binds section/acceptance hashes to the exact contract.
3. AttemptRegistry — immutable per-case/per-attempt identities and result history.
4. CheckpointSchema — versioned semantic resume envelope with required identity, plan, source, remote-effect, artifact and evidence fields.
5. RecoverySupervisor — verifies V11 store integrity, inventories nonterminal conditions, tasks and interrupted attempts, validates checkpoints and classifies remote reconciliation as ADOPT / SAFE_TO_RETRY / HOLD.
6. BoundedMissionScheduler — persistent approved-task queue with two intensive slots.
7. FailureRegistry — immutable failure and repair records linked to evidence, diff, commit and test report.
8. AcceptanceGate — blocks PASS unless the contract section and acceptance hashes match, the exact acceptance criterion is attested, a distinct validator receipt is verified, the V11 event/outbox chain is intact, and a semantic checkpoint exists.
9. IndependentValidationAdapter — requires a separate validator identity and caller-supplied signature verification.
10. StartupService — verifies V11 storage and inventories recoverable campaign work at system startup; it does not invent executors or blindly dispatch ambiguous remote operations.

## Deliberate scope boundary

This layer is orchestration infrastructure, not the domain implementation of all C05-C26 capabilities. The contract-specific executors, per-condition validators, actual GitHub/App/webhook adapters, GUI, tokenizer, voice, model routing, installer builds, clean-VM functional tests, and independent G23/G24 certification remain separately required. A green V12 unit suite does not make any C05-C26 condition PASS and does not grant production dispatch or release authorization.

All writes use the V11 SQLite database and its fenced mission/event/outbox path. V11 remains immutable and its certificate does not propagate to V12.


## Exact parent and source material

The V12 builder requires the certified V11 package (SHA-256 `675cf73f5ab2feed0dc19c2cc2581cb8e769400b74e4eb4b93b3b4f08b2f8057`, 1,047,830 bytes), its G24 certificate and its Sigstore verification record. It embeds the original V11 ZIPAPP byte-for-byte as `custoszv12/data/CUSTOSZV11-CERTIFIED.pyz`; it also embeds the V11 certificate and verification record. The V11 source directory is checked against source commit `f431b0a8ba25bd62771e45f066134b7c01daf287` before packaging.

The exact `PROTODEFINITIVO.txt` and `PROGRAMA_DE_ENTRENAMIENTO_DE_ALTA_RESOLUCION.txt` source files are vendored under `custoszv12/contracts/`. The build refuses to package unless it parses exactly 26 contract sections and finds the complete canonical `MGL5-INF-0001..MGL5-INF-1000` case population.

C05 attempt records persist a source-bound case manifest and a result manifest for every attempt. Each result manifest binds the fixture, environment, action, logs, exit code, metrics, evidence hashes, independent-oracle verdict and run ID. The population audit checks all 1,000 canonical IDs, exactly three normal repetitions, one negative control and one boundary control per case, attempt lineage, manifest digests and V11 journal bindings. C05 preserves authentic FAIL, BLOCKED and INCONCLUSIVE results; it does not require all cases to pass.

## Current implementation boundary

The boot-time systemd unit is a fail-closed recovery inventory and integrity gate. It does not execute an unregistered task adapter. The runtime deliberately returns HOLD when semantic checkpoints are missing or remote effects cannot be reconciled. A separate, registered condition executor and remote reconciler are required before a task can be resumed or dispatched.


## Fail-closed adapter and C05 controls

A campaign cannot be bootstrapped until all 26 conditions have explicit executor and distinct validator keys. Bindings are persisted per condition; a changed binding is treated as source/adapter drift and rejected. Condition start, attempt creation and acceptance must use those exact identities.

C05 attempts have immutable roots for repetitions 1, 2 and 3, negative controls and boundary controls. `REPAIR_RERUN` and `REEXECUTION` records must point to an earlier attempt in the same case; the parent is never overwritten. The population audit follows each attempt lineage to its latest result, requires all final chains to PASS, requires oracle evidence for each normal repetition, and checks all 1,000 canonical case IDs. The C05 AcceptanceGate invokes this audit itself, so a signed receipt cannot bypass an incomplete population.

Failure closure is also gated: the failure must have repair evidence, a linked passing rerun, and a distinct validator receipt accepted by the independent validation adapter. Every condition acceptance also requires its own verified semantic checkpoint. The scheduler allows ordinary tasks without consuming intensive slots while keeping the global intensive limit at two.

## Startup resume contract

`StartupService` accepts an optional registered resume handler. It invokes that handler only after integrity, semantic checkpoint, adapter and remote reconciliation gates pass; the handler must return an owner ID and fencing token that V11 verifies against the live lease. Unknown remote outcomes remain HOLD and are never redispatched blindly. The supplied systemd unit intentionally runs inventory only; without registered product executors and a resume handler it exits HOLD rather than pretending to resume work.
