# C05 forensic audit log — 2026-11-27

## Audit entry: PR #199 hosted run

- Inspected commit: `139b52a71f053bc81e9c9b6a9032bba0e4cc3b02`
- PR: #199 (open; not merged)
- Unit/adversarial validation run: `46020543585` — SUCCESS
- Hosted restricted-container run: `46020543843` — SUCCESS
- Hosted evidence artifact: `15208003564`, SHA-256 `d098e44388efd4adbad1ea4a40fa590dcaeacf51e2036364c0d935424f34da92`
- Coverage artifact: `15207908062`, SHA-256 `83dd2ce49603841c245c143c998c36c809a6ff36e1757dda44f3774a11d5a45f`
- Source-plan backlog artifact: `15208112766`, SHA-256 `e7b8b970ff3606600754c616830060770df19d5e17db4eacfaf30eb486e7e8c2`

## Evidence inspection

Downloaded and unpacked the hosted evidence archive; independently checked its layout and SHA-256 manifests:

- 95 distinct case directories.
- 5 repetitions per case: 475 distinct run UUIDs.
- 6,175 checksum entries verified against extracted bytes.
- 0 checksum mismatches / missing referenced files.
- Hosted population report: 95 PASS operations, 95 contractual PASS, 95 authentic results; 905 NOT_RUN; no blocked/failed/inconclusive rows.
- Population report explicitly says `c05_passed=false`, `c05_status=NOT_PASSED`; 1,000 cases are required.
- Backlog summary is a separate source-bound 1,000-case dossier population and explicitly reports `planned=0`, `not_run=1000`, `plan_fields_null_by_design=true`. Do not conflate that planning population with the 95 executed-plan evidence.

## Forensic conclusion

CI and hosted seed execution are green for the implemented subset; the evidence archive is byte-integrity-valid under the independently run manifest check. This is **not C05 certification**. Functional coverage remains 95/1,000 and 905 cases remain NOT_RUN/unimplemented. No merge or certification action was taken.

## Next work

Expand the executable-plan backlog with the next source-bound case(s), including implementation, negative/boundary controls, independent oracle, per-case evidence, tests and coverage/population count updates. Keep the append-only audit log updated with each subsequent inspection.


## Audit entry: 2026-11-29T12:37:25-03:00 — PR #205 exact-head forensic repair

- Repository: `Plomillo/luna-linux-bridge`.
- Inspected `main`: `b53ea644c21264360fa2b648e4a545a0db36c137`.
- Requested PR #199 is **merged and closed** (merge time `2026-11-27T16:11:00Z`); its branch `work/c05-closeout-20261127` remains at `93b323fe496a81cdc9f5675884d3ea6c1827d9c6`, an ancestor already merged into main. It cannot receive commits into an open PR without creating/reopening a different review.
- Continued on the existing C05 PR #205 branch `work/c05-animal-inf0065-apk-inventory-20261128`, inspected head `62f6d01ce2b0a26c75fe33a52d431c1be960c27c`; no duplicate PR created. PR #204 (`8e36ee24133e2a899b12f316ccd992a934e68c54`) and PR #197 (`769c702ba995159609432a72759d7230e01c5644`) remain separate open C05 branches.
- Exact-head hosted restricted run `46228987587` failed. Its population summary reported 320 compiled executable plans, 319 authentic result records, 680 NOT_RUN, and one additional rejected case: `MGL5-INF-0327` with `independent-case-validation-missing-or-invalid`. Independent-validation run `46228987613` also failed. Artifacts: restricted evidence `15297671721`; source backlog `15297187932`; TEO dossiers `15297123177`; coverage `15296813777`.
- The generated source-bound dossier artifact reports 1,000 dossiers, `planned=0`, `not_run=1000`, and `plan_fields_null_by_design=true`. This is a separate dossier inventory and must not be substituted for the executable-plan compiler result (320/1,000).
- Forensic root cause: INF-0327's boundary control reused the two-row normal fixture. The executor correctly retained the old WAL snapshot `[10,20]` while a fresh reader observed committed values `[11,21]`; the oracle incorrectly expected the fresh reader to see stale `[10,20]` and `latest_committed=false`. This made a correct snapshot-isolation observation fail its own control.
- Additional independence defect: the primary control adjudicator and independent evidence validator both delegated `d07-store-*` controls to the same `d07_storage_oracle.storage_oracle` function. The independent validator therefore did not independently recompute those control semantics.
- Remediation in this commit: make INF-0327's boundary fixture a one-row zero-value case; derive the executor's expected committed row from its typed fixture; correct the normal oracle's MVCC expectations; independently recompute all D07 storage control expectations inside `independent_validator.py` without importing the primary storage oracle; add regression tests including a monkeypatched oracle-dependency guard.
- No new case ID was added in this repair. The compiler count remains 320 until an exact-head workflow confirms otherwise. No execution credit is assigned to INF-0327 from the prior failed run. C05 remains `NOT_PASSED`.
- Evidence: [restricted run](https://github.com/Plomillo/luna-linux-bridge/actions/runs/46228987587), [independent validation](https://github.com/Plomillo/luna-linux-bridge/actions/runs/46228987613), [PR #205](https://github.com/Plomillo/luna-linux-bridge/pull/205).


## Audit entry: 2026-11-29T12:48:30-03:00 — reconcile coverage matrix and executable-plan compiler

- Exact candidate inspected: `df667e1a778fe4324d71b46a31662f25ad8b40d5` on PR #205 branch `work/c05-animal-inf0065-apk-inventory-20261128`.
- Unit/adversarial CI runs `46280155271` and `46280162456` completed successfully: Ruff passed and `205 passed, 9 warnings`. The coverage matrix artifact/log reports 321 ready plans and 679 blocked cases.
- Forensic comparison found the reason the prior restricted compiler census was 320 while the coverage matrix was 321: `build_c05_coverage_matrix.py` included `D06_TCP`, but `build_c05_executable_plans.py` omitted both the `d06_tcp_batch.CASES` import and that list from `CASE_SPECS`. The missing compiler case is `MGL5-INF-0265` (loopback TCP refusal); its normal plan, capability, negative control, boundary control and independent oracle are already authored.
- Corrective change in this commit: add `D06_TCP` to the executable compiler and add a regression that compares the compiler's exact case-ID set with all coverage-matrix `ready_for_execution` IDs. The test pins 321 compiled IDs, 679 outside the plan set, and requires INF-0265 to be present. Any future compiler/matrix drift now fails CI.
- The previous 320-plan restricted result remains historical evidence only. Restricted runs `46280155219` and `46280162545` for parent commit `df667e1` were still in progress when this audit delta was recorded; they are not evidence for the new compiler fix. New exact-head hosted execution and independent validation are required.
- No new source case was authored in this delta; one already-ready plan was omitted by the compiler. No NOT_RUN case receives execution credit. C05 remains `NOT_PASSED`.


## Audit entry: 2026-11-29T12:55:30-03:00 — reconcile the 321-plan compiler result and stale population tests

- Compiler/matrix fix commit: `8c6effb9c24858468c653dba04abbbaf77399b21`.
- Exact-head unit CI `46280757438` failed after Ruff passed. The new compiler/matrix equality test itself did not fail; the two failures were stale assertions in `tests/test_population_runner.py` that still expected 320 plans / 680 NOT_RUN. The compiler actually emitted **321** plans, and the matrix independently reported **321 ready / 679 blocked**. The failing assertions are at the previous test lines 131 and 213.
- Corrective change in this commit: update the population-runner test to assert 321 compiled plans, 679 outside the plan set, and rename the corresponding test. This aligns the test suite with the compiler/matrix result; it does not add a case.
- Exact-head restricted run `46280757460` for commit `8c6effb` was still running when recorded. Do not use its partial state as execution evidence. The new test commit requires a fresh exact-head CI run.
- The preceding exact-head restricted run on `df667e1` completed successfully: run `46280155219` recorded 320 authentic executions and 680 NOT_RUN, with C05 `NOT_PASSED`; artifact `15317753533`. The paired automated validation run `46280162456` succeeded. This confirms the INF-0327 repair but predates compiler inclusion of INF-0265.
- C05 remains `NOT_PASSED`; no NOT_RUN case is promoted.


## Audit entry: 2026-11-29 13:34:56 -03:00 — exact-head PR #205 and D06 TLS tranche

- Inspected main at b53ea644c21264360fa2b648e4a545a0db36c137; inspected PR #199 and its merged head 93b323fe496a81cdc9f5675884d3ea6c1827d9c6, merge commit a8ed0b3df175a4792eb36b5e02324f6512af9161. The requested closeout branch now points to main; PR #199 is closed/merged and cannot receive further commits.
- Reused the existing active C05 PR #205, branch work/c05-animal-inf0065-apk-inventory-20261128, exact head ee21ebe9e3c0910e316d1149816adc863c2fcdbf. No duplicate PR was created. PR #204 remains a separate open C05 continuation; this tranche is committed to the existing PR #205.
- Inspected exact-head hosted restricted run 46281191967 and independent validation run 46281191899. Hosted compiler/population log reports 321 compiled plans, 321 authentic execution records, 321 PASS outcomes, 679 NOT_RUN, 679 source-bound blockers, zero execution failures, and c05_status=NOT_PASSED. Restricted artifact 15318124255, 29,113,723 bytes, SHA-256 98ca2e8af623d62caab647af832d8c91800ce231b6cf37d79d45a47f0a4b423b. Unit/adversarial run reports 206 passed and 9 warnings; coverage/backlog artifacts 15318086946, 15318226524, and dossier artifact 15317827438. The dossier inventory says planned=0 by design and is not executable-plan evidence.
- Forensic review confirms INF-0065 APK inventory and INF-0066 fixture-signature distinction are present in the current PR #205 tree. INF-0066 uses a clearly labelled HMAC test envelope, not Android APK Signature Scheme v1/v2/v3/v4; it must not be represented as real Android APK signature verification. Current 321/679 population includes these plans; the exact-head hosted run above validates the population, not global C05 closure.
- Source review identified the next high-risk contiguous D06 family: INF-0281..0285 (valid CA chain, expired certificate, hostname mismatch, unknown CA, TLS version negotiation). These were absent from the 321-plan compiler set. Added a five-case loopback-only TLS batch with static test-only certificate fixtures (bundle SHA-256 e0e837b26ed83709587b9c800f7cff7fb02aed3dfbfdb82b0c196ede0acc3a0b), negative/boundary controls, Python ssl execution, and an independent OpenSSL CLI certificate verifier plus separately recomputed protocol-version intersection. No external network or host service is used.
- Added source-bound plans, registry schemas, independent oracles, dual control adjudication, deterministic regression tests, compiler/matrix wiring, exact count assertions, and OpenSSL to the pinned worker image. Expected authored-plan census after this commit: 326/1,000; expected unplanned/NOT_RUN inventory: 674. These five new cases receive zero execution credit until exact-head CI, restricted execution and independent validation complete.
- Historical CI on parent head: unit/adversarial 46281191899 SUCCESS (206 passed, 9 warnings); restricted execution 46281191967 SUCCESS (321 authentic PASS records, 679 NOT_RUN). The new TLS commit is a different head and requires fresh exact-head runs. No merge, PASS or certification.


## Audit entry: 2026-11-30 — D08 supply-chain tranche and exact-head failure repair

- Work branch: `work/c05-animal-inf0065-apk-inventory-20261128`; PR #205 remains open/draft and unmerged.
- Failure evidence preserved from exact head `0e7860d51587ff226b0f61f1cead8f78c7896482`: unit/adversarial workflow `46333087498` failed with 5 failed tests and 210 passed; restricted workflow `46333087523` produced 345 compiled plans, 344 authentic execution records, 655 NOT_RUN, and two execution failures (`MGL5-INF-0220`, `MGL5-INF-0369`). Artifact `15338899422`, SHA-256 `a77c6cabc1c85f0e1e638258e9d590a33d0b3fe253f8b25357925682e5cfe122`.
- Repaired D08 test/coverage drift: the expanded batch has 20 distinct cases, not 10; the control runner now includes D08 security cases; D08 0367/0368 boundary controls distinguish an absent rejection flag from explicit rejection; the compiler test expects the three intentionally incomplete source specs rather than zero skipped specs.
- Repaired D08 0369 oracle portability by comparing the reported primitive module with the runtime's actual `hmac.compare_digest.__module__`, rather than assuming the implementation module is literally `hmac`.
- Repaired D05 INF-0220 using a stronger, non-privileged isolation proof: the host runner records its own `/proc/self/ns/mnt` identity before Docker launch and passes that exact value into the restricted worker. The worker compares its mount namespace inode against the recorded host identity. This avoids requiring `unshare` privileges inside the restricted container and directly tests the source requirement (difference from host namespace). Negative control injects a malformed identity; boundary control verifies read-only namespace identity. The local subprocess-only unit test skips the normal Docker-only assertion; restricted execution remains the authority.
- Added source-grounded D08 normal plans INF-0371–INF-0374:
  - INF-0371 certificate revocation policy with explicit revoked serial and a verifiable unsupported-policy limitation path.
  - INF-0372 Ed25519 artifact signing/verification using ephemeral test keys; tampered signature and changed-byte rejection; private key never enters evidence.
  - INF-0373 SHA-256 before/after one-byte mutation with an explicit alert and invalid-offset rejection.
  - INF-0374 CycloneDX 1.5 SBOM generation including direct and transitive fixture components and missing-version rejection.
- Added separate independent recomputation for the four cases, negative and boundary controls, batch registration, registry schema extension through INF-0374, coverage/compiler wiring, and expanded regression assertions.
- Source provenance for D08 INF-0371–0374 is the immutable named source commit `b8e793c0a09021e6b269f0161ddee2396b792f76`, blob `c259b6bca37fdfc9711ffda07b3e388e3b9774ff`, SHA-256 `f67c32d8984be78e73ba1acac050349baef9c1fb6adeb59fef15e53821b88daf`. The source criterion for INF-0220 is “identify differences relative to the host namespace”; the host-injected identity is recorded as the comparison reference.
- Current authored-spec expectation after the D08 tranche: 352 normal specs; 349 ready for execution; 3 intentionally incomplete specs; 651 cases without a ready plan. These are candidate coverage counts only, not execution or certification.
- Latest code head before this audit append: `13709959670060f26013989bbd0c23ad4c4bafd2`. Exact-head CI was pending at the time of this entry; the next commit requires fresh unit/adversarial and restricted-container runs. C05 remains `NOT_PASSED`; no merge or certification is claimed.


## Audit entry: 2026-12-01 — D12 runtime Ruff repair

- Existing PR #232 head `99c0c21e560242b4d3f610ce06257ba1709df3d2` exact-head automated validation `46695531323` failed at Ruff before tests. Findings: LOG001 (direct isolated logger constructor), UP034 (quantile parentheses), F811 (redundant `temporary_root` annotation), FURB162 (ISO-Z normalization), and two I001 import formatting findings.
- Repairs preserve semantics: noqa for intentional standalone logger construction, simplify arithmetic grouping, remove redundant annotation, rely on Python 3.12 ISO-Z parsing, format imports.
- Concurrent D12 SLI/SLO/alert tranche was appended at head `e8a24f1a8d9c71087c044c3e617c7a92b4f3f29a`; these repairs are applied on that head. Fresh exact-head CI required; no test outcome inferred from Ruff-failed run.


## Audit correction: D12 SLI alert lint repair — 2026-12-01

- Exact-head run `46696201579` on `097ddfdc333433a5e964a9e82171c23257a37779` failed at Ruff only, before tests. The newly added D12 SLI alert executor had F811 (redundant temp-root annotation) and SIM223 (predicate simplified by constant false term).
- Corrected by removing the annotation and replacing `invalid and not (not datasource_available and False)` with `invalid`; equivalent predicate, because `invalid = not datasource_available`. Commit `ab6632228363e422093541c12dd9695d01f59dd6`.
- Fresh exact-head validation required. No restricted population or test success inferred.


## Audit correction: D12 SLI independent-validator import — 2026-12-01

- Hosted validation run `46696462650` on `1eb88cbc50a67236d566bfff0da98fe52b9a7960` failed Ruff with three F821 references to `math.isclose` in the new independent SLI/SLO oracle. This was a missing import, tests were not reached.
- Added `import math` to the independent validator at commit `554fc1ce6f2d8044b52c69272f0b3cce808e019c`. Exact-head CI required; no result inferred.


## Audit correction: D12 SLI validator import order — 2026-12-01

- Exact-head run `46696818151` on `3e7d906ad432b52fd7edc3ea87d8641baf249c00` failed Ruff I001 in `independent_validator.py`; `math` was present but sorted before `inspect/json` incorrectly. Tests were not reached.
- Sorted the standard-library imports at commit `7df0b7b4429474310e07e863a905d6e1b63f61fe`. Fresh exact-head CI required.
