# UNIVERSAL TECHNOLOGY FACTORY (UF)

**UF · Arquitectura taxonómica y axiomatizada V1.0**

Estado: **BASE DE ESPECIFICACIÓN APROBADA · IMPLEMENTACIÓN EN CURSO**  
Rama de trabajo: `uf/axiomatic-foundation-v1`  
Ubicación: `UNIVERSAL_TECHNOLOGY_FACTORY/`

UF es una plataforma universal, interdisciplinaria, modular y extensible para la manufactura, ingeniería, investigación, transformación, creación, optimización, integración, reparación, validación y mantenimiento de productos tecnológicos y creativos.

No es una fábrica exclusivamente de software, inteligencia artificial o sistemas operativos. Su alcance comprende artefactos digitales, sistemas complejos, infraestructura, hardware especializado, productos documentales y contenidos multimedia.

## Parámetros de diseño aprobados

| Elemento | Cantidad / alcance |
|---|---:|
| Subsistemas raíz | 13 |
| Familias de productos | 14 |
| Motores especializados e interdisciplinarios | 27 |
| Dominios de conocimiento | 8 |
| Contratos universales | 12 |
| Modalidades del ciclo de vida | 5 |
| Cobertura lingüística inicial objetivo | 560 lenguajes |

Las 560 entradas son una meta de cobertura inicial basada en GitHub Linguist como referencia de partida. No significan que los 560 lenguajes estén implementados o plenamente soportados.

## Estado epistemológico y de implementación

La aprobación de esta arquitectura aprueba la base de especificación. No constituye evidencia de que los motores, herramientas, servicios o capacidades estén implementados, probados o certificados.

Cada capacidad deberá declarar su estado: propuesta, especificada, implementada, probada, validada, certificada u operativa.

## Documentos normativos

- [Especificación raíz](SPECIFICATION.md)
- [Axiomas](AXIOMS.md)
- [Taxonomía de productos](PRODUCT_TAXONOMY.md)
- [Registro de motores](ENGINE_REGISTRY.md)
- [Runtime de despacho M01–M27](ENGINE_RUNTIME.md)
- [Procesadores funcionales limitados M01–M27](ENGINE_PROCESSORS_M01_M03.md)
- [Dominios de conocimiento](KNOWLEDGE_DOMAINS.md)
- [Contratos universales](UNIVERSAL_CONTRACTS.md)
- [Ciclo de vida](LIFECYCLE.md)
- [Gobernanza y certificación](GOVERNANCE_AND_ASSURANCE.md)
- [Plan de implementación](IMPLEMENTATION_PLAN.md)
- [Registro de estado](STATUS.md)

## Principio de aislamiento

UF se desarrolla en este directorio como un proyecto arquitectónico independiente. Su presencia en el repositorio anfitrión no la convierte en subsistema de otros proyectos ni transfiere autoridad, identidad o dependencias desde ellos. No se modifican ni se sustituyen los artefactos preexistentes del repositorio.

## Regla de cambio

La arquitectura se amplía de forma explícita, versionada y trazable. No se permiten reasignaciones silenciosas de identificadores, sustituciones encubiertas, pérdida de procedencia ni certificación automática por herencia.

## Primera capacidad de manufactura de productos

UF incorpora un adaptador ejecutable inicial para manufacturar proyectos de software Python (familia F02). Genera un paquete instalable, CLI, punto de entrada de módulo, configuración de construcción, prueba smoke y manifiesto del producto:

```bash
python UNIVERSAL_TECHNOLOGY_FACTORY/runtime/uf_factory.py manufacture-python \
  UNIVERSAL_TECHNOLOGY_FACTORY/examples/python_software_mission.json \
  --workspace-root workspaces
```

Esta es la primera vertical de manufactura implementada; no representa soporte funcional de las 14 familias ni de los 27 motores.

## Runtime ejecutable inicial

UF incorpora ahora un primer plano de control ejecutable para validar solicitudes y producir planes de misión:

```bash
python UNIVERSAL_TECHNOLOGY_FACTORY/runtime/uf_factory.py plan \
  UNIVERSAL_TECHNOLOGY_FACTORY/examples/multimedia_mission.json \
  --out build/uf-plan.json
python UNIVERSAL_TECHNOLOGY_FACTORY/runtime/uf_factory.py verify build/uf-plan.json
```

El planificador valida identificadores y criterios de aceptación, selecciona motores y contratos pertinentes, genera una huella SHA-256 y mantiene bloqueada la ejecución. No ejecuta proyectos ni declara certificación. Véase [runtime V1](runtime/README.md). Los 27 motores disponen ahora de procesadores deterministas limitados que generan planes y especificaciones tipadas; la ejecución especializada, el aislamiento y la certificación permanecen pendientes.


## Adaptadores de arranque para las 14 familias

Además del fabricante Python F02 y del fabricante de datos/conocimiento F06, el runtime incorpora `manufacture-template` para F01, F03–F05 y F07–F14. Genera artefactos de ingeniería específicos por familia (por ejemplo, arquitectura de SO, model card de IA, especificación de agente, gramática de lenguaje, topología de infraestructura, modelo de amenazas, workflow, BOM de hardware y storyboard multimedia), registra sus hashes SHA-256 y conserva ejecución bloqueada.

Esto proporciona un punto de partida manufacturable y trazable para las 14 familias, no significa que las 14 clases de producto estén completas ni que los 27 motores dispongan de ejecución especializada completa. La implementación de cada producto requiere completar sus especificaciones, herramientas, construcción, pruebas y validación independiente.
## Bounded engine execution

All 27 engine IDs now have an authenticated bounded in-process execution adapter. Operations include dependency resolution, source validation and Python compilation, model-artifact integrity checks, prediction metrics, default-deny tool-policy evaluation, interface compatibility checks, log triage, regression comparisons, heuristic threat screening, telemetry aggregation, evidence gates, quantization, lossless compression, dependency-preserving pruning analysis, lexical analysis, restricted arithmetic compilation/evaluation, structured data mapping, deterministic ZIP packaging, and image/audio/video container inspection.

Execute one adapter with an explicit mission-scoped authorization file:

```bash
python UNIVERSAL_TECHNOLOGY_FACTORY/runtime/uf_factory.py execute-engine \
  M19 UF-PROJ-9001 payload.json authorization.json --out receipt.json
```

Every receipt binds the mission, engine, authorization and input hash. The adapters do not collectively constitute completed specialized product engines: OS construction/boot, general model training, agent tool invocation, automatic repair, general compiler backends, image transformation, audio editing, video rendering, secure workload isolation, product-level functional validation and certification remain distinct unfinished capabilities. See [ENGINE_EXECUTION.md](ENGINE_EXECUTION.md).

## Functional F06 data ingestion

F06 now includes a mission-authorized ingestion pipeline backed by M09. It accepts bounded local JSON datasets, validates each record against the workspace JSON Schema subset, rejects duplicate JSON keys and non-standard numeric values, and atomically publishes canonical data only on an all-records PASS. Invalid datasets produce a failure receipt without publishing records. See [runtime instructions](runtime/README.md). This is schema validation, not semantic data assurance or certification.

## Functional F03 model-training pipeline

F03 now supports mission-authorized bounded linear-regression training via M08, a disjoint holdout evaluation, deterministic model artifact output and a SHA-256 evidence receipt. The pipeline rejects holdout leakage, malformed feature dimensions and invalid numeric data. It does not claim neural-network training, GPU support, generalized model serving, or automatic quality approval. See [runtime instructions](runtime/README.md).

## Functional F14 image/audio operations

F14 now performs real P6 PPM pixel transforms through M25 and PCM WAV peak normalization through M26. Each operation requires a mission-bound, engine-scoped approval, validates the returned bytes/hash, writes an actual media artifact and emits a receipt. This is not a full multimedia suite: PNG/JPEG transformation, video rendering/transcoding, loudness mastering and perceptual quality assurance are not implemented.

## Integrated product orchestration

UF now has a `run-pipeline` lifecycle coordinator for implemented F02, F03, F06 and F14 operations. It preflights mission/plan/manifest integrity, executes the family-specific authorized operation, records product artifact hashes and execution history in the project manifest, seals the final workspace and validates its recorded SHA-256 set. A failure in functional validation remains a pipeline failure; integrity PASS cannot override it. The coordinator emits a single orchestration receipt and never certifies automatically.

## Functional F07 language toolchain

F07 now has a narrow but executable arithmetic-language path: M22 tokenizes source expressions and M23 compiles them to restricted bytecode and evaluates them against numeric bindings. The pipeline generates a compiled-program artifact and evidence; it rejects unsupported syntax and does not run arbitrary code. This does not represent a general-purpose language, compiler backend or runtime.

## Functional F09 static security scanning

F09 now provides a bounded static scanner producing SARIF 2.1.0 and a hash-bound evidence receipt. It uses Python AST checks and secret-pattern screening on supported source/configuration files and invokes M15 for a heuristic trust-boundary pre-screen. Findings preserve a `REVIEW_REQUIRED` state; UF does not accept the risk or certify security automatically. The tool is not a complete SAST/DAST or dependency scanner.

## Functional F12 composite integration

F12 now resolves declared component dependencies through M03, checks exact-version interface requirements through M11, and builds a deterministic ZIP containing component descriptors and a resolved integration manifest through M16. Unresolved dependencies or interface incompatibilities block package publication. This is descriptor-level integration, not binary linking, executable service deployment, runtime acceptance or certification.

## Functional F04 deterministic agent workflows

F04 now supports declarative multi-step workflows using a closed registry of six in-process UF engine tools. M07 evaluates a default-deny tool policy, M03 resolves step order, and declared step dependencies support constrained output references. Only tools explicitly allowlisted and authorized for the mission can run. This is not an LLM-driven autonomous agent and cannot invoke external tools, shell, network or arbitrary code.

## Functional F05 deterministic chatbot

F05 now has a runnable finite-intent chatbot with phrase matching, slot collection, follow-up prompts, fallback responses and a default-deny M07 policy gate around its internal response action. The session transcript is emitted as a real artifact with hash-bound evidence. This is deterministic rule-based dialogue, not an LLM chatbot or general natural-language understanding system.

## Functional F10 document manufacturing

F10 now renders structured document inputs into Markdown and escaped HTML, validates section/source/citation relationships, and packages outputs plus source register and SHA-256 manifest through M16. Unresolved citations, invalid URIs or schema violations block publication. The scope is structured text output; it does not claim full Markdown/DOCX/PDF layout or factual source verification.

## Functional F08 infrastructure topology

F08 now creates a reproducible, digest-pinned Docker Compose topology and infrastructure package from a bounded services graph. It checks dependencies, exact interface contracts, host-port collisions and aggregate CPU/memory budgets. M15 heuristic security screening remains an explicit human-review gate. The pipeline does not pull images, provision cloud resources, deploy containers or certify infrastructure.

## Functional F13 hardware BOM manufacturing package

F13 now validates component references, quantities, unit costs, extended totals, budget ceiling, assembly dependencies and exact interface versions. It emits a CSV/JSON BOM and deterministic ZIP manufacturing package, with M15 supply-chain screening retained as a human review gate. This does not purchase, fabricate, assemble or physically certify hardware.

## Functional F11 event automation

F11 now evaluates a supplied event against exact-match rules, runs an authorized dependency DAG through five built-in UF engine actions, and records successful event IDs in a local replay ledger. M07 gates tools and M03 determines order; blocked and failed runs remain retryable. This does not provide a scheduler, external webhook listener, distributed queue or external side effects.

## F01 executable Linux initramfs manufacturing

The F01 vertical now creates a deterministic Linux `newc` initramfs from a supplied root filesystem. The builder requires an `/init` script or ELF, rejects symbolic links and special files, normalizes metadata, enforces resource bounds, validates its own CPIO structure, checks the format through M05 and verifies a packaged copy through M16.

Run it through the shared lifecycle coordinator:

```bash
python UNIVERSAL_TECHNOLOGY_FACTORY/runtime/uf_factory.py run-pipeline \
  workspaces/UF-PROJ-0001 BUILD_INITRAMFS os-auth.json --input ./rootfs
```

It emits `artifacts/os/initramfs.cpio`, a manifest and an evidence-bound package. This is a genuine initramfs payload, but it is not a complete bootable OS: the kernel is not included, dynamic dependencies are not resolved, no EFI/ISO is generated and no boot/QEMU test is claimed.

## Evidence readback and output sealing

The common `run-pipeline` coordinator validates the saved function receipt and every declared output in a separate read-only pass. It checks self-hashes, mission/authorization binding, ZIP CRC/member safety, strict JSON parsing and newc archive structure where applicable. All generated outputs are registered in the project manifest, sealed and checked by the workspace integrity validator. Review-required and idempotent duplicate outcomes are preserved rather than mislabeled as execution failures.

## Functional F06 dataset profiling

F06 now includes a second operation beyond ingestion: schema-validated dataset profiling with duplicate-record detection, missingness/null counts, type drift, cardinality, candidate-key heuristics, numeric summaries and privacy-preserving categorical fingerprints. M16 creates a reproducible dataset/profile package; the orchestrator records each output and verifies hashes and ZIP integrity. The profile is descriptive and does not constitute semantic quality, fairness or representativeness certification.

## Functional F14 MP4 inspection

F14 now has an MP4-specific ISO-BMFF structural probe that checks box sizes/offsets and extracts movie duration, track handlers, declared sample-entry codec tags and sample counts. M27 supplies the container preflight and a separate hash-bound report is generated. This is not video decoding, frame rendering or general transcoding; WebM is not handled by this MP4-specific parser.

## Functional F03 binary classifier

F03 now includes bounded binary logistic-regression training in addition to the linear-regression path. It trains deterministic batch gradient descent, evaluates a separate holdout split, emits classification metrics/confusion matrix, and packages the model plus evidence. This is a CPU-only baseline classifier; it does not imply deep learning, automatic feature engineering, GPU training or model serving.

## Additional executable pipelines and evidence assurance

- F03 binary logistic-regression training is available through `TRAIN_LOGISTIC_CLASSIFIER`. It produces a JSON model, a ZIP package verified through M16, holdout probabilities/predictions and accuracy, precision, recall, F1 and confusion-matrix evidence. This is a bounded CPU baseline, not a neural network or generalized model-serving stack.
- F14 MP4 structural inspection is available through `PROBE_MP4_VIDEO`. It validates ISO-BMFF box boundaries and selected movie/track/sample tables, reports declared codec tags and timing metadata, and emits hash-bound evidence. It does not decode or render video.
- Product orchestration now runs a second-pass readback validator over functional receipts and generated outputs, preserving functional FAIL/REVIEW_REQUIRED states while separately reporting artifact-integrity PASS. It does not imply semantic product correctness or certification.
