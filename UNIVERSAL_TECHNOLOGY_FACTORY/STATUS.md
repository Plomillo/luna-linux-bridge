# UF — Registro de estado

Fecha de inicio: 2026-11-28  
Versión de diseño: V1.0  
Rama: `uf/axiomatic-foundation-v1`

## Estado actual

| Componente | Estado |
|---|---|
| Base de diseño | APROBADA POR EL USUARIO |
| Especificación raíz | SPECIFIED |
| Registro de axiomas AX-UF-0001–0084 | SPECIFIED |
| Taxonomía F01–F14 | SPECIFIED |
| Motores M01–M27 | SPECIFIED |
| Dominios D01–D08 | SPECIFIED |
| Contratos C01–C12 | SPECIFIED |
| Modalidades O01–O05 | SPECIFIED |
| Procesadores deterministas limitados M01–M27 | IMPLEMENTED — 27/27; CI 55/55 PASS |
| Ejecución especializada completa M01–M27 | NOT IMPLEMENTED |
| Ejecución real de pipelines | IMPLEMENTED — 14 verticales por familia, con alcance acotado |\n| Segunda pasada de evidencia/artefactos | IMPLEMENTED — recibos, hashes, ZIP, JSON y CPIO |
| Certificación funcional de UF | **CERTIFIED — G23 + M17 + G24 keyless attestation verified on `main` commit `9ff3a30cdb369b821b839a1d40ebbe0997b063d5`** |

## Estado certificado y límites de alcance

**UF está CERTIFIED** mediante la cadena independiente G23 → M17 → G24, con attestations keyless verificadas y certificado G24 publicado para el candidato exacto en `main` (`9ff3a30cdb369b821b839a1d40ebbe0997b063d5`). La certificación valida la cadena de evidencia, readback, revisión independiente y certificado de release del alcance registrado; **no** declara terminadas ni certificadas universalmente todas las capacidades posibles de las 14 familias o los 27 motores. Las implementaciones siguen siendo acotadas y sus límites técnicos deben respetarse.

Los registros históricos de este archivo que muestran `NOT CERTIFIED`, “certification pending” o “branch not merged” describen estados anteriores a la certificación actual y no constituyen el estado vigente.

## Registro de cambios

- V1.0 — creación inicial de la especificación axiomatizada y estructura raíz.


## Manufactura de espacios de proyecto — V1.1

- Comando ejecutable: `runtime/uf_factory.py scaffold`.
- Entrada: misión validada con identificador estable `UF-PROJ-NNNN`.
- Salida: workspace nuevo con `mission.json`, `plan.json`, `project.manifest.json` y `README.md`.
- Estado inicial del producto: `SPECIFIED`; ejecución bloqueada; certificación `NOT_APPLICABLE`.
- Integridad operacional: creación por staging y renombrado atómico; rechaza colisiones y no sobrescribe proyectos existentes; limpia staging ante fallos.
- Pruebas añadidas: creación de artefactos, bloqueo de ejecución, protección contra sobrescritura y rechazo de traversal en el identificador.
- Límite: esto implementa admisión y bootstrap de proyectos; todavía no fabrica el producto final ni ejecuta los 27 motores.


## Primer adaptador de manufactura de productos — F02 Python

- Comando: `runtime/uf_factory.py manufacture-python`.
- Misión reproducible: `examples/python_software_mission.json`.
- Artefactos generados: paquete Python bajo `src/`, CLI, entry point `python -m`, `pyproject.toml`, prueba smoke, README y manifiesto.
- Adaptador: `python-software-v1`; restringido a misiones `manufacture` de la familia F02.
- El generador no ejecuta el código producido, no instala dependencias y no certifica el producto.
- Pruebas nuevas: generación de estructura/artefactos y rechazo de familias no soportadas.
- Alcance: primera vertical real de manufactura de software; no equivale a implementación de las 14 familias ni de los 27 motores.

## Evidencia de la primera validación

- GitHub Actions: `UF specification validation`.
- Ejecución: [46204222967](https://github.com/Plomillo/luna-linux-bridge/actions/runs/46204222967).
- Resultado: PASS.
- Validador estructural: PASS para 84 axiomas, 13 áreas raíz, 14 familias, 27 motores, 8 dominios, 12 contratos y 5 modalidades.
- Pruebas unitarias: 1 ejecutada, 1 aprobada.
- Alcance de esta evidencia: integridad documental y estructural de la especificación únicamente.
- Pull request de integración: [#206](https://github.com/Plomillo/luna-linux-bridge/pull/206), abierto como borrador.
- Rama: `uf/axiomatic-foundation-v1`.

La aprobación de estas comprobaciones no certifica los motores ni la operación funcional de UF.

## Capacidad auxiliar de diagnóstico y depuración — V1 inicial

- Herramienta: `tools/diagnose.py`.
- Documentación: `DEBUGGING_AND_REPAIR.md`.
- Pruebas: `tests/test_diagnose.py`.
- Función disponible: triage de logs de solo lectura para trazas Python, excepciones, fallos de pruebas, compilación/linker, OOM, dependencias ausentes, permisos, red y warnings.
- Salida: severidad, línea de evidencia, fingerprint, hipótesis y siguiente comprobación; admite reporte JSON.
- Seguridad: no ejecuta ni modifica el objetivo; no aplica reparaciones automáticas.
- Validación GitHub Actions: [46205241678](https://github.com/Plomillo/luna-linux-bridge/actions/runs/46205241678), PASS.
- Pruebas: 6 ejecutadas, 6 aprobadas.
- Límite: triage heurístico; la causa raíz, reproducción, reparación y certificación funcional siguen requiriendo etapas y adaptadores adicionales.


## Runtime ejecutable UF V1 — en validación

- Plano de control: `runtime/uf_factory.py`.
- Contrato de misión de entrada: `examples/multimedia_mission.json`.
- Funciones: validación fail-closed, selección de motores/dominios/contratos, generación de plan con SHA-256 y verificación de integridad.
- Seguridad: el planificador no ejecuta comandos ni proyectos; `execution_authorized=false`; certificación `NOT_APPLICABLE`.
- Pruebas: `tests/test_factory_runtime.py` (7 casos añadidos).
- Documentación: `runtime/README.md`.
- Estado de esta ampliación: validación CI PASS en [run 46205651613](https://github.com/Plomillo/luna-linux-bridge/actions/runs/46205651613); 13 pruebas aprobadas.
- Límite: primer plano de control operativo, no implementación funcional de los 27 motores ni certificación de productos.

La capacidad de diagnóstico es auxiliar y no constituye la fábrica. La ruta funcional prioritaria es admisión de misiones → planificación → workspace de proyecto → ejecución controlada → pruebas/evidencias → validación independiente → decisión de certificación.

## Validación de scaffolding y adaptador F02

- GitHub Actions: [run 46206705535](https://github.com/Plomillo/luna-linux-bridge/actions/runs/46206705535).
- Resultado: PASS; 16 pruebas ejecutadas, 16 aprobadas. Incluye creación de workspace, protección contra sobrescritura, rechazo de traversal y validación del adaptador de software Python.
- Esta ejecución corresponde al commit de scaffolding previo a incorporar el adaptador F02; la nueva suite ampliada queda pendiente de la ejecución CI posterior.


## Segundo adaptador de manufactura — F06 datos/conocimiento

- Comando: `runtime/uf_factory.py manufacture-data`.
- Misión reproducible: `examples/data_knowledge_mission.json`.
- Artefactos: JSON Schema de registros, dataset inicial vacío, validador Python y pruebas del validador.
- El adaptador rechaza familias distintas de F06 y no ejecuta código generado.
- Límite: esquema neutral; los campos de dominio, la ingestión real, la evaluación de calidad y la certificación siguen pendientes.


## Cobertura de adaptadores de arranque para las 14 familias

Se incorporó `manufacture-template` para las doce familias que no tenían adaptador dedicado:

- F01 sistemas operativos: arquitectura, plan de construcción y modelo de amenazas.
- F03 IA: model card, configuración de entrenamiento y plan de evaluación.
- F04 agentes: especificación del agente, herramientas y política.
- F05 chatbots: especificación conversacional, política de seguridad y casos de evaluación.
- F07 lenguajes: gramática EBNF inicial, semántica y plan de compilador.
- F08 infraestructura: topología, despliegue y controles de seguridad.
- F09 seguridad: alcance, modelo de amenazas y plan de verificación.
- F10 productos documentales: esquema, registro de fuentes y checklist editorial.
- F11 automatización: workflow, permisos y rollback.
- F12 productos compuestos: componentes, contratos y verificación.
- F13 hardware: requisitos, BOM y verificación.
- F14 multimedia: storyboard, registro de activos y especificación de render.

Los artefactos se registran en el manifiesto con SHA-256. El adaptador crea paquetes de arranque tipados; no afirma que un SO, modelo IA, agente, lenguaje, hardware o pieza multimedia esté terminado. La ingeniería específica, ejecución, pruebas de producto y certificación siguen siendo gates separados.


## Sellado e integridad de artefactos — V1

- Comandos: `seal-workspace` y `validate-workspace`.
- Sellado: registra SHA-256 de misión, plan, README y artefactos generados en el manifiesto.
- Validación: verifica correspondencia misión-plan, hash del plan, bloqueo de ejecución, presencia de artefactos esenciales e integridad de cada archivo sellado.
- Evidencia: `evidence/workspace-validation.json`, con alcance y limitaciones explícitas.
- Controles: rechaza enlaces simbólicos al sellar, rutas relativas inseguras, artefactos ausentes, hashes divergentes y planes no vinculados a la misión.
- La validación no ejecuta el producto, no evalúa criterios funcionales del dominio y no certifica.
- Pruebas añadidas: sellado y validación, detección de manipulación y rechazo de workspace no sellado. Ejecución CI posterior pendiente.


## Evidencia CI posterior a la ampliación de adaptadores y validación

- GitHub Actions: [run 46207801135](https://github.com/Plomillo/luna-linux-bridge/actions/runs/46207801135).
- Resultado: PASS.
- Validador de especificación: PASS.
- Suite completa: 25 pruebas ejecutadas, 25 aprobadas.
- Incluye cobertura de los doce adaptadores de arranque adicionales, sellado SHA-256, validación de workspace y detección de manipulación.
- Alcance: valida integridad de especificación y comportamiento de los adaptadores/control de workspace cubiertos por las pruebas; no certifica los 27 motores ni productos finales de todas las familias.


## Implementación de procesadores deterministas M01–M27 — V1 inicial

- Registro canónico: 27/27 contratos preservados.
- Procesadores: `runtime/engine_processors.py`, con una ruta de procesamiento limitada por cada ID M01–M27.
- Despacho: `runtime/engine_runtime.py`, con órdenes de trabajo hash-bound y autorización de ejecución bloqueada.
- Resultados: especificaciones, planes, matrices, inventarios y controles tipados; no ejecución especializada de productos.
- Controles: payload JSON de máximo 2 MB; rechazo de entradas no serializables; detección de dependencias desconocidas, duplicadas y cíclicas; orden topológico determinista; matriz M24 limitada a 4096 pares.
- Evidencia automatizada: GitHub Actions [UF specification validation #151](https://github.com/Plomillo/luna-linux-bridge/actions/runs/46209195892), PASS.
- Validador de especificación: PASS.
- Suite completa: 55 pruebas ejecutadas, 55 aprobadas.
- Commit validado: `6f03e2b21acf4d93fd6df062eee3d0ee92c8cf68`.
- PR: [#206](https://github.com/Plomillo/luna-linux-bridge/pull/206), abierta, draft, sin fusionar.
- Límite: estos procesadores no constituyen motores de ejecución especializados completos. Construcción de SO, entrenamiento de modelos, compilación, instalación, reparación, despliegue, render multimedia, aislamiento, validación funcional de productos y certificación siguen pendientes.

## Bounded execution tranche — M01, M02, M03, M04, M05, M06, M07, M08, M09, M10, M11, M12, M13, M14, M15, M16, M17, M18, M19, M20, M21, M22, M23, M24, M25, M26, M27

- Added `runtime/engine_execution.py` with actual deterministic in-process authenticated dependency graph resolution (M03), Python bytecode compilation without execution (M10), JSON record validation (M09), acceptance/evidence evaluation (M14), and claim/evidence gating (M17).
- Every call requires explicit approval scoped to a matching mission ID and engine allowlist; outputs include SHA-256-bound execution receipts.
- Safety boundary: built-in functions only; M05 validates image signatures but does not build/boot OS images; M19 quantizes tensors but does not quantize model weights; M20 performs zlib compression; M21 prunes graph nodes without equivalence proof; M22 tokenizes regex grammars; M23 executes only restricted arithmetic bytecode; M25 inspects image headers; M26 analyzes PCM WAV; M27 inspects MP4/WebM containers; M04 validates a source bundle and compile-checks Python without completing an application build; M06 verifies artifact hashes but does not train models; M08 evaluates predictions but does not train; M16 creates unsigned ZIP packages; M24 performs explicit field mapping; M07 policy evaluation does not invoke tools; M12 does not repair; M13 does not optimize; M15 threat matches are heuristic; M18 does not connect to live telemetry; M10 compiles but does not execute caller-supplied source. No subprocess, shell, package installation, network access, workspace mutation or product certification.
- Unsupported engine execution fails closed. No secure sandbox for arbitrary workloads is claimed.
- Tests: `tests/test_engine_execution.py` covers valid/invalid records, bounds, missing evidence, authorization failures and unsupported engines.
- Status: bounded execution adapters implemented for 27/27 engines; full specialized engine implementations remain pending still specification-processing-only. P05 remains OPEN; product validation and independent certification remain NOT IMPLEMENTED.


## Cobertura de ejecución acotada M01–M27 — 2026-11-29

- Adaptadores autenticados registrados: 27/27 en `runtime/engine_execution.py`.
- Despacho CLI: `runtime/uf_factory.py execute-engine`, con payload y autorización explícita por archivo, misión e ID de motor; emite recibo SHA-256.
- Pruebas CI: [UF specification validation run 46213248995](https://github.com/Plomillo/luna-linux-bridge/actions/runs/46213248995), PASS; 102 pruebas, 0 fallidas.
- Commit validado por esa ejecución: `14186a963f5a7d363c3cd5806a7c42771a16ad10`.
- Las modificaciones posteriores de integración CLI y documentación requieren su propia ejecución CI.
- Límite: 27/27 adaptadores de operaciones acotadas no equivalen a 27/27 motores especializados completos ni a certificación funcional de UF.

- Incremental domain operations added after run 46213248995: deterministic source ZIP creation (M04), bounded linear-regression training (M08), PPM pixel transforms (M25), and PCM WAV peak normalization (M26). These changes require CI revalidation.

- Validación de ampliación M04/M08/M25/M26: [UF specification validation run 46213515682](https://github.com/Plomillo/luna-linux-bridge/actions/runs/46213515682), PASS; 107 pruebas aprobadas, 0 fallidas. Commit: `a3d57cf9a7dd0e8bc60a563a24c19e1ae9f3cf6f`.

## F02 authorized build/test/package pipeline — implementation slice

- Added `runtime/software_pipeline.py`: Python source compile-check, generated unittest execution with bounded timeout, deterministic ZIP packaging, SHA-256 receipt and evidence record.
- CLI: `verify-python-product`, requires explicit authorization binding mission, operation and authorization ID.
- Fail-closed conditions: adapter mismatch, malformed authorization, missing directories, symlinks/path escapes, compile/test failures and timeout.
- Security boundary: Python isolated mode is not a sandbox; generated code can still access network/host resources. Only trusted code should be run. No independent certification is claimed.
- Automated tests added for successful pipeline, authorization rejection and wrong-family rejection. CI evidence pending.

## F06 authorized data ingestion — implementation slice

- Added `runtime/data_pipeline.py` and CLI `ingest-data`.
- Uses M09's bounded JSON schema validator with an exact mission-bound authorization allowlist.
- Strict UTF-8 JSON parsing rejects duplicate object keys and NaN/Infinity; source ceiling 2 MB / 10,000 records.
- Canonical dataset publication is atomic and occurs only when all records pass. Invalid records generate a failure receipt without publishing or overwriting the dataset.
- Receipt binds source SHA-256, schema SHA-256 and M09 execution receipt SHA-256.
- Added positive and negative tests for valid ingestion, invalid records, wrong mission/engine scope, duplicate keys and symlinked schema.
- CI validation pending for this tranche. Scope is local dataset schema validation; semantic quality, provenance, privacy review and certification remain outside this operation.

## F03 authorized model training and holdout evaluation — implementation slice

- Added `runtime/model_pipeline.py` and CLI `train-model`.
- Uses M08's actual bounded full-batch linear-regression trainer; computes holdout MSE using a disjoint validation split.
- Authorization binds project mission, `TRAIN_LINEAR_REGRESSION` and the exact M08 allowlist.
- Rejects overlapping training/validation rows, inconsistent feature widths, non-finite or excessive values, malformed splits and inputs beyond size/iteration bounds.
- Emits `artifacts/linear-regression-model.json` and `evidence/model-training-receipt.json`; receipts bind input, model and M08 execution hashes.
- Adds positive tests and negative tests for split leakage, authorization and validation dimensions.
- Scope: one transparent linear-regression algorithm. This is not general AI training, neural-network/GPU support, model registry, model quality approval or certification. CI validation pending.

## F14 image/audio processing — implementation slice

- Added `runtime/media_pipeline.py` with two real media operations and CLI commands `transform-image` and `normalize-audio`.
- M25: transforms P6 PPM pixel buffers (horizontal flip, vertical flip, 90° clockwise rotation), validates output SHA-256 and dimensions, and writes a real PPM artifact.
- M26: peak-normalizes PCM WAV, re-runs M26 inspection on the produced WAV, and records normalized peak, sample rate, channels and frame count.
- Authorization binds mission, exact operation and exact engine allowlist (M25 or M26).
- Added tests for pixel-order correctness, WAV post-transform peak measurement, cross-mission authorization rejection, unsupported transform and invalid WAV.
- Output writes reject symlinked ancestor directories and use temporary-file replacement.
- Scope limits: PNG/JPEG transformation, video render/transcode, loudness mastering and perceptual-quality scoring remain unimplemented. No independent validation or certification is claimed. CI validation pending.

## Cross-family product orchestration — implementation slice

- Added `runtime/orchestrator.py` and CLI `run-pipeline`.
- Preflight: validates mission contract, plan hash, plan-to-mission binding, manifest identity/family, execution lock and certification state.
- Dispatches only implemented, explicitly authorized operations for F02, F03, F06 and F14.
- Records the function receipt hash, artifact path/hash and pipeline history in `project.manifest.json`.
- Seals the resulting workspace and invokes non-executing hash validation after the functional operation.
- Produces `evidence/orchestrator-receipt.json`; returns FAIL if functional execution fails, even when workspace integrity passes.
- End-to-end tests cover successful F02 package/test/seal/validate and F06 rejected data with no dataset publication.
- Does not imply coverage of F01, F04–F05, F07–F13, full M01–M27 specialization, independent certification or automatic certification propagation. CI validation pending.

## F07 arithmetic-language toolchain — implementation slice

- Added `runtime/language_pipeline.py` for F07.
- M22 performs lexical analysis with bounded token definitions; M23 compiles accepted AST nodes into restricted arithmetic bytecode and evaluates expressions.
- Accepts bounded program JSON with numeric variables and 1–256 expressions; rejects calls and unsupported AST nodes, unrecognized tokens, invalid authorization and unsupported engine scope.
- Emits `artifacts/language/compiled-program.json` and SHA-256 evidence `evidence/language-pipeline-receipt.json`.
- Added direct positive/negative tests and an orchestrated end-to-end F07 test.
- Scope: arithmetic DSL only, not a general-purpose language/compiler or general program execution. CI validation pending.

## F09 static security scanning — implementation slice

- Added `runtime/security_pipeline.py`, integrated with `run-pipeline STATIC_SECURITY_SCAN`.
- Requires an F09 project and mission-scoped M15 authorization.
- Bounded scan: ≤200 supported files, ≤10 MB, rejects symbolic links and never executes or modifies scanned source.
- Python AST detections: dynamic execution, process/shell invocation, unsafe deserialization and direct network calls; selected config/text scans for likely hard-coded credentials.
- Secret contents are redacted from SARIF/evidence; the scan stores location and a digest only.
- Runs M15 heuristic trust-boundary/asset pre-screen and binds its execution receipt.
- Emits SARIF 2.1.0 at `security/scan-results.sarif` plus `evidence/security-scan-receipt.json`.
- Functional findings return `REVIEW_REQUIRED`; orchestrator preserves review-required state while still sealing and validating the workspace. This is not a complete SAST/DAST suite, risk acceptance, independent validation or security certification.
- Added clean-scan, finding/redaction, invalid authorization, symlink source and end-to-end orchestration tests. CI validation pending.

## F12 composite component integration — implementation slice

- Added `runtime/integration_pipeline.py`, wired into `run-pipeline INTEGRATE_COMPONENTS`.
- M03 resolves component dependency graph and deterministic topological order.
- M11 checks exact interface/version compatibility; any unsatisfied requirement blocks package publication.
- M16 creates deterministic ZIP containing component descriptors and resolved integration manifest; pipeline verifies member list, member bytes and ZIP SHA-256 before atomic publication.
- Requires exact mission-bound `INTEGRATE_COMPONENTS` authorization and `["M03","M11","M16"]` allowlist.
- Emits `artifacts/integration/integration-bundle.zip` and `evidence/integration-receipt.json`.
- Tests cover successful integration/package verification, incompatible interfaces, cycles, duplicate JSON keys, wrong authorization and orchestrated workspace sealing.
- Scope: component descriptor and contract integration only. No binary linking, deployment, runtime communication, rollback or certification is implemented.

## F04 policy-gated agent workflow runtime — implementation slice

- Added `runtime/agent_pipeline.py`, wired into `run-pipeline RUN_AGENT_WORKFLOW`.
- Fixed registry of six built-in tools: M22 tokenization, M23 arithmetic, M09 data validation, M03 graph resolution, M11 contract checks and M12 log triage.
- M07 evaluates default-deny allowlist/denylist before execution; M03 resolves the step DAG and rejects unknown dependencies/cycles.
- Step outputs can be referenced only from declared direct dependencies via typed `$ref` objects; unresolved references fail closed.
- Exact mission-bound authorization requires M03, M07 and the exact engine set for the requested tools.
- Emits a workflow artifact and hash-bound receipt; tool invocations remain inside the UF in-process engine registry.
- Tests cover multi-step execution/reference resolution, explicit deny, external tool rejection, authorization rejection and orchestrated sealing.
- Scope: deterministic declarative workflow runner, not LLM reasoning/autonomous agent, external integrations, shell/network execution or certification.

## F05 deterministic chatbot runtime — implementation slice

- Added `runtime/chatbot_pipeline.py`, wired into `run-pipeline RUN_CHAT_SESSION`.
- Implements bounded literal phrase matching, longest-match intent selection, ambiguity/fallback behavior, explicit required-slot collection and fixed response templates.
- Enforces slot-template consistency and scalar slot values; conversation input is bounded and strict JSON parsing rejects duplicate keys/non-standard numbers.
- M07 default-deny policy gates the only internal action `chat.respond`; external tools are not registered or callable.
- Emits `artifacts/chatbot/session.json` and `evidence/chat-session-receipt.json`.
- Tests cover intent resolution, missing-slot follow-up, fallback, default-deny block, malformed template/auth and orchestrated workspace sealing.
- Scope: deterministic finite-intent chatbot, not LLM, embeddings, semantic intent classification, entity extraction, persistent session store, external tools or generative output.

## F10 document rendering and packaging — implementation slice

- Added `runtime/document_pipeline.py`, wired into `run-pipeline RENDER_DOCUMENT`.
- M09 validates the structured document schema; custom gates validate section/source IDs, citation resolution, and absolute HTTP(S) source URIs.
- Generates Markdown and HTML; HTML output escapes all user-authored content and does not interpret raw HTML.
- M16 deterministically packages Markdown, HTML, cited source register and output manifest; package member content and SHA-256 are verified before output publication.
- Emits individual outputs under `artifacts/document/`, package ZIP, and `evidence/document-render-receipt.json`.
- Added tests for rendering/escaping/package contents/hash integrity, unresolved citation rejection, invalid URI, duplicate JSON keys, wrong engine authorization and end-to-end orchestration.
- Scope: structured plain text and simple hyphen bullet rendering; no full CommonMark, DOCX/PDF typesetting, source retrieval or factual accuracy certification.

## F08 container topology and resource-plan pipeline — implementation slice

- Added `runtime/infrastructure_pipeline.py`, wired into `run-pipeline BUILD_CONTAINER_TOPOLOGY`.
- Requires digest-pinned image references, unique service IDs and host ports, bounded port maps, CPU/memory per service and aggregate budgets.
- M03 resolves service DAG/topological order; M11 enforces exact interface-version compatibility; M15 records heuristic threat candidates; M16 produces and verifies a deterministic ZIP.
- Generates Compose YAML, topology descriptor and threat-screen artifact under `artifacts/infrastructure/`.
- Rejects incompatible interfaces, unpinned images, duplicate host-port/protocol assignments, invalid ports and CPU/memory budget overruns.
- Preserves M15 mandatory human review as `REVIEW_REQUIRED`; no automatic risk acceptance.
- Tests cover topology/package creation, interface rejection, unpinned images, port collision, resource budget overflow, wrong authorization and orchestration/sealing.
- Scope: topology/IaC descriptor generation only. No image pull, container start, cloud provisioning, deployment, runtime acceptance or certification.

## F13 hardware BOM and procurement-package pipeline — implementation slice

- Added `runtime/hardware_pipeline.py`, wired into `run-pipeline CREATE_HARDWARE_BOM`.
- Validates component references, manufacturer/part metadata, integer quantities, USD unit costs, lead-time estimates and aggregate budget with decimal arithmetic.
- M03 resolves assembly dependencies; M11 verifies exact declared interface versions; M15 screens third-party supplier assets; M16 creates and verifies a deterministic ZIP.
- Produces BOM CSV/JSON, supply-chain screen and ZIP under `artifacts/hardware/`.
- CSV cells beginning with formula-triggering characters are prefixed to mitigate spreadsheet formula injection.
- Rejects budget overrun, dependency cycles, unresolved interfaces, duplicate JSON keys and wrong authorization.
- Tests cover line totals and aggregate, assembly order, CSV injection mitigation, package member/hash verification, interface mismatch, budget overrun, cycle, duplicate keys, authorization and orchestrated sealing.
- M15 review remains mandatory `REVIEW_REQUIRED`; no automatic procurement risk acceptance.
- Scope: engineering BOM artifact only. Prices/lead times are user inputs; no supplier lookup, purchasing, fabrication, assembly, electrical/mechanical/thermal validation or certification is performed.

## F11 event automation runtime — implementation slice

- Added `runtime/automation_pipeline.py`, wired into `run-pipeline RUN_AUTOMATION`.
- Processes bounded JSON events against event-type rules and exact dot-path equality conditions; zero or ambiguous rule matches fail closed.
- Built-in action registry: M23 arithmetic, M09 data validation, M18 telemetry aggregation, M24 schema mapping, M20 zlib compression.
- M07 default-deny policy evaluates the selected rule's requested tools; M03 resolves step dependencies.
- Step parameters support typed `$event` and direct-dependency `$ref` references; no arbitrary command or external tool invocation.
- Successful event IDs are recorded in a workspace-local sequential replay ledger; replays are skipped. Failed/blocked runs are not marked processed and may be retried.
- Tests cover DAG execution/reference resolution, M07 deny and retry, no-rule rejection, wrong auth, duplicate JSON keys, duplicate-event skipping and orchestration/sealing.
- Scope: manual one-event local runner. No scheduler, webhook listener, distributed queue, cross-process exactly-once guarantee or external side effect integration.

## F01 — construcción reproducible de initramfs Linux

- Añadido `runtime/os_pipeline.py` y operación `BUILD_INITRAMFS` en `run-pipeline`.
- Construye un archivo real CPIO `newc` (070701) desde un rootfs externo al workspace.
- Requiere `/init` en forma de ELF o script con shebang; solo admite directorios y archivos regulares.
- Rechaza enlaces simbólicos, archivos especiales, rutas inseguras, exceso de entradas/tamaño y rootfs anidado o solapado con el workspace.
- Normaliza UID/GID, marcas de tiempo, modos y orden de entradas para reproducibilidad.
- Reparsea el CPIO generado, valida cabeceras, alineación, límites, rutas, duplicados y trailer; confirma formato mediante M05 y empaqueta/verifica copia mediante M16.
- Artefactos: `artifacts/os/initramfs.cpio`, `initramfs-manifest.json`, `os-build-package.zip`; evidencia `evidence/os-initramfs-receipt.json`.
- Pruebas: archivo y contenido, reproducibilidad byte a byte, ausencia de /init, symlink, autorización y orquestación con sellado.
- Límite: no incluye kernel, resolvedor de dependencias, construcción de EFI/ISO, arranque QEMU ni prueba de bootability. El recibo conserva `bootability_verified=false`.
- CI de esta nueva tranche pendiente.

## Segunda pasada de validación de evidencia — implementación transversal

- Añadido `runtime/independent_validation.py`, integrado en el orquestador común.
- Relee el recibo persistido, exige igualdad con el resultado funcional retornado, verifica SHA-256 canónico, misión, prefijo de operación y autorización exacta.
- Recorre todos los outputs declarados en `outputs` y `artifact`, comprueba rutas contenidas, tamaño y SHA-256.
- Reabre cada ZIP, valida CRC, nombres duplicados, traversal, enlaces/special entries y tamaño total expandido.
- Reparsea JSON con rechazo de claves duplicadas y constantes no finitas; comprueba contenedor SARIF 2.1.0.
- Revalida CPIO newc independientemente, incluyendo magic, cabeceras, nombres, tipos de archivo, tamaños, trailer e inclusión de `init`.
- El orquestador registra todos los outputs (no solo el ZIP principal) en `project.manifest.json`, luego sella y valida el workspace.
- Conserva separados el resultado funcional y el resultado de lectura de evidencias; `REVIEW_REQUIRED`, `FAIL`, `BLOCKED` y `DUPLICATE_SKIPPED` no se convierten en PASS funcional.
- Pruebas añadidas para detección de manipulación de salida/recibo, outputs múltiples y replay idempotente.
- Límite: verificador interno separado del productor, no auditor externo, no prueba semántica del producto ni certificación.
- Validación CI de esta tranche pendiente.

## F06 dataset quality profiling — implementation slice

- Added `runtime/data_profiling_pipeline.py`, wired into `run-pipeline PROFILE_DATASET`.
- Loads workspace record schema and validates the supplied JSON-object dataset with M09 under exact M09/M16 authorization.
- Computes row/field counts, duplicate-record count, missing/null counts, non-null distinct counts, type distributions, type drift, candidate-key heuristics, numeric min/max/mean and top-value frequency fingerprints.
- Raw top categorical values are not copied into the profile; only SHA-256 fingerprints/frequencies are emitted.
- M16 packages canonical dataset JSON plus profile; package members, content and hash are verified before publication.
- Outputs: `artifacts/data/dataset.json`, `dataset-profile.json`, `dataset-profile-package.zip`; evidence `evidence/dataset-profile-receipt.json`.
- Bounds: 1–100,000 records, 10 MB input, at most 256 fields. Duplicate keys and non-finite JSON values fail closed.
- Tests cover schema validation, numeric summaries, candidate key, categorical redaction, package integrity, invalid data, duplicate keys, wrong authorization and end-to-end orchestrator sealing.
- Scope: bounded single-file JSON profiling, not streaming/distributed ingestion, statistical representativeness/fairness or domain quality certification.
- CI validation pending.

## F14 MP4 structural probe — implementation slice

- Added `runtime/video_pipeline.py`, wired to `run-pipeline PROBE_MP4_VIDEO`.
- Requires exact mission authorization for M27; input bounded to 100 MB and must be a regular non-symlink file.
- Parses ISO-BMFF/MP4 box headers, 32-bit and extended 64-bit box sizes, container offsets and top-level box boundaries.
- Validates required `ftyp`, `moov`, `mdat`, unique movie/media headers, 1–32 tracks, nonzero timescales, handler types, sample descriptions and sample-size table dimensions.
- Emits declared movie duration, per-track media duration, handlers, sample-entry codec IDs, sample counts and container hashes.
- Artifact `artifacts/media/mp4-probe.json`, evidence `evidence/video-probe-receipt.json`; output is included in manifest, sealed and checked by the independent readback validator.
- Tests cover a minimal MP4 fixture, duration/track/codec/sample extraction, malformed/truncated box rejection and orchestrated validation/sealing.
- Scope: metadata inspection only. No decoding, rendering, audio/video synchronization, codec compatibility, WebM parser or perceptual quality evaluation.

## F03 binary logistic classification — implementation slice

- Added `runtime/classification_pipeline.py`, wired to `run-pipeline TRAIN_LOGISTIC_CLASSIFIER`.
- Requires an execution-locked F03 project and exact M08/M16 authorization.
- Trains L2-regularized binary logistic regression using deterministic batch gradient descent.
- Validates numeric finite feature matrices, stable feature dimensions, bounded train/validation rows and binary labels with both classes in each split.
- Computes holdout probabilities, predictions, accuracy, precision, recall, F1 and confusion matrix; records training log-loss and epoch count.
- M16 packages the JSON model; package member content and SHA-256 are verified before output publication.
- Outputs: `artifacts/ai/logistic-model.json`, `logistic-model-package.zip`; evidence `evidence/classifier-training-receipt.json`.
- Tests cover separable data/metrics, package integrity, non-binary labels, inconsistent dimensions, wrong authorization and end-to-end orchestration/readback.
- Scope: binary CPU classifier only; no feature scaling, categorical encoding, multiclass/multilabel model, neural network, GPU or model-serving deployment. CI pending.

## Functional pipeline tranche — F03, F14 and common evidence readback

- F03: added bounded binary logistic-regression training alongside the linear-regression path. The classifier uses deterministic batch gradient descent, L2 regularization, a separate validation split, binary classification metrics and a confusion matrix. M16 creates a deterministic ZIP model package; package content and hash are re-opened and checked.
- F14: added an ISO-BMFF/MP4 structural probe through M27. It checks bounded box structure, movie/media timing tables, track handlers, sample-entry tags and sample counts. It emits metadata and a hash-bound report; it does not decode or render video.
- Common orchestration: every supported product pipeline now performs a second-pass readback of its persisted functional receipt and declared output artifacts using `UF-INDEPENDENT-READBACK-V1`. The report is stored at `evidence/independent-validation-report.json`; mission/operation authorization is checked, receipt self-hashes are recomputed, and supported ZIP/CPIO/JSON/SARIF outputs are reopened.
- Corrected the final automation receipt digest so it is computed after the artifact descriptor is included and excludes the previous digest.
- Corrected pipeline execution-history artifact selection and MP4 timing fixture; classifier rejects numeric conversion overflow and enforces its configured epoch bound.
- CI evidence: [UF run 46220088494](https://github.com/Plomillo/luna-linux-bridge/actions/runs/46220088494), PASS; 183 tests passed; specification validator PASS, including the final cross-operation authorization-negative test. This tranche does not certify UF. External independent audit, complete specialized M01–M27 implementations, broader product acceptance and operational deployment remain separate gates.


## F01 initramfs interpreter preflight — V1.1

- Se corrigió una condición de falso positivo: un `/init` script podía aceptarse aunque el intérprete de su shebang no existiera dentro del rootfs.
- Ahora se valida la longitud máxima de la línea de intérprete, UTF-8, ruta absoluta segura, presencia del archivo, tipo regular y bit ejecutable del intérprete.
- El bit ejecutable del intérprete se conserva en el archivo newc y su ruta queda registrada en `initramfs-manifest.json`.
- Controles negativos: intérprete ausente e intérprete sin permisos de ejecución. Control positivo: intérprete presente, regular y ejecutable.
- GitHub Actions UF specification validation: [run 46222153235](https://github.com/Plomillo/luna-linux-bridge/actions/runs/46222153235), PASS; 185 pruebas aprobadas.
- Alcance: preflight del intérprete directo de scripts. No analiza dependencias transitivas, PT_INTERP/DT_NEEDED de ELF, kernel, módulos, init real ni arranque QEMU. `bootability_verified` permanece false.
- Código y pruebas en commits de la rama `uf/axiomatic-foundation-v1`; no se modificó C05 ni `main`.


## F01 — segunda pasada independiente del intérprete

- El lector independiente de CPIO vuelve a abrir el archivo persistido y verifica que `/init` sea un archivo regular ejecutable.
- Para scripts, analiza nuevamente el shebang y exige que el intérprete absoluto declarado exista dentro del CPIO como archivo regular y ejecutable.
- Rechaza intérpretes ausentes, no ejecutables, rutas inseguras, shebang no UTF-8 y líneas por encima del límite de 256 bytes.
- Se añadieron pruebas positivas y negativas para presencia, ausencia y permisos del intérprete, además del permiso ejecutable de `/init`.
- Esta verificación es una segunda lectura independiente del artefacto; no resuelve dependencias ELF/transitivas ni demuestra arranque del kernel. CI: GitHub Actions [run 46222867886](https://github.com/Plomillo/luna-linux-bridge/actions/runs/46222867886), ejecución #598, PASS (valida el commit de implementación/pruebas `0502429e5e86171b3402fee0a329836fb8915120`; los commits posteriores `6ec87af` y `bd56875` solo actualizan documentación).

## M17 — endurecimiento del gate de evidencia y revisión

- Se eliminó la aceptación de `independent_validation=true` como prueba suficiente. M17 exige el informe completo `UF-INDEPENDENT-READBACK-V1`.
- El informe debe corresponder a la misma misión, declarar lectura `PASS` y estado `NOT_CERTIFIED`, incluir recibo funcional y outputs comprobados, mantener coherente el recuento y verificar su SHA-256 canónico.
- La elegibilidad `ELIGIBLE_FOR_INDEPENDENT_REVIEW` exige evidencia no vacía para todas las claims y `functional_result=PASS`; resultados funcionales fallidos o evidencia incompleta quedan bloqueados.
- Se añadieron controles negativos para booleanos, misión cruzada, hash alterado, evidencia vacía y resultado funcional fallido.
- Se conserva la separación de autoridad: M17 no certifica. El hash propio del informe no autentica su origen ni sustituye una firma o auditoría externa.
- GitHub Actions `UF specification validation` [run 46223495460](https://github.com/Plomillo/luna-linux-bridge/actions/runs/46223495460), ejecución #627: PASS; validador de especificación PASS; 199 pruebas aprobadas.
- C05 no fue modificado. Sus workflows pueden ejecutarse automáticamente al sincronizar la PR; no forman parte de esta implementación.
- Estado global UF: NOT CERTIFIED. Persisten pendientes la ejecución especializada completa de M01–M27, toolchains controlados, pruebas de aceptación por producto, aislamiento operacional, rollback y revisión externa independiente.

## M17 — validación de esquema y confinamiento de rutas

- M17 exige `schema_version=1.0` y un alcance de validación declarado en el informe de lectura independiente.
- El recibo debe residir bajo `evidence/`; los outputs deben residir bajo `artifacts/`. Se rechazan rutas absolutas, traversal (`..`), separadores inversos y outputs duplicados.
- Cada output debe incluir `format_check`, tamaño no negativo y SHA-256 válido. El recuento debe coincidir exactamente con la lista.
- Añadidos controles negativos para traversal del recibo, traversal/duplicación de outputs y versión de esquema desconocida.
- Estos controles reducen ambigüedad y riesgo de referencias fuera del workspace; no autentican al emisor del informe. M17 sigue siendo un gate de expediente, no un certificador ni una autoridad de confianza externa.
- Código y pruebas en rama `uf/axiomatic-foundation-v1`; CI de esta tranche pendiente.
## M17 — autenticación criptográfica de procedencia (tranche RSA)

- M17 ya no considera suficiente el hash propio del informe: exige `attestation_status=ATTESTED` y una firma RSA PKCS#1 v1.5/SHA-256 verificable.
- La clave pública se obtiene exclusivamente del trust store externo `UF_M17_TRUSTED_RSA_KEYS`; no se acepta una clave proporcionada por el payload, misión o propio informe.
- Se validan identificador de clave, algoritmo exacto, codificación Base64, longitud de firma, módulo RSA impar de 2048–8192 bits y firma sobre JSON canónico que incluye `report_sha256`.
- El lector interno genera informes `UNATTESTED` y no firma su propia salida. Se añadió `tools/attest_independent_report.py` para que un servicio/operador separado revise, marque `ATTESTED`, recalcule el hash y firme con una clave privada fuera del runtime.
- Se añadieron pruebas para ausencia de trust store, firmante no confiable, algoritmo no soportado, estado no atestado y verificación RSA real con OpenSSL (incluida detección de manipulación).
- Límite: la verificación criptográfica aún depende de provisionamiento seguro, custodia/rotación/revocación de claves y separación real del servicio firmante. La utilidad de firma no convierte por sí sola al firmante en auditor independiente ni certifica UF.
- Estado CI de esta tranche: pendiente de completar la ejecución `UF specification validation` iniciada por sincronización de PR. No se declara PASS anticipadamente.
- C05 workflows y `main` no se modificaron.
- Estado UF: NOT CERTIFIED.

## M17 — atestación RSA y reparación de regresiones de readback

- Se incorporó el verificador RSA PKCS#1 v1.5/SHA-256 con trust store externo y el atestador separado `tools/attest_independent_report.py`.
- El lector interno conserva `UNATTESTED`; el firmante externo debe revisar, cambiar a `ATTESTED`, recalcular el hash y firmar. La prueba de integración usa OpenSSL para generar clave, firmar y verificar, y confirma que la manipulación invalida la firma.
- La suite UF volvió a PASS en GitHub Actions #724: 221 pruebas ejecutadas, 221 aprobadas; validador estructural PASS. Commit validado: `413fb12c1dab291e53ac9e6e932419e48e7c713a`. Incluye prueba de extremo a extremo: generación de clave RSA temporal, firma por el atestador, validación de la firma y gate M17 `ELIGIBLE_FOR_INDEPENDENT_REVIEW`, manteniendo `NOT_CERTIFIED`.
- Durante la corrección se ajustó el readback para permitir alias idénticos del artefacto principal, ignorar resultados internos de pasos que no son archivos, permitir informes de operaciones fallidas sin outputs y mantener la elegibilidad exitosa condicionada a outputs verificables. Se confinó SARIF F09 bajo `artifacts/`.

## Ejecución aislada de aceptación — runner común V1

- Se añadió `runtime/isolated_acceptance.py`: ejecuta la suite Python de un workspace únicamente dentro de una imagen Docker pre-cargada y fijada por digest mediante `UF_ACCEPTANCE_SANDBOX_IMAGE`.
- Política: red deshabilitada, rootfs y workspace de solo lectura, sin capacidades Linux, `no-new-privileges`, UID/GID no privilegiado, límites de PIDs/memoria/CPU/tamaño de archivo, `/tmp` tmpfs no ejecutable, sin variables de entorno reenviadas, timeout y captura de salida acotados.
- El runner falla cerrado si falta Docker o la imagen no está fijada por digest; no degrada a ejecución en el host.
- Pruebas nuevas de política: imagen mutable rechazada, controles de aislamiento presentes, ausencia de Docker bloquea ejecución, workspace simbólico rechazado y límites de timeout/salida.
- Límite: el runner no demuestra inmunidad ante escape del daemon/runtime/kernel. Para workloads hostiles se requiere Docker rootless o VM desechable; no se ha afirmado aislamiento certificado ni se ha conectado aún a todos los pipelines de producto.
- CI: la política y la interfaz CLI del runner quedaron cubiertas dentro de las 221 pruebas aprobadas en el run #724. No se ejecutó un contenedor real de aceptación en ese run; la ejecución operacional con una imagen digest-pinned provisionada sigue pendiente.
- `main` y workflows C05 permanecen sin modificación. UF sigue NOT CERTIFIED.
## M01 — clasificación léxica controlada

- M01 ahora genera candidatos de intención (crear, validar, transformar, integrar, diagnosticar, entrenar, analizar y desplegar) y de familia F01–F14 a partir de términos explícitos presentes en la solicitud.
- Cada candidato conserva los términos que lo sustentan. Se distinguen `SINGLE_LEXICAL_CANDIDATE`, `AMBIGUOUS` y `UNCLASSIFIED`; una negación inmediata no se convierte en intención positiva.
- Se amplió el contrato de salida declarado de M01 y se añadieron pruebas de candidato F01, conflicto de intención/familia y negación.
- Límite: clasificador léxico heurístico, no NLU semántico ni LLM. No autoriza ejecución; ambigüedad/no clasificación exige aclaración.
- GitHub Actions UF specification validation #744: PASS; 226 pruebas aprobadas y validador estructural PASS. Commit validado: `7e0ae662f1f155f230caee8b59d76c27318c6897`.
## F01 — segunda pasada ELF y resolución de PT_INTERP

- El lector independiente de newc ahora analiza ELF32/ELF64: clase, endianness, máquina, límites de cabecera y tabla de program headers.
- Si `/init` contiene `PT_INTERP`, valida ruta absoluta segura, terminación NUL, presencia dentro del CPIO como archivo regular y permiso ejecutable del dynamic loader.
- ELF sin `PT_INTERP` queda distinguido como imagen sin intérprete declarado; no se equipara a prueba de arranque.
- Pruebas añadidas: ELF64 con loader presente, loader ausente y tabla de program headers truncada.
- GitHub Actions UF specification validation #759: PASS; 229 pruebas aprobadas y validador estructural PASS. Commit validado: `d53ecd32e57b338261960324bb5c57ea42dbddeb`.
- Pendiente: resolución `DT_NEEDED`, RPATH/RUNPATH, dependencias transitivas, ABI/kernel y arranque QEMU.
## F01 — cierre transitivo de dependencias ELF

- Se amplió el análisis ELF para extraer `DT_NEEDED`, `DT_RPATH` y `DT_RUNPATH`, con límites de tamaño, validación de terminación de tablas y mapeo de `DT_STRTAB` mediante `PT_LOAD`.
- El lector recorre recursivamente `/init`, el loader `PT_INTERP` y las bibliotecas compartidas requeridas, resolviendo dependencias dentro del CPIO. Límite de 512 objetos; las dependencias no resueltas bloquean el readback.
- Política offline: `RUNPATH` o `RPATH`, `$ORIGIN` y directorios estándar del initramfs. No se consulta el host ni su `ld.so.cache`.
- Pruebas añadidas: dependencia directa, dependencia transitiva y dependencia transitiva ausente.
- Límite: no equivale a emular `ld.so`; no valida symbol versions, compatibilidad ABI, namespaces ni cadenas de symlinks. Arranque QEMU y compatibilidad kernel siguen siendo gates separados.
- GitHub Actions UF specification validation #793: PASS; 237 pruebas aprobadas y validador estructural PASS. Commit probado: `d38bc39ca1f519ac0ee8d7ce2aecdf70a3be5e56`. Incluye cierre transitivo, recorrido del loader `PT_INTERP` y rechazo de incompatibilidad de clase/máquina/endianness ELF.
## M02 — planificación de entrega trazable

- M02 amplió su contrato con `deliverables`, `acceptance_criteria`, `verification_methods`, `dependencies`, `risks` y `milestones`.
- Produce IDs estables para pasos, entregables, criterios y gates; cada criterio queda `NOT_VERIFIED` y exige evidencia.
- Genera vector de completitud y `missing_plan_elements`; devuelve `INCOMPLETE_DRAFT` si faltan elementos, sin inventarlos. `COMPLETE_DRAFT` solo acredita presencia de campos, no validación ni autorización.
- Rechaza duplicados normalizados y cardinalidad incompatible entre criterios y métodos de verificación. La ejecución permanece siempre no autorizada.
- Pruebas de aceptación añadidas para plan completo, plan incompleto, cardinalidad y duplicados.
- GitHub Actions UF specification validation #793: PASS; las 237 pruebas de la suite y el validador estructural aprobaron. El contrato conserva `objective` y `constraints` como entradas obligatorias y declara los campos adicionales como opcionales.
## M03 — resolución de capacidades restringida al grafo de dependencias

- M03 ya no acepta como proveedor a cualquier componente que casualmente declare una capacidad compatible.
- Para satisfacer `requires`, el proveedor debe pertenecer a la clausura transitiva de `depends_on` del consumidor.
- Los proveedores ajenos al grafo se exponen como `unrelated_provider_candidates` pero no satisfacen el requisito. Más de un proveedor compatible dentro de los ancestros produce `AMBIGUOUS`, no una selección arbitraria.
- Pruebas añadidas para proveedor no relacionado, proveedor transitivo y múltiples proveedores compatibles.
- GitHub Actions UF specification validation #806: PASS; 240 pruebas aprobadas y validador estructural PASS. Commit probado: `ea547960cb834833ac3a892b2313f6878b734302`.
## Motores M04-M27 — work orders trazables

- Se amplió el contrato de salida de M04-M27 con `work_order`: ID determinista, motor, hash SHA-256 de entrada canónica, campos de entrada, salidas declaradas y estados explícitos.
- Todos estos work orders quedan `SPECIFICATION_ONLY`, `execution_authorized=false` y `acceptance_status=NOT_VERIFIED`. No se propaga autorización ni certificación.
- M04 ahora asigna IDs `SWR-NNN` a requisitos de software y genera una matriz requisito-verificación estable; cada fila permanece `NOT_VERIFIED`.
- Se añadió límite de 4096 elementos para colecciones especializadas y se conserva el límite global de 2 MB por payload.
- Pruebas añadidas para trazabilidad M04, orden canónico, límites, hash determinista y ausencia de autorización.
- Alcance honesto: esto fortalece planificación y trazabilidad para M04-M27; no completa por sí solo las implementaciones especializadas ni sustituye sus gates de ejecución/aceptación. CI de esta tranche pendiente.

### Extensión M05, M08, M11, M14, M15 y M17

- M05 asigna IDs estables a objetivos de plataforma y mantiene cada validación como `NOT_VALIDATED`.
- M08 asigna IDs a criterios de evaluación; no declara entrenamiento ni evaluación completados.
- M11 materializa aristas `depends_on`, rechaza referencias desconocidas y ciclos; cada arista permanece `DECLARED_NOT_VERIFIED`.
- M14 asigna IDs `AC-NNN`, exige evidencia por criterio y conserva `NOT_VERIFIED`.
- M15 asigna IDs `THR-NNN`; las amenazas quedan `NOT_ASSESSED`.
- M17 asigna IDs `CLM-NNN`; no inventa evidencia y cada claim queda `EVIDENCE_REQUIRED`.
- M04-M27 ahora materializan además `stage_records` con IDs estables, secuencia, ruta de procedencia, `NOT_STARTED` y autorización falsa.
- Pruebas negativas y de invariantes añadidas para dependencias desconocidas/cíclicas, ausencia de evidencia, estados no verificados y etapas no ejecutadas.
- La validación CI de la última tanda sigue pendiente.

- GitHub Actions UF specification validation #848: PASS; 253 pruebas aprobadas y validador estructural PASS. Commit probado: `866711cae8e10ae49c1926bea4a7e9be379ff33d`. Incluye los cambios M11/M14/M17 y los registros de etapas M04-M27.

## M05 — construcción determinista de initramfs newc

- Se añadió la operación `BUILD_NEWC_INITRAMFS` al adaptador M05.
- Acepta hasta 4096 entradas regulares/directorios con rutas relativas seguras, permisos explícitos y contenido base64 acotado a 48 MB.
- Exige `init` en la raíz, regular, ejecutable y con formato ELF o shebang.
- Emite archivo newc determinista, manifiesto SHA-256, hash del archivo y recuentos por tipo.
- La prueba vuelve a abrir el CPIO con el parser independiente `_validate_newc`; no se confía solo en la cabecera generada.
- Límite: no compila kernel, no resuelve automáticamente el userspace y no demuestra arranque. El resultado declara `bootability_verified=false`.
- CI de esta tranche pendiente.

- GitHub Actions UF specification validation #864: PASS; 256 pruebas aprobadas y validador estructural PASS. Commit probado: `3e64ec624c58358df13156645b51bd26e1e9f806`. Incluye el constructor M05 newc y su relectura independiente.

## M06, M07 y M13 — endurecimiento de ejecución

- M06 rechaza nombres de artefactos absolutos, con traversal, separadores inseguros o duplicados antes de verificar hashes.
- M07 limita cantidad y longitud de nombres de herramientas para requested/allowlist/denylist; mantiene default-deny y no invoca herramientas.
- M13 compara métricas según dirección explícita por métrica: lower_is_better o higher_is_better. Las direcciones desconocidas o inválidas bloquean la evaluación; se conserva el comportamiento anterior para métricas sin dirección declarada.
- Pruebas añadidas para traversal M06, límites M07, regresión de precisión y validación de dirección M13. CI de esta tanda pendiente.

- GitHub Actions UF specification validation #878: PASS; 260 pruebas aprobadas y validador estructural PASS. Commit probado: `c20a15010723cc5cea34d46fce90856da009f9e5`. Incluye M05 builder, M06 artifact path hardening, M07 policy bounds y M13 direction-aware regression.

## M21 y M22 — límites de análisis

- M21 ahora rechaza ciclos antes de calcular el conjunto alcanzable; usa DFS iterativo para soportar cadenas de dependencias profundas sin depender del límite de recursión de Python.
- M22 endurece el filtro de expresiones regulares: rechaza grupos cuantificados con alternancia, lookarounds/backreferences y patrones con más de 32 cuantificadores. El lexer continúa limitado a 1 MB de fuente, 128 reglas y 50 000 tokens.
- Pruebas añadidas para ciclo M21, cadena de 1200 nodos, alternancia cuantificada y complejidad excesiva de regex. CI de esta tanda pendiente.

- GitHub Actions UF specification validation #894: PASS; 264 pruebas aprobadas y validador estructural PASS. Commit probado: `e27047ed1c39c55c33acb70ae7b55921c497dd1c`. Incluye endurecimiento M21/M22 y sus pruebas de ciclo profundo y regex.

## M25 — validación estructural PNG

- M25 ya no considera suficiente la firma PNG y las dimensiones del encabezado. Valida longitud exacta del chunk IHDR, CRC-32 del tipo+contenido y combinaciones admitidas de bit depth/color type, compresión, filtro e interlace.
- El alcance sigue siendo inspección de cabecera/dimensiones; no decodifica IDAT ni certifica la imagen completa.
- Se actualizó el fixture PNG con CRC correcto y se añadió prueba negativa para CRC alterado. CI de esta tranche pendiente.

- GitHub Actions UF specification validation #902: PASS; 265 pruebas aprobadas y validador estructural PASS. Commit probado: `3dbb3a2c289044098917c1bc68f6d9529f7b3b40`. Incluye validación CRC/estructura IHDR PNG de M25.


## M26/M27 container-validation hardening — 2026-11-29

- M26 now validates the RIFF/WAVE envelope and exact declared RIFF length before parsing; walks every chunk with bounds and padding checks; requires exactly one valid PCM `fmt ` chunk and one `data` chunk; checks supported PCM bit depth, channel/rate bounds, byte rate, block alignment and frame alignment.
- M27 now parses WebM EBML variable integers, validates the EBML header boundary, requires DocType `webm`, and requires a correctly bounded Segment element. The existing MP4 top-level box parser remains in place.
- Added negative tests for mismatched/truncated WAV input and incorrect WebM DocType, plus a valid minimal EBML/WebM structural fixture.
- Scope remains container-level validation: M26 does not decode compressed codecs; M27 does not decode frames, inspect codecs, validate all nested EBML elements, or prove playback.
- CI evidence for this tranche is pending; these changes do not alter the certification state. UF remains `NOT_CERTIFIED`.


## M19 numeric-boundary hardening — 2026-11-29

- M19 now rejects tensor magnitudes and error thresholds above 1e100 before float conversion, preventing oversized JSON integers from escaping as uncaught conversion overflows.
- Added negative tests for 1,000-digit integer inputs, oversized finite floats and oversized error thresholds.
- CI evidence pending. This is input-safety hardening, not evidence of model quality or certification.

## M02 — ejecución contrastada contra plan y artefactos (2026-11-29)

- La planificación M02 devuelve el plan de entrega completo, vinculado a misión e ID de autorización; su SHA-256 cubre toda la estructura, no solo pasos y gates.
- Se añadió `VALIDATE_EXECUTION`: verifica que el plan no haya cambiado, que el recibo pertenezca a la misma misión/autorización, que el runner sea el de aceptación UF y use una imagen fijada por digest, y que sus controles declarados coincidan con la política configurada.
- La validación exige cobertura exacta de cada paso, restricción/gate, criterio de aceptación y entregable. Cada evidencia tiene contenido acotado cuyo SHA-256 se recalcula; cada artefacto se decodifica desde Base64 y su hash se vuelve a calcular.
- Rechaza elementos omitidos, duplicados o desconocidos, planes incompletos, timestamps sin zona horaria, resultados contradictorios, imágenes mutables, aislamiento insuficiente y contenido alterado.
- Distingue integridad de procedencia: `HASH_VERIFIED_UNATTESTED`, requiere atestación externa posterior y conserva `NOT_CERTIFIED`. Un recibo coherente no demuestra por sí solo quién ejecutó el runner ni sustituye M17.

## M03 — ejecución de DAG con transferencia tipada de salidas (2026-11-29)

- Se separó `RESOLVE_DEPENDENCIES` de `EXECUTE_COMPONENT_GRAPH`; resolver orden y capacidades ya no se presenta como ejecución de componentes.
- La ejecución admite únicamente motores registrados no recursivos, exige autorización explícita por cada motor y ejecuta en orden topológico.
- Los consumidores reciben outputs previos por JSON Pointer acotado, solo desde ancestros declarados; los bindings no pueden sobrescribir claves de entrada ni repetirse.
- Las capacidades requeridas deben estar satisfechas antes de iniciar cualquier nodo. Un resultado funcional FAIL aborta la ejecución de nodos posteriores.
- Cada nodo conserva el recibo de ejecución y hashes de resultado/recibo. No hay shell, llamadas de red ni ejecución arbitraria: la composición se limita a los adaptadores built-in.
- El resultado permanece `NOT_CERTIFIED`; M03 no sustituye aceptación integral, ejecución aislada externa ni atestación de procedencia.

## M01 — clasificación semántica mediante vectores densos (2026-11-29)

- Se añadió `CLASSIFY_EMBEDDING`: clasifica intención y familia por similitud coseno entre embedding de solicitud y prototipos semánticos etiquetados, con umbral mínimo, margen de separación, top candidatos y estados `CLASSIFIED`, `AMBIGUOUS` y `UNCLASSIFIED`.
- Exige descriptor de encoder con revisión, digest de artefacto, dimensionalidad, normalización L2; todos los vectores deben compartir identidad de encoder, dimensión y normalización. Los prototipos se asocian a manifiestos de fuentes mediante SHA-256 y conteos.
- La modalidad léxica anterior se conserva como fallback explícito, sin presentarla como inferencia semántica.
- Límite todavía abierto: M01 valida y clasifica embeddings entregados por un encoder upstream; no ejecuta por sí mismo el modelo de embeddings, no verifica el contenido de pesos con el digest declarado ni certifica la procedencia del encoder. Esa provisión/ejecución del encoder y su atestación siguen pendientes para cerrar M01 de extremo a extremo.


## M04 / F02 — aceptación real en contenedor fijado por digest (2026-11-29)

- El pipeline autorizado `VERIFY_PYTHON_PRODUCT` ya no ejecuta tests de producto en el host. En el host solo inspecciona el workspace y compila sintácticamente los fuentes; la suite del producto se ejecuta exclusivamente mediante `UF-DOCKER-ACCEPTANCE-V1`.
- La ruta no tiene fallback: ausencia de Docker, imagen, digest, política completa o PASS de pruebas aborta el pipeline y bloquea la publicación del ZIP.
- El runner exige `UF_ACCEPTANCE_SANDBOX_IMAGE` con referencia `@sha256`, usa `--pull=never`, red deshabilitada, rootfs/workspace de solo lectura, todas las capacidades eliminadas, `no-new-privileges`, UID/GID 65534, límites de PIDs/memoria/CPU, tmpfs `noexec,nosuid,nodev`, timeout y salida acotados. Rechaza árboles src/tests con symlinks, más de 4096 entradas o más de 50 MB.
- El recibo funcional vincula la imagen exacta, política, hashes SHA-256 de stdout/stderr, cantidad de tests y hash del artefacto. La segunda pasada recalcula integridad y verifica el recibo. Corregida además la serialización del informe `workspace-validation.json`, que emitía un sufijo literal no válido como JSON.
- CI UF #979, commit `8c2ab324d638bb44b99c985274db13f9cb9130d5`: validador estructural PASS; **283 pruebas PASS, 0 fallos**; ejecución real Docker PASS con `python:3.12.16-slim@sha256:5b5fe805d367f8f5a359ded6ab2652b7f9a206453ee6ee789c0045ba6ec15016`; 1 test F02 ejecutado; readback independiente interno PASS; integridad del workspace PASS.
- Hash del recibo funcional: `d33986f1bf418f6df1fe4c4f11e694a972f98010e43276fafc4a72910515917a`. Artefacto de evidencia de Actions: `uf-live-digest-pinned-f02-acceptance`, SHA-256 `66e3f5075bbb49987cd76b07540f06c8a1c898e562f0baebedbaf4cd0969b50f`. Ejecución: https://github.com/Plomillo/luna-linux-bridge/actions/runs/46267897133
- Alcance: demuestra una ejecución operacional F02/F02-python en la imagen indicada; no certifica el aislamiento frente a compromiso del daemon/runtime/kernel, no demuestra aceptación integral de M01–M27, no valida todos los criterios de cualquier producto y no sustituye atestación independiente externa. Estado UF: `NOT_CERTIFIED`.

## Addendum M01 — encoder distributivo ejecutado localmente (2026-11-29)

Esta ampliación actualiza el límite funcional descrito en el bloque M01 anterior; aquella descripción se conserva como antecedente del estado previo a esta implementación.

- Se implementaron las operaciones TRAIN_DISTRIBUTIONAL_ENCODER y CLASSIFY_TEXT en runtime/semantic_encoder.py, con integración en execute_engine("M01", ...).
- Entrena un encoder SGNS (skip-gram negative sampling) de distribución de palabras, usando corpus etiquetado, separación obligatoria TRAIN/VALIDATION, semilla determinista, límite de vocabulario, dimensión 8–64, ventana 1–4, hasta cinco épocas y hasta tres negativos por par.
- Produce prototipos de intención y familia, manifiesto de corpus SHA-256, hashes de fuentes por prototipo, modelo JSON canónico, artefacto base64 con SHA-256 y métricas held-out de accuracy/coverage.
- CLASSIFY_TEXT verifica el digest real del artefacto, JSON canónico sin claves duplicadas ni constantes no finitas, dimensiones, normalización L2 y estructura de prototipos; codifica la solicitud localmente y utiliza similitud coseno, umbral mínimo y margen. Expone cantidad de tokens conocidos y proporción OOV; una petición totalmente OOV siempre queda UNCLASSIFIED.
- Se conserva CLASSIFY_EMBEDDING para vectores generados externamente y la modalidad léxica anterior como modalidad explícita, no como semántica.
- Límites y controles: SGNS de palabras, corpus y dominio específicos; no es un transformer preentrenado ni un LLM general. Las métricas permanecen declaradas dentro del artefacto hash-bound y no se recalculan en cada inferencia; el entrenamiento está hash-bound pero no atestado externamente. No autoriza ejecución ni certifica UF.
- CI UF #993, commit 909425b32969881b6fa4c451847782d490420175: 286 pruebas PASS, 0 fallos, incluidas reproducibilidad, evaluación reservada, inferencia de texto, rechazo de digest manipulado, rechazo de claves JSON duplicadas y clasificación OOV fail-closed. Ejecución: https://github.com/Plomillo/luna-linux-bridge/actions/runs/46268451249

## Addendum M04 — segunda ejecución operacional de F02 (2026-11-29)

- CI UF #993 repitió con éxito la ejecución Docker real del pipeline F02: imagen python:3.12.16-slim@sha256:5b5fe805d367f8f5a359ded6ab2652b7f9a206453ee6ee789c0045ba6ec15016, un test de producto ejecutado, readback independiente interno PASS e integridad PASS.
- Recibo funcional SHA-256: 935d74f9465c1b94ecea2361fb959043e7fdc2256bd1c31f9d849226b283fc53. Artefacto Actions uf-live-digest-pinned-f02-acceptance, SHA-256 4c087eddfc650e08bbc95ebebc7a5435a60746f4d2d67d805013727cd3f5f381.
- Esta segunda ejecución confirma la reproducibilidad del recorrido concreto F02; sigue sin equivaler a aceptación integral M01–M27 ni a certificación externa. Estado UF: NOT_CERTIFIED.

## M18 — observabilidad operacional vinculada al runtime (2026-11-29)

- Cada `run_product_pipeline` autorizado emite un trace append-only en `state/operational-telemetry.jsonl`: inicio, resultado funcional, readback independiente e integridad final. Los eventos enlazan misión, operación, autorización, timestamps, duración, metadatos limitados, secuencia y SHA-256 propio/anterior.
- Los writes usan bloqueo de archivo, append, fsync, rechazo de symlinks y límites de tamaño/eventos. Antes de extender el ledger se vuelve a verificar su cadena íntegra.
- `M18 VERIFY_OPERATIONAL_LEDGER` verifica JSON estricto, hashes, secuencia, orden de ciclo de vida, timestamps y continuidad de identidad de misión/operación/autorización. Resume tiempos y detecta traces interrumpidos o fallidos; un fallo funcional no se borra por tener después readback e integridad PASS.
- El orquestador exige que el trace actual llegue a `INTEGRITY_VALIDATED`, vuelve a sellar el ledger como artefacto del workspace, revalida la integridad y vincula hash, contadores y alertas en su recibo.
- Límites: observabilidad local por workspace; aún no exporta a un backend remoto ni envía notificaciones externas. La cadena hash no equivale a firma externa, almacenamiento WORM ni atestación independiente.
- Se añadieron pruebas de cadena completa, trace incompleto, orden inválido, manipulación, claves JSON duplicadas, symlink, cambio de autorización y preservación de estado fallido. La validación de CI para la cabeza posterior a estos cambios está pendiente.


## Current UF certification implementation — keyless G23 / M17 / G24

This entry supersedes the historical RSA/KMS implementation notes above for the active certification path; those earlier notes are retained as historical records, not current operating instructions.

- The active G23 authority workflow is `.github/workflows/uf-g23-m17-authority.yml`; it is bound to successful producer workflow runs on the repository's `main` branch.
- G23's exact readback report is attested with GitHub Artifact Attestations. The workflow identity and exact subject digest are verified through `gh attestation verify`.
- M17 executes only after the trusted launcher verifies the exact G23 attestation. Its receipt remains `ELIGIBLE_FOR_INDEPENDENT_REVIEW` and `NOT_CERTIFIED`; the G23 workflow separately attests the exact receipt.
- The active G24 authority workflow is `.github/workflows/uf-g24-independent-certification.yml`. It uses a separate GitHub Environment and signer workflow identity, independently verifies G23 and M17, and attests the exact scoped G24 certificate.
- AWS, KMS, AWS roles, AWS credentials, RSA trust stores, stored private-key signing and the old activation switch have been removed from the active certification implementation.
- Required non-secret trust configuration is limited to pinned G23/G24 validator source commits, the G23 validator distribution SHA-256, and distinct G23 evaluator/G24 authority identities.
- Acceptance remains fail-closed: producer PASS, independently verified G23, eligible M17 receipt, independent G24 review, and a verified G24 attestation bound to the exact candidate commit and release-manifest digest are all required.

Historical note: this paragraph described the pre-release implementation state and is superseded by the certification record below. The implementation has since been merged and the complete main-branch chain has run successfully.


## UF certification release — VERIFIED — 2026-11-30

- **Product state: CERTIFIED.** The completed certification chain ran on the repository's main branch for exact candidate commit `9ff3a30cdb369b821b839a1d40ebbe0997b063d5`.
- PR #223 was merged. Producer validation run [46474822975](https://github.com/Plomillo/luna-linux-bridge/actions/runs/46474822975): PASS.
- Independent G23 + M17 authority run [46475104701](https://github.com/Plomillo/luna-linux-bridge/actions/runs/46475104701): PASS. G23 readback report and M17 receipt were generated and keyless-attested; M17 verified the G23 attestation before execution.
- Independent G24 certification run [46475307259](https://github.com/Plomillo/luna-linux-bridge/actions/runs/46475307259): PASS. G24 independently verified the exact G23/M17 evidence, issued the scoped certificate, created a distinct keyless attestation, verified the certificate against the candidate commit and release-manifest digest, and published the attested release artifact.
- Published artifact: `uf-g24-certified-release-chain`; artifact ID `15405166848`; SHA-256 `0cad3b33bbfbf1368fb8e89baaa80ad3b42e0956e248f212d120090bdee7f2b1`.
- Certification evidence scope: trusted producer validation, independent readback G23, M17 verification of G23 evidence and receipt attestation, separate G24 authority review, exact-candidate/release-manifest binding, keyless signature verification, and publication of the G24 certificate.
- **Scope disclaimer:** UF's functional implementations remain bounded. Certification of the release/evidence chain must not be misrepresented as complete specialized implementation, universal functional acceptance, security certification, or operational capability for every conceivable product.
- Previous `NOT CERTIFIED` statements in this status file are historical snapshots; this section and the status table are authoritative for the current release state.
