# C05 next-execution handoff — 2026-11-29

## Authoritative starting point

- Repository: `Plomillo/luna-linux-bridge`
- Active continuation: PR #205, branch `work/c05-animal-inf0065-apk-inventory-20261128`
- Inspected parent head: `62f6d01ce2b0a26c75fe33a52d431c1be960c27c`
- Requested PR #199 was merged on 2026-11-27. Its branch is already in main and is not an open PR target. Continue on the existing PR #205; do not create another PR.

## Last exact-head evidence (before this repair)

- Hosted restricted run: [46228987587](https://github.com/Plomillo/luna-linux-bridge/actions/runs/46228987587) — failure.
- Independent validation run: [46228987613](https://github.com/Plomillo/luna-linux-bridge/actions/runs/46228987613) — failure.
- Compiler: 320/1,000 executable plans; 680 cases without a plan.
- Population: 319 authentic result records; 680 NOT_RUN; INF-0327 additionally rejected for invalid independent case validation.
- C05: `NOT_PASSED`. Do not convert any NOT_RUN row to execution credit.

## Repair committed in the next commit

1. INF-0327 normal and negative fixtures retain two rows `[10,20]`; boundary now exercises one row `[0]`.
2. Corrected MVCC oracle: old reader snapshot remains unchanged; a fresh reader sees the committed increment, including the one-row boundary.
3. Independent validator recomputes all D07 storage-control expectations directly and no longer imports `d07_storage_oracle` for `d07-store-*`.
4. Added regression for normal/negative/boundary distinction, oracle-dependency isolation, and rejection of mutated evidence.
5. Appended exact findings and evidence to `C05_FORENSIC_AUDIT_LOG.md`; see `C05_CASE_BACKLOG_DELTA_20261129.json`.

## Required next actions

- Wait for the exact new commit's `s3-pilot`, `C05 hosted restricted-container seed execution`, and `C05 automated independent validation` workflows.
- Inspect job steps and logs, then verify the evidence artifact's run IDs, source blob/hash, five runs per case, control identity, independent validation digest, and population counts.
- Count INF-0327 only if the exact-head hosted run and independent validator accept its normal, negative, and boundary evidence. Otherwise retain zero execution credit and append the next finding.
- Reconcile the PR description's candidate count against the compiler artifact; the last completed compiler log said 320, not the 321 claimed in the PR narrative.
- Continue the highest-risk unplanned domain from the generated per-case blocker inventory after the INF-0327 gate is clean. Do not merge or certify C05.


## Additional compiler/matrix divergence found on 2026-11-29

The parent-head unit CI completed with **205 tests passed** and Ruff clean. The coverage matrix reported **321 ready / 679 blocked**, but the previous restricted compiler run reported only 320 plans. Root cause: the coverage script included `D06_TCP`, while the executable-plan compiler omitted it. This excluded the already-authored case **INF-0265**.

The next commit adds D06_TCP to `CASE_SPECS` and a regression test requiring exact equality between coverage-ready IDs and compiled plan IDs (321 expected, 679 outside the plan set). The current restricted run on parent commit `df667e1` is not evidence for this compiler fix. Require a fresh exact-head compiler result and hosted restricted run before counting INF-0265.

## Exact-head validation and stale-test repair

- Commit `df667e1` passed the hosted restricted population: **320 authentic execution records, 680 NOT_RUN**, no additional invalid-evidence case; run [46280155219](https://github.com/Plomillo/luna-linux-bridge/actions/runs/46280155219), artifact `15317753533`. This validates the INF-0327 repair only for that exact head.
- The compiler reconciliation commit `8c6effb` adds INF-0265. CI confirmed the compiler emits **321** plans, matching the coverage matrix's **321 ready / 679 blocked**. Its unit workflow failed only because `test_population_runner.py` still asserted 320/680; Ruff and the compiler/matrix regression passed.
- The follow-up commit updates those stale assertions to 321/679. Require its exact-head unit workflow and hosted restricted run before counting INF-0265. The restricted run for `8c6effb` was still running at the time of this handoff.


## 2026-11-29 TLS tranche handoff

- Parent exact head: ee21ebe9e3c0910e316d1149816adc863c2fcdbf on PR #205 branch work/c05-animal-inf0065-apk-inventory-20261128.
- Parent hosted evidence: 321 authentic PASS executions, 679 NOT_RUN; restricted run 46281191967, artifact 15318124255; independent validation 46281191899; unit/adversarial 206 passed, 9 warnings.
- New authored batch: INF-0281..0285 (trusted CA, expired certificate, hostname mismatch, unknown CA, TLS 1.2 negotiation). Each has a typed normal plan, separate negative and boundary inputs, independent OpenSSL verification and independent control adjudication. Static test-only fixture bundle SHA-256: e0e837b26ed83709587b9c800f7cff7fb02aed3dfbfdb82b0c196ede0acc3a0b.
- Expected compiler/matrix counts: 326 plans / 674 not in plan set. Do not count these five until exact-head hosted execution and independent validation accept their evidence.
- Next gate: inspect new head CI; if TLS verification classification or OpenSSL output differs, fix exact fixture/oracle expectation and rerun. Then continue D06 with INF-0264/0266-0271 and the remaining TLS/socket/distributed cases, or select the next highest-risk source-bound family from the generated blocker inventory. Do not merge or certify C05.
