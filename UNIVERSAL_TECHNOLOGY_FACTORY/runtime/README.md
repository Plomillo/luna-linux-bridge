# UF runtime V1 — mission intake, planning and project scaffolding

This is the first executable control-plane slice of the Universal Technology Factory. It validates a mission request, selects relevant engines/domains/contracts and emits a content-hashed plan. It can also create a new, isolated project workspace containing the validated mission, plan, manifest and acceptance checklist. It does **not** execute arbitrary project code or claim product certification.

## Requirements

- Python 3.10+
- Standard library only

## Generate a plan

From the repository root:

\`\`\`bash
python UNIVERSAL_TECHNOLOGY_FACTORY/runtime/uf_factory.py plan \\
  UNIVERSAL_TECHNOLOGY_FACTORY/examples/multimedia_mission.json \\
  --out build/uf-plan.json
\`\`\`

Manufacture an initial Python CLI product (family F02):

```bash
python UNIVERSAL_TECHNOLOGY_FACTORY/runtime/uf_factory.py manufacture-python \
  UNIVERSAL_TECHNOLOGY_FACTORY/examples/python_software_mission.json \
  --workspace-root workspaces
```

This adapter generates a Python package, CLI and module entry point, `pyproject.toml`, generated metadata smoke test, manifest and README. It accepts only a new F02 manufacture mission. The generated code is not executed by the manufacturing command; execution and certification remain locked.

Create a project workspace (the destination must not already exist):

```bash
python UNIVERSAL_TECHNOLOGY_FACTORY/runtime/uf_factory.py scaffold \
  UNIVERSAL_TECHNOLOGY_FACTORY/examples/multimedia_mission.json \
  --workspace-root workspaces
```

This creates `workspaces/UF-PROJ-0001/` with `mission.json`, `plan.json`, `project.manifest.json` and `README.md`. Creation is staged and finalized with a same-filesystem rename; an existing project is never overwritten. The manifest starts at `SPECIFIED`, with execution locked and certification `NOT_APPLICABLE`.

Verify integrity and the execution lock:

\`\`\`bash
python UNIVERSAL_TECHNOLOGY_FACTORY/runtime/uf_factory.py verify build/uf-plan.json
\`\`\`

## Mission contract

Required fields: \`mission_id\` (UF-PROJ-NNNN), \`title\`, \`objective\`, \`operation\`, \`product_families\`, \`knowledge_domains\`, and non-empty \`acceptance_criteria\`. Repair, optimize, refine and integrate additionally require a versioned \`source_artifact\`.

## Safety properties

- Unknown IDs, missing requirements and malformed input fail closed.
- Engine selection is deterministic for the same mission.
- Plans are SHA-256 integrity checked.
- Planning and scaffolding never grant execution authority.
- Workspace creation refuses collisions and derives its directory name only from the validated mission ID.
- A failed scaffold is cleaned up; it does not silently overwrite an existing project.
- Certification remains \`NOT_APPLICABLE\` until later evidence and independent validation stages exist.

## Current boundary

This runtime implements mission validation, planning, project scaffolding and the first concrete F02 Python software manufacturing adapter, not the 27 engine implementations. It is the initial operational control plane and workspace bootstrapper. Actual product manufacturing, execution adapters, resource scheduling, checkpoints/rollback and independent certification remain subsequent implementation milestones.


## F06 data/knowledge manufacturing adapter

Run:

```bash
python UNIVERSAL_TECHNOLOGY_FACTORY/runtime/uf_factory.py manufacture-data UNIVERSAL_TECHNOLOGY_FACTORY/examples/data_knowledge_mission.json --workspace-root workspaces
```

The F06 adapter generates a JSON Schema record template, an empty dataset, a Python record validator, and validator tests. It rejects missions outside the F06 manufacturing scope. It does not infer domain-specific fields, execute generated code, ingest external data, or certify the product.


## Family-specific starter manufacturing — F01, F03–F05, F07–F14

Run:

```bash
python UNIVERSAL_TECHNOLOGY_FACTORY/runtime/uf_factory.py manufacture-template \\
  UNIVERSAL_TECHNOLOGY_FACTORY/examples/family_template_mission.json \\
  --workspace-root workspaces
```

This adapter creates a typed starter package for OS, AI, agents, chatbots, programming languages, infrastructure, security, documentary products, automation, composite products, specialized hardware and multimedia. It emits family-specific specification artifacts and SHA-256 records. These are structured starting points, not complete implementations: family-specific engineering, external toolchains, execution, verification and certification remain gated. F02 and F06 retain their dedicated adapters.


## Seal and validate a generated workspace

After a manufacturing adapter creates the project:

```bash
python UNIVERSAL_TECHNOLOGY_FACTORY/runtime/uf_factory.py seal-workspace workspaces/UF-PROJ-0020
python UNIVERSAL_TECHNOLOGY_FACTORY/runtime/uf_factory.py validate-workspace workspaces/UF-PROJ-0020
```

Sealing records SHA-256 for the mission, plan, README and generated files. Validation checks the mission/plan binding, plan hash, execution lock, required core artifacts and every recorded file hash. It writes `evidence/workspace-validation.json`. This is non-executing integrity validation only; it is not product testing, independent validation or certification.

## Authorized F02 verification pipeline

For an authorized F02 workspace, compile-check the Python source without executing it on the host, run the generated `unittest` suite in the digest-pinned Docker acceptance runner, and create the deterministic ZIP only after an isolated PASS:

```bash
export UF_ACCEPTANCE_SANDBOX_IMAGE='registry.example/uf/python@sha256:<64-hex-digest>'
python UNIVERSAL_TECHNOLOGY_FACTORY/runtime/uf_factory.py verify-python-product workspaces/UF-PROJ-0001 authorization.json --timeout 30
```

The image must already be present locally under the exact digest reference. The runner uses `--pull=never`; no mutable tag or implicit image download is accepted.

Authorization JSON must bind the exact mission and operation:

```json
{"approved":true,"mission_id":"UF-PROJ-0001","operation":"VERIFY_PYTHON_PRODUCT","authorization_id":"AUTH-EXAMPLE"}
```

The pipeline writes `artifacts/python-product.zip` and `evidence/python-pipeline-receipt.json`. Python syntax compilation runs without executing source; the product test suite runs only in `UF-DOCKER-ACCEPTANCE-V1` with network disabled, read-only rootfs/workspace, all Linux capabilities dropped, non-root UID/GID, no-new-privileges and bounded CPU/memory/PIDs/output/time. The receipt binds the immutable image reference, isolation controls, stdout/stderr digests and test count. Missing Docker, missing digest-pinned image, failed tests or incomplete isolation controls abort the pipeline; there is no host fallback and no package is published after failed acceptance. The boundary does not prove resistance to Docker daemon/container-runtime or host-kernel compromise. No third-party dependencies are installed or resolved. This is product acceptance evidence, not independent validation or certification.

## Authorized F06 dataset ingestion

The F06 data/knowledge adapter now has an executable ingestion route backed by bounded engine M09:

```bash
python UNIVERSAL_TECHNOLOGY_FACTORY/runtime/uf_factory.py ingest-data \
  workspaces/UF-PROJ-0060 records.json authorization.json
```

Authorization must bind the exact mission, operation and M09 allowlist:

```json
{"approved":true,"mission_id":"UF-PROJ-0060","operation":"INGEST_DATASET","engine_ids":["M09"],"authorization_id":"DATA-AUTH-001"}
```

The workspace schema is `schemas/record.schema.json`. Input must be a UTF-8 JSON array with at most 10,000 records and 2 MB. Duplicate object keys and non-standard numeric constants are rejected. The pipeline records the source/schema hashes and the M09 execution receipt. It atomically publishes canonical `artifacts/records.json` only when every record validates; a failed validation writes a failure receipt and does not publish or overwrite the dataset. Schema validation does not establish semantic correctness, data provenance, representativeness or privacy compliance.

## Authorized F03 linear-regression training

An F03 starter workspace can execute a bounded M08 regression-training pipeline:

```bash
python UNIVERSAL_TECHNOLOGY_FACTORY/runtime/uf_factory.py train-model \
  workspaces/UF-PROJ-0030 training-dataset.json authorization.json
```

Dataset JSON contract:

```json
{
  "training_data": [{"features":[0.0],"target":1.0},{"features":[1.0],"target":3.0}],
  "validation_data": [{"features":[2.0],"target":5.0}],
  "epochs": 200,
  "learning_rate": 0.03
}
```

Authorization is mission-scoped to operation `TRAIN_LINEAR_REGRESSION` and engine allowlist `["M08"]`. Training and validation rows must be disjoint, feature widths consistent, values finite and bounded, and the dataset must remain within the engine's row/iteration limits. The output is `artifacts/linear-regression-model.json` plus `evidence/model-training-receipt.json`, with training and holdout MSE and SHA-256 binding. This supports bounded full-batch linear regression only. Holdout metrics are recorded without automatic quality approval or certification.

## Authorized F14 image and audio processing

The F14 multimedia starter supports two concrete local media operations:

```bash
python UNIVERSAL_TECHNOLOGY_FACTORY/runtime/uf_factory.py transform-image \
  workspaces/UF-PROJ-0014 input.ppm flip_horizontal image-auth.json

python UNIVERSAL_TECHNOLOGY_FACTORY/runtime/uf_factory.py normalize-audio \
  workspaces/UF-PROJ-0014 input.wav 0.95 audio-auth.json
```

The image operation requires `TRANSFORM_IMAGE` plus engine allowlist `["M25"]`, and transforms binary P6 PPM pixels (horizontal/vertical flip or 90-degree clockwise rotation). The audio operation requires `NORMALIZE_AUDIO` plus `["M26"]`, normalizes uncompressed PCM WAV peak amplitude, then re-inspects the produced WAV with M26. Both create real files under `artifacts/media/` and SHA-256 evidence under `evidence/`. PNG/JPEG are not transformed, video is not rendered/transcoded, and audio peak normalization is not loudness mastering or perceptual-quality assurance.

## Integrated product-pipeline orchestration

The `run-pipeline` command coordinates one implemented family operation from a project workspace:

```bash
# F02: execute generated tests and package software
python UNIVERSAL_TECHNOLOGY_FACTORY/runtime/uf_factory.py run-pipeline \
  workspaces/UF-PROJ-0001 VERIFY_PYTHON_PRODUCT f02-auth.json

# F06: ingest and validate a data file
python UNIVERSAL_TECHNOLOGY_FACTORY/runtime/uf_factory.py run-pipeline \
  workspaces/UF-PROJ-0060 INGEST_DATASET f06-auth.json --input records.json

# F03: train and holdout-evaluate linear regression
python UNIVERSAL_TECHNOLOGY_FACTORY/runtime/uf_factory.py run-pipeline \
  workspaces/UF-PROJ-0030 TRAIN_LINEAR_REGRESSION f03-auth.json --input training-dataset.json

# F14: transform an image
python UNIVERSAL_TECHNOLOGY_FACTORY/runtime/uf_factory.py run-pipeline \
  workspaces/UF-PROJ-0014 TRANSFORM_IMAGE image-auth.json --input image.ppm --parameter flip_horizontal
```

For audio use operation `NORMALIZE_AUDIO`, `--input sound.wav` and `--parameter 0.95`.

The orchestrator verifies mission/plan/manifest binding before execution, dispatches only the operation implemented for that product family, records the generated functional evidence, updates the project manifest with output hashes and pipeline history, seals the workspace, and runs the non-executing workspace integrity validator. It emits `evidence/orchestrator-receipt.json`. The overall result is FAIL when functional validation fails even if workspace hashes are intact. The coordinator does not promote certification state.

## F07 arithmetic-language toolchain

The implemented F07 slice accepts a JSON program and runs lexical analysis (M22) plus restricted arithmetic bytecode compilation/evaluation (M23):

```bash
python UNIVERSAL_TECHNOLOGY_FACTORY/runtime/uf_factory.py run-pipeline \
  workspaces/UF-PROJ-0007 COMPILE_EVALUATE_PROGRAM language-auth.json \
  --input program.json
```

Program shape:

```json
{"variables":{"base":3},"expressions":["base + 2 * 4","(base ** 2) - 1"]}
```

The authorization must bind operation `COMPILE_EVALUATE_PROGRAM` and exact engine allowlist `["M22","M23"]`. Output: `artifacts/language/compiled-program.json` and `evidence/language-pipeline-receipt.json`. The toolchain implements only bounded arithmetic expressions, numeric bindings and the AST operations accepted by M23; it is not a general-purpose language/compiler.

## F09 static security scan and SARIF

Run a bounded static scan over a source directory from an F09 project:

```bash
python UNIVERSAL_TECHNOLOGY_FACTORY/runtime/uf_factory.py run-pipeline \
  workspaces/UF-PROJ-0009 STATIC_SECURITY_SCAN security-auth.json \
  --input ./source-tree
```

Authorization must bind operation `STATIC_SECURITY_SCAN` and exact M15 allowlist `["M15"]`. The scanner reads up to 200 supported files / 10 MB, rejects symbolic links, parses Python with AST and scans common configuration/source formats for credential patterns. It detects selected dynamic execution, process/shell execution, unsafe deserialization, direct network calls, syntax errors and likely hard-coded secrets. Secret content is not copied into the report; only the file/line and a digest are retained.

Outputs: `security/scan-results.sarif` (SARIF 2.1.0) and `evidence/security-scan-receipt.json`. A scan with findings is `REVIEW_REQUIRED`, not an accepted risk or successful security certification. This is bounded heuristic static screening, not comprehensive SAST/DAST, dependency, malware or secret-management assurance.

## F12 composite component integration

F12 can now compose a bounded component manifest, resolve dependencies (M03), verify exact interface versions (M11), and package the integration descriptor deterministically (M16):

```bash
python UNIVERSAL_TECHNOLOGY_FACTORY/runtime/uf_factory.py run-pipeline \
  workspaces/UF-PROJ-0012 INTEGRATE_COMPONENTS integration-auth.json \
  --input components.json
```

The specification has one `components` array. Each component has a safe `id`, optional `depends_on`, and interface maps `provides` / `requires` whose values are exact version strings. Authorization binds `INTEGRATE_COMPONENTS` and exact engine allowlist `["M03","M11","M16"]`. The resulting ZIP contains each component descriptor and `integration-manifest.json`. Cyclic/unknown dependencies or unsatisfied interface versions block packaging. This does not link executable binaries, deploy services or certify runtime compatibility.

## F04 deterministic agent workflow

F04 now runs declarative workflows through a default-deny M07 policy gate, M03 dependency ordering and a closed registry of built-in UF engine tools:

```bash
python UNIVERSAL_TECHNOLOGY_FACTORY/runtime/uf_factory.py run-pipeline \
  workspaces/UF-PROJ-0004 RUN_AGENT_WORKFLOW agent-auth.json \
  --input agent-workflow.json
```

The JSON workflow contains `tool_allowlist`, `denied_tools` and `steps`. Registered tools are `math.evaluate` (M23), `text.tokenize` (M22), `data.validate` (M09), `graph.resolve` (M03), `contract.check` (M11) and `logs.triage` (M12). Steps form a DAG; outputs can be referenced only from declared direct dependencies, using `{"$ref":"step_id.result_field"}`. Authorization must bind `RUN_AGENT_WORKFLOW` and the exact required engine allowlist (M03, M07 and the engines used by the declared tools).

Outputs: `artifacts/agent/agent-run.json` and `evidence/agent-run-receipt.json`. This is a deterministic tool-workflow runtime, not an LLM-driven autonomous agent. There are no external tools, shell commands, network calls, arbitrary code execution or deployment integrations.

## F05 deterministic chatbot session

Run a configured chatbot session through the F05 pipeline:

```bash
python UNIVERSAL_TECHNOLOGY_FACTORY/runtime/uf_factory.py run-pipeline \
  workspaces/UF-PROJ-0005 RUN_CHAT_SESSION chat-auth.json \
  --input conversation.json
```

The input file contains `bot` and `messages`. The bot uses literal phrase matching, configured responses, required slots and slot prompts. The only internal action is `chat.respond`, evaluated through M07 default-deny policy; exact authorization is mission-bound to M07. The runtime creates a JSON transcript/session artifact and evidence receipt. It has no LLM, embeddings, natural-language entity extraction, persistent database, external tool calls or generative responses.

## F10 structured document rendering

Render a structured document with citation-linkage validation and a reproducible ZIP:

```bash
python UNIVERSAL_TECHNOLOGY_FACTORY/runtime/uf_factory.py run-pipeline \
  workspaces/UF-PROJ-0010 RENDER_DOCUMENT document-auth.json \
  --input document.json
```

Input requires a title, language, ordered sections and source registry. Each section's citation IDs must resolve to declared source IDs; source URIs must be absolute HTTP(S). M09 validates the structural schema and M16 packages Markdown, HTML, source registry and output manifest. HTML body/title/headings are escaped; raw HTML is not interpreted. Outputs are written under `artifacts/document/` and evidence under `evidence/document-render-receipt.json`. The renderer supports structured plain text and simple hyphen lists, not full CommonMark, DOCX or PDF; source content is not fetched or verified.

## F08 pinned container topology

Generate an infrastructure package from a declarative services graph:

```bash
python UNIVERSAL_TECHNOLOGY_FACTORY/runtime/uf_factory.py run-pipeline \
  workspaces/UF-PROJ-0008 BUILD_CONTAINER_TOPOLOGY infra-auth.json \
  --input topology.json
```

Each service declares a unique ID, a container image pinned by `@sha256:`, dependencies, host/container ports, CPU millicores, memory MB, and provided/required interface versions. The input also declares aggregate CPU/memory budgets. M03 resolves dependency order, M11 checks exact interface versions, M15 performs heuristic threat screening, and M16 packages Compose YAML, topology and threat-screen artifacts. The pipeline blocks invalid images, duplicate host ports, budget overruns and incompatible interfaces. It writes a package under `artifacts/infrastructure/` and evidence receipt. M15's security review is always retained as `REVIEW_REQUIRED`. No image is pulled, no cluster is contacted and no infrastructure is provisioned.

## F13 hardware bill of materials

Generate a dependency-aware, costed BOM package:

```bash
python UNIVERSAL_TECHNOLOGY_FACTORY/runtime/uf_factory.py run-pipeline \
  workspaces/UF-PROJ-0013 CREATE_HARDWARE_BOM hardware-auth.json \
  --input hardware-bom.json
```

The input provides product name/revision, a USD budget and 1–256 component line items. Each line item includes reference, part number, manufacturer, description, quantity, unit cost, lead-time estimate, assembly dependencies and interface versions. M03 computes the assembly order, M11 checks exact interface versions, M15 screens third-party supply labels heuristically, and M16 packages the BOM CSV/JSON plus supply-chain screen. CSV formula-injection prefixes are neutralized. Output appears in `artifacts/hardware/`; evidence is recorded separately. The pipeline never purchases parts or validates electrical/mechanical/thermal safety.

## F11 event-driven automation

Process one supplied event using a mission-scoped, declarative automation DAG:

```bash
python UNIVERSAL_TECHNOLOGY_FACTORY/runtime/uf_factory.py run-pipeline \
  workspaces/UF-PROJ-0011 RUN_AUTOMATION automation-auth.json \
  --input automation-event.json
```

The workflow JSON contains one event, a tool allowlist/denylist and event-type rules. Rule conditions compare exact values at dot-separated event paths. Steps form a dependency DAG; inputs can bind event fields with `{"$event":"payload.path"}` and completed direct dependencies with `{"$ref":"step_id.output_field"}`. Supported internal actions: arithmetic evaluation (M23), JSON record validation (M09), telemetry aggregation (M18), schema mapping (M24) and zlib compression (M20). M07 enforces default-deny policy and M03 resolves order. Successful event IDs are recorded in a local workspace ledger; replays are skipped. This is a one-event local runner, not a webhook listener, scheduler, distributed queue or exactly-once cross-process service.

## F01 Linux newc initramfs construction

Build a deterministic newc initramfs from a user-supplied rootfs directory:

```bash
python UNIVERSAL_TECHNOLOGY_FACTORY/runtime/uf_factory.py run-pipeline \
  workspaces/UF-PROJ-0001 BUILD_INITRAMFS os-auth.json \
  --input ./rootfs
```

Authorization must bind `BUILD_INITRAMFS` and exact engine allowlist `["M05","M16"]`. The source rootfs must be outside the workspace and contain a top-level `init` that is either ELF or a script with a shebang. The builder includes regular files and directories only; symlinks and special files are rejected. It applies normalized root ownership, deterministic timestamps, safe modes, bounded entry/file/total sizes, newc alignment and a required trailer. The generated archive is parsed back, checked by M05 and included with its manifest in a verified M16 package.

Artifacts: `artifacts/os/initramfs.cpio`, `artifacts/os/initramfs-manifest.json`, `artifacts/os/os-build-package.zip`, and `evidence/os-initramfs-receipt.json`.

This is a real Linux initramfs payload, not a complete operating-system image. It does not include a kernel, resolve shared-library dependencies, install packages, build an EFI/ISO image or perform a QEMU/kernel boot test. The receipt explicitly keeps `bootability_verified=false`.

## Second-pass evidence validation

After each authorized family operation, `run-pipeline` now invokes `runtime/independent_validation.py` as a separate read-only verifier. It re-reads the persisted functional receipt, checks mission/operation/authorization binding and the receipt self-hash, rehashes every declared output, reopens generated ZIP files and verifies member paths, duplicates and CRCs, parses strict JSON outputs, and independently inspects newc CPIO headers/trailer. Its report is written to `evidence/independent-validation-report.json`.

The orchestrator also records every declared output (not just the primary ZIP) in the project manifest before sealing and workspace hash validation. Functional outcomes remain separate from evidence integrity: `REVIEW_REQUIRED` remains review-required, `FAIL` remains failure and a replayed event remains `DUPLICATE_SKIPPED`. The CLI returns success for a review gate or duplicate no-op, and a nonzero status for actual execution, evidence or integrity failure.

This is a second implementation/readback pass inside UF, not an external auditor or third-party attestation. It does not establish semantic product quality, factual accuracy, security assurance or certification.

## F06 dataset profiling and quality package

Run a schema-validated data profile for an F06 workspace:

```bash
python UNIVERSAL_TECHNOLOGY_FACTORY/runtime/uf_factory.py run-pipeline \
  workspaces/UF-PROJ-0006 PROFILE_DATASET data-profile-auth.json \
  --input ./records.json
```

The profile operation reads the project's `schemas/record.schema.json`, validates every record with M09, then calculates record/field counts, duplicate records, missing/null counts, type distributions, mixed-type flags, distinct counts, candidate keys, numeric min/max/mean and top-value fingerprints. Categorical values are represented by hashes in the profile; raw values remain in the normalized dataset artifact. M16 packages `dataset.json` and `dataset-profile.json`; output/evidence hashes are registered by the common orchestrator. Bounds: 1–10,000 object records and 2 MB input. This is descriptive profiling, not representativeness, fairness, causal or data-governance certification.

## F14 MP4 container metadata probe

Inspect a bounded MP4 file without decoding media samples:

```bash
python UNIVERSAL_TECHNOLOGY_FACTORY/runtime/uf_factory.py run-pipeline \
  workspaces/UF-PROJ-0014 PROBE_MP4_VIDEO mp4-auth.json \
  --input ./sample.mp4
```

The parser checks ISO-BMFF box boundaries, extended sizes, required `ftyp`, `moov`, `mdat`, movie/media headers, handler types, sample descriptions and sample-size table counts. It reports duration, track handlers, declared codec sample-entry tags and sample counts. M27 performs the bounded video-container preflight; the output is saved as `artifacts/media/mp4-probe.json` with evidence receipt. Maximum input is 100 MB. This operation reads declared metadata only; it does not decode/render frames, verify decoder compatibility, assess stream synchronization or validate perceptual quality. WebM/Matroska is not accepted by this MP4 parser.

## F03 binary logistic classifier

Train a binary logistic-regression model from a fixed train/validation split:

```bash
python UNIVERSAL_TECHNOLOGY_FACTORY/runtime/uf_factory.py run-pipeline \
  workspaces/UF-PROJ-0030 TRAIN_LOGISTIC_CLASSIFIER classifier-auth.json \
  --input binary-dataset.json
```

The input contains `training_features`, `training_targets`, `validation_features` and `validation_targets`. Targets must be 0/1 and both classes must occur in each split. The runtime runs deterministic batch gradient descent with a fixed learning rate and L2 regularization, then computes holdout accuracy, precision, recall, F1 and confusion matrix. It packages the JSON model through M16 and records SHA-256 evidence. Limits: 2 MB input, 5000 train rows, 2000 validation rows and 64 numeric features. No feature scaling, categorical encoding, neural networks, GPU training or external framework is claimed.

## F03 binary logistic classifier

```bash
python UNIVERSAL_TECHNOLOGY_FACTORY/runtime/uf_factory.py run-pipeline \
  workspaces/UF-PROJ-0030 TRAIN_LOGISTIC_CLASSIFIER classifier-auth.json \
  --input binary-dataset.json
```

The JSON dataset must contain `training_features`, `training_targets`, `validation_features` and `validation_targets`, with optional `max_epochs` (1–5000). Targets are binary 0/1 and both classes must occur in each split. The bounded CPU trainer uses deterministic batch gradient descent with L2 regularization and evaluates the separate holdout set. Outputs are `artifacts/ai/logistic-model.json` and `artifacts/ai/logistic-model-package.zip`; the package is generated and verified by M16. Limits: 2 MB input, 5000 training rows, 2000 validation rows and 64 numeric features. No automatic feature scaling, categorical encoding, multiclass model, neural network, GPU training or serving endpoint is claimed.

## F14 MP4 structural inspection

```bash
python UNIVERSAL_TECHNOLOGY_FACTORY/runtime/uf_factory.py run-pipeline \
  workspaces/UF-PROJ-0014 PROBE_MP4_VIDEO mp4-auth.json \
  --input ./sample.mp4
```

The MP4 parser validates top-level and nested ISO-BMFF box boundaries, movie/media headers, timing-table/sample-count consistency, handlers, sample-entry codec tags and sample-size table bounds. It emits `artifacts/media/mp4-probe.json` and a hash-bound evidence receipt. Maximum input: 100 MB; 1–32 tracks. Metadata inspection only: no frame decoding, rendering, transcoding, audio/video synchronization analysis, or codec conformance claim.

## Independent pipeline readback

After each registered family operation, orchestration reopens the persisted functional receipt and its declared output files with `runtime/independent_validation.py`. It verifies mission/operation authorization, receipt self-hash, output hashes/sizes, ZIP CRC and safe member paths, CPIO structure, strict JSON and SARIF 2.1.0 envelope. It emits `evidence/independent-validation-report.json`. This is an internal second implementation, not a third-party audit or semantic product certification.


### F01 script-interpreter preflight hardening

The initramfs builder parses a script `/init` shebang, enforces the Linux 256-byte interpreter-line bound, requires an absolute interpreter path, verifies that the interpreter is present as a regular rootfs file with an executable source mode, and preserves its executable bit in the archive. The manifest records the interpreter path. This closes the prior false-positive where a script with `#!/bin/sh` could pass despite `/bin/sh` being absent. It does not resolve the interpreter's own shared-library or runtime dependencies and does not establish bootability.


### F01 independent initramfs interpreter readback

The independent CPIO reader now reopens the persisted archive, verifies that top-level `/init` is a regular executable file, parses its shebang independently, and confirms that the named absolute interpreter is present as a regular executable archive member. It also rejects overlong/non-UTF-8 shebangs and unsafe interpreter paths. This second-pass check is independent of the builder's source-rootfs preflight; it still does not resolve ELF shared-library dependencies or prove kernel bootability.

### Restricted-container acceptance execution

`runtime/isolated_acceptance.py` provides a common execution boundary for Python acceptance suites. It refuses to fall back to host execution and requires a pre-pulled image pinned by digest in the out-of-band environment variable `UF_ACCEPTANCE_SANDBOX_IMAGE`.

Controls applied to the container include `--network=none`, read-only root filesystem, read-only workspace bind mount, dropped Linux capabilities, `no-new-privileges`, unprivileged UID/GID 65534, PID/memory/CPU/file-size limits, a bounded noexec `/tmp` tmpfs, no forwarded environment variables, bounded wall-clock time and bounded captured output. The image is never pulled by the runner (`--pull=never`).

Use `run_acceptance_suite(workspace)` only from a host with a trusted, preloaded, digest-pinned test image. A missing Docker runtime or missing image configuration is a hard failure; the runner never executes tests directly on the host.

This is a constrained Docker execution boundary, not a proof against Docker daemon, container-runtime or host-kernel compromise. For hostile workloads, use rootless Docker or a disposable dedicated VM and keep signer credentials outside the test container. Acceptance PASS remains evidence for the executed suite only; it is not certification.

Run the same gate through the factory CLI after provisioning the digest-pinned image:

```bash
export UF_ACCEPTANCE_SANDBOX_IMAGE='registry.example/uf/python@sha256:<64-hex-digest>'
python UNIVERSAL_TECHNOLOGY_FACTORY/runtime/uf_factory.py isolated-acceptance workspaces/UF-PROJ-9001 --timeout 300
```

The command prints a JSON evidence record with the container policy, image digest, exit status, bounded stdout/stderr and their SHA-256 hashes. A non-PASS result returns exit code 3; missing isolation prerequisites return the factory's fail-closed error code.

### F01 ELF `/init` interpreter readback

The persisted newc second-pass reader now parses ELF32/ELF64 identification, byte order, ELF machine, program-header bounds and `PT_INTERP`. If a dynamic loader is declared, the reader requires its absolute safe path to resolve inside the same CPIO archive to a regular executable file. Static/no-`PT_INTERP` ELF images are distinguished from dynamically interpreted images.

This check does not yet resolve `DT_NEEDED` shared-library closure, RPATH/RUNPATH, symbol versions, kernel ABI compatibility or bootability. A passing interpreter check is not a successful boot test.

### F01 ELF dynamic dependency closure

The persisted newc reader extracts `DT_NEEDED`, `DT_RPATH` and `DT_RUNPATH` from bounded ELF dynamic tables, maps `DT_STRTAB` through a file-backed `PT_LOAD` segment, and recursively resolves required library basenames inside the archive. The closure includes `/init`, its `PT_INTERP` loader, and transitively required shared objects. Resolution is bounded to 512 ELF objects.

The current offline search policy uses object `RUNPATH` or `RPATH`, then `/lib`, `/lib64`, `/usr/lib` and `/usr/lib64` inside the archive. `$ORIGIN` is expanded relative to the containing object. Unsupported dynamic tokens, unsafe/empty search components and unresolved dependencies fail closed.

Scope limitation: this is a conservative archive-closure check, not a complete emulation of `ld.so`. It does not consult host `ld.so.cache`, environment variables, hardware-capability directories, linker namespaces, symbol-version compatibility, or arbitrary symlink chains; unsupported symlinked library layouts fail closed. A successful closure does not establish kernel ABI compatibility or bootability.

### M02 traceable delivery planning

M02 now accepts optional `deliverables`, `acceptance_criteria`, `verification_methods`, `dependencies`, `risks` and `milestones` in addition to the objective and constraints. It normalizes and bounds these lists, rejects duplicate normalized entries, and requires either one shared verification method or one method per acceptance criterion.

The result includes stable step, deliverable, criterion and constraint-gate IDs; explicit `NOT_VERIFIED` criterion states; a completeness vector; and `missing_plan_elements`. Missing inputs remain missing: M02 does not invent deliverables, acceptance evidence, risks or dependencies. `COMPLETE_DRAFT` means all plan fields were supplied, not that the plan is validated or authorized. `execution_authorized` remains false.

### Specialized engine work orders (M04-M27)

The deterministic planning adapters for M04-M27 append a canonical, input-bound `work_order` record to their declared output contract. The record carries a stable 24-character ID derived from the engine ID and canonical JSON SHA-256, the complete input digest, supplied field names, and declared output names. Key ordering does not change the digest. Any input change changes the work-order identity.

These records are planning evidence only: `SPECIFICATION_ONLY`, `execution_authorized=false`, `acceptance_status=NOT_VERIFIED`. They do not claim that a specialized operation ran, that acceptance passed, or that an engine is certified. M04 additionally maps each supplied software requirement to a stable `SWR-NNN` traceability record whose verification status remains `NOT_VERIFIED`.
