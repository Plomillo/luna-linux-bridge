# PLAN MAESTRO C05–C26 — UF CERTIFICADA COMO FÁBRICA EJECUTORA

**Versión:** 3.0 — revisión forense de capacidades y ampliación operacional  
**Fecha:** 2026-11-30  
**Repositorio:** Plomillo/luna-linux-bridge  
**Rama:** plan/uf-c05-c26-master-20261130  
**Baseline UF certificado:** 9ff3a30cdb369b821b839a1d40ebbe0997b063d5  
**HEAD documental inspeccionado:** 8c201c3f78dab836e621399d8375f95eac272ed5  
**Autoridad contractual:** PROTODEFINITIVO.txt  
**Subplan C05 preservado:** C05_UF_INTEGRATED_EXECUTION_PLAN_V1_20261130.md  
**Auditoría de capacidades:** UF_FORENSIC_CAPABILITY_AUDIT_20261130.md  
**Estado:** PLAN PROPUESTO; NO EJECUTADO; requiere aprobación explícita de su hash y alcance.

---

## 0. Decisión ejecutiva

Esta V3 corrige el modelo técnico de V2. UF no se tratará como una colección de adaptadores de arranque ni como una arquitectura que todavía necesita que se construyan sus motores principales. UF es una fábrica modular con 27 motores especializados, operaciones ejecutables, 14 pipelines de familia, orquestación por dependencias, ejecución DAG, validación, evidencia, telemetría y certificación independiente del release.

La misión es que UF se haga cargo de C05–C26 como una misión continua. La fábrica debe interpretar el contrato, descomponer condiciones, seleccionar motores/dominos/contratos/familias, componer operaciones en DAGs, fabricar capacidades específicas faltantes mediante sus motores, ejecutar cada condición en orden, probar, diagnosticar, reparar, validar, producir evidencia y habilitar automáticamente la condición siguiente tras PASS.

El usuario no debe volver a diseñar manualmente C06, C07, C08 y las sucesivas. La planificación integral se realiza una vez; UF compila planes particulares al llegar cada turno y continúa secuencialmente bajo el alcance aprobado.

**Principio central:** aprovechar el 100% de las capacidades existentes de UF pertinentes a cada operación; no forzar motores irrelevantes ni afirmar que una capacidad específica de LOUKSNA ya existe solo porque UF puede fabricarla.

## 1. Secuencia contractual y autoridad

La secuencia es inmutable:

C05 → C06 → C07 → C08 → C09 → C10 → C11 → C12 → C13 → C14 → C15 → C16 → C17 → C18 → C19 → C20 → C21 → C22 → C23 → C24 → C25 → C26.

C01–C04 siguen siendo prerrequisitos contractuales; no se eliminan ni redefinen. C05 conserva V1 y sus 26 oleadas internas; esas oleadas no son las 26 condiciones contractuales. C06 precede a C07. Si un defecto exige contención inmediata durante C05/C06, UF preserva evidencia y contiene el daño entonces; C07 mantiene su lugar formal para consolidar diagnóstico, causa raíz, reparación y no regresión. C08 cierra la población INF después de C05/C07 según el contrato. C09 valida independientemente; C10 certifica y congela METAGENTE LUNA. C11–C26 no pueden realizar reconstrucción/integración definitiva antes de C10 PASS. Una regresión anterior reabre la condición y bloquea checkpoints dependientes.

La autoridad de condiciones, criterios, artefactos, conteos y transiciones permanece en PROTODEFINITIVO.txt. UF ejecuta la metodología; no cambia el contrato.

## 2. Baseline certificado de UF

El release UF certificado es el candidato exacto 9ff3a30cdb369b821b839a1d40ebbe0997b063d5. El productor (#46474822975), G23/M17 (#46475104701) y G24 (#46475307259) terminaron PASS. El artefacto uf-g24-certified-release-chain tiene ID 15405166848 y SHA-256 0cad3b33bbfbf1368fb8e89baaa80ad3b42e0956e248f212d120090bdee7f2b1.

El certificado confirma el release y el alcance de evidencia registrado: F01–F14 14/14, M01–M27 con pruebas ejecutadas 27/27, integración intermotor 26/27 (M17 reservado al gate G23/M17), 24 informes canónicos, readback G23, verificación M17, revisión G24 y atestaciones exactas. No certifica automáticamente METAGENTE LUNA, LOUKSNA, otro commit ni capacidades fuera de alcance.

El HEAD documental posterior es 8c201c3f78dab836e621399d8375f95eac272ed5. La comparación con el candidato certificado muestra cuatro commits posteriores y cambios en STATUS, manifiestos y el plan V1, sin cambios en runtime, motores, pipelines ni workflows UF. Por la regla de no propagación, V3 fija 9ff3a30... como baseline certificado y conserva 8c201c3... como referencia documental posterior. Antes de ejecutar, UF debe verificar el candidato y cualquier modificación posterior; no atribuir certificación automática al HEAD nuevo.

## 3. Modelo operacional de UF

UF aporta 13 áreas raíz A01–A13; cerebro central; orquestación; taxonomía F01–F14; motores M01–M27; infraestructura; transformación; ecosistema lingüístico; multimedia; dominios D01–D08; ciclo de vida O01–O05; validación/certificación; contratos C01–C12 y workspaces de proyecto aislados.

M01–M27 son motores independientes por identidad, responsabilidad e interfaz. Cada uno dispone de procesador y operación ejecutable delimitada, autorización por misión/motor y recibo hash-bound. M03 compone motores registrados en DAG, transfiere outputs reales entre nodos ancestros, verifica capacidades y aborta downstream ante fallo. Son operaciones reales y autónomas dentro de su ámbito autorizado, no simples adaptadores de API. Tampoco son ejecución arbitraria ilimitada.

### 3.1 Motores M01–M27

| Motor | Operación que debe aprovecharse | Frontera funcional |
|---|---|---|
| M01 | Encoder semántico local SGNS, clasificación de texto/intención/familia, coseno, OOV y evidencia por cláusula. | Corpus y dominio limitados; no LLM general ni autorización. |
| M02 | Descomposición de objetivos, work items, gates, entregables, aceptación, dependencias, riesgos y milestones. | No inventa criterios ni autoriza ejecución. |
| M03 | DAG, capacidades transitivas, ejecución autorizada, bindings JSON-Pointer, recibos y aborto fail-closed. | Solo motores built-in registrados; no shell/código arbitrario. |
| M04 | Validación de bundles fuente y manufactura de software F02 con runner Docker digest-pinned, tests, paquete y recibo. | Vertical F02 Python no implica todos los lenguajes/productos. |
| M05 | Construcción newc initramfs con /init, manifiesto/hash e inspección de imágenes/SquashFS. | No construye kernel ni prueba boot completo. |
| M06 | Validación de configuración y artefactos de modelos por hash. | No implica entrenamiento general ni calidad del modelo. |
| M07 | Allowlist/denylist, default-deny y gate de herramientas. | Política; ejecución por DAG/pipeline autorizado. |
| M08 | Entrenamiento lineal determinista, holdout, métricas y matriz de confusión. | No sustituye deep learning ni evolución Q5. |
| M09 | JSON Schema acotado, ingestión atómica, profiling, duplicados, missingness y drift. | No certifica verdad semántica ni representatividad. |
| M10 | Compilación Python acotada a bytecode CPython hash-based. | Compilar no es ejecutar código arbitrario. |
| M11 | Compatibilidad de interfaces, versiones y contratos. | Contrato declarado no demuestra despliegue runtime. |
| M12 | Triage de logs, fingerprints e hipótesis. | No confirma automáticamente causa raíz ni repara por sí solo. |
| M13 | Comparación baseline/candidate y presupuesto de regresión. | No sustituye pruebas funcionales ni optimiza artefactos. |
| M14 | Matriz de aceptación; cada criterio requiere resultado y evidencia SHA-256 verificada. | No sustituye oráculo contractual ni independencia externa. |
| M15 | Screening heurístico de amenazas y supply chain; integración F09/SARIF. | No es SAST/DAST/SCA completo. |
| M16 | ZIP determinista, manifiestos, hashes y empaquetado reproducible. | ZIP no es constructor DEB/SH. |
| M17 | Gate claim-evidence y verificación de atestación G23; elegibilidad para revisión. | Nunca certifica por sí solo. |
| M18 | Ledger append-only, hashes encadenados, estados, duración, interrupciones y alertas. | No es memoria transaccional ni WORM remoto. |
| M19 | Cuantización signed-int8 y gate de error. | No se presume backend universal para modelos productivos. |
| M20 | Compresión zlib lossless y round-trip. | No sustituye compresores especializados universales. |
| M21 | Alcanzabilidad, candidatos de pruning y detección de ciclos. | No elimina ni demuestra equivalencia conductual. |
| M22 | Lexer regex, tokens, offsets y límites de complejidad. | No es tokenizer LLM ni parser general. |
| M23 | AST aritmético restringido a bytecode de pila y evaluación acotada. | No es compilador general. |
| M24 | Mapeo estructurado explícito, campos requeridos y colisiones. | No infiere reconciliación semántica. |
| M25 | Inspección PNG/JPEG/PPM y transformación P6 PPM. | No transforma PNG/JPEG de forma general. |
| M26 | RIFF/WAVE, PCM, duración, peak/RMS y normalización. | No implementa STT/TTS. |
| M27 | Inspección estructural MP4 ISO-BMFF y WebM EBML. | No decodifica/renderiza/transcodifica. |

### 3.2 Pipelines F01–F14

El workflow certificado requiere aceptación de 14 familias; la matriz declara tres pruebas por familia (positiva, negativa e integración con run_pipeline).

| Familia | Pipeline que UF debe reutilizar |
|---|---|
| F01 | Initramfs Linux newc, /init, manifiesto, inspección y empaquetado. |
| F02 | Software Python, source bundle, compilación M10, runner Docker digest-pinned, tests, paquete y recibo. |
| F03 | Entrenamiento lineal/logístico acotado, holdout y métricas. |
| F04 | Workflow declarativo multi-paso de agente, herramientas built-in, M07 y DAG M03. |
| F05 | Chatbot determinista de intenciones finitas, slots, follow-up, fallback y sesión. |
| F06 | Ingestión y profiling de datasets. |
| F07 | Lexer M22, compilador M23 y evaluación aritmética restringida. |
| F08 | Docker Compose digest-pinned, contratos, puertos y presupuestos CPU/memoria. |
| F09 | Scanner estático acotado, SARIF 2.1.0 y REVIEW_REQUIRED. |
| F10 | Markdown/HTML, fuentes/citas, validación y paquete. |
| F11 | Automatización por eventos, DAG, replay ledger e idempotencia. |
| F12 | Dependencias, interfaces/versiones e integración de componentes. |
| F13 | BOM CSV/JSON, costes, presupuesto y orden de ensamblaje. |
| F14 | Transformación PPM, WAV PCM e inspección MP4. |

La aceptación 14/14 es para operaciones y pruebas declaradas, no soporte universal de toda variante posible.

### 3.3 Cadenas intermotor

Reutilizar cuando proceda: M01→M02; M03→M10→M16; M04→M06→M14; M07→M14; M09→M08; M11→M14; M12→M18→M14; M13→M14; M15→M14; M19→M20; M21→M14; M22→M23; M25→M27→M14. La cobertura certificada declara 26/27 motores integrados; M17 está reservado al gate G23/M17.

## 4. Ejecución por condición C05–C26

### C05 — Ejecución individual de los 1.000 casos
M01 clasifica casos y conserva ambigüedad/OOV; M02 produce planes tipados; M09 normaliza metadatos; M03 compone DAGs y ejecuta motores autorizados; M07 aplica default-deny; M04/F02 fabrica harnesses y runners aislados cuando corresponda; M10 compila; M06 verifica artefactos; M11 contratos; M24 mapeos; M14 criterios/evidencias; M12 triage; M13 regresión; M15 riesgos; M18 ledger; M16 expedientes; M17 claims/evidencia. M19–M21, M22–M23 y M25–M27 se activan según artefacto. Mantener V1 y 26 oleadas, 20 dominios × 50, 50 TEO separados y 15 Q5 sin mezclar poblaciones. Ejecutar tres NORMAL limpias, una NEGATIVE y una BOUNDARY por cada INF; 5.000 RUN_ID auténticos, con fixture, entorno, stdout/stderr, exit code, oráculo, métricas y hashes. Tests UF no cuentan como RUN_ID INF.

**Gate:** 1.000 expedientes completos, 5.000 ejecuciones válidas y validador C05 PASS; CP-C05.

### C06 — Demostración material de quinto orden
M01/M02 formalizan limitación, hipótesis, variables, métricas y preregistro; M09 separa train/validation/reserved; M06 fija artefactos; M04/F02 fabrica harness y maquinaria; F04 compone workflow experimental; M03 ejecuta DAG; M08 entrena/evalúa modelos numéricos dentro de su alcance, sin sustituir el mecanismo adaptativo Q5; M11 contratos; M12 diagnóstico; M13 comparación; M14 criterios; M15 riesgos; M17/M18 evidencias. Ejecutar M0, M1, comparación controlada, ablation, reserved test, validación independiente, transferencia inédita y M1→M2 repitiendo controles.

**Gate:** dossier M0/M1/M2, pruebas controladas, ablation, reserved test, transferencia y validación independiente; CP-C06.

### C07 — Diagnóstico forense, depuración y reparación
Consolidar fallos C05/C06 preservando originales; M12 triage; M01/M02 contextualizan; M03 localiza dependencias; M18 conserva secuencia; M09 normaliza registro. Reproducir, confirmar o etiquetar hipótesis de causa, preservar inputs/logs/hashes/commit/entorno; M04/F02 fabrica parche/harness; M10 compila; M07 autoriza; M15 revisa seguridad; checkpoint; aplicar reparación dentro de scope; M14 repite pruebas originales, negativas, frontera e integración; M13 compara; M17/M18 sellan evidencia. M12 no se presenta como reparador automático.

**Gate:** defectos, causas, diffs, reparaciones y regresiones cerradas; CP-C07.

### C08 — Reejecución y cierre de los 1.000 casos
M03 agenda población afectada; M09 reconcilia IDs; M13 compara; M14 valida; M18 reconstruye conteos desde ledger; M16 empaqueta; M17 verifica evidencia. Reejecutar desde limpio las cinco corridas exigidas o adicionales contractuales para afectados; nunca reutilizar resultado antiguo como nueva corrida.

**Gate:** 1.000/1.000 PASS, 5.000/5.000 válidos, cero gaps; CP-C08.

### C09 — Validación independiente del metagente
M16 crea paquete read-only; M06/M09 fijan manifiestos; M14 valida población y criterios; M15 revisa procedencia/seguridad; M18 verifica trazas; M17 claims/atestaciones. Reutilizar patrón G23 de evaluador distinto, readback sin escritura y candidato exacto, pero crear expediente específico del metagente. La excepción TEO conserva su alcance autorizado y no se presenta como revisión humana si fue sustituida por evaluación automatizada.

**Gate:** dictamen independiente reproducible, muestra, método y límites; CP-C09.

### C10 — Certificación y congelación del agente
M06 fija modelos/artefactos; M09 manifiestos; M14 criterios; M15 supply chain; M16 paquete; M17 claims; M18 ledger. G23/G24 de UF son infraestructura de referencia, no certificado transferible. Emitir certificado propio de METAGENTE LUNA, commit, versión, manifiesto y SHA congelados.

**Gate:** C01–C09 PASS y certificado hash-bound; CP-C10.

### C11 — Incorporación al núcleo LOUKSNA
M01/M02 arquitectura; M03 dependencias; M04/F02 manufactura; M06 modelo/agente; M07 herramientas; M09 datos; M10 compilación; M11 interfaces; M12/M13/M14 depuración/regresión/validación; M15 seguridad; M16 paquete; M17/M18 evidencia; M24 interoperabilidad. F04 workflows de agente y F12 integración de componentes. Integrar exactamente el artefacto certificado en C10.

**Gate:** agente certificado ejecutable en el núcleo con identidad/hash verificados; CP-C11.

### C12 — Congelación de referencias y reconstrucción
M02 diseña reconstrucción; M03 dependencias; M04 fabricación; M09 inventario; M11 contratos; M12/M13/M14 inspección/comparación; M15 procedencia; M16 snapshots; M17/M18 evidencia; M24 mapeos. Worktree limpio, refs congeladas, comparación de árboles y transferencia selectiva; GUI fuente read-only; no sobrescribir refs.

**Gate:** candidato reconstruido desde refs exactas y reproducible; CP-C12.

### C13 — Preservación y depuración Directiva V3 0.3.0
F02 fabrica GUI/servicios; F05 aporta diálogo finito donde corresponda; F10 documentación; F12 integración; M01/M02 interpretación/plan; M03 dependencias; M11 interfaces; M13 comparación; M14 pruebas; M15 seguridad; M18 trazas; M24 esquemas. Preservar los seis apartados y comportamiento original; prohibido reemplazo por dashboard genérico.

**Gate:** GUI preservada y seis apartados funcionales; CP-C13.

### C14 — Identidad única, orquestación, conversación y sesiones
F04 workflows multi-paso; F05 sesión/slots/fallback; F11 eventos/DAG/idempotencia; F12 integración. M01 clasifica mensajes; M02 planifica; M03 orquesta; M07 política; M09 aislamiento de sesión; M11 contratos; M14 pruebas; M15 seguridad; M17/M18 evidencia. Fabricar identidad/sesiones persistentes LOUKSNA usando estas capacidades sin declarar que F04/F05 ya son LUNA general.

**Gate:** identidad única, sesiones aisladas, dos tareas intensivas y conversación simultánea; CP-C14.

### C15 — Tokenizador y administrador de contexto
F03/M06 modelos; F06/M09 corpus/documentos; F07/M22/M23 parsers/DSL; M01 semántica; M02 plan; M10 compilación; M11/M14/M15/M18/M24 integración/validación. Implementar tokenizer real del modelo elegido y context manager compatible. M22 no sustituye tokenizer LLM. Prohibido truncamiento silencioso.

**Gate:** tokenizer/model hash exactos, context manager y pruebas de límites; CP-C15.

### C16 — GitHub App y API REST/GraphQL
F02 servicio/cliente; F08 infraestructura; F09 seguridad; F11 eventos; F12 integración. M02 scopes; M03 operaciones; M07 herramientas; M09 metadatos; M11 contratos; M12 diagnóstico; M14 pruebas; M15 seguridad; M17/M18 evidencia; M24 mapeos. Implementar App real, instalación, tokens cortos, mínimos privilegios, REST/GraphQL, paginación, rate limits, backoff, idempotencia y revocación. El conector usado en el desarrollo no demuestra la App empaquetada.

**Gate:** App del producto operativa y pruebas reales; CP-C16.

### C17 — Git Database API y motor Git
F02/F12 servicio e integración; M03 DAG; M10 compilación; M11 contratos; M14 pruebas; M15 seguridad; M17/M18 evidencia; M24 objetos/metadatos; M16 fixtures. Implementar blobs, trees, commits, refs, tags, SHA, concurrencia, expected SHA, conflictos y recuperación.

**Gate:** Git Database real, integridad, concurrencia y recuperación; CP-C17.

### C18 — Webhooks, Actions y puente local-remoto
F11 eventos/DAG/idempotencia; F08 topología; F02/F12 bridge; M03 orquestación; M07 autorización; M09 persistencia; M11 contratos; M12 fallos; M14 pruebas; M15 seguridad; M17/M18 evidencia. Extender replay ledger local a webhooks firmados, deduplicación de delivery IDs, persistencia, dispatch/polling Actions, recuperación de runners y correlación Task/Run/Artifact IDs. CI UF no prueba por sí solo el bridge empaquetado.

**Gate:** puente firmado, durable, idempotente y recuperable; CP-C18.

### C19 — Razonamiento remoto y presupuesto local
F08 topologías/presupuestos; F11 jobs/eventos; F02/F12 cliente; M02 plan; M03 DAG; M07 herramientas; M09 payloads; M10 compilación; M13 eficiencia; M14 validación; M15 seguridad; M18 telemetría. Razonamiento pesado en runners remotos autorizados; medir procesos locales y respetar 1 GiB/1 CPU como techo de diseño, no consumo objetivo. Dos tareas intensivas concurrentes; excedentes a cola.

**Gate:** ejecución remota y mediciones reproducibles; CP-C19.

### C20 — Voz, STT, TTS y Voice Router
F14/M26 WAV PCM; F03/M06 artefactos de modelos; F02 empaquetado; F08 ejecución; F11 eventos; M03 orquestación; M07 control; M09 metadatos; M10 integración; M14 pruebas; M15 seguridad; M17/M18 evidencia. Implementar Whisper.cpp tiny multilingual CPU, Piper contractual y Chatterbox remoto secundario on-demand; Router primario Piper. M26 no es STT/TTS. Prueba física no se sustituye por fixture WAV.

**Gate:** STT/TTS/Router/continuidad probados; hardware PASS o BLOCKED explícito; CP-C20.

### C21 — Memoria persistente, adjuntos, cola y continuidad
F06/M09 ingestión/profiling; F10 documentación; F11 replay/idempotencia; F08 almacenamiento; F02/F12 servicio; M03 coordinación; M07 permisos; M18 trazabilidad; M20 compresión; M14/M15/M17 validación/evidencia. Construir memoria transaccional versionada de 15 capas, adjuntos hash-bound, permisos por tarea, cola durable, locks, recuperación y aislamiento. M18 no sustituye memoria transaccional.

**Gate:** 15 capas, adjuntos, cola, persistencia, reinicio y recuperación; CP-C21.

### C22 — Planificación, aprobación, autonomía, detención y continuidad
M01 clasifica mensajes; M02 planes; M03 DAG/estado; M07 autorización; M09 estado; M11 interfaces; M14 pruebas; M15 seguridad; M17/M18 evidencia; F04/F05/F11/F12 agente/conversación/eventos/integración. La aprobación maestra cubre solo hash/scope; ampliaciones materiales requieren nueva aprobación. Implementar stop, checkpoint, resumen, resume y continuidad entre chat/voz.

**Gate:** aprobación hash-bound, autonomía en scope, stop/resume y conversación concurrente; CP-C22.

### C23 — Seguridad, autorreparación, depuración y no regresión
F09 scanner/SARIF; F08 topología; F11 eventos; F12 integración. M07 default-deny; M12 triage; M13 regresión; M14 validación; M15 screening; M17 evidencia; M18 ledger; M03 dependencias; M04/F02 parches. Threat model, secretos, scopes, aislamiento, autenticidad, prompt injection, auditoría, reparación autorizada, checkpoint y rollback. M15 es heurístico, no seguridad total.

**Gate:** Zero Trust, reparación limitada, no regresión, rollback y cero críticos/altos; CP-C23.

### C24 — Auditoría integral y pruebas funcionales cortas
M01/M02 matriz requisito-función; M03 DAG; F01–F14 verticales pertinentes; M12/M13 defectos/regresión; M14 28 pruebas contractuales; M15 seguridad; M17/M18 evidencia/telemetría; M16 paquete. Ejecutar chat, programación, GitHub, aprobación, voz, desconexión, stop/resume, sesiones, dos tareas, cola, adjuntos, reinicio, recursos y recuperación. Hardware/Wayland reales.

**Gate:** 28 pruebas con evidencia, gaps físicos explícitos y cero bloqueantes; CP-C24.

### C25 — Construcción LOUKSNA.deb y LOUKSNA.sh
F02 software; F01 payload/estructura; F03/F06 modelos/datos; F08 topología; F09 seguridad; F10 documentación; F11 servicios/eventos; F12 integración; F14 multimedia. M03 dependencias; M04/M05/M06/M09/M10/M11/M13/M14/M15/M16/M17/M18/M20/M24 build, validación y paquete. Un payload canónico, dos constructores reales. M16 ZIP no es constructor DEB/SH.

**Gate:** .deb/.sh reproducibles desde payload común, locks, SBOM, hashes, paridad y smoke tests; CP-C25.

### C26 — Validación independiente, certificación y entrega
M03/M09/M14/M15/M16/M17/M18/M24 inventario, validación, seguridad, paquete y dictamen. Reutilizar disciplina G23/M17/G24 con expediente LOUKSNA: dos instalaciones limpias, una por instalador, Debian 13 + KDE + Wayland nativo, pruebas completas, hashes exactos y evaluador distinto. G23 read-only; M17 verifica atestaciones; G24 certifica. Sin Wayland nativo/hardware: BLOCKED; no X11/XWayland/containers.

**Gate:** dos instaladores validados por separado, G23 PASS, M17 elegible, G24 PASS y CP-C26.

## 5. Compilación y continuidad autónoma

Antes de C05, UF compila los 22 planes en un grafo maestro: requisitos fuente-vinculados, motores, familias, dominios, contratos, recursos, runners, criterios, riesgos, evidencia y checkpoints. Cada plan se revalida al llegar su turno; la compilación anticipada no ejecuta condiciones posteriores.

En cada condición: leer checkpoint; preparar workspace aislado; ejecutar DAG M03; invocar motores/pipelines pertinentes; probar positivo/negativo/frontera/integración/regresión; sellar recibos/ledger/manifiestos; validar M14 y readback independiente; emitir dictamen; solo con PASS habilitar automáticamente la siguiente. Fallo: preservar, contener, reparar dentro del scope y reintentar; no avanzar con gate abierto.

Una aprobación explícita puede cubrir una vez este V3 identificado por SHA-256, repositorio, rama, commit base, misión, operaciones y permisos. No cubre ampliaciones materiales, permisos nuevos ni despliegues externos no descritos. No se solicitará aprobación redundante por cada archivo o prueba dentro del scope aprobado.

Persistir Mission ID, Task ID, condición, etapa, plan hash, commit, DAG, motores, autorización, inputs/outputs, RUN_ID, checkpoint, hashes, fallos y reintentos. M18 aporta ledger; C21 implementa persistencia transaccional de tareas/adjuntos. Desconexión no equivale a stop. Stop explícito crea checkpoint verificado e informe; resume retoma sin duplicar efectos.

## 6. Checkpoints y evidencia

Cada CP-Cxx contiene condition.json, plan hash-bound, fuente contractual, DAG, motores/familias, autorización, fixtures/hashes, recibos, logs/stdout/stderr/exit code, outputs/manifiesto SHA-256, pruebas/regresiones, dictamen M14, readback independiente, commit/candidato y rollback. Estados permitidos: PASS/FAIL/BLOCKED/INCONCLUSIVE/NOT_RUN. M18 conserva secuencia; M16 empaqueta; M17 verifica claims/evidencia; G23/G24 conservan separación. Hash no sustituye atestación y test unitario no sustituye aceptación contractual.

## 7. GAPs reales: fabricar lo faltante, no reconstruir UF

No se etiqueta a los 27 motores como pendientes. GAPs específicos:
1. experimento adaptativo Q5 M0/M1/M2 con reserved test y transferencia;
2. reparación autónoma de código arbitrario con runner/rollback seguros;
3. runtime LOUKSNA de identidad, sesiones y colas;
4. tokenizer del modelo y context manager;
5. GitHub App embebida, REST/GraphQL y tokens;
6. Git Database completo, concurrencia y recuperación;
7. webhook firmado y puente local-remoto durable;
8. STT Whisper.cpp, TTS Piper/Chatterbox y Voice Router;
9. memoria transaccional 15 capas, adjuntos y cola persistente;
10. GUI Directiva V3 preservada e integrada;
11. constructores DEB/SH desde payload canónico;
12. entornos Debian 13/KDE/Wayland nativo y hardware de voz.

No son déficits de la arquitectura general UF: son productos/servicios que UF debe fabricar con su cerebro, motores, pipelines, contratos, infraestructura, ciclo de vida y certificación.

## 8. Criterio de terminación

C05–C26 PASS en orden; checkpoints completos; METAGENTE LUNA certificado en C10; agente exacto integrado desde C11; producto reconstruido; ambos instaladores desde payload canónico; instalaciones independientes; G23/M17/G24 completos; entrega con hashes exactos. El contador C01–C26 solo es 26/26 si C01–C04 también están aprobadas.

## 9. Declaración de no ejecución

Esta V3 corrige el modelo de capacidades y define la utilización integral de UF. Su creación no ejecuta C05 ni C06–C26, no genera RUN_ID contractuales, no modifica el contrato ni certifica METAGENTE/LOUKSNA. La ejecución comienza solo tras aprobación explícita del hash V3 y verificación del estado contractual.

**Resultado esperado:** una sola misión maestra gobernada por UF; C05 se cierra primero y UF continúa automáticamente C06, C07, C08… hasta C26, sin pedir al usuario que vuelva a diseñar cada fase y sin saltarse gates.

---

## 10. Addendum obligatorio — fuentes reproducibles y reanudación exacta

Este apartado se incorpora de forma append-only a V3. No reemplaza, reescribe ni altera las secciones anteriores, la V1 de C05, el contrato ni los artefactos históricos.

### 10.1 Fuentes obligatorias antes de ejecutar C05

UF y el equipo ejecutor DEBEN leer íntegramente, registrar y reconciliar estas fuentes antes de autorizar la primera ejecución contractual de C05:

1. **Autoridad contractual:** `PROTODEFINITIVO.txt`. Es la única autoridad para condiciones, orden, cantidades, criterios PASS, artefactos obligatorios, gates y reglas de transición. No se modifica.
2. **Especificación reproducible obligatoria:** `PROGRAMA_DE_ENTRENAMIENTO_DE_ALTA_RESOLUCION.txt`, en la raíz del repositorio. Es una entrada normativa-operativa obligatoria para la ejecución reproducible de los 1.000 casos INF: conserva IDs, títulos, operaciones y criterios PASS y establece fixtures deterministas, oráculo independiente, controles negativos/de frontera, repeticiones, estados y evidencia mínima. Debe leerse completa, no solo su encabezado ni una muestra. SHA/blob observado en `main` al preparar este addendum: `c259b6bca37fdfc9711ffda07b3e388e3b9774ff`; verificar nuevamente la referencia y el hash del contenido exacto en la rama/candidato de ejecución antes de usarla. La lectura no autoriza a cambiar sus criterios ni a marcar casos como ejecutados.
3. **Fuente operacional e histórica:** el corpus completo `missions/training-alta-resolucion-20261123/`, incluidos sus registros raíz y todos sus subdirectorios/archivos pertinentes al entrenamiento, C05, resultados, defectos, checkpoints, evolución, validaciones, adjudicaciones, informes y evidencias. Debe inventariarse y leerse íntegramente antes de la ejecución; no basta con leer únicamente `s3/reports` ni el plan. Registrar por archivo ruta, commit/blob, tamaño, hash SHA-256 cuando sea calculable, estado de lectura, relevancia y relaciones de procedencia. Distinguir hechos ejecutados, propuestas, hipótesis, resultados históricos y estados vigentes. El corpus informa el estado y la continuidad; no puede contradecir ni modificar `PROTODEFINITIVO.txt` o los criterios preservados del programa reproducible.
4. **Plan de continuidad:** `C05_UF_INTEGRATED_EXECUTION_PLAN_V1_20261130.md` y los informes/planes históricos relacionados se leen para conservar decisiones, oleadas, casos, hallazgos y trabajo previo, sin sustituir esta V3 ni reescribir el historial.

### 10.2 Reconciliación de fuentes y conflictos

UF debe generar un registro de lectura y reconciliación con referencias exactas, hashes, fechas/commits y estado por fuente. Si existe discrepancia:
- prevalece `PROTODEFINITIVO.txt` para el contrato;
- el programa reproducible conserva sus IDs, operaciones, criterios PASS y requisitos de evidencia dentro de su ámbito;
- el corpus histórico aporta evidencia y contexto, pero un registro histórico no equivale por sí solo a PASS vigente;
- no se resuelve ninguna colisión mediante modificación silenciosa, inferencia o sustitución;
- una contradicción que afecte un criterio, un conteo, la identidad de un caso o la validez de evidencia bloquea únicamente la operación afectada hasta adjudicación trazable, sin reiniciar automáticamente toda la misión.

### 10.3 Punto de reanudación: C05; C01–C04 no se reinician

La misión se reanuda en **C05**, no en C01. Antes de C05, UF realiza solo una verificación de prerrequisitos C01–C04: localiza sus expedientes y evidencias existentes, verifica integridad/hash, commit, criterios, dictámenes y estado actual, y registra PASS/FAIL/BLOCKED/INCONCLUSIVE/NOT_RUN según evidencia real. Esta comprobación no constituye reejecución de C01–C04.

Queda prohibido reiniciar o repetir C01–C04 por defecto, reconstruirlos desde cero o consumir recursos de ejecución en ellos cuando sus evidencias válidas ya existan. Si se detecta una brecha material, regresión, evidencia ausente o inválida, UF debe describir el impacto y proponer/remediar exclusivamente el prerrequisito afectado, con alcance mínimo, trazabilidad y autorización aplicable. Nunca presumir PASS ni convertir una revisión documental en ejecución.

Tras esa verificación, el punto de trabajo es el estado real pendiente de **C05**, reconciliado con V1, el registro de casos, los resultados, defectos, checkpoints y el corpus completo. UF continúa C05 y, una vez alcanzado PASS verificable, avanza en orden C06, C07 … C26 bajo los gates ya definidos. No vuelve a solicitar al usuario que rediseñe cada condición.

### 10.4 Gate de lectura previo a ejecución

No se emite autorización de ejecución C05 mientras falte cualquiera de estas evidencias: (a) lectura completa de `PROTODEFINITIVO.txt`; (b) lectura completa y hash-bound de `PROGRAMA_DE_ENTRENAMIENTO_DE_ALTA_RESOLUCION.txt`; (c) inventario y lectura completa del corpus operacional/histórico indicado, con excepciones de acceso declaradas; (d) reconciliación del estado C01–C04 sin reejecución por defecto; (e) identificación del checkpoint exacto de reanudación C05. Una fuente inaccesible, truncada o parcialmente leída se registra como GAP y bloquea solo las operaciones que dependan de ella. No se declara lectura completa por haber inspeccionado índices, nombres, resúmenes o fragmentos.

**Invariante:** contrato intacto; programa reproducible preservado; corpus histórico inmutable; C01–C04 verificados como prerrequisitos sin reinicio automático; C05 como punto de reanudación; C05→C26 en secuencia; evidencia antes de PASS; fail-closed.
