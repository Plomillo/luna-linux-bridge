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
