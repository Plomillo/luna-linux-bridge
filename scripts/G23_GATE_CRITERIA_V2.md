# G23_GATE_CRITERIA_V2

Derived, release-scoped acceptance predicates for the current METAGENTE_LUNA candidate.
This file is subordinate to and does not replace either operational protocol or the canonical Louksna.md gate registry.
Gate identities are copied from Louksna.md; operational requirements are sourced from plan definitivo.txt, PROTODEFINITIVO.txt, and the current executive order.
Applicability decisions for G14/G15 are explicit and must be proven against the complete candidate payload; they are not silent downgrades.

## G01-G24 acceptance predicates

G01 | SOURCE_INTEGRITY | The exact candidate branch and commit, both operational protocol byte hashes, canonical authority hash, source snapshot, payload, and installer hashes are verified against original evidence.
G02 | BASELINE_INTEGRITY | Verify the protocol-authorized C12 baseline commit/tree/tag; verify its clean detached reference candidate descends from that baseline, and verify the preserved C12 active branch HEAD is an ancestor of the exact C25/C26 release candidate. Preserve the protocol prohibition on merge, rebase, and history rewrite.
G03 | SEMANTIC_EQUIVALENCE | All 1,000 C05 cases have latest PASS attempt chains with input, result, oracle, and manifest hashes, and C09 independently validates the same population.
G04 | IDENTITY_PRESERVATION | METAGENTE_LUNA identity and version are bound to the frozen C10 certificate, C11 integration, and the exact embedded source identity in C26.
G05 | SCOPE_PRESERVATION | C01-C26 are PASS in the durable V12 campaign ledger, with no missing required execution, and both installers contain the declared candidate payload.
G06 | FUNCTION_PRESERVATION | GUI, tokenizer, GitHub, reasoning, voice, persistence, autonomy, installation, smoke, and functional tests applicable to this release all pass.
G07 | RELATION_PRESERVATION | Session, task, memory, attachment, approval, queue, voice-to-chat, disconnect, and recovery relationships are independently evidenced as persistent and isolated.
G08 | RESPONSIBILITY_PRESERVATION | CUSTOSZ V12 remains the principal worker, independent validators remain separate identities, and the approved responsibility allocation is unchanged.
G09 | AGENT_COMPATIBILITY | The frozen METAGENTE_LUNA agent identity is compatible with the installed runtime, provider routing, voice path, and both exact installer environments.
G10 | COMMAND_COMPATIBILITY | The canonical command inventory and tokenizer/interface contracts remain compatible with the tested GUI and session routing.
G11 | ENGINE_COMPATIBILITY | The declared E01-E15 engine mappings remain intact and the applicable execution, reasoning, Git, and runtime integrations pass.
G12 | CFE_COMPATIBILITY | The declared CFE001-CFE074 extension-family mappings remain intact, with no reassignment, collision, or silent replacement.
G13 | PYTHON_LIBRARY_COMPATIBILITY | The Python runtime, dependency manifest, package imports, compile checks, and applicable integration tests match the exact built payload.
G14 | REFORMED_BIBLICAL_DICTIONARY_VALIDATION | For this installer release only, NOT_APPLICABLE is permitted only when the complete hash-verified C25 source snapshot, 419-capability manifest, and exact payload prove that no dedicated Reformed Biblical Dictionary corpus or capability is shipped; canonical G14 remains PENDING and unchanged.
G15 | HERMENEUTICAL_NON_REGRESSION | Applicable because D18 transfer and D20 metatheological missions are present in the C25 source snapshot; independently execute normal, negative, and boundary variants for MGL5-INF-0887 and MGL5-INF-0991 against their separate oracles; preserve provisional/no-doctrinal-conclusion behavior and disclose canonical PASS_WITH_COUNT_LIMITATION.
G16 | CAPABILITY_NON_DUPLICATION | The frozen capability registry and command-engine-CFE mappings contain no duplicate identities, silent reassignment, or unauthorized substitution.
G17 | TRAINING_INTEGRITY | C05 population, attempt chains, source contract, training program, and C09 independent audit prove integrity of the 1,000 executed training cases.
G18 | STRESS_TEST_VALIDATION | The applicable concurrency, queue, persistence, resource, installation, and recovery stress tests pass with measured resource use and no artificial reservation.
G19 | PROVENANCE | Every certified report and release artifact is bound to the exact candidate commit, source snapshot, build manifest, dependency manifest, and cryptographic hashes.
G20 | AUDITABILITY | The V12 database integrity check, validation receipts, journal/outbox reconciliation, evidence inventory, and independent reports are complete and traceable.
G21 | ROLLBACK | The preserved checkpoints, failure closures, rollback tests, uninstall/recovery evidence, and restoration verification pass.
G22 | GLOBAL_NON_REGRESSION | C01-C26 remain PASS, all failures are closed, and targeted C19/C24 plus final C25/C26 revalidation show no regression on the certified candidate.
G23 | INDEPENDENT_VALIDATION | A separate GitHub Actions evaluator independently rechecks the V12 state export, raw reports, source hashes, both installers, payload parity, and all applicable gates, then attests its G23 report.
G24 | CERTIFICATION | A separate terminal certifier rechecks G23 PASS and its attestation, binds exact artifact hashes, issues the formal certificate, and records release authorization without automatic activation.
