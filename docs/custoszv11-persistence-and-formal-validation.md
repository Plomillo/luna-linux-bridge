# CUSTOSZ V11 — durable persistence and formal validation

## Frozen parent and lineage

V11 is an additive successor built from the exact G22/G23/G24-certified V10 ZIPAPP:
- parent artifact: `CUSTOSZV10-CERTIFIED.pyz`
- parent SHA-256: `6c5f199d5bc539fcd116059602021aed6a88873365a9b5525b2dc28a54d518a3`
- parent size: `518300` bytes
- source commit bound by the V10 certificate: `da31a965349474787cd09f0f1f842fc8a6921056`
- G24 certificate: workflow run `51902338314`, artifact `17893889572`

The V10 bytes are embedded byte-for-byte at `custoszv11/data/CUSTOSZV10-CERTIFIED.pyz`. V10/V9/V8 source members are copied from the verified ZIPAPP without mutation. V11 does not edit the parent, does not inherit its certification, and starts as `NOT_GRANTED`.

## V11 native additions

- One SQLite database owns mission state, append-only hash-chained events, transactional outbox rows, fencing leases, checkpoints and idempotent effect records.
- Event and outbox insertion occur in the same SQLite transaction. V10 queue events are mirrored into the V11 outbox on the same SQLite connection and transaction; V10 action-result writes are similarly fenced and journaled.
- V10 evidence events are first committed to the V11 outbox, then projected into the legacy V10 hash-chained JSONL journal. Startup replays any missing projection entries by event identity without duplicating existing evidence.
- Projection is rebuilt atomically from the authoritative event table; repeated projection is byte-identical and cannot duplicate entries.
- Lease acquisition uses `BEGIN IMMEDIATE`; expiry increments a monotonically increasing fencing token. Queue mutations and GitHub requests renew the same lease, while every transactional queue append validates owner, token and expiry on the transaction's own SQLite connection.
- The V11 adapter is single-mission scoped; inherited global queue claiming and background-worker entry points are explicitly denied.
- Checkpoints are digest-bound and strictly monotonic.
- The V11 GitHub runtime wraps the preserved V10 coordinator and queue. V10 queue writes and every workflow_dispatch POST are guarded by the V11 lease/fencing token; each POST first creates a durable V11 effect record.
- Remote effects are prepared durably before external work and can be adopted by stable idempotency key after a lost response.
- Downloaded artifact bytes are SHA-256 verified, written atomically, and recorded against the originating mission and artifact identity; recovery is idempotent and tampering is rejected.
- Backup uses SQLite's online backup API and is accepted only after integrity and hash-chain post-validation.
- Restore is performed to a new destination and is accepted only after full post-validation.

No second worker, external orchestrator, or production workflow dispatch is introduced by the V11 test harness.

## Formal and empirical verification

The campaign has two distinct subjects:
1. V10 baseline characterization: rerun the certified V10 package and record what its existing implementation proves and what it does not implement.
2. V11 conformance: execute P01–P15 against the new native V11 store, including process restarts, abrupt termination, transaction rollback, outbox replay, checkpoint monotonicity, idempotency, lost remote response adoption, repeated remote outages, fencing, HTTP artifact download and mission-bound recovery, tamper detection, backup/restore, read-only GitHub integration, repeated recovery and parent regression.

A V10 baseline gap is not retroactively treated as a V10 certification failure. It is a V11 implementation obligation. A V11 test failure is retained as FAIL/HOLD with its exact evidence; it is not reclassified as PASS by a retry.

The Agda model proves the abstract invariants for event/outbox atomicity, fencing-token freshness, monotonic checkpoints, idempotency and recovery. G23 must independently type-check the exact source and execute the exact V11 ZIPAPP and tests on a clean runner. The proof does not, by itself, establish full Python-to-Agda implementation correspondence.

## Gate sequence

SPECIFICATION → BASELINE_CHARACTERIZATION → IMPLEMENTATION → FORMAL_VALIDATION → INDEPENDENT_VALIDATION (G23) → CERTIFICATION (G24) → ADVERSARIAL_TESTING → BLOCKER_AUDIT → REPAIR → REVALIDATION → RECERTIFICATION.

Any digest, parent identity, source-scope, proof, test, attestation or evidence mismatch is HOLD. No merge to main, production dispatch, host activation or C05 operation is authorized by this V11 candidate.
