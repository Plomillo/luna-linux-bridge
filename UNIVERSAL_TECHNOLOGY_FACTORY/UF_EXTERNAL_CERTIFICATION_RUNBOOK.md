# UF external certification runbook — G23 / M17 / G24

## Main-branch producer trigger

The producer workflow runs on pushes to `main` as well as the retained `uf/axiomatic-foundation-v1` maintenance branch. This is required because the privileged consumer accepts only successful producer runs whose `workflow_run.head_branch` is `main`. Pull-request validation remains separate: the merge commit pushed to `main` must receive its own producer run, and that completed run is the only event eligible to enter the protected G23/M17/G24 chain. `workflow_dispatch` remains available for a deliberate, authorized main-branch producer run.

## Current producer evidence baseline

For each candidate release, select one completed UF specification workflow run and use only its artifacts. The release manifest and G23 bundle bind the exact candidate merge commit; never mix artifacts across runs or substitute the PR branch HEAD for the workflow candidate SHA. PR #207 records the latest observed run and artifact references as an operational snapshot.

The producer acceptance contract currently requires:

- Product families: F01-F14, 14/14 passing.
- Engine adapters with executed tests: M01-M27, 27/27.
- Cross-engine integration: 26/27; M17 is reserved for the signed external-readback gate.
- Evidence reports: 24/24.
- Manifest and G23 bundle: PASS and exact candidate-bound inventories.
- G23 and G24 remain NOT_PERFORMED until the external authority chain completes.
- Certification remains NOT_CERTIFIED until the exact G23/M17/G24 evidence chain is independently verified.

A producer CI pass is not an independent audit. A test-generated RSA key is not a production trust root. The producer workflow must never receive the G23 or G24 private keys.

## Reproducible G23 validator distribution

The candidate repository now contains `tools/package_uf_g23_validator_distribution.py`. It builds a deterministic ZIP containing the standalone G23 readback validator, the G23 signing utility, the AWS KMS RSA signing adapter, and a machine-readable inventory with per-file SHA-256 values. The Python code uses the standard library; the KMS signing path additionally requires the AWS CLI and OpenSSL. It excludes candidate runtime code and all private keys. The archive is a transport package, not a trust anchor.

Build it from the exact reviewed source revision:

```sh
python UNIVERSAL_TECHNOLOGY_FACTORY/tools/package_uf_g23_validator_distribution.py \
  --root UNIVERSAL_TECHNOLOGY_FACTORY \
  --output /secure-output/uf-g23-validator-distribution.zip \
  --source-commit <40_HEX_SOURCE_COMMIT>
sha256sum /secure-output/uf-g23-validator-distribution.zip
```

The archive inventory binds all three source files to the exact `source_commit`; the evaluator must verify that it matches the reviewed commit. The builder prints the archive SHA-256, size, inventory SHA-256 and the mandatory `REQUIRES_OUT_OF_BAND_SHA256_PIN` status. The independent G23 authority must inspect the source, reproduce the archive, compare the digest through an authenticated channel, and pin that digest outside the candidate repository before relying on this distribution. A digest copied only from the candidate PR, its workflow, or its artifact metadata is not an independent trust decision. The G23 evaluator must record the pinned distribution digest and use it as `--validator-trust-root-sha`. The distribution builder itself is not the validator and its PASS does not establish trust.


## Producer-side real-bundle preflight

The producer workflow now runs `validate_uf_g23_release.py` against the actual manifest, 24 report files and generated ZIP bundle after building the validator distribution. It records a separate `uf-g23-producer-preflight-unattested` artifact. This catches path, inventory, byte-binding and validator-operability defects against real workflow output rather than fixtures alone.

This preflight is explicitly **not independent G23**: it executes code from the candidate workflow and uses the candidate-built distribution digest. It remains `UNATTESTED` and `NOT_CERTIFIED`. The external G23 evaluator must still reproduce the distribution, pin its digest out of band, independently obtain the candidate evidence, and rerun the validator in a separately controlled read-only environment before signing.


## Evidence acquisition and G23

1. Select the exact completed UF specification workflow run for the candidate commit under review. Do not mix evidence from different runs or commits.
2. Download the `uf-g23-independent-review-bundle` artifact from that run. Verify the downloaded ZIP SHA-256 against the artifact digest in the GitHub Actions artifact metadata before extraction.
3. Extract the ZIP into a clean, access-controlled directory. It must contain:
   - `uf-release-evidence-manifest.json`
   - `bundle-index.json`
   - `evidence-reports/` containing exactly the 24 canonical report files.
4. Verify the bundle-index self-hash, candidate commit, manifest digest, and 24 raw report hashes. The G23 validator independently repeats the critical raw-file checks against the manifest.
5. Obtain the reproducible validator distribution described above through a separately trusted channel. Do not rely only on a copy supplied by the candidate branch. Record the independently pinned distribution SHA-256 as the out-of-band validator trust-root value.
6. Run the G23 readback without checking out, importing or executing the candidate repository:

```sh
python validate_uf_g23_release.py \
  --manifest /readonly/uf-release-evidence-manifest.json \
  --evidence-root /readonly/evidence-reports \
  --bundle-archive /readonly/uf-g23-independent-review-bundle.zip \
  --candidate-commit <40_HEX_CANDIDATE_COMMIT> \
  --evaluator-identity <DISTINCT_EXTERNAL_G23_EVALUATOR_ID> \
  --validator-trust-root-sha <64_HEX_PINNED_VALIDATOR_DISTRIBUTION_SHA> \
  --out /secure-output/uf-g23-readback.json
```

7. Review the exact candidate SHA, manifest digest, all 24 raw report hashes, product and engine matrices, 26 integration chains, replay evidence, security/isolation receipts, limitations and G23 output. A PASS readback remains `UNATTESTED`; it is not a G23 attestation until signed.
8. Use a G23 RSA private key held only by the independent evaluator in a protected keystore. The key file must be mode 0600 and must not be copied into Git, repository secrets, Actions artifacts, or the producer workflow. Sign the report and export only the public M17 trust store:

```sh
python sign_uf_g23_report.py \
  --report /secure-output/uf-g23-readback.json \
  --private-key /secure-keystore/uf-g23-private.pem \
  --key-id <G23_KEY_ID> \
  --signed-report-out /secure-output/uf-g23-readback-signed.json \
  --m17-trust-store-out /secure-output/m17-g23-trust-store.json
```

9. Preserve the signed report and public trust store in the controlled evidence vault. Never upload the G23 private key.

## M17 verification receipt

M17 verifies the signed G23 report using the G23 public key configured out-of-band. It does not issue a certificate; the maximum positive result is `ELIGIBLE_FOR_INDEPENDENT_REVIEW`.

Run the M17 verifier in the trusted UF runtime corresponding to the exact candidate:

```sh
python verify_uf_g23_with_m17.py \
  --g23-report /secure-input/uf-g23-readback-signed.json \
  --g23-trust-store /secure-input/m17-g23-trust-store.json \
  --out /secure-output/uf-m17-verification-receipt.json
```

The resulting receipt must state all of the following:
- engine `M17`;
- `ELIGIBLE_FOR_INDEPENDENT_REVIEW`;
- G23 report hash verified;
- G23 report signature verified;
- trusted G23 key ID matches the signed report;
- `certification_status=NOT_CERTIFIED`.

The raw receipt has only a self-hash. A self-hash does not prove who executed M17. After the M17 runtime has terminated and no longer has access to the G23 private key, the G23 evaluator must attest the receipt in a separate signing step using the same G23 identity and key:

```sh
python attest_uf_m17_receipt.py \
  --g23-report /secure-input/uf-g23-readback-signed.json \
  --g23-trust-store /secure-input/m17-g23-trust-store.json \
  --m17-receipt /secure-input/uf-m17-verification-receipt.json \
  --manifest /secure-input/uf-release-evidence-manifest.json \
  --private-key /secure-keystore/uf-g23-private.pem \
  --out /secure-output/uf-m17-verification-receipt-attested.json
```

The attestor verifies the G23 signature, candidate/manifest binding, M17 input hash, M17 receipt self-hash and key correspondence before signing. Keep the G23 private key away from the M17 execution environment. G24 consumes only the G23-signed M17 attestation; it does not infer provenance from an unsigned receipt.

## G24 independent review and separate certification

G24 must be performed by a distinct certification authority. The G24 authority identity must differ from the G23 evaluator identity. Its signing key must also be cryptographically distinct from the G23 signing key; the tooling checks key IDs and public-key fingerprints.

1. The G24 authority independently obtains the signed G23 report, G23 public trust store, M17 receipt and raw release manifest from the controlled evidence vault.
2. Run the G24 review. It re-verifies the G23 RSA signature against the supplied G23 trust store, checks the report self-hash, compares the signed candidate SHA and raw manifest digest, validates the release-manifest self-hash, reconstructs the expected M17 input binding and validates the M17 receipt self-hash and decision:

```sh
python review_uf_g24_certification.py \
  --g23-report /secure-input/uf-g23-readback-signed.json \
  --g23-trust-store /secure-input/m17-g23-trust-store.json \
  --m17-attestation /secure-input/uf-m17-verification-receipt-attested.json \
  --manifest /secure-input/uf-release-evidence-manifest.json \
  --authority-identity <DISTINCT_G24_CERTIFICATION_AUTHORITY_ID> \
  --authority-scope UF_CANDIDATE_RELEASE \
  --out /secure-output/uf-g24-review.json
```

3. The review must return `review_status=PASS`, recommendation `CERTIFY_EXACT_CANDIDATE_SCOPE`, and `certification_status=NOT_CERTIFIED`. This is a review recommendation, not the certificate.
4. A separately controlled G24 authority signs that exact review with its own private RSA key. This key must not be the G23 private key and must remain outside the repository and all producer workflows:

```sh
python sign_uf_g24_certificate.py \
  --review /secure-output/uf-g24-review.json \
  --g23-report /secure-input/uf-g23-readback-signed.json \
  --g23-trust-store /secure-input/m17-g23-trust-store.json \
  --m17-attestation /secure-input/uf-m17-verification-receipt-attested.json \
  --manifest /secure-input/uf-release-evidence-manifest.json \
  --private-key /secure-keystore/uf-g24-private.pem \
  --key-id <G24_AUTHORITY_KEY_ID> \
  --certificate-out /secure-output/uf-g24-certificate.json \
  --trust-store-out /secure-output/uf-g24-public-trust-store.json
```

5. Export the G24 public trust store through an independently authenticated channel and calculate its digest. Do not trust the trust store merely because it accompanies the certificate:

```sh
sha256sum /secure-output/uf-g24-public-trust-store.json
```

The expected digest must be pinned by the relying party outside the certificate delivery channel. Verify the signed G24 certificate using that out-of-band pin, and pin the expected candidate and manifest:

```sh
python verify_uf_g24_certificate.py \
  --certificate /secure-output/uf-g24-certificate.json \
  --trust-store /secure-output/uf-g24-public-trust-store.json \
  --expected-trust-store-sha256 <64_HEX_OUT_OF_BAND_G24_TRUST_STORE_DIGEST> \
  --expected-candidate-commit <40_HEX_CANDIDATE_COMMIT> \
  --expected-manifest-sha256 <64_HEX_RAW_MANIFEST_SHA256> \
  --out /secure-output/uf-g24-verification.json
```

A valid signed G24 decision yields `certification_status=CERTIFIED` only for the named UF candidate release scope, exact commit and exact manifest digest. It does not authorize runtime activation, production deployment, external provider claims, or automatic certification propagation. The certificate, both signed reports, the M17 receipt and public trust stores must be retained together as the release evidence chain.

## Fail-closed rules

- Missing reports, non-canonical or duplicate-key JSON, a candidate SHA mismatch, raw evidence digest drift, incomplete product coverage, a missing integration chain, failed or skipped tests, a false M17 decision, an untrusted G23 key, an invalid RSA signature, or a mismatched receipt denies progression.
- G23 and G24 identities and RSA public-key fingerprints must be distinct.
- Never generate a test key and use it as a production G23 or G24 trust root.
- Never place any G23 or G24 private key in Git, repository variables, pull-request artifacts, or a producer job.
- Do not use M14 or M17 as a substitute for G23 or G24.
- Do not mutate canonical authority, activate the runtime, or propagate certification automatically.
- G23/G24 signatures and certificates are external release evidence; do not add their private material or secrets to the source repository.
- No C05 files or workflows are part of this procedure.


## Automated protected GitHub authority chain

The repository now includes `.github/workflows/uf-independent-certification.yml`. It is deliberately a privileged `workflow_run` workflow: GitHub only loads this trigger from the repository default branch. It must therefore be present on `main` before any producer completion can activate G23/M17/G24. A copy on a pull-request branch is testable source, not an active authority.

The workflow is fail-closed and uses four isolated jobs:

1. `g23-independent-readback` runs in protected environment `uf-g23-authority`. It downloads the exact producer run's G23 bundle, authenticates the GitHub artifact ZIP digest, safely extracts only the expected regular-file inventory, rebuilds the validator distribution from a separately pinned trusted source commit, verifies its out-of-band SHA-256 pin, performs read-only G23, and signs the report.
2. `m17-verify` checks out only the candidate commit and receives the signed G23 report plus public trust store. It has no protected environment and no G23/G24 private key. Its job is isolated from both signing jobs.
3. `g23-receipt-attestation` runs only after M17 terminates, in `uf-g23-authority`, and signs the exact M17 receipt with the G23 identity.
4. `g24-independent-certification` runs in separate protected environment `uf-g24-authority`. It revalidates the full chain, signs a scope-limited G24 certificate with a distinct key, checks the out-of-band G24 trust-store digest, and verifies the certificate before publishing the final evidence artifact.

### Required protected-environment and KMS configuration

The automated authority chain uses AWS KMS asymmetric RSA keys through GitHub OIDC. Private signing keys remain non-exportable inside KMS; no PEM private key is stored in GitHub, Actions secrets, variables, artifacts, or the repository. The workflow obtains short-lived AWS credentials only inside the corresponding G23 or G24 GitHub Environment execution boundary, with OIDC trust restricted to that exact environment subject.

Configure two distinct GitHub Actions environments as the execution boundaries for the two machine-verifiable authorities. Human reviewers are not a UF requirement and are not used as proxies for G23 or G24. The workflow calls `tools/verify_uf_github_authority_environments.py` before each authority signing phase and records that the exact G23 and G24 environment identities are present and distinct. The cryptographic separation is enforced by distinct AWS IAM roles, non-exportable KMS signing keys, authority identities, public-key fingerprints and independently pinned trust stores. Configure:

- `uf-g23-authority`: G23 execution boundary, dedicated evaluator identity, AWS IAM role and KMS key.
- `uf-g24-authority`: G24 execution boundary, distinct certification identity, AWS IAM role and distinct KMS key.

GitHub required-human-reviewer rules are optional administrative controls, not UF certification criteria. Do not treat a GitHub user or team reviewer as G23 or G24 authority evidence.

Create two distinct AWS KMS asymmetric keys. Each must use `KeyUsage=SIGN_VERIFY`, an RSA key spec of at least 2048 bits, and signing algorithm `RSASSA_PKCS1_V1_5_SHA_256`. The G23 and G24 public-key fingerprints must differ. Disable key export; do not create or retain an exportable private-key copy for this automated path.

Create separate IAM roles with web-identity trust restricted to this repository and the corresponding GitHub Environment subject:

- G23 role trust subject: `repo:Plomillo/luna-linux-bridge:environment:uf-g23-authority`.
- G24 role trust subject: `repo:Plomillo/luna-linux-bridge:environment:uf-g24-authority`.

The trust policy must use audience `sts.amazonaws.com`, issuer `https://token.actions.githubusercontent.com`, and the exact subject above. Do not allow branch-wide or repository-wide subjects for these signing roles. Give each role only `kms:DescribeKey`, `kms:GetPublicKey`, and `kms:Sign` on its own exact KMS key ARN. G23's role must not access the G24 key; G24's role must not access the G23 key.

Set only non-secret GitHub Environment variables:

**Environment `uf-g23-authority`:**
- `UF_AWS_REGION`
- `UF_G23_AWS_ROLE_ARN`
- `UF_G23_KMS_KEY_ARN`
- `UF_G23_KEY_ID`
- `UF_G23_EVALUATOR_ID`
- `UF_G23_VALIDATOR_SOURCE_COMMIT`
- `UF_G23_VALIDATOR_DISTRIBUTION_SHA256`
- `UF_G23_TRUST_STORE_SHA256`

**Environment `uf-g24-authority`:**
- `UF_AWS_REGION`
- `UF_G24_AWS_ROLE_ARN`
- `UF_G24_KMS_KEY_ARN`
- `UF_G24_KEY_ID`
- `UF_G24_AUTHORITY_ID`
- `UF_G24_VALIDATOR_SOURCE_COMMIT`
- `UF_G24_TRUST_STORE_SHA256`

### Reproducible AWS KMS authority provisioning

The repository also provides `security/uf-authority-kms-stack.template.json`, a CloudFormation stack for the AWS side of the automated route. It creates two separate RSA_2048 `SIGN_VERIFY` KMS keys, retained against accidental stack deletion/replacement, two aliases, and two IAM roles. Each role trusts only its matching GitHub Environment OIDC subject and receives only `kms:DescribeKey`, `kms:GetPublicKey`, and `kms:Sign` on its own key. The stack intentionally requires an existing GitHub OIDC provider ARN; it does not create a duplicate provider or guess a certificate thumbprint.

Run only from an AWS administrator session authorized to create IAM roles/policies and KMS keys. First verify the target account and that the OIDC provider exists with `sts.amazonaws.com` as a client audience:

```sh
aws sts get-caller-identity
aws iam list-open-id-connect-providers
```

Validate and deploy the stack, substituting the verified 12-digit account ID and region:

```sh
aws cloudformation validate-template \
  --template-body file://UNIVERSAL_TECHNOLOGY_FACTORY/security/uf-authority-kms-stack.template.json

aws cloudformation deploy \
  --template-file UNIVERSAL_TECHNOLOGY_FACTORY/security/uf-authority-kms-stack.template.json \
  --stack-name uf-independent-authorities \
  --region <AWS_REGION> \
  --parameter-overrides \
    OidcProviderArn=arn:aws:iam::<ACCOUNT_ID>:oidc-provider/token.actions.githubusercontent.com \
    GitHubOwner=Plomillo \
    GitHubRepository=luna-linux-bridge \
  --capabilities CAPABILITY_NAMED_IAM
```

Read the six stack outputs and map them to the protected environment variables: `G23RoleArn` → `UF_G23_AWS_ROLE_ARN`; `G23KmsKeyArn` → `UF_G23_KMS_KEY_ARN`; `G23KmsKeyId` → `UF_G23_KEY_ID`; and the corresponding G24 outputs to `UF_G24_AWS_ROLE_ARN`, `UF_G24_KMS_KEY_ARN`, and `UF_G24_KEY_ID`. Set `UF_AWS_REGION` in both environments. The stack does not create GitHub environments, variables, or trust-store pins.

Before enabling the chain, independently verify each role's trust policy and effective permissions, both KMS key descriptions (`KeySpec=RSA_2048`, `KeyUsage=SIGN_VERIFY`, `Enabled=true`), and distinct public-key fingerprints. Export each public trust store using `tools/export_uf_kms_public_trust_store.py`; authenticate its SHA-256 through a channel independent of GitHub and the repository, then set the corresponding `UF_G23_TRUST_STORE_SHA256` and `UF_G24_TRUST_STORE_SHA256`. Do not set the repository activation variable until GitHub environment policy, all required variables, AWS OIDC assumptions, key separation, and out-of-band pins have been verified.

Repository policy templates are provided at:
- `security/uf-g23-oidc-trust-policy.template.json`
- `security/uf-g24-oidc-trust-policy.template.json`
- `security/uf-g23-kms-signing-permissions.template.json`
- `security/uf-g24-kms-signing-permissions.template.json`

Replace only the documented account/key ARN placeholders before creating the two roles and attaching each role's matching single-key permission policy. Create each key as a KMS asymmetric RSA `SIGN_VERIFY` key (for example, `aws kms create-key --key-spec RSA_2048 --key-usage SIGN_VERIFY`). Create separate aliases and retain the returned key ARNs as environment variables. Do not enable key-material export.

After assuming each environment's OIDC role, export its public trust store and calculate the digest with:

```sh
python UNIVERSAL_TECHNOLOGY_FACTORY/tools/export_uf_kms_public_trust_store.py \
  --kms-key-id <KMS_KEY_ARN> \
  --key-id <AUTHORITY_KEY_ID> \
  --out /secure-output/uf-authority-public-trust-store.json
```

Authenticate the printed `trust_store_sha256` through an independent channel before setting `UF_G23_TRUST_STORE_SHA256` or `UF_G24_TRUST_STORE_SHA256`. The export contains only RSA public numbers.

The G23 and G24 source commits, key IDs, role ARNs, public trust-store SHA-256 pins and authority identities are public configuration, not credentials. Authenticate each public trust-store digest through a channel independent of this repository and the workflow artifact. The workflow rebuilds the G23 validator distribution from its pinned source commit and compares its digest before readback. G23 and G24 signing calls use short-lived OIDC credentials and the AWS KMS `Sign` API; no private-key bytes are written to the runner.

The G23 trust-store digest is checked immediately after the G23 signer exports the public RSA numbers. The G24 trust-store digest is checked after certificate signing and before final certificate verification. Pin both digests out of band before enabling the chain.

The standalone signer CLIs retain their `--private-key` mode for a separately controlled offline authority that owns its own keystore. The protected GitHub workflow must use `--kms-key-id`; never put a PEM key in an Actions secret or environment variable.

### Activation and configuration preflight

The privileged consumer has one additional repository-level activation switch: set the non-secret repository Actions variable `UF_INDEPENDENT_AUTHORITY_CHAIN_ENABLED` to the exact string `true` only after both distinct G23/G24 authority environments, all environment variables, AWS OIDC roles, KMS keys and out-of-band trust pins have been configured and independently checked. This variable is not a substitute for any of those controls.

Every eligible successful producer run on `main` also executes the unprivileged `authority-chain-preflight` job. It records only whether the repository activation switch is exactly `true`; it does not inspect environment existence, environment variables, AWS roles, KMS keys, or trust-store pins. Its artifact `uf-authority-chain-preflight` is diagnostic evidence and always records `certification_status=NOT_CERTIFIED`; it cannot authorize G23, M17 or G24. The G23 readback, G23 receipt-attestation, and G24 jobs each validate their own required non-secret environment variables inside their separately bound GitHub Environment before using the corresponding OIDC role. Missing or malformed values fail the relevant job closed. Environment policy evidence records the declared job/environment binding; it does not independently prove GitHub protection rules or AWS trust-policy configuration.

### Activation and acceptance boundary

The workflow is intentionally not activated by `pull_request` or `workflow_dispatch`. This prevents candidate-controlled workflow code from receiving protected authority credentials. After the workflow has been reviewed and admitted to the default branch, a successful producer run on `main` triggers the privileged chain. The candidate must therefore be a committed main-branch release, not a stale pull-request merge ref. G23 and G24 execute in separate environment-scoped OIDC contexts and sign with cryptographically distinct KMS keys. The workflow fails if artifacts are expired/missing, hashes differ, source pins are absent, the keys are not provisioned, M17 fails, authority identities/keys collide, or the G24 trust-store pin differs.

A successful G23/M17/G24 chain creates artifact `uf-g24-certified-release-chain` for the exact candidate commit and raw manifest digest. This certificate is scoped to that release only; it does not merge the PR, activate deployment, or mutate canonical authority. The producer manifest remains an immutable historical record of the pre-certification state. The signed G24 certificate is the separate terminal authority evidence; no automatic rewrite or propagation of the producer manifest is performed.

### PR validation

The PR-side regression test `tests/test_uf_independent_certification_workflow.py` checks the trigger, permission boundary, environment separation, M17 key isolation, post-M17 attestation order, and G24 verification chain. These tests validate the workflow contract as source. They do not prove protected environment configuration or execute the privileged workflow while it remains outside the default branch.
