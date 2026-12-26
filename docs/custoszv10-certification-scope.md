# CUSTOSZ V10 — G22/G23/G24 certification scope

## Trusted baseline

- Exact V10 candidate source base: `07d3ca8fd704d896e6147952e60ccfe2b3d38ea5`.
- Certified V9 parent source: `badd87ddee1a2a00cfcb9b1b54df139cdeda8a59`.
- Certified V9 parent package: 236,326 bytes, SHA-256 `667ceac7d7e59682292c864777ec3e1c228074716dc5dba17fe150e4d826ccf3`.
- V9 G24 certificate artifact: run `39007291701`, artifact `custoszv9-certified-scope-badd87ddee1a2a00cfcb9b1b54df139cdeda8a59`.
- V10 candidate branch: `feature/custoszv10-persistent-github-lifecycle-20261226`.

## G22 — exact identity, lineage and preservation

The G22 trust-root implementation is loaded from the default branch, not the candidate branch. It binds the producer run's exact commit and package SHA-256, checks V10 source ancestry from the validated V10 baseline and certified V9 parent, verifies the separately certified V9 package certificate and its Sigstore attestation, compares the embedded V9 bytes with that certified parent, compares every V9/V8 runtime member copied into the outer V10 archive, verifies the deterministic-build and test records, and checks that Louksna.md and PUAC2.md remain byte-identical to the trusted default-branch copies. Any unregistered path, V9 runtime mutation, C05 path change, missing evidence or identity mismatch is FAIL/HOLD.

## G23 — independent execution and formal type checking

G23 uses a separate clean runner with an allowlisted environment and no signing secrets. It verifies the G22 binding, type-checks the Agda formal source set with Agda 2.8.0.2 and the Cubical bridge with Cubical Agda v0.9, executes the exact V10 ZIPAPP's version/status/recovery commands, runs the 14 integration tests with the V10 and certified V9 ZIPAPPs imported from their exact archives, and performs bounded AST contract checks over the lifecycle adapter. The G23 report binds all source hashes, package hash, G22 hash, command output hashes and toolchain versions, then receives a GitHub OIDC/Sigstore attestation in a separate job.

## G24 — certificate decision

G24 verifies the G23 Sigstore attestation against the trusted workflow identity, checks that G22 and G23 refer to the same source commit and exact V10 package digest, and emits a machine-readable certificate bound to those records. The certificate itself is attested and verified. G24 returns HOLD when any prerequisite is absent or mismatched.

## Scope limitations

A successful certificate means `CERTIFIED_FOR_DECLARED_STANDALONE_SOFTWARE_SCOPE` for the exact CUSTOSZV10.pyz bytes and the claims above. It is not certification of the complete canonical Louksna G01-G24 system, does not admit PUAC2 C25-C32, does not authorize production workflow dispatch, does not transfer authority from Louksna.md, and does not grant canonical promotion or operational activation. The formal model and bounded source/runtime checks do not constitute a universal Python-to-Agda refinement theorem. No live production GitHub operation or production-host rollback is claimed.
