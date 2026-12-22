# C05 Qwen4 recovery handoff — 2026-12-22

## Durable task state
- Task: 20261222T065110-bde541c5.
- Repository: Plomillo/luna-linux-bridge.
- Branch: work/c05-v4-d15-control-repair-20261202; PR #239.
- Durable checkpoint: round 44; SHA-256 6ddc3ee0e1ac0e055b0732cfed549a3944bd657e1e85ec0cab8fd14f4f9137ef.
- Round 45 was cancelled before any tool call. The model server remains running, and its slot was verified idle. No model settings or budgets were changed.

## Population truth
- Preserve 646 accepted contractual PASS records; do not re-execute or recount them.
- Remaining population is exactly 354: 353 NOT_RUN plus MGL5-INF-0468, whose evidence was executed but rejected by independent boundary validation.
- MGL5-INF-0476 is already accepted PASS and is not pending.
- Exact 353 blocked IDs and source excerpts: C05_POPULATION_BLOCKERS_RUN_51145963852.jsonl (SHA-256 5f133dd18be2cd7b92d0b4a63327cb5eb67ac2003b65dffc975ce7f88537e229). Every one lacks a normal execution plan, negative control, and boundary control.
- Domain counts: D17=50, D18=50, D19=50, D20=50, D12=48, D13=32, D14=30, D10=25, D06=17, D05=1.

## Repairs in the worktree
1. runner.py retains /tmp noexec and mounts a dedicated /run/c05-hooks tmpfs with exec,nosuid,nodev,size=4m. Dockerfile creates that mountpoint. C05_HOOK_TMP is passed into the container.
2. d10_recover_exec.py and d10_recover_oracle.py both use C05_HOOK_TMP; direct local unit tests fall back to /tmp. The restricted container always receives /run/c05-hooks as the dedicated executable tmpfs while /tmp stays noexec.
3. execute_c05_population.py now dispatches cases sequentially in canonical ID order, not through a 4-worker pool.
4. Regression tests were added/updated for the mount policy and serial execution.

## Validation and next actions
- python3 -m py_compile passed for all modified Python modules and tests.
- Host lacks pytest (No module named pytest); pytest has not passed locally. GitHub Actions must run focused tests and independent validation.
- Review the diff and run focused CI. Repair/re-execute only MGL5-INF-0468; preserve the 646 accepted records.
- Author source-grounded normal/negative/boundary plans for all 353 blocked IDs; execute one case at a time with three normal repetitions, negative and boundary controls, persisted hashes, and independent oracle validation.
- C05 remains NOT_PASSED. Do not start C06.
- Do not use CUSTOSZ V7, Louksna.md, or LEEME.txt. Preserve main, PR history, and historical evidence.

## Individual dispatch
- reports/C05_PENDING_INDIVIDUAL_CASE_IDS_20261222.json is the exact 354-ID dispatch allowlist (SHA-256 fb82611da623b11235e7019874e13eddb577f83242c1796ca0fbe81de272aea3): 353 NOT_RUN, one rejected re-execution MGL5-INF-0468; excludes accepted MGL5-INF-0476.
- The rejected 0468 ledger row is separately retained at C05_REJECTED_CASE_MGL5-INF-0468_RUN_51145963852.json; all 70 original evidence artefacts are copied to its dated evidence directory.
- scripts/execute_c05_single_case.py requires exactly one allowlisted ID, one source-grounded plan, a pinned image, three normal repetitions, negative and boundary controls, and independent validation. It writes per-run evidence to exclusive paths and does not modify the historical population ledger.
- .github/workflows/c05-individual-case.yml is manual-only and dispatches exactly one ID per run. First intended dispatch: MGL5-INF-0468. A PASS from this workflow accounts for one case only; C05 remains NOT_PASSED until all 354 pending IDs are independently closed.

## Case completion delta — 0468
- Individual workflow run 51164657363 completed SUCCESS at commit f99514e23820aed5c493e818c137adfb853c6c8b.
- MGL5-INF-0468: execution PASS; contract PASS; independent validator 1.3.0 PASS; 5/5 runs and 70/70 evidence artefacts checked.
- Evidence stored in reports/C05_INDIVIDUAL_RESULT_MGL5-INF-0468_RUN_51164657363/; all five per-run SHA256SUMS manifests independently verified (65 file entries).
- Ledger SHA-256: 64ed964f16a324e61188384d45526140c5ffc814034cdc0609234b60b8b88405.
- Evidence digest: aba42b1c502e84f3df50b04c23af909a69540300182e1c29aeb0c041cf1efb66.
- C05 accepted contractual PASS count is now 647/1000; remaining pending count is 353. This is a single-case delta only, not C05 certification.

## Next individual case — 0467
- Source-grounded operation: verify Git commit signature and configured signer identity.
- Dedicated capability d10_git_sign_probe, executor d10_git_sign_exec.py, independent oracle d10_git_sign_oracle.py.
- Normal/boundary use an ephemeral Ed25519 test key; negative signs with a separate unauthorized ephemeral key. The authorized identity is pinned in the test-only allowed-signers file.
- The oracle reconstructs Git commit/tree/blob object hashes and independently invokes ssh-keygen -Y verify; negative signature rejection is evaluated semantically (nonzero Git result and nonzero SSHSIG verification).
- Smoke test passed for normal, negative and boundary. The individual workflow request is pinned to the 353-ID V2 allowlist SHA-256 cf063f01e47b73f9cedfdc7411e86f1c2cc42cb3e6e492db4a6808b53bd30d2c.
- The case is not yet credited; execution and independent CI result are still required.

## Failed dispatch attempt — 0467 (run 51172492596)
- The workflow validated the 353-ID V2 allowlist and compiled 648 plans (352 without plans).
- The individual executor produced five INCONCLUSIVE runs because registry dispatch calls executors using keyword arguments, while the new git_sign_probe accepted one positional mapping.
- Error in all five run stderr files: TypeError: git_sign_probe() got an unexpected keyword argument 'case_id'.
- No case result was accepted; MGL5-INF-0467 remains NOT_RUN. The run artifact is preserved at https://github.com/Plomillo/luna-linux-bridge/actions/runs/51172492596 (artifact SHA-256 51c5b1e300478f41fe313fe0868957d544de9740f260b361b96edcb2d1dbf531).
- Adapter repair: expose git_sign_probe(**arguments) and invoke it with keyword expansion in the focused tests. Re-dispatch only 0467 after validation.
