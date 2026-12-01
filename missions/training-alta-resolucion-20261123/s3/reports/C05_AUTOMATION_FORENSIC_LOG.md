# C05 append-only forensic automation log

## Entry 2026-12-01T12:41:25-03:00

- Repository: `Plomillo/luna-linux-bridge`.
- Main inspected: `871963958bdbac915650b5629bc7f1c5b7a04d37`.
- Requested PR #199: CLOSED / MERGED on 2026-11-27; head `93b323fe496a81cdc9f5675884d3ea6c1827d9c6`, merge commit `a8ed0b3df175a4792eb36b5e02324f6512af9161`. Its branch `work/c05-closeout-20261127` is not an active review branch.
- Current closeout branch inspected: `work/c05-closeout-20261127` at `b53ea644c21264360fa2b648e4a545a0db36c137`, a merge of PR #203; it is stale relative to main and no open PR #199 can receive new commits.
- Active C05 PRs inspected: #204 head `8e36ee24133e2a899b12f316ccd992a934e68c54`; #205 head `8699a6f7c887483914f566aebe913e398c1f8d31`. No duplicate PR created.
- Work continued on the existing pushed branch `work/c05-d10-git-cases-0452-0455-20261201`, initially inspected at `0a37937bf58b9d51dc04891999e0228883eda7ef`.

### Evidence and findings

- Automated validation run `46678963204` failed at Ruff (10 findings); pytest was skipped. Artifacts were uploaded: coverage `15504187596`, source backlog `15504207513`, TEO dossiers `15504582038`. These are inventory/backlog artifacts, not execution evidence.
- The run's source census is 1,000 unique IDs across 20 domains (50/domain); backlog output says `planned=0`, `not_run=1000`.
- Coverage inventory reported 502 normal specs, 501 ready, 499 blocked, one duplicate ID `MGL5-INF-0503`, and 1 incomplete spec. This is plan-readiness inventory, not run count.
- The duplicate `INF-0503` was source-bound to “Código de salida” (commands exit 0, 1, 127). A legacy `batch5.py` plan used `exit_codes` and duplicated the newer D11 source plan; controls for the legacy capability were silently overwritten by D11 controls. Removed the duplicate normal spec and legacy controls; retained D11's subprocess-backed plan and controls.
- D12 `INF-0551..0600` is a 50-case synthetic observability/resilience model batch. It is absent from the compiler, capability registry and coverage matrix, and has no negative/boundary controls materialized. Therefore all 50 remain blocked; the model itself is not proof of testing actual services and must not be promoted.
- D12 executor was computing `fixture_root_removed_on_return` inside the TemporaryDirectory context, so it reported false while the temporary directory still existed. Corrected the check to occur after context cleanup; it now writes and rereads a disposable fixture.
- D12 case `INF-0570` calculated an unused `prevented` flag and did not independently adjudicate `allocation_blocked_before_overrun`. Added output and independent control-boundary check.
- D12 case `INF-0600` had a constant-comparison Ruff finding and oracle did not check the SLO value/target. Added explicit target and independent numeric adjudication.
- D12 common oracle now checks synthetic-only secret handling, fixture write/read/cleanup, and recomputes the fixture-output SHA-256. Normal/negative/boundary candidate tests were added, but these do not count as C05 plans or execution.
- Local sparse clone attempt failed at DNS resolution (`Could not resolve host: github.com`); local tests could not run. CI is the available execution path.

### Actions / commits

1. `bded778903c31e86fe385c12fd9a54b75824f78f` — D12 fixture write/verify and cleanup semantics, memory-boundary output, SLO output.
2. `6c59b22726eee97cc31766ee25c888280b4c9f2f` — independent D12 lifecycle/digest/resource/SLO oracle.
3. `a8d95def6c37b82931a2df331ff938896f42f068` — candidate tests for all 50 IDs and all variants; explicitly preserve unmaterialized coverage.
4. `f3f71f768a7e01909c95fe67d86d0e1925c16f80` — remove duplicate `INF-0503` legacy plan.
5. `a2e305677f3d2cb2afdb687c55d6e1b07bf59b6c` — reconcile batch5 test count.
6. `381759b8998fab4eb5f2bdb8f053a69f34d713c8` — remove legacy `INF-0503` controls that were overwritten.
7. `7a42e4d410837708f9ae4c5f7ac74113013d9021` — regression assertions for duplicate-free coverage and source-bound D11 `INF-0503`.

### Validation status

- Latest candidate head after the code changes: `7a42e4d410837708f9ae4c5f7ac74113013d9021` (audit/handoff files added later in this run).
- Expected coverage after duplicate removal: 501 normal specs / 501 ready / 499 blocked / zero duplicate IDs. This is pending regenerated CI artifact confirmation.
- No hosted restricted execution has been run for this candidate head; no per-case run IDs or evidence bundle exist for these changes.
- C05 remains open, no PASS/certification/merge claim.

### Next action

Review latest CI logs and candidate test results. If tests fail, fix and rerun. Then materialize source-grounded plans and real negative/boundary controls for the next security-relevant case (INF-0066 APK signature verification) or next D10 source case. Do not integrate the D12 simulation batch as executable coverage until its capabilities, controls, source bindings, and actual target operations are implemented and independently validated.

## Entry 2026-12-01T13:00:08-03:00

- Latest candidate commit inspected: `e6b00ac28c7afd0b5235750d41def4ab6797ee95`; main remains `871963958bdbac915650b5629bc7f1c5b7a04d37`. The requested PR #199 remains merged/closed; work branch remains the existing non-PR branch.
- CI failure `46684521159` identified `F821 by_id` in the coverage regression test; fixed in `e5b3bfc17e46ce602ae0da8f52d18450d32b2191`.
- CI failure `46685486969` identified missing `hashlib/json` imports and a missing final oracle return (F841) in D12; fixed in `e6b00ac28c7afd0b5235750d41def4ab6797ee95`. The INF-0600 oracle also had an incorrect negative expectation (3 instead of 2 faults); fixed independently.
- Latest validation run `46685853233` is in progress on the fixed oracle commit; no final conclusion yet.
- Forensic false-positive review: INF-0065 uses an APK-like synthetic ZIP and checks only member names. INF-0066 signs a custom `META-INF/LUNA.TESTSIG` envelope with HMAC-SHA256; the implementation explicitly states it is **not** Android APK signature schemes v1/v2/v3/v4. Neither fixture satisfies the source operation as a real APK test.
- Removed INF-0065 and INF-0066 from source plan compilation, controls, and registry capability exposure. Their low-level ZIP/HMAC helper tests remain, clearly scoped as helpers, not case execution. This deliberately reduces readiness by two rather than falsely counting them.
- After duplicate INF-0503 removal and blocking synthetic APK cases, expected inventory is 499 ready / 501 blocked / 0 duplicate normal specs, pending artifact confirmation. D12 INF-0551..0600 remains unmaterialized and blocked.
- AOSP reference for authentic APK-signature fixtures: `platform/tools/apksig` tests use signed APK fixtures; CTS `pkgsigverify` test APKs are generated with `apksigner`. See https://android.googlesource.com/platform/tools/apksig/+/refs/heads/main/src/test/java/com/android/apksig/ApkVerifierTest.java and https://android.googlesource.com/platform/cts/+/refs/heads/main/hostsidetests/appsecurity/res/pkgsigverify/README.md. No binary fixture has been imported or claimed verified in this run.
- Hosted restricted execution remains blocked operationally: its workflow is `workflow_dispatch` only; the available GitHub connector has no workflow-dispatch action. No new restricted population run or per-case evidence is claimed. Local clone also failed DNS.

### New corrective commits

8. `14c7c59845b4b3346fccad19d5b0ebe2766714ef` — block synthetic APK inventory/HMAC cases from C05 coverage, remove registry/control exposure, and assert blockers.
9. `e6b00ac28c7afd0b5235750d41def4ab6797ee95` — restore D12 oracle imports/return and correct negative INF-0600 expected SLO observations.

### Next authorized work

Wait for run `46685853233` and inspect logs/artifacts. Repair any failures. Then materialize INF-0065/0066 only with authentic upstream APK fixture bytes, pinned source commit, exact SHA-256, and verifier that checks actual Android APK signing (not HMAC). Do not promote D12 simulations or count NOT_RUN as execution.
