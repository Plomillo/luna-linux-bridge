# UF bounded engine execution adapters

## Scope of this implementation slice

`runtime/engine_execution.py` adds actual, deterministic, in-process execution for twenty-seven bounded engine operations:

- **M04 — Software manufacturing:** the planning processor assigns stable requirement IDs (`SWR-NNN`) and a requirement-to-verification matrix whose rows remain `NOT_VERIFIED`. The bounded engine adapter validates source bundles and syntax-compiles Python without executing it. The separate F02 product pipeline now requires the digest-pinned Docker acceptance runner for generated `unittest` execution and only packages after isolated PASS. Dependency resolution, external build backends, non-Python toolchains and complete requirement-level acceptance remain open.
- **M06 — AI manufacturing:** validates model configuration and verifies bounded base64-encoded model artifact bytes against SHA-256; it does not train or assess model quality.
- **M08 — Training and evaluation:** trains a bounded deterministic linear-regression model with gradient descent or computes accuracy, per-class precision/recall/F1 and a confusion matrix from supplied predictions; it does not train neural networks.
- **M16 — Packaging:** creates deterministic ZIP packages from bounded base64 file inputs, with fixed timestamps and a content manifest; packages remain unsigned.
- **M24 — Interoperability:** maps structured records using explicit field mappings and rejects missing fields or target collisions.
- **M05 — OS image construction and inspection:** in addition to bounded image signature inspection, `BUILD_NEWC_INITRAMFS` creates deterministic `newc` CPIO archives from bounded file/directory entries, requires a safe executable top-level `/init`, and emits a content manifest plus image hash. The generated archive is re-opened by the independent `newc` parser in tests. Kernel bootability remains unverified; no OS kernel or userspace is built by this operation.
- **M19 — Quantization:** performs symmetric signed-int8 quantization of supplied finite numeric tensors bounded to magnitude 1e100 and measures reconstruction error against a finite, non-negative, bounded caller-declared threshold.
- **M20 — Compression:** performs zlib lossless compression and verifies decompression round-trip integrity.
- **M21 — Pruning:** computes the root-reachable component set and reports unreachable components as pruning candidates; no files are removed and behavioral equivalence is not asserted.
- **M22 — Language engineering:** performs ordered-regex lexical analysis with bounded token rules and source offsets; potentially unsafe regex constructs are rejected.
- **M23 — Compiler engineering:** compiles a restricted arithmetic expression AST into a small stack instruction set and safely evaluates it with numeric/exponent bounds; calls and general Python syntax are rejected.
- **M25 — Image engineering:** inspects PNG/JPEG/PPM headers and can flip/rotate bounded P6 PPM pixel buffers; PNG/JPEG transformations remain unsupported.
- **M26 — Audio engineering:** validates the RIFF/WAVE envelope, declared RIFF length, chunk boundaries, PCM fmt fields, block alignment and frame payload length; computes duration/peak/RMS and can normalize peak amplitude while preserving PCM format.
- **M27 — Video engineering:** inspects MP4 top-level boxes and validates the WebM EBML header, DocType and Segment element; rejects truncated or inconsistent container boundaries; no video decoding or rendering is performed.
- **M01 — Semantic interpretation:** preserves lexical candidates and upstream `CLASSIFY_EMBEDDING`, and adds `TRAIN_DISTRIBUTIONAL_ENCODER` plus `CLASSIFY_TEXT`. Training uses deterministic corpus-bounded skip-gram negative sampling, explicit TRAIN/VALIDATION splits, source manifests and a SHA-256-addressed model artifact. Inference verifies canonical artifact bytes, performs local text-to-vector encoding, and classifies intent/family with cosine thresholds and OOV accounting. This is a domain-trained word-level distributional model, not a pretrained transformer or general LLM; quality depends on corpus coverage, reported validation metrics are artifact-declared and not independently recomputed at each inference, and training provenance remains unattested.
- **M02 — Architecture and planning:** decomposes objective clauses into work items and explicit constraint gates, and records deliverables, acceptance criteria, verification methods, dependencies, risks and milestones. It reports missing plan elements instead of inferring them; criteria remain `NOT_VERIFIED` and execution is never authorized by M02.
- **M07 — Agent manufacturing:** evaluates requested tools against an explicit allowlist and denylist, with default-deny behavior; it never invokes tools.
- **M11 — Integration:** checks declared component interface/version requirements and reports unsatisfied contracts.
- **M12 — Diagnosis:** scans bounded supplied log lines for known failure signatures; root cause remains unconfirmed and no repair is applied.
- **M13 — Optimization:** compares matching finite non-negative baseline/candidate metrics against a declared regression budget; it does not optimize artifacts.
- **M15 — Security:** emits heuristic threat candidates from asset descriptions and trust boundaries; security review remains mandatory.
- **M18 — Observability:** retains bounded event aggregation and adds `VERIFY_OPERATIONAL_LEDGER`, which verifies the orchestrator's append-only per-workspace SHA-256 event chain, event order, mission/authorization binding, duration distributions and incomplete/failed pipeline traces. The orchestrator records `started`, `functional_completed`, `readback_validated` and `integrity_validated` events and seals the ledger into workspace integrity evidence. Alerts are emitted as deterministic findings in the report; no external notification service is invoked.
- **M03 — Dependency management:** validates dependency identifiers and graph structure, rejects unknown/duplicate/cyclic dependencies, resolves capabilities only through declared transitive dependency ancestry and can separately execute an explicitly authorized DAG of registered built-in engines. It transfers only JSON-Pointer outputs from completed ancestors, checks all required capabilities before execution, records per-node receipts and aborts downstream work on the first failed node. It does not execute arbitrary components, shell commands or network actions.
- **M10 — Compilation and execution:** compiles up to 32 bounded Python source files into hash-based CPython bytecode artifacts. It rejects unsafe relative paths, caps each file at 64 KiB and total input at 512 KiB, reports syntax diagnostics, and discards all partial artifacts on failure. Compilation does not import or execute the resulting bytecode; artifacts are CPython-version-specific.
- **M09 — Data and knowledge:** validates up to 10,000 JSON records against a deliberately bounded JSON Schema subset (types, required properties, properties, additionalProperties=false, enum, string length, array length, object property count and numeric bounds).
- **M14 — Testing and validation:** evaluates a complete acceptance-criterion matrix. Every criterion must have exactly one PASS/FAIL result, bounded UTF-8 evidence content (maximum 1 MB per result), and a SHA-256 digest that is recomputed and matched against that content. Missing results fail closed.
- **M17 — Evidence and certification:** checks claim-to-evidence coverage, recomputes every supplied UTF-8 evidence-content SHA-256 (maximum 1 MB per item), validates the complete independent-readback report and its canonical SHA-256, then verifies an RSA PKCS#1 v1.5/SHA-256 signature against the out-of-band `UF_M17_TRUSTED_RSA_KEYS` trust store. Complete evidence with a trusted signature can become eligible for independent review; M17 never certifies the product.

## M17 external report attestation

M17 does not trust a public key supplied in the mission payload or report. The verifier reads a JSON trust store from the execution environment variable `UF_M17_TRUSTED_RSA_KEYS`. Its shape is a mapping from key IDs to RSA public parameters:

```json
{
  "independent-validator-2026": {
    "n": "<lowercase-or-uppercase-hex-RSA-modulus>",
    "e": 65537
  }
}
```

The modulus must be an odd integer of 2048–8192 bits. The report must include exactly `report_signature` with `algorithm=RSA-PKCS1v1_5-SHA256`, a trusted `key_id` and base64 signature bytes. The signature covers canonical JSON for the complete report with only `report_signature` removed; this includes `report_sha256`. The private key must remain outside the UF runtime and outside untrusted pull-request execution. The independent readback process does not sign its own report. Without an out-of-band trust store and a valid signature, M17 denies eligibility.

Provision trust keys through protected runtime configuration, not repository payloads, mission files or PR-controlled inputs. Key custody, rotation/revocation, signer separation and external review are operational responsibilities and remain required before certification. RSA verification proves that the signature matches the configured public key; it does not establish semantic correctness or organizational independence by itself.

## M17 external report attestation

M17 does not trust a public key supplied in the mission payload or report. The verifier reads a JSON trust store from `UF_M17_TRUSTED_RSA_KEYS`, mapping key IDs to RSA public parameters (`n` as hexadecimal modulus and `e` as integer exponent). The modulus must be odd and 2048–8192 bits. The report must declare `attestation_status=ATTESTED` and contain `report_signature` with `algorithm=RSA-PKCS1v1_5-SHA256`, a trusted `key_id` and base64 signature bytes. The signature covers canonical JSON for the complete report with only `report_signature` removed, including `report_sha256`.

The internal readback process deliberately emits `attestation_status=UNATTESTED` and never signs its own report. A separately controlled signer may use `tools/attest_independent_report.py` after reviewing the report:

```bash
python UNIVERSAL_TECHNOLOGY_FACTORY/tools/attest_independent_report.py \
  --report workspace/evidence/independent-validation-report.json \
  --private-key /secure/attestation/private.pem \
  --key-id independent-validator-2026
```

Keep the private key outside the UF runtime and outside untrusted pull-request execution. Provision the matching public key through protected runtime configuration, never through mission payloads or repository-controlled input. Key custody, rotation/revocation, signer separation and external review remain operational gates. A valid signature proves correspondence with the configured key, not semantic correctness or organizational independence by itself.

## Authorization and safety boundary

Every call requires an explicit authorization object with `approved=true`, a matching `mission_id`, an explicit engine allowlist and a bounded `authorization_id`. Authorization is scoped to one mission and one or more named engines.

The engine adapters are bounded built-in Python operations only. M10 parses and compiles caller-supplied source but never imports or executes it. M07 only evaluates policy; it never invokes tools. M04's engine adapter builds a source manifest and compile-checks Python; the separate F02 product pipeline invokes test code only through the digest-pinned Docker acceptance runner; M06 only verifies supplied model artifacts; M08 only evaluates supplied predictions; M16 creates unsigned ZIP packages; M24 maps records using explicit field mappings. M05 inspects image signatures only; M19 quantizes numeric tensors; M20 compresses bytes losslessly; M21 prunes unreachable graph nodes; M22 tokenizes with regex rules; M23 compiles/evaluates a restricted arithmetic language; M25 inspects image headers; M26 analyzes PCM WAV; M27 inspects MP4/WebM container structure. M12 only triages supplied logs; it never repairs. M13 only compares metrics; it never optimizes. M15 produces heuristic candidates, not a security assessment. M18 verifies both supplied telemetry and the live orchestration ledger. No adapter invokes a shell, spawns subprocesses, installs dependencies, accesses a network, modifies a workspace or issues a product certificate. Unsupported engine execution is rejected. These adapters are not a secure sandbox for arbitrary workloads and do not claim operating-system-level isolation.

## Command-line entry point

The same adapter registry is reachable through the factory CLI. Supply separate JSON files for the operation payload and the explicit authorization:

```bash
python UNIVERSAL_TECHNOLOGY_FACTORY/runtime/uf_factory.py execute-engine M19 UF-PROJ-9001 payload.json authorization.json --out receipt.json
```

The command fails closed on invalid JSON, missing approval, mission mismatch, or an engine absent from the authorization allowlist.

## API

```python
from UNIVERSAL_TECHNOLOGY_FACTORY.runtime.engine_execution import execute_engine

receipt = execute_engine(
    "M09",
    "UF-PROJ-9001",
    {"schema": {"type": "object"}, "records": [{"id": 1}]},
    {
        "approved": True,
        "mission_id": "UF-PROJ-9001",
        "engine_ids": ["M09"],
        "authorization_id": "CHANGE-CONTROL-0001",
    },
)
```

The returned receipt binds the input hash, authorization identity, engine, mission and structured result with SHA-256. A receipt is execution evidence, not independent validation or certification.

## Verification

Run:

```bash
python -m unittest UNIVERSAL_TECHNOLOGY_FACTORY.tests.test_engine_execution -v
```

The tests cover dependency resolution, unknown/cyclic dependency rejection, Python bytecode compilation and syntax/path/size failures, successful and failed data validation, bounded input size, invalid schemas, non-finite JSON, missing acceptance evidence, evidence-gate behavior, authorization mismatch and unsupported execution paths.

## M04-M27 planning evidence extensions

The deterministic processors for M04-M27 now add a canonical input-bound work order and materialize each declared `stages` entry as a stable `STG-NNN` record with source path, sequence, `NOT_STARTED`, and `execution_authorized=false`. This makes the planned sequence inspectable without implying that a stage ran.

Additional engine-specific records:
- M04: `SWR-NNN` software requirement-to-verification traceability.
- M05: `PLAT-NNN` platform target records, still unvalidated.
- M08: `EVAL-NNN` evaluation criteria, still unevaluated.
- M11: declared dependency edges, rejecting unknown dependencies and cycles.
- M14: `AC-NNN` acceptance criteria with empty evidence references and `NOT_VERIFIED`.
- M15: `THR-NNN` threat records, still unassessed.
- M17: `CLM-NNN` claims with no invented evidence and `EVIDENCE_REQUIRED`.

These are traceability and planning improvements. They do not certify specialized operations, execute stage plans, or replace independent acceptance.

### Additional bounded execution hardening

- **M05:** deterministic newc initramfs construction from supplied files/directories; safe paths, explicit modes, executable top-level /init, manifest and SHA-256; independent readback parser test. Bootability remains unverified.
- **M06:** model artifact names must be unique safe relative paths; traversal and absolute names are rejected before integrity acceptance.
- **M07:** requested/allowed/denied tool lists and individual names have explicit bounds; default-deny semantics remain unchanged and no tools are invoked.
- **M13:** metric regression checks now accept explicit per-metric direction (lower_is_better or higher_is_better); unspecified metrics retain the legacy lower-is-better default. Unknown metric names and invalid directions fail closed.

## F02 isolated product acceptance bridge (M04)

The authorized F02 `VERIFY_PYTHON_PRODUCT` path now calls `runtime/isolated_acceptance.py` directly. Host-side work is limited to path/manifest checks, UTF-8 source reads and syntax compilation; product test modules are not executed on the host. Docker must have the exact `UF_ACCEPTANCE_SANDBOX_IMAGE` digest reference preloaded. The runner uses `--pull=never`, invokes unittest with an explicit `/workspace/src` import root, and binds the immutable image reference, policy controls, bounded output hashes and test count into the F02 receipt. If Docker, the image, the policy, test discovery or a passing test result is unavailable, the pipeline aborts and does not publish the product ZIP. This does not provision third-party dependencies or establish resistance to daemon/runtime/kernel compromise, and it does not certify UF.

## M01 local distributional encoder (TRAIN_DISTRIBUTIONAL_ENCODER / CLASSIFY_TEXT)

The M01 execution adapter now has a complete in-process training and inference path in `runtime/semantic_encoder.py`, using the Python standard library only:

1. `TRAIN_DISTRIBUTIONAL_ENCODER` accepts labeled records with `sample_id`, text, intent, family and an explicit `TRAIN` or `VALIDATION` split. It bounds corpus size, token count, vocabulary, embedding dimension, context window, epochs and negative samples; trains skip-gram negative-sampling word vectors with a deterministic seed; builds intent/family prototypes from TRAIN samples; and computes held-out accuracy/coverage metrics without training on VALIDATION text.
2. The output contains a canonical JSON model artifact, base64 transport, SHA-256 digest, corpus manifest digest, revision descriptor, prototype source hashes and held-out validation results. The artifact is capped at 1.3 MB.
3. `CLASSIFY_TEXT` requires the artifact bytes and matching SHA-256. It rejects noncanonical/duplicate-key JSON, malformed vectors and invalid model structure, encodes the request locally, and delegates classification to the same cosine/threshold/margin path used by `CLASSIFY_EMBEDDING`. It reports known-token count and OOV ratio; an all-OOV request is always `UNCLASSIFIED`.

The model is domain-trained and corpus-specific. It is not a general-language model, it does not supply pretrained transformer semantics, and it does not infer trust from a digest. Validation metrics are preserved as artifact-declared evidence, not independently recomputed on every inference; the training record is hash-bound but not externally attested. Low-coverage or weak held-out quality must be treated as a rejection signal by the caller. M01 never authorizes downstream execution and remains `NOT_CERTIFIED`.

## M18 operational telemetry ledger

Every authorized `run_product_pipeline` call now creates a trace in `state/operational-telemetry.jsonl`. Each event binds sequence, UTC timestamp, trace ID, mission, operation, authorization ID, result, optional duration, bounded metadata, previous-event digest and its own SHA-256. Appends are serialized with an OS file lock, use append-only writes and fsync, reject symlinks, enforce byte/event bounds and verify the existing chain before extending it.

The lifecycle is ordered and validated: `pipeline.started` → `pipeline.functional_completed` → `pipeline.readback_validated` → `pipeline.integrity_validated`. M18 `VERIFY_OPERATIONAL_LEDGER` checks strict JSON, unique keys, canonical hashes, sequence continuity, timestamps, previous-hash links and invariant mission/operation/authorization identity. It reports complete, incomplete and failed traces, duration percentiles and alert records for interrupted/failed pipelines. A failure stays failed even if later readback and workspace-integrity steps themselves pass.

The orchestrator appends the ledger before final workspace sealing, verifies the trace is complete, then reseals and revalidates the ledger as a workspace artifact. The orchestrator receipt binds ledger path and SHA-256 plus trace counts and alerts. The log is local to the workspace; it does not yet export to a remote metrics backend or send external notifications. It stores metadata/digests rather than raw application logs. A hash chain detects mutation relative to the retained head but is not an external signature, WORM guarantee or independent attestation.
