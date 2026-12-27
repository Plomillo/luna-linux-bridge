# C05 — root-cause audit of the 738 unplanned INF cases

**Audit date:** 2026-11-28  
**Repository:** `Plomillo/luna-linux-bridge`  
**Branch:** `work/c05-animal-inf0065-apk-inventory-20261128`  
**Audited code head:** `c5f59a420b889753ce535bc9128d02e583c7929f`  
**Normative source:** `PROGRAMA_DE_ENTRENAMIENTO_DE_ALTA_RESOLUCION.txt`  
**Source Git blob:** `c259b6bca37fdfc9711ffda07b3e388e3b9774ff`  
**Source SHA-256:** `f67c32d8984be78e73ba1acac050349baef9c1fb6adeb59fef15e53821b88daf`  
**Historical root-cause register blob:** `978b29cc7567dedc07e960cf4b31bb957d3d5a77`

## Executive finding

The current plan compiler materializes only cases that already have a typed normal specification, both authored controls, and registered capabilities. It does not author plans. The interpreter is intentionally not allowed to promote a candidate to an executable normal plan. This is a fail-closed control, not a plan-generation mechanism.

The source corpus contains exactly 1,000 unique ordered INF cases. The initial audited plan set contained 262 unique IDs (738 missing). Seven source-bound DNS plans for INF-0257–0263 and one D10 Git plan for INF-0451 have since been appended, bringing the current plan count to 286 and reducing the current unplanned population to 714. The arithmetic is independently reproducible from the source IDs and the plan-module inventory.

## Root-cause classification of the current 714

The historical `CASE_ROOT_CAUSE_REGISTER.jsonl` was joined by exact `CASE_ID` against the initial 262 plan IDs. Fifteen original missing cases (INF-0257–0263, INF-0272–0275, INF-0278–0280, and INF-0451) have since received source-bound plans. Twelve were classified as `NO_REGISTERED_CAPABILITY`; INF-0260 and INF-0273 were historically artifact-classified, but both source blocks explicitly authorize creating a typed minimal fixture; INF-0451 was historically marked as an underspecified action despite an explicit operation and acceptance criterion. After the later append-only additions, the current remaining population is therefore:

| Historical reason | Missing cases | Interpretation |
|---|---:|---|
| `NO_REGISTERED_CAPABILITY` | 684 | No executor capability was registered for the case in the historical investigation. |
| `SOURCE_AUTHORIZED_FIXTURE_NOT_MATERIALIZED` | 30 | The source explicitly authorizes creating a typed minimal fixture; the fixture has not yet been authored. |

| **Total** | **714** | **All remain without a compiled normal plan.** |

The 30 currently unresolved source-authorized fixture IDs are: `INF-0222, INF-0227, INF-0229, INF-0232, INF-0264, INF-0270, INF-0281, INF-0289, INF-0294, INF-0325, INF-0335, INF-0339, INF-0366, INF-0367, INF-0370, INF-0375, INF-0385, INF-0390, INF-0398, INF-0471, INF-0525, INF-0529, INF-0536, INF-0541, INF-0569, INF-0760, INF-0853, INF-0855, INF-0868, INF-0956`. `INF-0451` is no longer in the backlog; it is materialized as a typed Git plan: create a local Git repository, commit README, require HEAD to point to the commit and a clean worktree, and use Git plumbing/object hashes as the independent oracle.

Source inspection also corrected one historical false classification: `INF-0260` was marked `LAB_ARTIFACT_NOT_IN_SOURCE`, but its authoritative source explicitly instructs the implementer to create a typed minimal fixture and supplies no required literal artifact. The local authoritative DNS fixture now implements that instruction, so INF-0260 is no longer in the missing-artifact count.

The register marks every historical root cause as `HYPOTHESIS`; these are diagnostic classifications, not independently certified truths. The 693 count is not proof that 693 cases are impossible. It means the repository has not yet supplied the corresponding registered capabilities and plans. The 31 fixture cases are actionable: every one of their source blocks explicitly says `literales=ninguno explícito. Crear fixture tipado mínimo`. The historical `LAB_ARTIFACT_NOT_IN_SOURCE` label therefore confuses an uncreated fixture with a missing source artifact. Build those fixtures strictly from each case's operation and acceptance criterion, freeze their hashes, and preserve source provenance. INF-0451 is no longer in the backlog. All 723 currently unplanned cases are actionable from the repository's source: 693 need domain-specific capabilities and 30 need source-authorized fixtures materialized and hashed.

## Distribution of the current 723 by source domain

The corpus contains 20 domains with 50 cases each. Current materialization is highly uneven:

| Domain | Planned | Missing |
|---|---:|---:|
| D01 | 50 | 0 |
| D02 | 50 | 0 |
| D03 | 50 | 0 |
| D04 | 50 | 0 |
| D05 | 38 | 12 |
| D06 | 20 | 30 |
| D07 | 1 | 49 |
| D08 | 0 | 50 |
| D09 | 2 | 48 |
| D10 | 1 | 49 |
| D11 | 1 | 49 |
| D12 | 2 | 48 |
| D13 | 18 | 32 |
| D14 | 0 | 50 |
| D15 | 0 | 50 |
| D16 | 3 | 47 |
| D17–D20 | 0 | 200 |
| **Total** | **286** | **714** |

This is not a uniform 714-case execution failure. It is predominantly an authoring/capability coverage gap concentrated in D06–D20, with 30 missing cases remaining in D06.

## Specific source-grounded example: D06

Cases INF-0251 through INF-0256 already had plans. New source-bound loopback DNS plans now cover INF-0257 through INF-0263 (A, AAAA, CNAME, NXDOMAIN, timeout, TTL, and cache expiry). The remaining D06 cases INF-0264–0300 (except the seven implemented HTTP cases) require TCP/UDP, MTU, HTTP framing/chunking, TLS, sockets, load balancing, health checks, replication, partition handling, leader election, messaging, retries, distributed idempotency, and multi-worker recovery.

The registry now includes loopback-only DNS plans INF-0257–0263 and HTTP plans INF-0272–0275, INF-0278–0280. It still lacks TCP/UDP, HTTP framing/chunking, TLS, and distributed-system executors for the remaining D06 cases. This is why adding more interpreter heuristics alone cannot close D06. These cases need dedicated local, controlled fixtures, typed executors, independent observation/oracles, and authored negative/boundary controls. Operations that require packet shaping, network namespaces, multiple workers, or cluster semantics must be run in a harness that actually supplies those facilities; a pure in-memory assertion must not be mislabeled as a network execution.

## Corrective actions

1. Preserve the source corpus and historical root-cause register unchanged.
2. Add dedicated capability families by source domain, starting with D06, and bind every plan to the exact source excerpt/hash.
3. Build only controlled, deterministic local fixtures; use loopback services or isolated test namespaces where the source requires network behavior. Do not access external networks or mutate host networking.
4. Register a typed normal plan and two distinct controls per case. The independent oracle must derive expected behavior independently of the executor.
5. Keep unsupported facilities, missing artifacts, and underspecified source requirements as BLOCKED/NOT_RUN. Never turn an interpreter result or fixture simulation into PASS.
6. Execute three clean normal repetitions plus negative and boundary controls; persist the complete per-case evidence bundle and independent validation.
7. Recompute the coverage matrix after each append-only batch. Do not advance the 1,000-case C05 gate until all case dossiers and the population-level independent validator pass.

## Separate defect found during this audit

The latest unit/adversarial run failed INF-0218 because its read-only target discovery only examined a mount root, a short hard-coded path list, and immediate directory entries. It missed eligible regular files nested deeper under read-only pseudo-filesystem mounts. The executor has now been patched to perform bounded, non-symlink traversal (depth 4, at most 512 entries), retain the most-specific read-only mount check, and require a regular file with write permission bits so the kernel's read-only mount policy—not a chmod-only fixture—must deny the open. This patch is pending CI verification.

## D06 DNS implementation appended after the initial audit

Seven additional plans were appended for INF-0257–0263. They use a local UDP DNS fixture bound to 127.0.0.1 only, decode the wire response independently, and include negative/boundary controls for A, AAAA, CNAME chains/cycles, NXDOMAIN versus timeout, TTL reporting, and cache reuse/expiry. The restricted population workflow executes the DNS cases inside the pinned Docker worker with `--network none`; this is intended to ensure the fixture does not rely on external network access. The updated plan census is 286/1,000, with 714 still unplanned. This append is pending the current CI and restricted-container results.

## D06 HTTP implementation appended

Seven additional HTTP plans were appended for INF-0272–0275 and INF-0278–0280. A local server binds only to 127.0.0.1. The cases cover JSON GET contract, POST exactly-one-resource semantics, PUT idempotence, redirect-chain/cycle handling, gzip decompression, ETag/304 cache reuse, and byte-range 206 responses. Each has a normal plan and distinct negative/boundary controls with an independent oracle. HTTP Content-Length mismatch (INF-0276) and chunked transfer/trailer reconstruction (INF-0277) have since been added to the typed D06 batch, controls, executor, independent oracle, and regression suite. Their authored-plan census and execution evidence are pending exact-head validation; do not count them as certified.

## D10 Git initialization plan

INF-0451 was not semantically underspecified. Its source explicitly requires a local repository, a README commit, HEAD pointing to that commit, a clean worktree, and an independent Git-plumbing/object-hash oracle. A typed plan now creates an ephemeral local Git repository with a deterministic README and commit, captures raw commit/tree/blob objects, and lets an independent oracle recompute Git object IDs and validate the commit→tree→blob graph. The negative control dirties the worktree after commit; the boundary control commits an empty README. The restricted worker image now includes the Git CLI. This is a local-only fixture; no remote is configured.

## Status

- Unique source cases: **1,000**
- Materialized typed plans with both controls: **286** (append-only implementation batches through INF-0230, INF-0231, INF-0235, INF-0246, INF-0248, INF-0222, D03, D06, D10, and INF-0065; exact-head CI pending)
- Cases without compiled executable plans: **714**
- C05: **NOT_PASSED / NOT_CERTIFIED**
- This report is a source-grounded diagnosis and remediation queue; it is not execution evidence and does not claim any of the remaining 714 cases have been completed.


## 2026-11-28 exact-head update

The PR #205 candidate has since advanced from this audit's historical 277-plan snapshot to **286/1,000** authored normal plans with both controls; **714** remain unplanned. The current source-domain census is D01–D04 complete (200), D05 38/50, D06 20/50, D07 1/50, D08 0/50, D09 2/50, D10 1/50, D11 1/50, D12 2/50, D13 18/50, D14–D15 0/50, D16 3/50, and D17–D20 0/200. Root-cause join: 684 no registered capability, 30 source-authorized fixtures not yet materialized, 0 underspecified cases. C05 remains NOT_PASSED.

The exact candidate validation identified two Ruff-only issues before tests ran: an unused `hashlib` import in `d06_http_exec.py` and import-order violations in `controls.py`. Both were corrected on the PR branch. This report update does not treat CI or population validation as passed; the correction commits must be validated at exact head.


## Execution-session note

This audit is not certification evidence. INF-0276 and INF-0277 remain pending plan materialization and execution evidence; no implementation or run is claimed by this note.


## Latest append-only D06 delta

INF-0276 and INF-0277 were implemented on the PR branch in the HTTP executor, typed batch, control catalog, case oracle, independent control adjudicator, and three-repeat regression tests. The HTTP regression suite now declares nine normal cases (the prior seven plus these two). Exact-head CI/status checks remain absent from the GitHub integration response, so neither the plan census nor test/population status is updated on this basis. C05 remains NOT_PASSED.
