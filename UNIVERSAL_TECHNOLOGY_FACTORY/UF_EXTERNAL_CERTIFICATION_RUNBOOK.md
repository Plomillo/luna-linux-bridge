# UF external certification runbook — G23 / M17 / G24

## 1. Release candidate and producer evidence

The certification chain is eligible only after a successful **UF specification validation** workflow run for a merge commit on `main`. The G23 authority workflow accepts only a completed successful producer run from this repository and branch. Never mix artifacts from different runs or substitute the PR head for the exact producer `head_sha`.

The producer acceptance baseline is:

- Product families F01–F14: 14/14 passing.
- Executed engine adapters M01–M27: 27/27.
- Cross-engine integration: 26/27; M17 is reserved for the G23/M17 evidence gate.
- Evidence reports: 24/24.
- Manifest and G23 review bundle: PASS with exact candidate-bound inventories.
- Producer validation does not perform G23 independent readback and never sets the final product state to CERTIFIED.

The certification chain is strictly ordered: **G23 independent readback → M17 verification receipt → G24 independent certification**.

## 2. G23 independent readback

The dedicated workflow is `.github/workflows/uf-g23-m17-authority.yml`. It is triggered by the completed producer workflow and is restricted to the same repository and `main`.

G23 must:
1. Download the exact `uf-g23-independent-review-bundle` from the triggering producer run.
2. Verify the GitHub artifact archive digest before extraction.
3. Safely extract the bundle and require the exact manifest, bundle index and 24 canonical evidence reports.
4. Verify candidate SHA, manifest binding, bundle index and raw report hashes.
5. Rebuild the independently pinned G23 validator distribution from the configured trusted source commit and compare the exact distribution SHA-256.
6. Execute the pinned, read-only validator. Candidate code is neither imported nor executed, and the evaluator receives no write access to the candidate.
7. Require a PASS report with `certification_status=NOT_CERTIFIED` and an explicitly distinct evaluator identity.

The G23 report is canonicalized by `tools/sign_uf_g23_report.py`, then the workflow creates a GitHub Artifact Attestation for those exact bytes using the official `actions/attest` action. No private signing key, repository secret, AWS role, AWS credential, KMS key or external signing service is used.

## 3. M17 verification receipt

M17 runs only after the G23 job succeeds. The trusted launcher `tools/verify_uf_g23_with_m17.py` invokes `gh attestation verify` and enforces:
- Exact subject SHA-256 of the G23 report.
- Repository identity.
- Signer workflow `<repository>/.github/workflows/uf-g23-m17-authority.yml`.
- Source ref `refs/heads/main`.
- SLSA provenance predicate type.
- A verified Sigstore certificate in the CLI verification result.

Only after that verification does the launcher pass the structured verification receipt to the bounded M17 engine. The M17 receipt must state:
- `engine_id=M17`.
- `certification_decision=ELIGIBLE_FOR_INDEPENDENT_REVIEW`.
- `certification_status=NOT_CERTIFIED`.
- The exact G23 report digest and verified signer workflow identity.

The G23 workflow creates a separate GitHub Artifact Attestation over the exact M17 receipt bytes. M17 never certifies the product.

## 4. G24 independent certification

The distinct G24 workflow is `.github/workflows/uf-g24-independent-certification.yml`. It is triggered only by a successful G23/M17 workflow run on this repository's `main` branch and runs in the separate `uf-g24-authority` GitHub Environment.

G24 must:
1. Download G23 and M17 artifacts from the exact completed authority run.
2. Check out the independently pinned G24 validator source.
3. Verify that the G23 and G24 GitHub authority environments are distinct.
4. Independently run `gh attestation verify` for the G23 report and M17 receipt, binding each to its exact bytes and the G23 signer workflow.
5. Recompute manifest, G23, M17 input and receipt hashes; confirm candidate SHA and distinct G23 evaluator/G24 authority identities.
6. Produce the scoped G24 certificate with `tools/sign_uf_g24_certificate.py`.
7. Create a GitHub Artifact Attestation for the exact certificate from the separate G24 workflow identity.
8. Verify the certificate subject digest, signer workflow identity, candidate commit and raw manifest digest before publishing the final artifact.

The final artifact is `uf-g24-certified-release-chain`. It must contain the review, certificate, verification result and authority-environment policy evidence. A content-only PASS is not enough: the G24 attestation must verify against the exact certificate bytes.

## 5. Non-secret GitHub authority configuration

The only authority environments are:
- `uf-g23-authority` for G23 readback and M17 execution.
- `uf-g24-authority` for independent G24 certification.

Validator provenance and authority identities are pinned directly in the version-controlled workflows; no repository/environment variables or owner-side secret provisioning are required:

| Contract | Immutable value |
|---|---|
| G23 validator source commit | `d233d7357951f04d3de895180b646f506025e475` |
| G23 reproducible validator distribution SHA-256 | `6f3c4dece45e0a30ce14130658fae902241ee4beb293ae723ae051c358870d0b` |
| G23 evaluator identity | `github-actions:Plomillo/luna-linux-bridge/.github/workflows/uf-g23-m17-authority.yml` |
| M17 launcher source | Exact producer candidate SHA (`workflow_run.head_sha`) |
| G24 validator source commit | `136425e8166a9b812bc8d1b036368ac1e3b45d1d` |
| G24 authority identity | `github-actions:Plomillo/luna-linux-bridge/.github/workflows/uf-g24-independent-certification.yml` |

The G23 readback validator source commit is checked out by full SHA and its distribution is rebuilt and byte-verified against the pinned digest before readback. M17 checks out and executes the launcher from the exact producer candidate SHA carried by `workflow_run.head_sha`; the M17 receipt therefore uses the same candidate code that G23 evaluated. G24 checks out the independently pinned validator source at `136425e8166a9b812bc8d1b036368ac1e3b45d1d`. Distinct GitHub Environment names and distinct signed workflow identities are verified during the chain.

There is no AWS, KMS, cloud-role, cloud-region, stored private-key or activation-switch configuration. GitHub Artifact Attestations use short-lived Sigstore identity certificates tied to the actual workflow identity. The GitHub Environments are execution boundaries; they do not require externally supplied keys or additional authority variables.

## 6. Formal acceptance and scope

UF reaches `CERTIFIED` only when all of the following are demonstrated for the exact main-branch candidate:
- Successful producer evidence and exact candidate binding.
- G23 read-only independent validation is PASS and its GitHub attestation verifies.
- M17 verifies the exact G23 attestation and emits a complete eligible receipt.
- The exact M17 receipt has a valid G23-workflow GitHub attestation.
- G24 independently revalidates the evidence and identities.
- The G24 certificate carries `certification_status=CERTIFIED` and its distinct G24 GitHub attestation verifies against the exact certificate bytes.
- The published certificate's candidate commit and manifest digest equal the triggering main-branch producer run.

The certificate is scoped to the exact candidate release. It does not authorize deployment, runtime activation, mutation of canonical sources, external provider behavior, or propagation of certification to another commit, branch or product.

A failed or missing attestation is a hard failure. A successful producer workflow, content hash, test fixture, local test key or self-declared status does not constitute independent certification.
