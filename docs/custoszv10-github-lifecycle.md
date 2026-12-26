# CUSTOSZ V10 — GitHub Actions persistent lifecycle

## Parent identity and preservation

V10 is additive and built only from the locally verified V9 package:
- V9 SHA-256: 667ceac7d7e59682292c864777ec3e1c228074716dc5dba17fe150e4d826ccf3
- V9 size: 236326 bytes
- V9 source commit: badd87ddee1a2a00cfcb9b1b54df139cdeda8a59
- Certification scope artifact: custoszv9-certified-scope-badd87ddee1a2a00cfcb9b1b54df139cdeda8a59

The V10 builder checks the exact V9 digest and byte count before unpacking. Its declared certification scope is embedded byte-for-byte at custoszv10/data/certification_scope.json and hashed into the build manifest; a trusted default-branch G22 verifier must compare that exact policy to its independently maintained trust-root copy. It embeds the complete V9 package byte-for-byte at custoszv10/data/CUSTOSZV9.pyz and preserves the V9/V8 runtime members in the ZIPAPP. It does not rebuild or modify V9. The V9 standalone certificate is not transferred to V10.

## Architecture

CUSTOSZV10 is the single persistent CUSTOSZ process. The additive adapter composes:
- V8 GitHubBridge request contract, subclassed to expose response headers and paginated run/job/detail reads;
- V9 PersistentMissionQueue, bounded coordinator, authorization preflight, resource gate, anti-paralysis retry decision, checkpoint/restoration validator and append-only evidence journal;
- V10 SQLite tables for remote operation identity, idempotency key, dispatch attempts, ambiguity, remote run ID/status, job evidence, action replay results and checkpoint bytes.

No second worker or external orchestrator is introduced. The same runtime exposes run_worker_once(mission_resolver) and run_forever(mission_resolver, stop_event, poll_interval_seconds) for a single long-lived CUSTOSZ process. The resolver is an injected trusted adapter that rehydrates the task's actions, measured resources and current authorization decisions after restart; credentials and authorization grants are never restored from SQLite. Stop signalling is explicit.

## Dispatch/reconciliation safety

Each managed workflow must expose a workflow_dispatch input named custosz_operation_key and use a run name of the form CUSTOSZ:<key>. For example:

    run-name: CUSTOSZ:${{ inputs.custosz_operation_key }}
    on:
      workflow_dispatch:
        inputs:
          custosz_operation_key:
            description: Stable CUSTOSZ operation key
            required: true
            type: string

The adapter persists operation identity and a pre-dispatch checkpoint before sending POST. It marks DISPATCHING durably before the network request. If the response is lost, the process restarts, or transport fails, it searches Actions runs for the unique marker and checks event, branch, workflow identity and creation time. It never automatically resends a DISPATCHING/ambiguous request. One matching run is fetched in detail and its jobs are paginated and checked. Zero matches produce a bounded reconciliation wait; multiple matches or unresolved effects produce manual HOLD. A later retry is possible only after a definitive rate-limit response, Retry-After/reset expiry, proof no corresponding run exists, valid authorization scope and the V9 bounded retry policy.

The remote run marker is an application-level correlation key. Without it, reconciliation is unsafe and V10 fails closed.

## Recovery

On startup call PersistentGitHubMissionRuntime.resume_pending() or:

    CUSTOSZV10.pyz github-resume --db /path/to/custosz.sqlite

The runtime verifies the V9 queue hash chain, V9 JSONL evidence chain and persisted pre-dispatch checkpoint before reconciling active remote operations. It recovers run IDs/states and transitions waiting missions to READY or FAILED. The caller then resumes the bounded CRFU plan; durable per-action results prevent repeating completed V10 actions. A checkpoint digest is not treated as proof that an arbitrary host has been restored.

## Validation boundaries

The Agda model proves only the declared abstract dispatch-decision equations: uncertain dispatches reconcile, duplicate matches HOLD, and remote success is observed. It does not prove arbitrary Python implementation correspondence. CI integration tests exercise the Python adapter against a local GitHub API simulator, including lost response, restart, duplicate dispatch prevention, rate limits, pagination, scope denial and tamper detection. Simulated tests are not live GitHub host evidence.

V10 starts as PROPOSED_UNCERTIFIED_SUCCESSOR. The builder emits PASS_BUILD_ONLY_NOT_CERTIFIED. G22/G23/G24, Sigstore attestation, operational authorization, canonical promotion and real-host rollback are not claimed. V9 certification does not propagate.

Each target workflow must follow the marker contract above. The caller-provided scope verifier must independently authorize repository, workflow, ref and operation; a token/reference alone is not authorization.


## CUSTOSZ V10 assurance gates

The separate trusted G22/G23/G24 workflow evaluates the exact V10 binary. G22 verifies the V9 certificate and Sigstore evidence, binds the exact V10 package digest and source commit, checks the embedded V9 package byte-for-byte, and verifies protected-source preservation and reproducible-build evidence. G23 runs on a clean runner without signing secrets, type-checks the Agda and Cubical Agda source set, imports the exact V10 and V9 ZIPAPPs for the 14 integration tests, and records bounded static conformance checks. G23 is attested only after these checks complete. G24 verifies that attestation, checks the shared package digest and source identity, issues a scope-limited certificate, and attests that certificate.

A successful G24 certificate applies only to the declared standalone V10 software scope and exact package hash. It does not grant operational authorization, canonical promotion, PUAC2 admission or certification of the complete Louksna G01-G24 system.
