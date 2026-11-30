# PLAN MAESTRO DEFINITIVO C05–C26 — UNIVERSAL TECHNOLOGY FACTORY

**Versión:** 2.0 — ampliación integral append-only de V1.0  
**Fecha:** 2026-11-30  
**Repositorio:** `Plomillo/luna-linux-bridge`  
**Rama de trabajo:** `plan/uf-c05-c26-master-20261130`  
**Base inspeccionada:** `main` — `8c201c3f78dab836e621399d8375f95eac272ed5`  
**Autoridad normativa:** `PROTODEFINITIVO.txt`  
**Alcance:** C05, C06, C07, C08, C09, C10, C11, C12, C13, C14, C15, C16, C17, C18, C19, C20, C21, C22, C23, C24, C25 y C26.  
**Modo:** planificación integral para ejecución secuencial automatizada por UF, con gates contractuales, evidencia append-only, procedencia, no regresión, rollback y cierre fail-closed.  
**Estado de este artefacto:** PLAN PROPUESTO; NO EJECUTADO; NO APROBADO TODAVÍA COMO AUTORIZACIÓN DE EJECUCIÓN.

---

## 0. Decisión y alcance

Este documento amplía el alcance de `C05_UF_INTEGRATED_EXECUTION_PLAN_V1_20261130.md`, que organiza exclusivamente la materialización y ejecución de C05. V1 se conserva sin modificación como antecedente histórico y plan específico de C05. V2 no lo sustituye ni altera sus criterios: lo incorpora como el primer tramo de un plan maestro que continúa por todas las condiciones contractuales hasta C26.

El objetivo operativo es que, una vez aprobado el plan maestro, **UF gestione la misión completa de forma continua y secuencial**: materialice los planes de cada condición, resuelva sus dependencias, prepare los recursos, invoque las capacidades reales disponibles, identifique e implemente las capacidades faltantes dentro del alcance autorizado, ejecute las pruebas, capture evidencia, repare defectos, solicite validación independiente cuando corresponda y habilite la condición siguiente únicamente después de un PASS contractual.

El usuario no debe tener que diseñar manualmente C06, luego C07, luego C08, etc. La fábrica debe convertir el contrato C05–C26 en una cola de ejecución durable y gobernada. La continuidad automática se refiere a la orquestación dentro del plan aprobado; **no** permite saltarse gates, inventar capacidades, elevar permisos, aprobarse a sí misma ni declarar condiciones PASS por la mera creación de archivos.

### 0.1 Secuencia contractual inmutable

`C05 → C06 → C07 → C08 → C09 → C10 → C11 → C12 → C13 → C14 → C15 → C16 → C17 → C18 → C19 → C20 → C21 → C22 → C23 → C24 → C25 → C26`

- C05 sigue abierto y conserva su plan operativo V1 y sus 26 oleadas internas.
- Las 26 oleadas de V1 son **oleadas internas de C05**, no las 26 condiciones contractuales C01–C26.
- C06–C26 son condiciones distintas, con sus propios objetivos, operaciones, aceptación, pruebas, evidencia y checkpoints.
- C07 tiene una función transversal de reparación inmediata ante fallos detectados antes de su turno formal. La contención y reparación necesaria para evitar propagación se realiza cuando se detecta el defecto; su consolidación contractual y checkpoint formal siguen en C07, después de C06.
- C08 no se inicia como cierre de población hasta que C05 y C07 hayan satisfecho sus criterios y el orden del contrato permita la transición.
- No hay ejecución definitiva de C11–C26 antes de C10 PASS. Antes de C10 solo se permite lectura forense, planificación, preservación y preparación no destructiva expresamente compatible con la regla de transición del contrato.

### 0.2 Una aprobación maestra, no 22 aprobaciones repetitivas

C22 exige plan previo y aprobación explícita. Este documento propone que el usuario pueda aprobar **una sola vez la versión íntegra del plan maestro C05–C26**, identificada por su SHA-256, rama, commit, repositorio, alcance, operaciones permitidas y límites. Esa aprobación autorizaría la ejecución autónoma de las operaciones descritas en todas las condiciones, sin solicitar aprobación redundante por cada archivo, prueba, reparación o etapa interna.

La aprobación no será general ni indefinida: se limita a este repositorio, misión, rama/candidatos autorizados, alcance y versión del plan. Cualquier ampliación material, permiso nuevo, efecto externo no descrito, cambio de criterios o cambio de autoridad exige una nueva aprobación. La solicitud actual del usuario pide elaborar este plan; **no constituye por sí sola aprobación de ejecución ni autoriza cambios materiales**.

---

## 1. Fuentes inspeccionadas y autoridad

### 1.1 Fuentes normativas y de planificación

| Fuente | Rama / ubicación | Uso en V2 |
|---|---|---|
| `PROTODEFINITIVO.txt` | `main` | Autoridad de las 26 condiciones, criterios, dependencias, artefactos, checkpoints y reglas de transición. |
| `PROGRAMA_DE_ENTRENAMIENTO_DE_ALTA_RESOLUCION.txt` | `feat/metagente-luna-1000-casos-alta-resolucion` | Corpus y metodología de acreditación: 1.000 INF, 50 TEO, 15 controles Q5 y evidencias de entrenamiento. |
| `C05_UF_INTEGRATED_EXECUTION_PLAN_V1_20261130.md` | `main` | Plan detallado de C05, 27 motores, 14 familias, dominios, contratos, modalidades, 26 oleadas C05, gates y puente C05-side. |
| `FORENSIC_RECONCILIATION_26_CONDITIONS_20261127.md` | `main` | Línea base histórica de estado, faltantes, evidencias y dependencias; no se toma como estado vivo sin refresco. |
| `UNIVERSAL_TECHNOLOGY_FACTORY/STATUS.md` | `main` | Capacidades UF implementadas, límites reales y estado de certificación de la cadena UF. |
| `UNIVERSAL_TECHNOLOGY_FACTORY/ENGINE_REGISTRY.md` | `main` | Identidad y responsabilidad de M01–M27. |
| `UNIVERSAL_TECHNOLOGY_FACTORY/ENGINE_EXECUTION.md` | `main` | Alcance real de adaptadores deterministas y operaciones acotadas. |
| `UNIVERSAL_TECHNOLOGY_FACTORY/uf.manifest.yaml` | `main` | Identificadores, política de no reasignación y declaración de implementación/certificación. |

### 1.2 Identidad de las fuentes inspeccionadas

- `PROTODEFINITIVO.txt`: blob SHA `c40ca28ef8e515b25c8d8c6b035d4e0a8eebe2bf`; 103.187 caracteres; leído por tramos a través de todo el documento, incluidas las 26 condiciones y la regla final.
- `PROGRAMA_DE_ENTRENAMIENTO_DE_ALTA_RESOLUCION.txt`: blob SHA `c259b6bca37fdfc9711ffda07b3e388e3b9774ff`; 849.313 caracteres; referencia exacta registrada por el informe forense. V2 conserva sus poblaciones y metodología declaradas; la ejecución deberá volver a verificar el blob y su contenido.
- V1 C05: blob SHA `11895d2a74a06f00011c7448e083c972fc6d3232`; 31.543 caracteres; lectura completa en cuatro tramos.
- Informe forense: blob SHA `72e7028dff5fc05c393e99951af78ae784721472`; 12.409 caracteres; lectura completa.
- UF STATUS: blob SHA `3a833dc0005c490599ff547522a1f54dc089b25b`.
- UF ENGINE_EXECUTION: blob SHA `5ba4717dfac1be27bd8e12e9a5616f6e01d04ece`.
- UF ENGINE_REGISTRY: blob SHA `9b2effa38b3e8f625808ebc718674492b3dbfc4f`.
- UF manifest: blob SHA `b86188407b1d7e4d2822c2c2c4cdcadee10877e6`.

La rama `main` inspeccionada tenía HEAD `8c201c3f78dab836e621399d8375f95eac272ed5`. La verificación de ejecución deberá revalidar HEAD, hashes y referencias antes de cualquier operación. Si una fuente cambió, se detiene la compilación del plan y se registra el delta; no se sustituye silenciosamente.

### 1.3 Reglas de lectura y fidelidad

La descomposición de cada condición en este documento deriva de su bloque original en `PROTODEFINITIVO.txt`. Los detalles del entrenamiento se derivan del programa de entrenamiento y del informe forense. Las asignaciones de motores y subsistemas UF son propuestas de implementación, no requisitos añadidos al contrato. Cuando el contrato no define una implementación concreta, V2 la marca como diseño operacional propuesto y exige validación antes de materializarla.

---

## 2. Dictamen forense: qué faltaba en V1

V1 es un plan detallado para C05, no un plan maestro C05–C26. Su tabla de “26 oleadas” descompone la población INF y sus cinco ejecuciones por caso; **no** desarrolla las condiciones C06–C26. Su criterio terminal es “C05 cerrado con evidencia real”. Por tanto, no es correcto utilizar V1 como plan integral de misión.

La omisión se corrige en V2 mediante:
1. incorporación de las 22 condiciones C05–C26 como etapas contractuales distintas;
2. plan de trabajo de UF por condición;
3. mapeo de motores, familias, contratos y pipelines según pertinencia;
4. artefactos, pruebas y gates propios por condición;
5. cola secuencial que solo libera la condición siguiente tras PASS;
6. tratamiento explícito de capacidades UF no implementadas o acotadas;
7. checkpoints CP-C05…CP-C26 y reanudación desde el último checkpoint válido;
8. cadena de validación independiente y certificación final de C26.

No se reescribe V1 ni se cambia el contrato normativo.

---

## 3. Estado real de UF y límites que afectan al plan

La evidencia de `UNIVERSAL_TECHNOLOGY_FACTORY/STATUS.md` distingue:
- procesadores deterministas de especificaciones M01–M27: 27/27;
- adaptadores de ejecución acotada: implementados con alcance limitado;
- pipelines reales por familia: 14 verticales con alcance acotado;
- cadena de evidencia/artefactos y release G23/M17/G24: certificada para el alcance y candidato exactos registrados;
- motores especializados completos M01–M27: no implementados universalmente;
- certificación de la cadena UF: no equivale a que todas las capacidades especializadas de las 14 familias o 27 motores estén completas.

Ejemplos explícitos de límites que V2 debe respetar:
- M04 valida bundles y compila sintácticamente Python; no equivale por sí solo a construir cualquier aplicación.
- M05 puede crear/validar initramfs newc en alcance acotado; no construye kernel ni demuestra arranque.
- M06 verifica artefactos/configuraciones y hashes; no entrena modelos generales.
- M07 evalúa allowlists; no invoca automáticamente herramientas.
- M08 realiza evaluación numérica y entrenamiento lineal acotado; no acredita por sí mismo el entrenamiento de redes neuronales ni la evolución de quinto orden.
- M10 compila bytecode Python; no ejecuta código arbitrario.
- M12 diagnostica logs con alcance acotado; no repara autónomamente el producto.
- M13 compara métricas; no garantiza optimización funcional general.
- M14 evalúa criterios y evidencia técnica; no sustituye al validador contractual ni al evaluador independiente.
- M15 produce análisis de amenazas acotado/heurístico; no equivale a una auditoría integral de seguridad.
- M16 produce ZIP deterministas sin firma; no constituye cualquier instalador final.
- M17 verifica claims/evidencias dentro de su alcance; no certifica por sí solo el producto.
- M18 aporta ledger local append-only con límites; no equivale a almacenamiento WORM ni atestación externa.
- M19–M27 operan sobre formatos y operaciones acotadas; no equivalen a entrenamiento, renderizado o procesamiento multimedia general.

**Regla de fabricación:** cuando una condición necesite una capacidad no disponible, UF debe crear un registro tipado de GAP con especificación, interfaces, dependencias, riesgos, plan de implementación, pruebas y evidencia requerida. La capacidad se implementará mediante un adaptador/runner especializado aprobado. Hasta que sus pruebas y validación estén completas, su estado será `NOT_IMPLEMENTED`, `BLOCKED` o `NOT_VERIFIED`, nunca PASS. No se debe simular una capacidad ni rebautizar un procesador de planificación como ejecución especializada.

---

## 4. Arquitectura operacional maestra de UF

### 4.1 Flujo de control

`CONTRACT_SOURCE → FORENSIC_PARSE → REQUIREMENT_REGISTER → CAPABILITY_GAP_ANALYSIS → CONDITION_PLAN → USER_MASTER_APPROVAL → CONDITION_PREFLIGHT → DEPENDENCY_DAG → AUTHORIZED_MATERIALIZATION → EXECUTION → OBSERVATION → REPAIR_IF_REQUIRED → REGRESSION → EVIDENCE_READBACK → CONTRACT_VALIDATION → INDEPENDENT_VALIDATION → CHECKPOINT → NEXT_CONDITION`

La certificación de C10 y C26 sigue además sus cadenas específicas y no se hereda de la certificación de UF.

### 4.2 Componentes de orquestación que UF debe materializar

| Componente | Responsabilidad |
|---|---|
| Contract Reader | Parsear cada bloque C05–C26 desde el archivo normativo, conservando texto fuente, rango/ubicación, hash y versión. |
| Requirement Extractor | Crear requisitos tipados por condición: objetivo, dependencias, operaciones, entregables, aceptación, pruebas, evidencia y prohibiciones. |
| Condition Registry | Mantener C05–C26, orden, estado, predecessor, checkpoint, hash del plan y evidencia. |
| Capability Resolver | Comparar cada operación con M01–M27, F01–F14, D01–D08, C01–C12, O01–O05 y adaptadores reales. |
| Gap Compiler | Crear órdenes de implementación para capacidades faltantes; no convertir ausencia en ejecución. |
| Plan Compiler | Generar plan versionado y hash-bound por condición, derivado del contrato y el plan maestro. |
| Approval Gate | Verificar aprobación de usuario vinculada a plan, versión, repo, branch, scope y commit. |
| Dependency Scheduler | Ejecutar DAG topológico; no despachar condiciones dependientes bloqueadas. |
| Factory Dispatcher | Invocar APIs reales de los motores y pipelines, con autorización por misión, condición y operación. |
| Specialized Runner Registry | Registrar runners externos/aislados para operaciones que UF no ejecuta de forma nativa. |
| Evidence Collector | Capturar inputs, outputs, logs, stdout/stderr, exit code, recibos, artefactos y hashes. |
| Repair Coordinator | Preservar fallos, diagnosticar, proponer/aplicar reparación autorizada y reejecutar. |
| Regression Manager | Ejecutar pruebas afectadas y reabrir condiciones previas si hay regresión. |
| Contract Validator | Validar criterios del contrato; no delegar la decisión contractual a un motor genérico. |
| Independent Evaluator | Separar productor y evaluador; repetir lectura y pruebas de la evidencia exacta. |
| Checkpoint Manager | Sellar estado, commits, hashes, autorizaciones, pendientes y estado de recuperación por CP-Cxx. |
| Persistent Mission Queue | Mantener el plan C05–C26 y su estado a través de desconexiones/reinicios, sin duplicar ejecuciones. |
| Release Gate | Permitir release solo con C26 PASS, G23 PASS, G24 PASS y hashes de artefactos exactos. |

### 4.3 Artefactos globales nuevos

La fábrica debe materializar, al menos:
- `C05_C26_MASTER_PLAN.json` — estructura ejecutable del plan maestro.
- `C05_C26_REQUIREMENTS.jsonl` — requisitos fuente-vinculados.
- `C05_C26_CONDITION_REGISTER.json` — estados y dependencias C05–C26.
- `C05_C26_CAPABILITY_MATRIX.json` — requisito → motor/familia/pipeline/runner.
- `C05_C26_CAPABILITY_GAPS.jsonl` — capacidades no disponibles, con estado y plan de implementación.
- `C05_C26_EXECUTION_DAG.json` — grafo global con dependencias.
- `C05_C26_APPROVAL.json` — aprobación exacta del plan, cuando exista.
- `C05_C26_RUN_LEDGER.jsonl` — operaciones y recibos append-only.
- `C05_C26_EVIDENCE_INDEX.json` — índice de evidencias por condición.
- `C05_C26_CHECKPOINTS.jsonl` — CP-C05…CP-C26.
- `C05_C26_REPAIR_REGISTER.jsonl` — fallos, causa, parche, repetición y regresión.
- `C05_C26_REGRESSION_MATRIX.json` — pruebas y condiciones afectadas.
- `C05_C26_RELEASE_MANIFEST.json` — solo al llegar a C26; hashes de los dos instaladores.

Los artefactos deben tener esquema versionado, identificadores estables, SHA-256, referencias de fuente y estado real. Los archivos históricos nunca se sobrescriben: cada nueva versión se añade.

### 4.4 Algoritmo de continuidad

1. Leer el último checkpoint consistente.
2. Verificar integridad de ledger, plan, aprobaciones y artefactos.
3. Reconciliar el estado real de GitHub y de runners remotos.
4. Identificar la primera condición no PASS en orden contractual.
5. Verificar que todas sus dependencias estén PASS y que no exista regresión abierta.
6. Si la condición está `NOT_STARTED`, materializar su plan desde el requisito fuente.
7. Si el plan no está cubierto por la aprobación vigente, detenerse y solicitar aprobación.
8. Ejecutar únicamente nodos autorizados y con capacidades verificadas.
9. Capturar evidencia y realizar readback desde almacenamiento persistente.
10. Si hay fallo, preservar resultado original y activar reparación/contención.
11. Ejecutar regresiones relevantes.
12. Validar aceptación contractual e independencia requerida.
13. Crear checkpoint solo con evidencia íntegra.
14. Marcar PASS únicamente tras aceptación completa.
15. Liberar la condición siguiente. No ejecutar el siguiente gate si el anterior no es PASS.

Los subprocesos paralelos solo se permiten dentro de una misma condición cuando el DAG demuestre independencia, recursos disponibles y aislamiento. **Las condiciones C05–C26 nunca se ejecutan fuera de orden ni en paralelo como sustituto de la secuencia.**

---

## 5. Mapa integral C05–C26: trabajo que debe hacer UF

Cada condición tiene su propio plan compilado, orden de trabajo, DAG, recibos, pruebas, evidencia, validación y checkpoint. Las asignaciones M/F que aparecen a continuación son rutas de apoyo; la selección definitiva debe derivarse del análisis de cada requisito y del capability registry. No se exige invocar un motor irrelevante solo para demostrar uso de UF.

### C05 — Ejecución individual de los 1.000 casos

**Contrato:** tres ejecuciones NORMAL limpias, una NEGATIVE y una BOUNDARY por INF; cinco RUN_ID por caso; fixtures, entorno, procedimiento, stdout/stderr, exit code, observado, oráculo, métricas, hashes y expediente individual.

**UF debe:** conservar y ejecutar V1 como plan específico; leer los 1.000 INF de la fuente exacta; conciliar 20 dominios × 50; mantener 50 TEO fuera del contador INF; registrar Q5-01…Q5-15; clasificar, planificar y crear DAG por caso; materializar planes NORMAL/NEGATIVE/BOUNDARY con controles existentes; validar los planes con el compilador C05; despachar exclusivamente al ejecutor C05 especializado; capturar cinco ejecuciones auténticas por caso; reconciliar 5.000 RUN_ID; empaquetar evidencia sin sustituir originales.

**UF:** M01–M03, M04/F02, M06, M07, M09/F06, M10, M11, M12, M13, M14, M15/F09, M16, M17, M18, M20, M21, M22, M23, M24; M05/M25/M26/M27 solo por tipo de artefacto. Mantener las 26 oleadas internas V1.

**Gate / salida:** 1.000 expedientes contractualmente completos y 5.000 ejecuciones auténticas, aceptadas por el compilador/validador C05 y revisión independiente. CP-C05. Ningún test UF se cuenta como ejecución INF.

### C06 — Demostración material de quinto orden

**Contrato:** demostrar evolución recursiva de maquinaria adaptativa M0→M1→M2; diagnóstico, hipótesis, transformación material, experimento, comparación controlada, ablation, reserved test, validación independiente, transferencia a problema nuevo, segunda evolución, no regresión y trazabilidad. Cambiar prompts, herramientas, modelos o código superficialmente no basta.

**UF debe:** materializar protocolo experimental preregistrado; congelar M0 y su hash; definir limitación reproducible y benchmark; preregistrar hipótesis, variable independiente, métricas, umbrales, semillas, datos de entrenamiento/validación/reserva y condiciones de parada; implementar mecanismo adaptativo versionado que transforme la maquinaria que produce/selecciona/evalúa metamodelos; ejecutar M0 y M1 en condiciones comparables; realizar ablations; evaluar test reservado no usado para ajustar; validar independientemente M1; demostrar transferencia a problema nuevo; efectuar segunda evolución M1→M2; repetir controles, no regresión y evaluación independiente de M2. Registrar cada artefacto, dataset, código, configuración, experimento y resultado por hash.

**UF:** M01/M02 para hipótesis y clasificación; M03 DAG; M04/M06/M07 para instrumentación y artefactos; M08 solo para métricas/modelos numéricos dentro de su alcance, nunca como sustituto del entrenamiento adaptativo especializado; M09/M11/M12/M13/M14/M15/M17/M18/M24. Requiere runner especializado de experimentación/evolución si el runtime actual no lo implementa.

**Gate / salida:** dossier M0/M1/M2, comparaciones controladas, ablation, reserved test, transferencia inédita, dos dictámenes independientes, no regresión y CP-C06. Si falta una de estas pruebas, BLOCKED.

### C07 — Diagnóstico forense, depuración y reparación

**Contrato:** ciclo FAIL→CAPTURE→CLASSIFY→ROOT_CAUSE_ANALYSIS→REPRODUCE→INVESTIGATE→CHECKPOINT→REPAIR→RERUN→REGRESSION→VALIDATE; preservar fallos originales y no modificar criterios.

**UF debe:** consolidar el registro de defectos de C05/C06; deduplicar por fingerprint sin borrar registros; asociar cada fallo con RUN_ID, input hash, output, commit, entorno y condición; reproducir; identificar causa confirmada o hipótesis explícita; localizar componente responsable; proponer parche mínimo; verificar autorización; crear checkpoint; aplicar cambio; repetir prueba original, NEGATIVE, BOUNDARY y regresiones relacionadas; conservar diffs y hashes; cerrar cada defecto solo con evidencia posterior.

**UF:** M12 diagnóstico (alcance actual acotado), M13 comparación, M14 pruebas, M15 seguridad, M18 ledger, M17 evidencia, M03 dependencias, M04/F02 para harnesses y runners. Reparación real exige adaptador de escritura/runner autorizado; M12 actual no repara por sí solo.

**Gate / salida:** registro completo de defectos, causas, parches, pruebas y regresiones; cero defectos bloqueantes abiertos para C08; CP-C07. Los fallos originales permanecen inmutables.

### C08 — Reejecución y cierre de los 1.000 casos

**Contrato:** 1.000 esperados, 1.000 ejecutados, 1.000 PASS, cero no ejecutados, cero FAIL sin resolver y cero gaps de aceptación; no promedios.

**UF debe:** reconstruir la lista exacta de casos afectados por reparaciones; reejecutar desde estados limpios las tres NORMAL y controles NEGATIVE/BOUNDARY que correspondan; mantener los cinco RUN_ID y la historia por caso; validar que las reparaciones no invalidaron otros casos; ejecutar regresión de población; recalcular conteos desde expedientes persistentes, no desde resumen en memoria; ejecutar validador C05.

**UF:** M03 DAG, M09 normalización, M11 integración, M13 regresión, M14 criterios, M17 compuerta, M18 ledger, M24 conciliación, F02 runner aislado, M16 empaquetado.

**Gate / salida:** 1.000/1.000 PASS y 5.000/5.000 registros válidos según protocolo C05, validador final PASS y CP-C08. BLOCKED/INCONCLUSIVE/NOT_RUN nunca se promueven.

### C09 — Validación independiente del metagente

**Contrato:** evaluador distinto del productor; inspección de identidad, fuentes, población, expedientes, evidencias, hashes, fallos, reparaciones, reejecuciones, M0/M1/M2, transferencia, competencias y limitaciones; reproducir muestra representativa y pruebas críticas.

**UF debe:** crear paquete de evaluación de solo lectura; fijar el candidato y hashes; asignar evaluador/proceso separado; ejecutar validación poblacional de IDs, estados, duplicados, cinco ejecuciones, controles y evidencia; reproducir muestra preregistrada más pruebas críticas; comprobar evidencia Q5 y C06; verificar procedencia; emitir hallazgos y dictamen firmado/atestado por la cadena autorizada. No permitir que el productor edite evidencia durante la revisión.

**TEO:** conservar los 50 casos separados de los 1.000 INF. El informe forense registra una modificación de misión autorizada que reemplaza la revisión humana como gate por validación automatizada independiente; V2 no la presenta como revisión académica humana ni amplía su equivalencia.

**UF:** M09/M14/M15/M17/M18/M24, M03, evaluador aislado y readback desde artefactos persistentes.

**Gate / salida:** dictamen independiente favorable, método, muestra, artefactos y limitaciones declarados; CP-C09.

### C10 — Certificación y congelación de METAGENTE LUNA

**Contrato:** certificar solo tras C01–C09 PASS; generar manifiestos y resultados; congelar commit, implementación, configuración, dependencias, interfaces, identidad, hashes, evidencias y dictamen. Cambios conductuales posteriores requieren versión y revalidación.

**UF debe:** ensamblar los archivos de certificación enumerados por PROTO; verificar consistencia cruzada y hashes; fijar candidato inmutable; producir manifest SHA256SUMS; ejecutar validación independiente; enlazar certificado al commit exacto; crear etiqueta/referencia protegida sin sobrescribir; registrar versión congelada para C11.

**UF:** M06 integridad de artefactos, M09 esquemas, M14 criterios, M15 cadena de suministro, M17 claims/evidencia, M18 trazas, M16 empaquetado; G23/G24 de agente solo si el protocolo de certificación de agente lo define y mantiene independencia. La certificación de UF no se propaga a METAGENTE LUNA.

**Gate / salida:** `METAGENTE_LUNA_CERTIFIED=PASS`, versión congelada y manifiesto vinculado al SHA; CP-C10. C11 no se libera antes.

### C11 — Incorporación del agente certificado al núcleo de LOUKSNA

**Contrato:** integrar la implementación exacta certificada como componente operativo interno en arquitectura, runtime, orquestación, sesiones, memoria, planificación, ejecución, supervisión, recuperación e interfaz; no proyecto paralelo ni versión simplificada.

**UF debe:** inspeccionar arquitectura y puntos de extensión; elaborar mapa de interfaces; importar el artefacto exacto congelado; resolver dependencias; integrar servicios/runtime; conectar identidad, memoria, planificador, motor de tareas, supervisión y GUI; ejecutar pruebas de contrato y de extremo a extremo; comparar hash/versiones; activar análisis de impacto y revalidación si cualquier cambio afecta comportamiento certificado.

**UF:** M01/M02 diseño, M03 dependencias, M04/F02 manufactura, M06 integridad, M07 política de herramientas, M09 datos, M10 compilación, M11 integración, M12 diagnóstico, M13 regresión, M14 pruebas, M15 seguridad, M17 evidencia, M18 observabilidad, M24 interoperabilidad; F04/F12/F11.

**Gate / salida:** METAGENTE LUNA certificado integrado y ejecutable dentro del núcleo, identidad/version/hash verificados; CP-C11.

### C12 — Congelación de referencias y reconstrucción del producto

**Contrato:** referencia de producto exacta `work/luna-v3-reconstruction-20261119` HEAD `113d63a921cf69fe9f090932a180188bba03d103`, tag y SHA declarados; candidato `candidate/louksna-clean-deb-sh-20261123`; worktree limpio; no merge/rebase/force push ni reescritura de referencias históricas; GUI como fuente de solo lectura; transferencia selectiva y documentada.

**UF debe:** verificar todas las ramas, tags, SHAs, ancestros, árboles y archivos; crear worktree limpio desde referencia aprobada; preservar rama GUI en solo lectura; comparar baseline; transferir cambios de forma selectiva; registrar cada patch y procedencia; verificar que la rama candidata existente no sea sobrescrita; ejecutar pruebas de reconstrucción y no regresión.

**UF:** M02/M03/M04/M09/M11/M12/M13/M14/M15/M17/M18/M24; F02/F06/F09/F11/F12. Las operaciones Git se ejecutan por los mecanismos autorizados, no por una simulación de motor.

**Gate / salida:** candidato limpio y reproducible, refs congeladas, procedencia y baseline verificables, CP-C12.

### C13 — Preservación y depuración de Directiva V3 0.3.0

**Contrato:** preservar GUI fuente y SHA `ec8e4abb9d57ea9708fc273856227b5c41329b3f`; rediseño y dashboard genérico prohibidos; seis apartados: Centro de Mando, Repositorios, Pull Requests, Evidencia, Chat/Llamada, Configuración.

**UF debe:** extraer y comparar estructura, componentes, navegación y comportamiento de referencia; mapear cada apartado a API/servicio real; integrar agente y runtime sin reemplazar GUI; conectar estados reales de tareas, repos, PR, evidencia, voz, memoria y configuración; probar controles, accesibilidad, estados de error y actualizaciones; documentar cada desviación y reparar regresiones visuales/funcionales.

**UF:** M01/M02, M04/F02, M09, M11, M12, M13, M14, M15, M18, M24; F05/F10/F12. Se requiere runtime GUI especializado real; una plantilla F05 o un paquete scaffold no constituye interfaz funcional.

**Gate / salida:** GUI 0.3.0 preservada y funcional con los seis apartados integrados; CP-C13.

### C14 — Identidad única, orquestación, conversación y sesiones concurrentes

**Contrato:** una identidad lógica LUNA; sesiones persistentes de chat/voz/tarea separadas; memoria/contexto con aislamiento; conversación simultánea mientras se trabaja; máximo dos tareas intensivas; conversaciones normales ilimitadas por el contrato; cola persistente; detener por orden explícita, checkpoint y reporte.

**UF debe:** implementar identidad/Task ID/session ID; separar canal conversacional del worker; mantener estado durable de tarea; permitir consultas y mensajes sin bloquear ejecución; manejar múltiples ventanas; implementar dos slots intensivos con aislamiento y cola; diferenciar charla casual, consulta, instrucción dentro de alcance, modificación material y stop; recuperación tras desconexión sin duplicación.

**UF:** M02/M03/M07/M09/M11/M14/M15/M17/M18/M24; F04/F05/F11/F12. Requiere motor persistente de sesiones y colas; M18 ledger no equivale por sí solo a runtime durable.

**Gate / salida:** identidad única, múltiples sesiones y ventanas, dos trabajos independientes y conversación simultánea demostrados; CP-C14.

### C15 — Tokenizador y administrador de contexto

**Contrato:** tokenizador real compatible con modelo remoto, conteo, límites, presupuesto de contexto, segmentación, procedencia y prohibición de truncamiento silencioso; aislamiento entre sesiones y tareas.

**UF debe:** inspeccionar modelo/tokenizer real y licencia/procedencia; fijar versión y hash; implementar tokenización compatible, conteo verificable, context window manager, asignación entre instrucciones/historial/documentos/RAG, segmentación y resumen con registro; mostrar truncamiento/exclusión de forma explícita; comprobar aislamiento y pruebas de límites/OOV/codificación.

**UF:** M01/M02/M06/M09/M10/M11/M14/M15/M18/M22/M24; F03/F06/F07/F12. M22 lexer acotado no es tokenizer de LLM; no presentarlo como tal.

**Gate / salida:** tokenizador del modelo exacto y administrador de contexto funcional, sin truncamiento silencioso; CP-C15.

### C16 — GitHub App y API REST/GraphQL

**Contrato:** GitHub App, instalación, tokens y permisos mínimos; operaciones REST y GraphQL; paginación, rate limits, backoff, idempotencia y vinculación de cada operación al plan autorizado; no secrets en el payload.

**UF debe:** diseñar/implementar GitHub App propia del producto; gestionar private key fuera del repo, installation tokens con expiración/renovación/revocación; aplicar permisos efectivos mínimos; implementar REST/GraphQL, paginación, retry/backoff, rate limits, idempotencia y control de concurrencia; pruebas reales autorizadas para lectura/escritura, PR, issues, checks, Actions, logs y artefactos; auditar secretos.

**UF:** M02/M03/M04/M07/M09/M11/M12/M14/M15/M17/M18/M24; F02/F08/F09/F11/F12. La conexión GitHub usada para desarrollar el repositorio no demuestra que la App dentro del producto esté implementada.

**Gate / salida:** GitHub App del producto operativa y probada con permisos mínimos; CP-C16.

### C17 — Git Database API y motor Git

**Contrato:** blobs, trees, commits, refs, SHA, detección de concurrencia, historial, tags, ramas, PR y recuperación; Git CLI complementa, no sustituye la API.

**UF debe:** implementar operaciones Git Database; verificar SHA esperado y fast-forward/concurrency; proteger refs frente a carreras; crear/leer blobs/trees/commits; manejar conflictos, tags, ramas, PR y recuperación; probar actualizaciones concurrentes, refs movidas externamente, objetos incompletos y restauración.

**UF:** M02/M03/M04/M09/M10/M11/M12/M14/M15/M17/M18/M24; F02/F08/F09/F11/F12.

**Gate / salida:** motor Git Database funcional con integridad de objetos, concurrencia y recuperación verificadas; CP-C17.

### C18 — Webhooks, Actions y puente local-remoto

**Contrato:** webhooks firmados; eventos push/commit/PR/issues/workflow/check suites/branches; dispatch, consulta, logs, artefactos, retry, idempotencia, checkpoints remotos; persistencia independiente de chat/voz; no asumir runner permanente.

**UF debe:** implementar endpoint de webhook y verificación HMAC; deduplicar delivery IDs; persistir eventos; implementar dispatch y polling/recuperación de runs; correlacionar Task ID, workflow/run IDs y artifacts; gestionar timeouts, runner finalizado, pérdida de eventos y reintentos idempotentes; reconectar y reconstruir estado sin duplicar commits/PR/workflows.

**UF:** M02/M03/M04/M07/M09/M11/M12/M14/M15/M17/M18/M24; F02/F08/F09/F11/F12. GitHub Actions existentes de CI de UF no prueban por sí solas este puente empaquetado.

**Gate / salida:** puente local-remoto durable, firmado, idempotente y recuperable; CP-C18.

### C19 — Razonamiento remoto y presupuesto local

**Contrato:** razonamiento pesado en GitHub-hosted runners estándar; LLM local y cómputo pesado local prohibidos; presupuesto de referencia 1 GiB RAM/1 CPU, sin consumo mínimo ni desperdicio; máximo dos tareas intensivas.

**UF debe:** implementar protocolo de job remoto, serialización, validación, IDs, dispatch, recuperación, reintentos y checkpoints; fijar runner/toolchain; medir árbol completo de procesos local mediante cgroups cuando corresponda; medir escenarios normales y dos tareas intensivas; optimizar/encolar/delegar en lugar de consumir artificialmente el presupuesto; registrar resultados y límites de Actions.

**UF:** M02/M03/M04/M07/M09/M10/M11/M12/M13/M14/M15/M17/M18/M24; F02/F08/F11/F12. M08 y motores numéricos no se deben confundir con LLM remoto.

**Gate / salida:** razonamiento remoto real y eficiencia local demostrados, mediciones reproducibles, dos trabajos persistentes dentro del diseño; CP-C19.

### C20 — Voz, STT, TTS y Voice Router

**Contrato:** Whisper.cpp tiny multilingual local CPU; Piper 1.8.0, es_ES-sharvard-medium.onnx + JSON, speaker_id=1, es_ES; Chatterbox Multilingual secundario on-demand remoto; Voice Router primario Piper; no cargar ambos modelos simultáneamente; micrófono/audio crudo local; voz durante tareas; desconexión no cancela; prueba física real o BLOCKED.

**UF debe:** inspeccionar los artefactos y hashes reales; implementar captura local/VAD/Whisper.cpp; integrar Piper y verificar metadata/config/speaker ID y prueba auditiva; integrar Chatterbox como secundario remoto bajo demanda; implementar Voice Router, fallback y aislamiento de modelos; enlazar Voice Session con Task ID sin acoplar ciclo de vida; probar audio físico, corte accidental, reconexión, conversación casual, órdenes explícitas y cambio a chat. Las pruebas virtuales no sustituyen micrófono/altavoz físico.

**UF:** M02/M03/M04/M06/M07/M09/M10/M11/M12/M14/M15/M17/M18/M24/M26; F02/F03/F08/F11/F12/F14. M26 actual valida/transforma WAV/PCM acotado; no implementa STT/TTS.

**Gate / salida:** STT, Piper, Chatterbox, Voice Router y continuidad de voz probados; prueba física real PASS o explícitamente BLOCKED; CP-C20.

### C21 — Memoria persistente, adjuntos, cola y continuidad

**Contrato:** memoria lógica de 15 capas, versionada, con procedencia/auditoría; adjuntos y hashes; lista persistente ilimitada de pendientes; máximo dos tareas intensivas activas; recuperación tras reinicio/desconexión; aislamiento entre tareas.

**UF debe:** implementar almacenamiento transaccional con escrituras atómicas, versionado, backup, cifrado de datos sensibles y recuperación; modelo de permisos por tarea; gestión de adjuntos (metadatos, hash, referencia, almacenamiento y acceso); cola durable con prioridad/orden/dependencias/estados; locks/idempotencia para evitar duplicados; recuperación de procesos remotos; demostrar dos slots y tercer trabajo queued.

**UF:** M02/M03/M04/M07/M09/M11/M12/M14/M15/M17/M18/M20/M24; F02/F06/F08/F10/F11/F12. Ledger M18 no reemplaza la base transaccional de memoria/cola.

**Gate / salida:** memoria, adjuntos, cola, persistencia y recuperación funcionales; CP-C21.

### C22 — Planificación, aprobación, autonomía, detención y orquestación conversacional

**Contrato:** plan completo antes de cambios materiales; aprobación explícita y versionada; autonomía dentro del alcance aprobado; pedir nueva aprobación para cambio material; chat/voz simultáneos; stop explícito con checkpoint e informe; desconexión no detiene; dos tareas intensivas y queue.

**UF debe:** convertir el plan maestro y cada condición en plan hash-bound; registrar autorización con scope exacto; permitir ejecución autónoma de tareas incluidas; clasificar mensajes en consulta, conversación, instrucción cubierta, ampliación material o stop; implementar protocolo stop seguro; checkpoint e informe de plan/completado/pendiente/cambios/riesgos; reanudación explícita; pruebas de desconexión y cambio de canal.

**UF:** M01/M02/M03/M07/M09/M11/M12/M14/M15/M17/M18/M24; F04/F05/F11/F12. La aprobación de este documento todavía está pendiente; no se debe iniciar la implementación material antes de recibirla.

**Gate / salida:** aprobación exacta, autonomía dentro de scope, stop/resume y conversación concurrente probados; CP-C22.

### C23 — Seguridad, autorreparación, depuración y no regresión

**Contrato:** Zero Trust, mínimo privilegio, secretos, validación de origen, auditoría, contenido externo no confiable, reparación sin autoampliación de permisos, sesiones aisladas, persistencia segura, no regresión y rollback.

**UF debe:** crear threat model por superficie; inventariar secretos y permisos; integrar secret scanning/SAST/SCA/SARIF; verificar autenticidad de webhooks; aislar tareas/adjuntos/repos; defender contra prompt injection desde repos/issues/PR/files; controlar credenciales y revocación; hacer que la autorreparación solo opere dentro del plan; exigir checkpoint, pruebas, validación independiente y rollback; medir regresiones y reabrir dependencias.

**UF:** M02/M03/M07/M09/M11/M12/M13/M14/M15/M17/M18/M24; F02/F08/F09/F11/F12. El análisis heurístico M15 y la política M07 no equivalen por sí solos a seguridad completa.

**Gate / salida:** controles de seguridad y autorreparación verificados, no regresión y rollback probados, sin vulnerabilidades críticas/altas abiertas; CP-C23.

### C24 — Auditoría integral, depuración y pruebas funcionales cortas

**Contrato:** inventario de todos los subsistemas; revisar problemas históricos; batería corta de 28 pruebas descritas en PROTO, incluyendo chat, programación, GitHub, plan/aprobación, conversación/voz, desconexión, stop/resume, múltiples sesiones, dos tareas, tercer trabajo en cola, adjuntos, reinicio, recursos y recuperación de fallos. Pruebas de hardware deben ser reales; simulación no cuenta.

**UF debe:** construir matriz requisito→función→prueba→evidencia; ejecutar 28 pruebas en entorno aislado; registrar inputs exactos, outputs, tiempos, recursos, hashes y commit; ejecutar pruebas físicas de voz donde exista hardware; clasificar BLOCKED si CI no dispone de hardware/Wayland real; reparar defectos y repetir pruebas originales y regresiones; auditar issues históricos CP-07 Voice E2E, mTLS, evidencia ficticia, runners, G23/G24, merge, divergencia de ramas e instalación; no marcar resuelto sin prueba posterior.

**UF:** todos los motores pertinentes M01–M27, F01–F14 según requisito, M14/M15/M17/M18 para aceptación/seguridad/evidencia/observabilidad. No se invoca M19–M27 artificialmente; su participación depende de operaciones reales.

**Gate / salida:** 28 pruebas con estados y evidencias; cero fallos bloqueantes; gaps físicos explícitos; auditoría integral y CP-C24.

### C25 — Construcción de LOUKSNA.deb y LOUKSNA.sh

**Contrato:** dos instaladores desde un único payload canónico; build reproducible; locks de dependencias/modelos; mismo agente certificado, GUI, voz, runtime y capacidades; .deb real y .sh autocontenido; paridad funcional; instalación KDE de dos clics; sin dependencias de herramientas de desarrollo.

**UF debe:** congelar source revision; construir payload único; generar SBOM/dependency/model manifests; construir ambos formatos; incluir servicios, GUI, lanzadores, permisos, actualizador/desinstalador y modelos/configs requeridos; comparar payload extraído y manifiestos; ejecutar escaneo de seguridad, integridad y determinismo; documentar diferencias legítimas de formato; instalar en staging y verificar paridad antes de CP-C25.

**UF:** M02/M03/M04/M05/M06/M09/M10/M11/M13/M14/M15/M16/M17/M18/M20/M24; F01/F02/F03/F08/F09/F10/F11/F12. M16 ZIP determinista actual no es constructor .deb ni instalador shell; deben existir constructores especializados y pruebas reales.

**Gate / salida:** ambos artefactos construidos desde payload único, hashes y manifiestos, paridad demostrada y smoke tests previos; CP-C25.

### C26 — Validación independiente, certificación y entrega

**Contrato:** instalaciones limpias independientes para .deb y .sh en Debian 13, KDE Plasma y Wayland nativo; pruebas separadas; G23 independiente; G24 certificación posterior a G23; manifiestos, SHA y release; BLOCKED si el entorno no puede demostrar Wayland nativo o hardware físico; no sustituir con X11/XWayland/containers/simulaciones.

**UF debe:** provisionar dos VMs limpias separadas; verificar Debian 13, KDE y Wayland nativo; instalar un artefacto por VM; ejecutar toda la matriz de instalación, actualización, desinstalación, GUI, chat, agente, GitHub, voz, memoria, persistencia, sesiones, queue, recursos, seguridad y smoke tests; guardar logs y hashes de artefacto instalado; asignar evaluador G23 separado del productor; comprobar cada artefacto por su hash exacto; ejecutar G24 solo después de G23 PASS con identidad de autoridad distinta; emitir certificados/manifiestos vinculados a SHA-256 de .deb y .sh; publicar release solo con 26/26 PASS y ambos artefactos certificados.

**UF:** M03/M09/M14/M15/M16/M17/M18/M24, workflows de release, G23 y G24. La certificación actual de UF no se transfiere a LOUKSNA ni a sus instaladores.

**Gate / salida:** C26 PASS, G23 PASS, G24 PASS, release autorizado y CP-C26.

---

## 6. Matriz de capacidades y asignación M01–M27

La selección de motores es por función, no por cuota. Los motores transversales más probables son M01/M02/M03/M09/M11/M12/M13/M14/M15/M17/M18/M24. M04–M08 y M10/M16 se emplean en fabricación/entrenamiento/compilación/empaquetado cuando el alcance real lo permita. M19–M27 se invocan solo cuando los artefactos/operaciones lo requieren.

| Motor | Aporte al plan maestro | Límite que debe permanecer visible |
|---|---|---|
| M01 | Interpretación semántica y clasificación de requisitos/casos. | La clasificación debe conservar ambigüedad; el encoder SGNS no es un LLM general. |
| M02 | Planes por condición y órdenes de trabajo. | No autoriza ejecución ni infiere criterios ausentes. |
| M03 | DAG y resolución de dependencias. | Solo ejecuta grafos con motores/adaptadores registrados y autorización explícita. |
| M04 | Harnesses, software, adaptadores, compilación/paquetes. | No construye cualquier aplicación automáticamente; F02 tiene límites y sandbox. |
| M05 | Artefactos de SO/initramfs. | No construye kernel ni certifica arranque. |
| M06 | Artefactos y configuraciones de IA, hashes. | No entrena redes neuronales generales ni valida calidad de modelos por sí solo. |
| M07 | Políticas de herramientas y default-deny. | No ejecuta herramientas por sí mismo. |
| M08 | Métricas y entrenamiento lineal acotado. | No es el motor de evolución de quinto orden. |
| M09 | Esquemas, registros, datasets, integridad. | Validación estructural no equivale a aceptación de dominio. |
| M10 | Compilación/bytecode y diagnóstico. | No ejecuta código arbitrario. |
| M11 | Contratos e interfaces entre componentes. | Verificar interfaces declaradas no demuestra integración runtime. |
| M12 | Triage/diagnóstico. | No aplica reparaciones autónomas por defecto. |
| M13 | Comparación y no regresión por métricas. | Métricas no sustituyen pruebas funcionales. |
| M14 | Evaluación técnica de criterios/evidencia. | No reemplaza validador contractual ni evaluador independiente. |
| M15 | Threat model y controles de cadena de suministro. | Heurístico/acotado; requiere scanners y pruebas especializados. |
| M16 | ZIP/manifiestos y empaquetado acotado. | No crea DEB ni instalador SH por sí solo. |
| M17 | Claim-evidence gating. | Elegibilidad documental no equivale a certificación completa. |
| M18 | Ledger append-only y readback. | No es WORM ni atestación externa por sí solo. |
| M19 | Cuantización numérica acotada. | No cuantiza modelos de producción de forma general. |
| M20 | Compresión zlib y round-trip. | No sustituye compresión/model packaging especializada. |
| M21 | Análisis de alcanzabilidad/pruning. | No elimina componentes ni demuestra equivalencia conductual. |
| M22 | Lexing regex acotado. | No sustituye tokenizer de modelo ni parser general. |
| M23 | AST aritmético restringido. | No es compilador de propósito general. |
| M24 | Mapeo explícito de esquemas. | Rechaza campos faltantes/colisiones; no reconcilia semántica sin reglas. |
| M25 | Inspección PNG/JPEG/PPM y transformaciones PPM acotadas. | No renderiza ni transforma todos los formatos. |
| M26 | Validación/normalización WAV PCM. | No implementa STT/TTS ni codecs generales. |
| M27 | Inspección estructural MP4/WebM. | No decodifica ni renderiza vídeo. |

---

## 7. Matriz de producto y ciclo de vida

Las familias F01–F14, dominios D01–D08, contratos universales C01–C12 y modalidades O01–O05 de V1 se conservan. Para C06–C26 se asignan según el artefacto:
- F01/F08: SO, VMs, runners, topologías, recursos y entornos.
- F02/F04/F05/F11/F12: software, agente, interfaz conversacional, automatización y producto compuesto.
- F03/F06/F07: modelos, datos, tokenizador y conocimiento.
- F09: seguridad y cadena de suministro.
- F10: expedientes, informes y manifiestos.
- F13: hardware cuando haya validación física.
- F14: voz/audio/video y activos multimedia.

Los dominios se asignan a partir de los requisitos originales y se conservan junto con cualquier clasificación C05 preexistente. Los contratos universales se aplican transversalmente: artefacto, ejecución, dependencias, evidencia, reparación, integración, refinamiento, transformación, lenguaje, recursos, multimedia e interdisciplinariedad. Las modalidades O01–O05 describen fabricar, reparar, optimizar, refinar e integrar; no reemplazan las condiciones.

---

## 8. Plan de ejecución automático: cómo UF recorrerá C05–C26

### 8.1 Admisión de misión

- Cargar `PROTODEFINITIVO.txt` y verificar SHA.
- Cargar V1 y mantenerlo como subplan C05.
- Cargar corpus y evidencias previas.
- Construir los 22 expedientes de condición.
- Detectar el primer estado real no PASS y sus dependencias.
- Validar rama, permisos, runner, capacidad y autorización.

### 8.2 Compilación integral anticipada

Antes de iniciar la ejecución de C05, UF debe materializar planes preliminares para C05–C26, con dependencias, operaciones, gaps, recursos, criterios y evidencia. La planificación anticipada de C06–C26 no equivale a ejecutar esas condiciones ni permite alterar la regla C10 para reconstrucción definitiva. Cada plan se vuelve a compilar contra el estado real cuando llega su turno.

### 8.3 Ejecución secuencial

- Ejecutar C05 conforme a V1.
- Al alcanzar C05 PASS, crear checkpoint y habilitar C06.
- Ejecutar C06; solo tras PASS habilitar C07.
- Ejecutar C07 formalmente; reparar y consolidar todos los defectos.
- Solo tras C07 PASS habilitar C08.
- Continuar del mismo modo hasta C26.
- No solicitar al usuario que vuelva a escribir el plan de la condición siguiente: UF lo deriva de la fuente y el plan maestro ya aprobado.
- No iniciar la condición siguiente si la actual está BLOCKED, FAILED, AWAITING_VALIDATION o REOPENED.
- Si una reparación afecta una condición anterior, reabrir esa condición y recalcular los estados dependientes.

### 8.4 Continuidad y reporte

El runtime guarda Task ID, Mission ID, plan hash, condición activa, etapa, commit, runner/run ID, checkpoint, operaciones pendientes, evidencia y errores. La desconexión de voz/chat no detiene la misión. Una orden explícita de stop pausa de forma segura, sella checkpoint y produce informe de plan, avance, cambios, riesgos y pendientes. La reanudación retoma desde el último checkpoint verificado sin duplicar operaciones.

---

## 9. Gates y checkpoints C05–C26

Cada condición debe tener:
- `CP-Cxx/condition.json`;
- plan compilado y SHA;
- requisitos fuente-vinculados;
- dependencias y DAG;
- autorización exacta;
- entradas/fixtures y hashes;
- recibos de cada motor/runner;
- stdout/stderr/exit code cuando aplique;
- resultados observados;
- pruebas y regresiones;
- evidencia y SHA256SUMS;
- validación contractual;
- validación independiente cuando el contrato la exija;
- commit/candidato;
- dictamen PASS/FAIL/BLOCKED;
- registro de rollback/reapertura.

| Condición | Gate terminal obligatorio |
|---|---|
| C05 | 1.000 expedientes y 5.000 ejecuciones reales; validador C05 PASS. |
| C06 | M0→M1→M2, controlled comparison, ablation, reserved test, transferencia y validación independiente. |
| C07 | Fallos preservados, causas, reparaciones, reejecución y regresiones cerradas. |
| C08 | 1.000/1.000 PASS; cero pendientes o gaps de aceptación. |
| C09 | Dictamen independiente del agente y población. |
| C10 | Certificación y congelación hash-bound de METAGENTE LUNA. |
| C11 | Agente certificado integrado y ejecutable en núcleo. |
| C12 | Referencias congeladas y candidato reconstruido con procedencia. |
| C13 | Directiva V3 0.3.0 preservada y funcional. |
| C14 | Identidad única, sesiones y dos tareas concurrentes probadas. |
| C15 | Tokenizador real y context manager sin truncamiento silencioso. |
| C16 | GitHub App y REST/GraphQL reales con permisos mínimos. |
| C17 | Git Database API y motor Git con concurrencia/recuperación. |
| C18 | Webhooks/Actions/puente remoto durable y recuperable. |
| C19 | Razonamiento remoto y presupuesto local medido. |
| C20 | STT/TTS/Voice Router y continuidad vocal probados. |
| C21 | Memoria, adjuntos, cola y recuperación probados. |
| C22 | Plan/aprobación/autonomía/stop/resume/conversación demostrados. |
| C23 | Seguridad, autorreparación controlada, no regresión y rollback. |
| C24 | Auditoría integral y batería de 28 pruebas. |
| C25 | DEB y SH desde payload único, paridad y hashes. |
| C26 | Instalación independiente, G23 PASS, G24 PASS y release. |

Los checkpoints no son certificados por existir. Solo se marcan PASS cuando la evidencia completa es leída de vuelta y validada. G23 y G24 pertenecen a C26 y no son condiciones adicionales.

---

## 10. Reparación, no regresión y rollback transversal

Toda condición utiliza el ciclo:

`DETECT → CAPTURE → CLASSIFY → ROOT_CAUSE → REPRODUCE → CHECKPOINT → REPAIR → RERUN → REGRESSION → VALIDATE → READBACK`

- Conservar el resultado fallido original y sus hashes.
- No modificar criterios ni oráculos para producir PASS.
- No permitir que el mismo proceso productor se certifique a sí mismo.
- Ejecutar pruebas negativas y de frontera de la reparación.
- Vincular cada cambio con diff, causa, autorización, commit y recibo.
- Reabrir condición previa cuando cambie una dependencia o evidencia crítica.
- Restaurar el checkpoint anterior si el cambio rompe invariantes.
- No eliminar logs, evidencias ni artefactos históricos.
- Fallos en capacidades faltantes se registran como GAP/BLOCKED; no se sustituyen por simulaciones.

---

## 11. Riesgos y bloqueos identificados

1. **Plan V1 limitado a C05:** corregido en estructura por esta V2; aún requiere revisión y aprobación.
2. **Motores UF especializados:** 27/27 procesadores de especificación no equivalen a 27 motores completos. Varios adaptadores solo ejecutan operaciones acotadas.
3. **Runners especializados:** entrenamiento adaptativo, integración de producto, GitHub App, voz física, tokenizador, almacenamiento persistente, .deb/.sh y VMs Wayland requieren implementaciones específicas y pruebas reales.
4. **C05 no cerrado:** el informe forense del 27-11 registró 1.000 dossiers NOT_RUN, ausencia de 5.000 ejecuciones y C05 NOT_PASSED. Este estado debe refrescarse antes de ejecutar.
5. **C06 evidencia inexistente en el informe histórico:** no se acreditaban M0/M1/M2, controlled comparison, ablation, reserved test, transferencia y validación independiente.
6. **C07 consolidación incompleta:** el informe histórico no tenía registro completo de defectos, causas, reparaciones y regresiones.
7. **C09–C10 bloqueadas por etapas anteriores:** no se deben anticipar.
8. **C12 referencias protegidas:** comprobar cada SHA antes de usarlo; no sobrescribir ramas ni tags.
9. **Voz física y Wayland nativo:** si el runner no ofrece hardware o entorno gráfico real, marcar BLOCKED y programar runner compatible.
10. **Certificación UF:** la certificación de la cadena UF valida el alcance registrado y no certifica automáticamente LOUKSNA ni METAGENTE LUNA.

---

## 12. Secuencia de implementación del propio plan maestro

Antes de ejecutar C05–C26, la implementación de V2 deberá completar esta preparación del sistema de planificación:

1. Validar el documento contra `PROTODEFINITIVO.txt` y V1.
2. Materializar el esquema de 22 condiciones y sus requisitos.
3. Construir el parser fuente-vinculado y el registro de dependencias.
4. Implementar el compilador de planes por condición.
5. Implementar la matriz de capacidades y GAPs.
6. Implementar el scheduler secuencial y su bloqueo fail-closed.
7. Implementar el registro append-only y checkpoint/recovery.
8. Implementar los contratos de recibos de runners especializados.
9. Implementar la vista de estado C05–C26 y el informe de stop/resume.
10. Validar con pruebas negativas: condición fuera de orden, dependencia ausente, plan alterado, permiso no autorizado, evidencia faltante, hash divergente, runner simulado, regresión y checkpoint corrupto.
11. Validación independiente de la planificación y su trazabilidad.
12. Presentar al usuario el plan final compilado y su SHA-256 para aprobación única.

Esta preparación no debe marcar C05–C26 como ejecutadas. Su salida es un plan maestro ejecutable, un motor de orquestación validado y un expediente de aprobación.

---

## 13. Criterio de terminación global

La misión solo termina cuando:
- C05…C26 están PASS en orden contractual;
- cada CP-C05…CP-C26 contiene evidencia completa y verificable;
- METAGENTE LUNA está certificado en C10 y su versión exacta integrada en C11;
- C12–C24 están implementadas y probadas;
- ambos instaladores se construyen desde payload canónico en C25;
- cada instalador se valida por separado en C26;
- G23 independiente PASS;
- G24 certificación PASS;
- SHA-256 exactos de `LOUKSNA.deb` y `LOUKSNA.sh` están incluidos en manifiestos/certificado;
- release autorizado;
- no quedan defectos críticos/altos, regresiones abiertas ni evidencia obligatoria faltante.

`GLOBAL_CONDITION_COUNTER = 26/26` solo cuando las 26 condiciones C01–C26 del contrato estén válidamente aprobadas. El plan de trabajo C05–C26 cubre las 22 condiciones finales; no redefine ni elimina C01–C04.

---

## 14. Declaración de no ejecución

La creación y revisión de este plan no ejecuta C05 ni C06–C26, no modifica los criterios del contrato, no crea RUN_ID contractuales, no genera resultados de casos, no certifica capacidades UF ni declara ningún checkpoint PASS.

**Estado esperado al aprobar V2:** `MASTER_PLAN_APPROVED`; misión aún en el estado real que determine el último checkpoint verificado.

**Objetivo:** UF se hace cargo de la orquestación de todo el recorrido C05–C26 dentro del alcance aprobado, y avanza automáticamente de una condición a la siguiente, sin saltos, sin exigir al usuario que diseñe cada plan sucesivo y sin fingir capacidades o resultados.


---

## AVISO DE VERSIÓN — V2 SUPERSEDIDA POR V3 (2026-11-30)

Esta V2 se conserva íntegra como registro histórico de la primera ampliación C05–C26. Tras la auditoría forense del release UF certificado, se detectó que su descripción de las capacidades UF subestimaba el alcance real de los 27 motores, las 14 familias, la ejecución DAG, los pipelines y las cadenas intermotor. **V2 no debe utilizarse como plan operativo vigente.**

La revisión corregida y vigente para evaluación es:

- Auditoría: UF_FORENSIC_CAPABILITY_AUDIT_20261130.md
- Plan maestro: C05_C26_UF_MASTER_EXECUTION_PLAN_V3_20261130.md

V3 conserva la secuencia C05–C26 y los gates contractuales, pero toma como baseline el release UF certificado exacto 9ff3a30cdb369b821b839a1d40ebbe0997b063d5, reutiliza las operaciones ejecutables M01–M27, los pipelines F01–F14 y las integraciones verificadas, y restringe los GAP a capacidades específicas aún no cubiertas. Esta anotación no borra ni reescribe el contenido histórico de V2.
