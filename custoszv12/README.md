# CUSTOSZ V12 — durable campaign orchestration

V12 is an additive layer over the exact CUSTOSZ V11 baseline. It does not modify the certified V11 package, V10 parent bytes, V11 source files, or V11 certificate scope.

## Components

1. CampaignController — transactional C01-C26 state machine, ordered dependencies, derived contiguous PASS counter, regression reopening.
2. ConditionRegistry — parses all 26 contract sections and binds section/acceptance hashes to the exact contract.
3. AttemptRegistry — immutable per-case/per-attempt identities and result history.
4. CheckpointSchema — versioned semantic resume envelope with required identity, plan, source, remote-effect, artifact and evidence fields.
5. RecoverySupervisor — verifies V11 store integrity, inventories nonterminal work, validates checkpoints and classifies remote reconciliation as ADOPT / SAFE_TO_RETRY / HOLD.
6. BoundedMissionScheduler — persistent approved-task queue with two intensive slots.
7. FailureRegistry — immutable failure and repair records linked to evidence, diff, commit and test report.
8. AcceptanceGate — blocks PASS unless the contract section and acceptance hashes match and a distinct independent validator receipt is verified.
9. IndependentValidationAdapter — requires a separate validator identity and caller-supplied signature verification.
10. StartupService — verifies V11 storage and inventories recoverable campaign work at system startup; it does not invent executors or blindly dispatch ambiguous remote operations.

## Deliberate scope boundary

This layer is orchestration infrastructure, not the domain implementation of all C05-C26 capabilities. The contract-specific executors, per-condition validators, actual GitHub/App/webhook adapters, GUI, tokenizer, voice, model routing, installer builds, clean-VM functional tests, and independent G23/G24 certification remain separately required. A green V12 unit suite does not make any C05-C26 condition PASS and does not grant production dispatch or release authorization.

All writes use the V11 SQLite database and its fenced mission/event/outbox path. V11 remains immutable and its certificate does not propagate to V12.
