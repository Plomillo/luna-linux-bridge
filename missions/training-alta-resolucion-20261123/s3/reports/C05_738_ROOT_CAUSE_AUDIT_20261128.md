# C05 — root-cause audit of the 738 unplanned INF cases

**Audit date:** 2026-11-28  
**Repository:** `Plomillo/luna-linux-bridge`  
**Branch:** `work/c05-animal-inf0065-apk-inventory-20261128`  
**Audited code head:** `53f5cb865d0e96f68fdcf9c8c267b9de6c61e51e`  
**Normative source:** `PROGRAMA_DE_ENTRENAMIENTO_DE_ALTA_RESOLUCION.txt`  
**Source Git blob:** `c259b6bca37fdfc9711ffda07b3e388e3b9774ff`  
**Source SHA-256:** `f67c32d8984be78e73ba1acac050349baef9c1fb6adeb59fef15e53821b88daf`  
**Historical root-cause register blob:** `978b29cc7567dedc07e960cf4b31bb957d3d5a77`

## Executive finding

The current plan compiler materializes only cases that already have a typed normal specification, both authored controls, and registered capabilities. It does not author plans. The interpreter is intentionally not allowed to promote a candidate to an executable normal plan. This is a fail-closed control, not a plan-generation mechanism.

The source corpus contains exactly 1,000 unique ordered INF cases. The initial audited plan set contained 262 unique IDs (738 missing). Seven source-bound DNS plans for INF-0257–0263 have since been appended, bringing the current plan count to 269 and reducing the current unplanned population to 731. The arithmetic is independently reproducible from the source IDs and the plan-module inventory.

## Root-cause classification of the current 731

The historical `CASE_ROOT_CAUSE_REGISTER.jsonl` was joined by exact `CASE_ID` against the initial 262 plan IDs. Seven original missing cases (INF-0257–0263) have since received source-bound plans. Six were classified as `NO_REGISTERED_CAPABILITY`; INF-0260 was historically artifact-classified, but source inspection confirms its fixture must be created by the implementer. The current remaining population is therefore:

| Historical reason | Missing cases | Interpretation |
|---|---:|---|
| `NO_REGISTERED_CAPABILITY` | 699 | No executor capability was registered for the case in the historical investigation. |
| `SOURCE_AUTHORIZED_FIXTURE_NOT_MATERIALIZED` | 31 | The source explicitly authorizes creating a typed minimal fixture; the fixture has not yet been authored. |
| `SOURCE_OPERATION_NOT_MATERIALIZED` | 1 | The source defines the operation and acceptance oracle; the typed plan has not yet been authored. |
| **Total** | **731** | **All remain without a compiled normal plan.** |

The 31 currently unresolved source-authorized fixture IDs are: `INF-0222, INF-0227, INF-0229, INF-0232, INF-0264, INF-0270, INF-0273, INF-0281, INF-0289, INF-0294, INF-0325, INF-0335, INF-0339, INF-0366, INF-0367, INF-0370, INF-0375, INF-0385, INF-0390, INF-0398, INF-0471, INF-0525, INF-0529, INF-0536, INF-0541, INF-0569, INF-0760, INF-0853, INF-0855, INF-0868, INF-0956`. The remaining operation case is `INF-0451`, but source inspection shows it is sufficiently specified: create a local Git repository, commit README, require HEAD to point to the commit and a clean worktree, and use Git plumbing/object hashes as the independent oracle.

Source inspection also corrected one historical false classification: `INF-0260` was marked `LAB_ARTIFACT_NOT_IN_SOURCE`, but its authoritative source explicitly instructs the implementer to create a typed minimal fixture and supplies no required literal artifact. The local authoritative DNS fixture now implements that instruction, so INF-0260 is no longer in the missing-artifact count.

The register marks every historical root cause as `HYPOTHESIS`; these are diagnostic classifications, not independently certified truths. The 699 count is not proof that 699 cases are impossible. It means the repository has not yet supplied the corresponding registered capabilities and plans. The 31 fixture cases are actionable: every one of their source blocks explicitly says `literales=ninguno explícito. Crear fixture tipado mínimo`. The historical `LAB_ARTIFACT_NOT_IN_SOURCE` label therefore confuses an uncreated fixture with a missing source artifact. Build those fixtures strictly from each case's operation and acceptance criterion, freeze their hashes, and preserve source provenance. INF-0451 is also actionable from source; its typed Git plan and fixture should be authored rather than left blocked. Therefore all 731 currently unplanned cases are actionable from the repository's source, although 700 capability implementations and 31 source-authorized fixtures still need to be materialized.

## Distribution of the current 731 by source domain

The corpus contains 20 domains with 50 cases each. Current materialization is highly uneven:

| Domain | Planned | Missing |
|---|---:|---:|
| D01 | 50 | 0 |
| D02 | 50 | 0 |
| D03 | 48 | 2 |
| D04 | 50 | 0 |
| D05 | 31 | 19 |
| D06 | 13 | 37 |
| D07 | 1 | 49 |
| D08 | 0 | 50 |
| D09 | 2 | 48 |
| D10 | 0 | 50 |
| D11 | 1 | 49 |
| D12 | 2 | 48 |
| D13 | 18 | 32 |
| D14 | 0 | 50 |
| D15 | 0 | 50 |
| D16 | 3 | 47 |
| D17 | 0 | 50 |
| D18 | 0 | 50 |
| D19 | 0 | 50 |
| D20 | 0 | 50 |
| **Total** | **269** | **731** |

This is not a uniform 731-case execution failure. It is predominantly an authoring/capability coverage gap concentrated in D06–D20, with 37 missing cases remaining in D06.

## Specific source-grounded example: D06

Cases INF-0251 through INF-0256 already had plans. New source-bound loopback DNS plans now cover INF-0257 through INF-0263 (A, AAAA, CNAME, NXDOMAIN, timeout, TTL, and cache expiry). The remaining D06 cases INF-0264 through INF-0300 require TCP/UDP, MTU, HTTP, TLS, sockets, load balancing, health checks, replication, partition handling, leader election, messaging, retries, distributed idempotency, and multi-worker recovery.

The registry now includes a loopback-only DNS protocol executor and independent packet oracle for INF-0257–0263. It still lacks TCP/UDP/HTTP/TLS/distributed-system executors for INF-0264–0300. This is why adding more interpreter heuristics alone cannot close D06. These cases need dedicated local, controlled fixtures, typed executors, independent observation/oracles, and authored negative/boundary controls. Operations that require packet shaping, network namespaces, multiple workers, or cluster semantics must be run in a harness that actually supplies those facilities; a pure in-memory assertion must not be mislabeled as a network execution.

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

Seven additional plans were appended for INF-0257–0263. They use a local UDP DNS fixture bound to 127.0.0.1 only, decode the wire response independently, and include negative/boundary controls for A, AAAA, CNAME chains/cycles, NXDOMAIN versus timeout, TTL reporting, and cache reuse/expiry. The restricted population workflow executes the DNS cases inside the pinned Docker worker with `--network none`; this is intended to ensure the fixture does not rely on external network access. The updated plan census is 269/1,000, with 731 still unplanned. This append is pending the current CI and restricted-container results.

## Status

- Unique source cases: **1,000**
- Materialized typed plans with both controls: **269** (seven new D06 DNS plans; CI pending)
- Cases without compiled executable plans: **731**
- C05: **NOT_PASSED / NOT_CERTIFIED**
- This report is a source-grounded diagnosis and remediation queue; it is not execution evidence and does not claim any of the remaining 731 cases have been completed.
