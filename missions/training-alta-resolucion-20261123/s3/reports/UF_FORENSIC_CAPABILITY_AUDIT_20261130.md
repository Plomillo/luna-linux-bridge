# AUDITORÍA FORENSE DE CAPACIDADES UF CERTIFICADA

**Fecha:** 2026-11-30  
**Repositorio:** Plomillo/luna-linux-bridge  
**Release UF certificado:** 9ff3a30cdb369b821b839a1d40ebbe0997b063d5  
**HEAD actual inspeccionado:** 8c201c3f78dab836e621399d8375f95eac272ed5  
**Resultado:** CONFIRMACIÓN DE CERTIFICACIÓN DEL RELEASE UF + CORRECCIÓN DEL MODELO DE CAPACIDADES UTILIZADO EN V2  
**Alcance:** arquitectura, 27 motores, runtime, pipelines F01–F14, integración intermotor, pruebas, evidencias, workflows G23/M17/G24 y aplicabilidad a C05–C26.  
**Naturaleza:** auditoría documental y de código del repositorio; no constituye una nueva certificación ni ejecuta las condiciones C05–C26.

---

## 1. Dictamen ejecutivo

La caracterización de UF en V2 como una plataforma principalmente compuesta por «adaptadores» y con capacidades mayoritariamente pendientes es incompleta y subestima la implementación real.

UF dispone de una arquitectura modular de fábrica, con 13 áreas raíz, 14 familias de productos, 27 motores especializados e interdisciplinarios M01–M27, 8 dominios de conocimiento, 12 contratos universales y 5 modalidades de ciclo de vida. Tiene runtime de despacho, procesadores especializados, operaciones ejecutables por motor, autorización por misión, DAG de ejecución intermotor, pipelines de manufactura por familia, validación de aceptación, recibos, readback, ledger operacional y una cadena independiente de certificación.

Los motores no son simples adaptadores de transporte. Son unidades especializadas con identidad, responsabilidad, interfaz, operación implementada, validación de entrada, límites explícitos, autorización y recibo. La ejecución disponible es real y autónoma dentro de las operaciones registradas y del ámbito autorizado; no debe confundirse con ejecución arbitraria ilimitada ni con capacidades generales que el código no implementa.

**Conclusión de corrección:** el plan C05–C26 debe usar UF como fábrica ejecutora y coordinadora principal. No debe tratarla como un mero proveedor de plantillas ni proponer reconstruir desde cero capacidades ya implementadas. Los GAP deben limitarse a capacidades específicas que la evidencia demuestra que faltan para LOUKSNA/METAGENTE o para operaciones fuera del alcance funcional vigente.

## 2. Identidad y alcance certificado

### 2.1 Release certificado

El registro STATUS.md identifica el estado CERTIFIED y documenta esta cadena:

| Etapa | Workflow | Run | Resultado |
|---|---|---:|---|
| Productor | UF specification validation | 46474822975 | PASS |
| G23 + M17 | UF G23-M17 authority chain | 46475104701 | PASS |
| G24 | UF G24 independent certification | 46475307259 | PASS |

Los tres runs están completados sobre el candidato exacto 9ff3a30cdb369b821b839a1d40ebbe0997b063d5.

El artefacto publicado uf-g24-certified-release-chain tiene ID 15405166848 y SHA-256 0cad3b33bbfbf1368fb8e89baaa80ad3b42e0956e248f212d120090bdee7f2b1.

La cadena aplica G23 como lectura independiente de solo lectura; M17 verifica la atestación G23 y emite elegibilidad para revisión independiente, sin certificar; G24, con workflow e identidad distintos, verifica G23/M17, emite el certificado de alcance y atesta el certificado exacto mediante GitHub Artifact Attestations/Sigstore.

### 2.2 Qué certifica y qué no certifica

La certificación confirma el release UF y el alcance de evidencia registrado para el candidato exacto: validación productora, integridad del paquete de evidencia, readback independiente, identidad de evaluador separada, verificación M17, revisión G24, vinculación a commit/manifiesto y atestaciones verificadas.

No transfiere automáticamente la certificación a LOUKSNA, METAGENTE LUNA, otro commit, otra rama, un producto derivado o una capacidad no incluida en el alcance. Tampoco convierte una operación acotada en una capacidad universal ilimitada.

### 2.3 Diferencia entre release certificado y HEAD posterior

El HEAD actual inspeccionado es 8c201c3f78dab836e621399d8375f95eac272ed5. La comparación con el candidato certificado 9ff3a30cdb369b821b839a1d40ebbe0997b063d5 muestra cuatro commits posteriores y cambios en STATUS.md, uf.manifest.json, uf.manifest.yaml e incorporación del plan V1 de C05. La comparación no reporta cambios en el código runtime, motores, pipelines ni workflows UF.

Por política de no propagación, el plan debe fijar como baseline certificado el candidato 9ff3a30cdb369b821b839a1d40ebbe0997b063d5 y conservar el HEAD actual como referencia documental posterior. No se debe declarar que el certificado G24 cubre automáticamente el commit 8c201c3.

## 3. Arquitectura de fábrica verificada

| Capa | Capacidad disponible |
|---|---|
| A01 Gobernanza | Autoridad, políticas, seguridad, procedencia, auditoría y rollback. |
| A02 Cerebro central | Interpretación, clasificación, razonamiento interdisciplinario, planificación y decisión, con capacidades M01/M02. |
| A03 Orquestación | Workflows, dependencias, concurrencia, checkpoints y recuperación; runtime de pipelines, DAG y ledger dentro de su alcance. |
| A04 Taxonomía | 14 familias F01–F14 con pipelines de aceptación funcional acotada. |
| A05 Motores | 27 motores M01–M27 con contratos, procesadores y operaciones ejecutables. |
| A06 Infraestructura | Perfiles para cómputo, almacenamiento, bases de datos, contenedores, red y GPU; no se presume despliegue universal. |
| A07 Transformación | Operaciones reales de cuantización, compresión y análisis de adelgazamiento. |
| A08 Ingeniería lingüística | Lexing y compilación/evaluación de lenguaje aritmético restringido, además de compilación Python acotada. |
| A09 Multimedia | Transformaciones PPM, normalización/análisis WAV PCM e inspección MP4/WebM. |
| A10 Ciclo de vida | Manufactura, reparación, optimización, refinamiento e integración como modalidades. |
| A11 Validación/certificación | M14, M17, readback independiente y workflows G23/G24. |
| A12 Contratos | C01–C12 para artefactos, ejecución, dependencias, evidencia, reparación, integración, refinamiento, transformación, lenguajes, recursos, multimedia e interdisciplinariedad. |
| A13 Proyectos | Workspaces aislados, misión, plan, manifiesto, artefactos y evidencia. |

El registro transversal D01–D08 es infraestructura de conocimiento interdisciplinaria. No es una familia de productos ni un motor adicional.

## 4. Auditoría de M01–M27

El runtime engine_runtime.py dispone de contratos y despacho 27/27. engine_processors.py implementa procesadores deterministas 27/27. engine_execution.py contiene rutas de ejecución especializadas para los 27 IDs, autorización explícita ligada a misión y motor, ejecución in-process acotada y recibos hash-bound. M03 puede ejecutar un DAG autorizado de motores registrados, transferir salidas reales entre nodos ancestros, verificar capacidades requeridas y abortar downstream ante fallos.

La suite tests/test_engine_execution.py contiene 98 métodos de prueba. El inventario validate_m01_m27_executed_acceptance.py ejecuta esa suite, asigna resultados a motores y exige pruebas ejecutadas para 27/27. El workflow certificado incorpora además evidencias de integración separadas. Una prueba unitaria PASS no se convierte por sí sola en certificación de producto.

| Motor | Operación funcional que UF debe aprovechar | Frontera que debe respetar |
|---|---|---|
| M01 | Encoder semántico local SGNS, clasificación de texto/intención/familia, similitud coseno, cobertura/OOV, evidencia por cláusula y clasificación vectorial. | Corpus/dominio y vocabulario limitados; no es LLM general ni autoriza ejecución. |
| M02 | Descomposición de objetivos, work items, gates de restricciones, entregables, aceptación, verificación, dependencias, riesgos y milestones; valida resultados y outputs reales. | No inventa criterios ausentes ni autoriza por sí solo. |
| M03 | Resolución topológica, capacidades transitivas, ejecución de DAG autorizado, bindings JSON-Pointer desde ancestros, recibos por nodo y aborto fail-closed. | Solo motores registrados y operaciones permitidas; no ejecuta shell ni código arbitrario. |
| M04 | Validación de bundles fuente, compilación sintáctica y manufactura de software F02 con runner Docker fijado por digest, tests, paquete y recibos. | F02 Python aceptado no equivale a cualquier lenguaje o aplicación imaginable. |
| M05 | Inspección de imágenes y construcción determinista de initramfs newc con /init, manifiesto y hash; inspección de cabecera SquashFS. | No construye kernel ni prueba arranque completo de una distribución. |
| M06 | Validación de configuración y ciclo de vida/integridad de artefactos de modelo con hash. | No implica entrenamiento general ni calidad de modelos. |
| M07 | Política de herramientas allowlist/denylist, default-deny, autorización y aceptación aislada de herramientas registradas. | Gate de política; la ejecución ocurre por motor/pipeline autorizado, no por invocación irrestricta. |
| M08 | Entrenamiento lineal determinista, evaluación holdout, métricas de regresión y clasificación, matriz de confusión, precision/recall/F1. | No sustituye aprendizaje profundo ni el mecanismo adaptativo de quinto orden. |
| M09 | Validación de datasets JSON contra subconjunto de JSON Schema, ingestión atómica, profiling, duplicados, missingness, drift, cardinalidad y métricas descriptivas. | No certifica verdad semántica, representatividad ni calidad de dominio por sí solo. |
| M10 | Compilación de fuentes Python acotadas a bytecode CPython hash-based, diagnósticos y descarte de parciales ante error. | Compilar no equivale a ejecutar bytecode o código arbitrario. |
| M11 | Compatibilidad de interfaces, versiones y contratos entre componentes; participación en cadenas de integración. | Contrato declarado no demuestra por sí solo despliegue o interoperabilidad runtime. |
| M12 | Triage de logs y detección de firmas de fallos con evidencia y fingerprints. | El triage no confirma automáticamente causa raíz ni aplica por sí solo una reparación. |
| M13 | Comparación de métricas baseline/candidate, dirección de mejora y presupuesto de regresión. | No sustituye pruebas funcionales ni optimiza artefactos automáticamente. |
| M14 | Evaluación de matrices completas de criterios; cada criterio exige resultado y evidencia UTF-8 con SHA-256 verificado; ausencia falla. | Valida criterios declarados; no reemplaza oráculo contractual ni evaluador independiente. |
| M15 | Screening heurístico de amenazas, límites de confianza y riesgos de cadena de suministro; integración F09/SARIF. | No es SAST/DAST/SCA completo ni aprobación automática del riesgo. |
| M16 | ZIP determinista, manifiestos, hashes y empaquetado reproducible. | ZIP no equivale a constructor DEB/SH ni a firma por sí solo. |
| M17 | Gate claim-evidence, verificación de informe G23 y atestación exacta; emite elegibilidad para revisión independiente. | Nunca certifica por sí solo; G24 conserva autoridad separada. |
| M18 | Ledger operacional append-only por workspace, hashes encadenados, secuencia, estados, duración, interrupciones y alertas deterministas. | No es por sí solo WORM remoto, base transaccional de memoria ni notificador externo. |
| M19 | Cuantización simétrica signed-int8 de tensores numéricos con medición de error y gate. | No se presume backend de cuantización de cualquier modelo productivo. |
| M20 | Compresión zlib lossless con round-trip y verificación de integridad. | No equivale a compresores especializados para todos los formatos/modelos. |
| M21 | Análisis de alcanzabilidad, detección de componentes no alcanzables y candidatos de pruning; detección de ciclos. | No elimina componentes ni demuestra equivalencia conductual automáticamente. |
| M22 | Lexer regex ordenado, tokens y offsets, límites de complejidad y rechazo de patrones inseguros. | No es tokenizer de LLM ni parser general. |
| M23 | Compilador AST aritmético restringido a bytecode de pila y evaluación acotada; rechaza llamadas y sintaxis general. | No es backend de compilador general. |
| M24 | Mapeo estructurado explícito entre registros, valida campos requeridos y colisiones. | No infiere reconciliación semántica sin reglas explícitas. |
| M25 | Inspección PNG/JPEG/PPM y transformaciones de buffers P6 PPM (flip/rotación). | No transforma PNG/JPEG de forma general. |
| M26 | Validación RIFF/WAVE y PCM, duración, peak/RMS y normalización de amplitud preservando formato. | No implementa STT/TTS ni codecs generales. |
| M27 | Inspección estructural MP4 ISO-BMFF y WebM EBML, cajas/elementos y límites. | No decodifica, renderiza ni transcodifica vídeo. |

Estos son motores con operaciones reales ejecutables, no simples adaptadores de API. Sus límites técnicos se respetan.

## 5. Pipelines de manufactura F01–F14

El workflow certificado exige aceptación de 14 familias. validate_f01_f14_product_acceptance.py declara tres pruebas por familia: positiva, negativa e integración con run_pipeline; 42 pruebas de familia.

| Familia | Capacidad de fábrica que debe reutilizarse |
|---|---|
| F01 Sistemas operativos | Construcción newc initramfs, /init, manifiesto, inspección y empaquetado. |
| F02 Software | Workspace Python, source bundle, compilación M10, runner Docker digest-pinned, tests, paquete y recibo. |
| F03 IA | Entrenamiento lineal/logístico acotado, holdout disjunto, métricas y paquete de modelo. |
| F04 Agentes | Workflow declarativo multi-paso, herramientas built-in, política M07, DAG M03 y referencias de outputs. |
| F05 Chatbots | Diálogo determinista por intención finita, slots, follow-up, fallback, sesión y artefacto. |
| F06 Datos/conocimiento | Ingestión schema-validated, profiling, detección de duplicados/drift, paquete y evidencia. |
| F07 Lenguajes | Lexer M22, compilador M23 y evaluación aritmética restringida. |
| F08 Infraestructura | Topología Docker Compose digest-pinned, contratos, colisiones de puertos y presupuestos CPU/memoria. |
| F09 Seguridad | Scanner estático acotado, SARIF 2.1.0, recibo y estado REVIEW_REQUIRED preservado. |
| F10 Documentos | Markdown/HTML escapado, registro de fuentes/citas, validación de relaciones y paquete. |
| F11 Automatización | Reglas de evento, DAG built-in, autorización, replay ledger local e idempotencia. |
| F12 Productos compuestos | Resolución de dependencias, interfaces/versiones y paquete de integración determinista. |
| F13 Hardware | BOM CSV/JSON, costes, presupuesto, orden de ensamblaje y paquete; no fabricación física. |
| F14 Multimedia | Transformación PPM, normalización WAV PCM e inspección MP4; outputs y recibos hash-bound. |

La aceptación 14/14 es de las operaciones y pruebas declaradas por cada familia; no significa cobertura universal de todas las variantes posibles.

## 6. Integración intermotor ya demostrada

UF debe aprovechar las cadenas ya verificadas cuando la misión las requiera:

- M01 → M02: clasificación semántica a planificación.
- M03 → M10 → M16: dependencias, compilación y empaquetado.
- M04 → M06 → M14: manufactura, integridad de artefactos y aceptación.
- M07 → M14: política de herramientas y aceptación.
- M09 → M08: dataset validado a entrenamiento/evaluación.
- M11 → M14: contratos de interfaz y aceptación.
- M12 → M18 → M14: triage, ledger y validación.
- M13 → M14: comparación de regresión y aceptación.
- M15 → M14: screening de seguridad y aceptación.
- M19 → M20: cuantización y compresión con round-trip.
- M21 → M14: candidatos de pruning y validación.
- M22 → M23: lexing y compilación.
- M25 → M27 → M14: operaciones multimedia y validación.

El manifiesto del productor declara 26/27 de cobertura intermotor; M17 queda reservado para G23/M17. Los 13 validadores de cadena nombrados no deben confundirse con 13 motores: son flujos de aceptación que cubren el mapa declarado.

## 7. Ejecución por condición C05–C26

### C05 — Ejecución individual de los 1.000 casos

**Resultado contractual:** 1.000 expedientes INF individuales; tres ejecuciones NORMAL limpias, una NEGATIVE y una BOUNDARY por caso; 5.000 RUN_ID distintos y auténticos; fixtures fuente-vinculados, entorno, procedimiento, stdout/stderr, exit code, observado, oráculo, métricas, hashes y expediente íntegro.

**Operación UF:**
1. Importar PROTO, V1, programa de entrenamiento y fuentes; fijar SHA de cada una.
2. M01 clasifica requisitos/casos y conserva ambigüedad; M02 genera plan tipado por caso; M09 normaliza datos y metadatos sin alterar fuentes.
3. M03 construye DAG por familia/capacidad y ejecuta operaciones autorizadas; M07 aplica default-deny.
4. Usar M04/F02 para harnesses y runners Python aislados cuando proceda; M10 para compilación; M06 para verificar artefactos de modelo; M11 para contratos; M24 para mapeo de datos.
5. M14 comprueba criterios y evidencia; M12 triage de fallos; M13 compara ejecuciones/regresión; M15 revisa riesgos; M18 conserva ledger; M16 empaqueta expedientes; M17 valida claims/evidencia cuando exista el informe requerido.
6. M19/M20/M21 solo si el tipo de artefacto admite cuantización, compresión o análisis de pruning; M22/M23 para parsers/DSLs restringidos; M25/M26/M27 para artefactos multimedia.
7. Ejecutar cinco corridas auténticas por caso. Las pruebas unitarias UF no se cuentan como RUN_ID INF.
8. Mantener las 26 oleadas internas V1, 20 dominios × 50 casos, 50 TEO separados y 15 controles Q5 sin mezclar poblaciones.

**Gate:** 1.000 expedientes completos y 5.000 ejecuciones verificables, aceptadas por el validador contractual. CP-C05.

### C06 — Demostración material de quinto orden

**Resultado contractual:** evolución recursiva de maquinaria adaptativa M0→M1→M2; comparación controlada, ablation, reserved test, validación independiente, transferencia a problema nuevo, segunda evolución y no regresión.

**Operación UF:**
1. M01/M02 formalizan limitación, hipótesis, variables, métricas, umbrales, dataset y preregistro.
2. M09 crea datasets versionados con separación train/validation/reserved; M06 fija artefactos y hashes.
3. M04/F02 fabrica harness y maquinaria experimental; F04 compone workflow controlado; M03 ejecuta DAG con outputs vinculados.
4. M08 entrena/evalúa modelos numéricos dentro de su alcance; no se lo presenta como sistema de evolución de quinto orden.
5. M11 verifica contratos entre M0/M1/M2; M12 analiza fallos; M13 mide diferencias y regresión; M14 aplica criterios; M15 analiza riesgos; M17/M18 registran claims, evidencias y trazas.
6. Ejecutar M0, producir M1, comparar en condiciones iguales, ejecutar ablations y test reservado; después transferencia inédita y M1→M2 con repetición de controles.
7. Separar productor y evaluador. Ningún resultado declarado por el entrenamiento sustituye reserved test ni validación independiente.

**Gate:** evidencia completa M0/M1/M2, comparación controlada, ablation, reserved test, transferencia, segunda evolución, validación independiente y CP-C06.

### C07 — Diagnóstico forense, depuración y reparación

Consolidar fallos C05/C06 sin borrar registros; deduplicar fingerprints conservando todos los RUN_ID. M12 realiza triage; M01/M02 contextualizan; M03 localiza dependencias; M18 vincula secuencia y eventos; M09 normaliza el registro. Reproducir cada fallo; diferenciar causa confirmada de hipótesis; conservar stdout/stderr, inputs, hashes, commit y entorno. Usar M04/F02 para fabricar y probar el parche/harness; M10 compila cuando aplique; M07 autoriza herramientas; M15 revisa impacto de seguridad. Crear checkpoint; aplicar reparación solo dentro de la autorización; M14 ejecuta pruebas originales, negativas, frontera y regresión; M13 compara baseline; M17/M18 sellan evidencia. Si se requiere edición de repositorio, usar mecanismo GitHub autorizado; no asumir que M12 modifica archivos.

**Gate:** causas, reparaciones, diffs, pruebas y regresiones cerradas; fallos originales preservados; CP-C07.

### C08 — Reejecución y cierre de los 1.000 casos

M03 agenda la población afectada y dependencias; M09 reconcilia IDs; M13 ejecuta comparaciones; M14 valida cada criterio; M18 reconstruye conteos desde ledger; M16 empaqueta; M17 verifica claims/evidencia. Reejecutar desde estado limpio las cinco corridas exigidas o las corridas adicionales prescritas para los casos afectados. No reutilizar un resultado previo como nueva ejecución.

**Gate:** 1.000/1.000 PASS, 5.000/5.000 registros válidos, cero gaps contractuales y CP-C08.

### C09 — Validación independiente de METAGENTE LUNA

UF fabrica paquete de solo lectura con M16 y manifiesto M06/M09; M14 verifica población, criterios y evidencia; M15 revisa seguridad/procedencia; M18 verifica trazas; M17 comprueba claims y atestaciones. G23 proporciona patrón de evaluador distinto, readback sin escritura y binding a candidato, pero se genera expediente específico de METAGENTE LUNA. La modificación autorizada sobre TEO conserva su alcance exacto y no se describe como revisión humana si fue sustituida por evaluación automatizada independiente.

**Gate:** dictamen independiente reproducible, alcance/muestra/limitaciones declarados y CP-C09.

### C10 — Certificación y congelación de METAGENTE LUNA

M06 fija artefactos y modelos; M09 valida manifiestos; M14 verifica criterios; M15 verifica cadena de suministro; M16 empaqueta; M17 evalúa claims/evidencia; M18 sella trazas. G23/G24 de UF sirven como infraestructura de referencia, no como certificado transferible. Generar certificado de METAGENTE LUNA con autoridad, commit, versión, manifiesto y SHA propios; congelar referencias sin sobrescritura.

**Gate:** C01–C09 PASS, candidato exacto congelado, certificado y manifiesto verificables; CP-C10.

### C11 — Integración del agente certificado en LOUKSNA

M01/M02 mapean interfaces y arquitectura; M03 resuelve dependencias; M04/F02 fabrica componentes; M06 verifica agente/modelo; M07 controla herramientas; M09 gestiona configuración/datos; M10 compila; M11 integra interfaces; M12/M13/M14 reparan y validan; M15 asegura; M16 empaqueta; M17/M18 evidencian; M24 adapta esquemas. F04 sirve como motor de workflow de agente y F12 como integración de componentes. Integrar el artefacto exacto de C10, no una versión simplificada.

**Gate:** identidad, hash, interfaces y ejecución del agente certificado dentro del núcleo; CP-C11.

### C12 — Congelación de referencias y reconstrucción

M02 diseña reconstrucción; M03 resuelve dependencias; M04 fabrica; M09 inventaría fuentes; M11 comprueba contratos; M12/M13/M14 inspeccionan y comparan; M15 verifica procedencia; M16 empaqueta snapshots; M17/M18 registran evidencia; M24 mapea metadatos. Usar worktree limpio, refs congeladas, comparación de árboles y transferencia selectiva. Mantener GUI fuente de solo lectura y nunca sobrescribir refs protegidas.

**Gate:** candidato reconstruido desde refs exactas, árbol reproducible y procedencia completa; CP-C12.

### C13 — Preservación y depuración de Directiva V3 0.3.0

F02 fabrica componentes GUI y servicios; F05 aporta patrón de conversación finita donde sea útil; F10 fabrica documentación y manifiestos; F12 integra componentes; M01/M02 interpretan y planifican; M03 ordena dependencias; M11 verifica interfaces; M13 compara; M14 prueba; M15 revisa seguridad; M18 registra; M24 conecta esquemas. Preservar estructura y comportamiento original, seis apartados y referencias hash; no sustituir por dashboard genérico.

**Gate:** seis apartados preservados y conectados a servicios reales; CP-C13.

### C14 — Identidad única, orquestación, conversación y sesiones concurrentes

F04 aporta workflows multi-paso con herramientas built-in; F05 aporta sesión/slots/fallback deterministas; F11 aporta eventos, DAG e idempotencia; F12 integra servicios. M01 clasifica mensajes; M02 planifica; M03 orquesta; M07 aplica política; M09 separa datos de sesión; M11 contratos; M14 pruebas; M15 seguridad; M17/M18 evidencia. UF fabrica la capa de identidad y sesión persistente del producto usando estos componentes como motores reales, sin declarar que F04/F05 ya son LUNA conversacional general.

**Gate:** identidad única, sesiones aisladas, dos tareas intensivas concurrentes y conversación simultánea demostradas; CP-C14.

### C15 — Tokenizador y administrador de contexto

F03/M06 gestionan artefactos de modelo; F06/M09 preparan corpus/documentos; F07/M22/M23 ayudan a parsers/DSLs; M01 interpreta semántica; M02 planifica; M10 compila; M11/M14/M15/M18/M24 integran y validan. Implementar tokenizer real del modelo elegido y context manager compatible con su ventana. M22 lexer no se sustituye por tokenizer LLM. Medir tokens, límites, segmentación, procedencia, aislamiento y exclusiones explícitas; prohibido truncamiento silencioso.

**Gate:** tokenizer/model hash exactos, context manager operativo y pruebas de límites; CP-C15.

### C16 — GitHub App y API REST/GraphQL

F02 fabrica servicio y cliente; F08 modela infraestructura/servicios; F09 analiza seguridad; F11 procesa eventos; F12 integra. M02 diseña scopes; M03 ordena operaciones; M07 controla herramientas; M09 almacena metadatos; M11 contratos; M12 diagnóstico; M14 pruebas; M15 seguridad; M17/M18 evidencia; M24 mapeos. Implementar App real, instalación, tokens de corta duración, mínimos privilegios, REST/GraphQL, paginación, rate limits, backoff, idempotencia y revocación. La conexión GitHub usada para desarrollar el repositorio no demuestra la App empaquetada.

**Gate:** GitHub App del producto operativa, autorizaciones mínimas y pruebas reales; CP-C16.

### C17 — Git Database API y motor Git

F02/F12 fabrican e integran el servicio; M03 gestiona DAG de objetos/dependencias; M10 compila cliente; M11 valida interfaces; M14 prueba; M15 asegura; M17/M18 evidencian; M24 mapea objetos y metadatos; M16 empaqueta fixtures. Implementar blobs, trees, commits, refs, tags, SHA, concurrencia, expected SHA, conflictos y recuperación. La operación GitHub connector de esta sesión no sustituye el motor Git del producto.

**Gate:** Git Database real con integridad de objetos, concurrencia y recuperación probadas; CP-C17.

### C18 — Webhooks, Actions y puente local-remoto

F11 es pipeline base para eventos/DAG/idempotencia; F08 prepara topología; F02/F12 fabrican e integran el bridge; M03 orquesta; M07 autoriza; M09 persiste eventos; M11 contratos; M12 recupera fallos; M14 pruebas; M15 seguridad; M17/M18 evidencias. Extender el replay ledger local a recepción externa firmada, deduplicación de delivery IDs, persistencia, dispatch/polling de Actions, recuperación de runners y correlación Task/Run/Artifact IDs. Los workflows CI de UF son evidencia de fábrica, no prueba de webhook bridge ya empaquetado.

**Gate:** puente firmado, durable, idempotente y recuperable; CP-C18.

### C19 — Razonamiento remoto y presupuesto local

F08 produce topologías digest-pinned y presupuestos; F11 orquesta jobs/eventos; F02/F12 construyen el cliente; M02 planifica; M03 distribuye DAG; M07 limita herramientas; M09 prepara payloads; M10 compila; M13 compara eficiencia; M14 valida; M15 seguridad; M18 telemetría. Ejecutar razonamiento pesado en runners remotos autorizados; medir árbol de procesos local y mantener el presupuesto contractual 1 GiB/1 CPU como techo de diseño, no consumo objetivo. Dos tareas intensivas simultáneas deben ser sostenibles; excedentes van a cola.

**Gate:** ejecución remota real, mediciones locales reproducibles y concurrencia conforme; CP-C19.

### C20 — Voz, STT, TTS y Voice Router

F14/M26 aporta procesamiento real WAV PCM; F03/M06 gestiona modelos/artefactos; F02 empaqueta binarios y servicios; F08 configura ejecución; F11 mantiene eventos; M03 orquesta; M07 controla; M09 conserva metadatos; M10 integra; M14 prueba; M15 seguridad; M17/M18 evidencia. Implementar Whisper.cpp tiny multilingual CPU, Piper con modelo/configuración/speaker_id contractuales y Chatterbox remoto secundario on-demand; Voice Router primario Piper; no cargar modelos incompatibles simultáneamente. M26 no es STT/TTS. Las pruebas de micrófono/altavoz reales no se sustituyen por fixtures WAV.

**Gate:** STT/TTS/Router/continuidad probados; prueba física PASS o BLOCKED explícito; CP-C20.

### C21 — Memoria persistente, adjuntos, cola y continuidad

F06/M09 aporta ingestión, profiling y esquema; F10 empaqueta registros y documentación; F11 aporta ledger local de replay/idempotencia; F08 prepara almacenamiento; F02/F12 implementan e integran servicio; M03 coordina; M07 controla; M18 aporta trazabilidad operacional; M20 comprime cuando sea útil; M14/M15/M17 validan y evidencian. Construir almacenamiento transaccional versionado, modelo lógico de 15 capas, adjuntos hash-bound, permisos por tarea, cola durable, locks, recuperación y aislamiento. El ledger M18 no reemplaza la memoria transaccional.

**Gate:** 15 capas, adjuntos, cola, persistencia, reinicio y recuperación probados; CP-C21.

### C22 — Planificación, aprobación, autonomía, detención y continuidad

M01 clasifica mensajes; M02 produce planes y criterios; M03 administra DAG/estado; M07 verifica autorización; M09 conserva estado; M11 interfaces; M14 pruebas; M15 seguridad; M17/M18 evidencia/ledger; F04/F05/F11/F12 componen agente, conversación, eventos e integración. La aprobación maestra autoriza solo el hash y alcance definidos; mensajes de expansión material requieren nueva aprobación. Implementar stop seguro, checkpoint, resumen de estado, reanudación e independencia del canal chat/voz.

**Gate:** aprobación hash-bound, autonomía dentro del scope, stop/resume y conversación concurrente demostrados; CP-C22.

### C23 — Seguridad, autorreparación, depuración y no regresión

F09 proporciona scanner estático/SARIF; F08 topología; F11 eventos; F12 integración. M07 default-deny; M12 triage; M13 regresión; M14 validación; M15 screening; M17 evidencia; M18 ledger; M03 dependencias; M04/F02 fabricación de parches. Construir threat model, secretos, scopes, aislamiento, autenticidad, protección ante prompt injection, auditoría, reparación autorizada, checkpoint y rollback. M15 es screening heurístico real, no seguridad total.

**Gate:** Zero Trust, reparación limitada, no regresión y rollback verificados; cero críticos/altos abiertos; CP-C23.

### C24 — Auditoría integral y pruebas funcionales cortas

Usar M01/M02 para matriz requisito-función; M03 para DAG; F01–F14 para validar verticales pertinentes; M12/M13 para defectos/regresión; M14 para las 28 pruebas contractuales; M15 para seguridad; M17/M18 para evidencia/telemetría; M16 para paquete. Ejecutar pruebas de chat, programación, GitHub, aprobación, voz, desconexión, stop/resume, sesiones, dos tareas, cola, adjuntos, reinicio, recursos y recuperación. Hardware y Wayland deben ser pruebas reales.

**Gate:** 28 pruebas con resultados y evidencia; gaps físicos explícitos; cero defectos bloqueantes; CP-C24.

### C25 — Construcción de LOUKSNA.deb y LOUKSNA.sh

F02 construye software; F01 aporta payload/estructura de sistema cuando corresponda; F03/F06 aportan modelos/datos; F08 topología; F09 seguridad; F10 documentación; F11 servicios/eventos; F12 integración; F14 multimedia. M03 resuelve dependencias; M04/M05/M06/M09/M10/M11/M13/M14/M15/M16/M17/M18/M20/M24 componen build, validación, empaquetado y evidencia. Crear payload canónico único y construir ambos formatos desde el mismo manifiesto. M16 ZIP no se presenta como constructor DEB/SH: se requieren toolchains reales.

**Gate:** .deb y .sh reproducibles desde payload canónico, locks, SBOM, hashes, paridad y smoke tests; CP-C25.

### C26 — Validación independiente, certificación y entrega

M03/M09/M14/M15/M16/M17/M18/M24 coordinan inventario, validación, seguridad, paquete, evidencia y dictamen. Reutilizar disciplina G23/M17/G24 de UF con expediente específico de LOUKSNA: dos instalaciones limpias separadas, una por instalador, Debian 13 + KDE Plasma + Wayland nativo, pruebas completas, hashes exactos y evaluador distinto del productor. G23 read-only; M17 verifica atestaciones exactas; G24 emite certificado independiente. Si el runner no dispone de Wayland nativo/hardware, BLOCKED; no sustituir con X11/XWayland/containers.

**Gate:** ambos instaladores validados por separado, G23 PASS, M17 elegible y G24 PASS; release y CP-C26.

## 8. Compilación de misión y ejecución autónoma secuencial

### 8.1 Compilación integral anticipada

Antes de ejecutar C05, UF compila los 22 planes C05–C26 en un único grafo maestro: requisitos fuente-vinculados, motores, familias, dominios, contratos, recursos, runners, criterios, riesgos, evidencia y checkpoints. El plan de cada condición se revalida al llegar su turno. La compilación anticipada no ejecuta ni habilita fases posteriores.

### 8.2 Ejecución por gates

1. Leer el último checkpoint válido y determinar la primera condición pendiente.
2. Preparar workspace de misión aislado y manifiesto global.
3. Ejecutar operaciones de la condición actual mediante DAG M03.
4. Invocar motores especializados y pipelines de familia pertinentes.
5. Ejecutar pruebas positivas, negativas, de frontera, integración y regresión.
6. Sellar artefactos, recibos, ledger y manifiestos.
7. Validar con M14 y realizar readback independiente adecuado.
8. Emitir dictamen de condición.
9. Solo con PASS y checkpoint íntegro, habilitar la siguiente condición automáticamente.
10. Si falla, contener, preservar, reparar dentro del alcance y reintentar; no avanzar mientras el gate permanezca abierto.

### 8.3 Aprobación maestra

Una aprobación explícita del usuario puede cubrir una sola vez este plan V3, identificado por SHA-256, repositorio, rama, commit base, misión, operaciones y permisos. No cubre ampliaciones materiales, cambios de autoridad, permisos nuevos, despliegues externos no descritos ni cambios de criterios. Las operaciones rutinarias enumeradas no requieren aprobación repetitiva por cada archivo o prueba.

### 8.4 Estado durable y continuidad

El estado persiste: Mission ID, Task ID, condición, etapa, plan hash, commit, DAG, motores invocados, autorización, inputs, outputs, RUN_ID, checkpoint, hashes, fallos y reintentos. M18 aporta trazabilidad operacional; C21 debe implementar la persistencia transaccional de tareas/adjuntos. Desconexión de chat/voz no equivale a stop. Stop explícito genera checkpoint verificado e informe; resume retoma sin duplicar efectos.

## 9. Artefactos, evidencia y checkpoints

Cada condición produce CP-Cxx con condition.json y plan hash-bound; requisito contractual y referencia fuente; grafo de dependencias y motores/familias activados; autorización por misión/operación/motor; fixtures y hashes; recibos por motor y pipeline; logs/stdout/stderr/exit code cuando corresponda; outputs y manifiesto SHA-256; resultados positivos, negativos, frontera, integración y regresión; dictamen M14; readback/validación independiente cuando el contrato lo exige; commit/candidato, referencias y rollback; estado PASS/FAIL/BLOCKED/INCONCLUSIVE/NOT_RUN.

M18 conserva secuencia operacional; M16 empaqueta; M17 verifica claims/evidencia; G23/G24 conservan separación. Un hash no sustituye firma/atestación; una prueba unitaria no sustituye aceptación contractual.

## 10. GAPs reales: fabricar lo faltante, no reconstruir UF

La auditoría no autoriza a etiquetar los 27 motores como pendientes. Los GAP se limitan a la funcionalidad específica que los contratos C05–C26 necesitan y que las operaciones actuales no cubren directamente:

1. experimento adaptativo de quinto orden M0/M1/M2 con reserved test y transferencia;
2. reparación autónoma de código arbitrario con runner y rollback seguros;
3. runtime LOUKSNA conversacional de identidad/sesiones/colas;
4. tokenizer del modelo concreto y administrador de contexto;
5. GitHub App embebida, REST/GraphQL y gestión de tokens;
6. Git Database completo con concurrencia y recuperación;
7. endpoint de webhooks firmado y puente local-remoto durable;
8. STT Whisper.cpp, TTS Piper/Chatterbox y Voice Router;
9. memoria transaccional de 15 capas, adjuntos y cola persistente;
10. integración de GUI Directiva V3 preservada;
11. constructores reales DEB/SH desde payload canónico;
12. entornos independientes Debian 13/KDE/Wayland nativo y hardware de voz.

Estos no son déficits de la arquitectura general UF: son productos/servicios específicos que UF debe fabricar usando su cerebro, motores, pipelines, contratos, infraestructura, ciclo de vida y certificación.

## 11. Criterio de terminación

La misión termina únicamente cuando C05–C26 estén PASS en orden, cada checkpoint tenga evidencia completa, METAGENTE LUNA esté certificado en C10, el agente exacto esté integrado desde C11, el producto esté reconstruido e integrado, ambos instaladores estén construidos desde payload canónico, cada uno pase instalación independiente, G23/M17/G24 estén completos y la entrega esté vinculada a hashes exactos.

El contador global C01–C26 solo puede ser 26/26 si C01–C04 también están válidamente aprobadas. Este plan cubre C05–C26 sin redefinir prerrequisitos.

## 12. Declaración de no ejecución

Esta V3 corrige el modelo de capacidades y define la utilización integral de UF. Su creación no ejecuta C05 ni C06–C26, no genera RUN_ID contractuales, no modifica el contrato ni certifica METAGENTE LUNA/LOUKSNA. La ejecución comienza solo tras aprobación explícita del hash de V3 y verificación del último estado contractual.

**Resultado esperado:** una sola misión maestra gobernada por UF; C05 se cierra primero y UF continúa automáticamente C06, C07, C08… hasta C26, sin pedir que el usuario vuelva a diseñar cada fase y sin saltarse ningún gate.

---

## 10. Censo adicional del código de pipelines (baseline certificado)

Se inspeccionaron los módulos de runtime de las 14 familias en el commit certificado 9ff3a30cdb369b821b839a1d40ebbe0997b063d5. El censo confirma que no son únicamente documentos de diseño: hay módulos ejecutables especializados con funciones concretas.

| Familia | Módulo runtime | Tamaño inspeccionado | Función de entrada / responsabilidad |
|---|---|---:|---|
| F01 | runtime/os_pipeline.py | 382 líneas | build_linux_initramfs; genera newc, valida rutas/entradas, manifiesto y paquete. |
| F02 | runtime/software_pipeline.py | 271 líneas | verify_python_workspace; compila, ejecuta tests generados en runner digest-pinned, empaqueta y produce recibo. |
| F03 | runtime/model_pipeline.py | 212 líneas | train_linear_regression; entrenamiento y holdout acotados. |
| F03 | runtime/classification_pipeline.py | 284 líneas | train_logistic_classifier; clasificación binaria, métricas y holdout. |
| F04 | runtime/agent_pipeline.py | 265 líneas | run_agent_workflow; workflow multi-paso con seis herramientas built-in: M23, M22, M09, M03, M11 y M12. |
| F05 | runtime/chatbot_pipeline.py | 269 líneas | run_chat_session; intención finita, slots, follow-up, fallback y sesión. |
| F06 | runtime/data_pipeline.py | 164 líneas | ingest_and_validate_dataset; JSON estricto, schema y publicación atómica. |
| F07 | runtime/language_pipeline.py | 161 líneas | compile_arithmetic_program; lexer M22 + compilador/evaluador M23 restringido. |
| F08 | runtime/infrastructure_pipeline.py | 309 líneas | build_container_topology; Compose digest-pinned, interfaces, puertos y presupuestos. |
| F09 | runtime/security_pipeline.py | 252 líneas | scan_f09_workspace; scanner estático Python/configuración y SARIF. |
| F10 | runtime/document_pipeline.py | 326 líneas | render_document; valida estructura/fuentes/citas, render seguro y paquete. |
| F11 | runtime/automation_pipeline.py | 338 líneas | run_automation; evento, reglas, DAG de cinco acciones built-in e idempotencia/replay. |
| F12 | runtime/integration_pipeline.py | 248 líneas | integrate_components; dependencias, interfaces/versiones y paquete determinista. |
| F13 | runtime/hardware_pipeline.py | 308 líneas | create_hardware_bom; BOM, costes, presupuesto, CSV/JSON y paquete. |
| F14 | runtime/media_pipeline.py | 181 líneas | transform_ppm_image / normalize_wav_audio; imagen PPM y audio WAV PCM. |
| F14 | runtime/video_pipeline.py | 384 líneas | inspect_mp4 / probe_mp4_video; inspección ISO-BMFF/MP4 y metadatos de pistas. |

Los 16 módulos anteriores suman 4.334 líneas de runtime de pipelines de familia. Esta cifra es un inventario de líneas de los módulos identificados, no una métrica de calidad ni de cobertura universal.

### Hallazgos operacionales concretos

- F01 aplica límites explícitos a cantidad de archivos, tamaño individual, total y tamaño del archivo newc; normaliza el formato y valida el initramfs generado.
- F02 ejecuta únicamente workspaces generados/confiables en la imagen Docker fijada por digest. El propio módulo declara que no es un sandbox de seguridad de sistema operativo para código arbitrario.
- F03 separa train/holdout y rechaza fuga de datos; hay dos rutas de aprendizaje supervisado acotado: regresión lineal y clasificación logística binaria.
- F04 ejecuta workflows de agente reales, con referencias entre outputs y gate M07; las seis herramientas están cerradas a operaciones UF built-in. No usa shell, red, LLM ni código arbitrario.
- F05 es un chatbot ejecutable de intención/slots y sesión, no un chatbot LLM general.
- F06 rechaza claves JSON duplicadas y constantes no estándar, valida registros y publica solo después de aceptación total.
- F07 crea un artefacto de programa compilado/evaluado en un lenguaje aritmético restringido.
- F08 valida imágenes fijadas por digest, puertos, contratos y recursos agregados; genera topología, no aprovisiona cloud ni despliega servicios.
- F09 produce SARIF y conserva REVIEW_REQUIRED; es scanner estático acotado, no análisis total de seguridad.
- F10 verifica relaciones entre secciones, fuentes y citas, escapa HTML y empaqueta artefactos.
- F11 ejecuta reglas/eventos sobre acciones built-in, conserva replay ledger local y bloquea IDs duplicados; no es listener externo distribuido.
- F12 resuelve dependencias y compatibilidad de interfaces/versiones antes de publicar paquete.
- F13 valida cantidades, costes, presupuesto, orden de ensamblaje y neutraliza fórmulas CSV; no fabrica hardware físico.
- F14 procesa bytes PPM/WAV reales y genera outputs; la inspección MP4 es estructural, no decodificación/renderizado.

### Resultado del censo

La evidencia respalda que UF ya ejecuta pipelines funcionales de 14 familias y compone motores reales. El plan C05–C26 debe orquestar estas capacidades existentes como bloques de manufactura y reservar trabajo nuevo para extensiones de producto no cubiertas, sin rebajar el estado de los motores a «adaptadores» ni declarar capacidades universales no demostradas.


### Corrección aritmética del censo

La suma de las 16 cifras de líneas de la tabla anterior es **4.354 líneas**, no 4.334. Se corrige aquí el total agregado; las cifras individuales por módulo permanecen sin cambios.