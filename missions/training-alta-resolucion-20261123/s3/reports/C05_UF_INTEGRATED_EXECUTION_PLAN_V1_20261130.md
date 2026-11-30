# PLAN DEFINITIVO DE EJECUCIÓN INTEGRADA C05 + UNIVERSAL TECHNOLOGY FACTORY

**Versión:** 1.0  
**Fecha:** 2026-11-30  
**Repositorio:** `Plomillo/luna-linux-bridge`  
**Base UF:** `main`, commit de referencia `a4c45e4a8793763030230a41104bfd01820d032e`  
**Objetivo:** completar la población contractual C05 de 1.000 casos mediante el aprovechamiento coordinado de la infraestructura ya existente de UF.  
**Modo:** ejecución orientada a resultados; trazabilidad integral; preservación de evidencia; no regresión; fail-closed.

---

## 1. Decisión ejecutiva

Se adopta UF como plataforma de apoyo de ingeniería, planificación, fabricación de artefactos, coordinación, ejecución de operaciones deterministas, análisis, validación técnica, observabilidad, empaquetado y consolidación de evidencia para el cierre de C05.

El plan utiliza de manera coordinada:

- los **27 motores M01–M27**;
- las **14 familias de producto F01–F14**;
- los **8 dominios de conocimiento D01–D08**;
- los **12 contratos universales C01–C12**;
- las **5 modalidades de ciclo de vida O01–O05**;
- los 13 subsistemas raíz, el registro transversal de conocimiento, el runtime, los pipelines por familia, los adaptadores de ejecución, los validadores, las pruebas, el sistema de evidencias, la observabilidad, el empaquetado y la infraestructura de liberación.

La aplicación se hará por pertinencia funcional: cada motor, familia, dominio, contrato y modalidad participará donde aporte una operación concreta al caso o al conjunto de casos. Las capacidades compartidas se compondrán en cadenas de trabajo para evitar repetir manualmente tareas que UF puede realizar de forma determinista.

**C05 conserva íntegramente su autoridad contractual y su infraestructura.** UF aporta capacidad de trabajo y coordinación; no sustituye los expedientes, los controles, los oráculos, los ejecutores especializados ni el validador contractual de C05.

## 2. Resultado contractual que debe alcanzarse

La población objetivo permanece fijada en los 1.000 identificadores canónicos:

`MGL5-INF-0001` a `MGL5-INF-1000`.

Para cada caso se debe completar el protocolo ya establecido:

1. Tres ejecuciones NORMAL independientes desde estado limpio.
2. Una ejecución NEGATIVE con el control y resultado esperado ya definidos.
3. Una ejecución BOUNDARY con el control y resultado esperado ya definidos.
4. Cinco RUN_ID distintos y trazables.
5. Fixture vinculado a la fuente y a su hash.
6. Entorno y procedimiento identificados.
7. stdout, stderr, exit code y resultado observado de cada ejecución.
8. Oráculo independiente y métricas.
9. Manifiesto SHA-256 de todos los artefactos.
10. Evaluación contractual, validación independiente y expediente individual completo.

El objetivo cuantitativo es **1.000/1.000 expedientes contractualmente completos y 5.000/5.000 registros de ejecución auténticos**. El estado final solo se declara cuando el validador C05 acepte la población completa y la revisión independiente confirme la evidencia.

## 3. Invariantes de preservación

Este plan no autoriza rediseñar C05 ni modificar sus criterios. Se preservan:

- los 1.000 IDs y su orden canónico;
- la fuente de autoridad y sus fragmentos vinculados;
- los controles NEGATIVE y BOUNDARY ya definidos;
- los oráculos, fixtures autorizados y procedimientos;
- los contratos, esquemas, validadores y reglas de aceptación de C05;
- la separación entre preparación, ejecución, observación, evaluación y validación independiente;
- el registro histórico y toda evidencia anterior;
- los estados NOT_RUN, BLOCKED, FAIL e INCONCLUSIVE cuando correspondan;
- los controles de entorno, aislamiento, autorización y límites de ejecución.

No se convierten pruebas unitarias de UF en ejecuciones C05. No se fabrican RUN_ID, stdout, stderr, fixtures, resultados ni firmas. No se promueve una propuesta de plan a plan ejecutable sin pasar por el compilador y las comprobaciones actuales de C05.

## 4. Arquitectura de cooperación: UF trabaja para C05

Se establece una integración desde el lado de C05. El punto de coordinación será un adaptador/orquestador C05-side que invoque las interfaces existentes de UF y traduzca sus recibos a artefactos consumibles por C05. No se altera la autoridad de UF ni se crea una dependencia de certificación por herencia.

Flujo operativo:

`C05_SOURCE → M01_INTERPRETATION → M02_PLAN → M03_DEPENDENCY_GRAPH → F06_DATA_NORMALIZATION → F04/F11_ORCHESTRATION → SPECIALIZED_C05_EXECUTOR → M14_ACCEPTANCE → M12_DIAGNOSIS → M13_REGRESSION → M15_SECURITY → M18_TRACE → M17_EVIDENCE_GATE → M16_PACKAGE → C05_INDEPENDENT_VALIDATION`

Los nodos se ejecutan solo cuando sus entradas, autorización y dependencias están satisfechas. La salida de cada etapa se vincula por misión, caso, operación, versión, hash y recibo. Los resultados se conservan en el expediente C05 correspondiente.

## 5. Aprovechamiento integral de los 27 motores

| Motor | Trabajo concreto dentro de C05 |
|---|---|
| **M01 — Interpretación semántica** | Interpretar el texto fuente de cada INF, identificar intención, operación, entradas, resultado esperado, restricciones y familia técnica. Usar el encoder distributivo local y clasificación textual cuando el corpus sea pertinente; conservar candidatos ambiguos para resolución explícita. |
| **M02 — Arquitectura y planificación** | Descomponer cada caso en tareas, entregables, criterios, métodos de verificación, dependencias, riesgos y hitos. Producir planes de trabajo tipados para normal, negativo y frontera, vinculados al fragmento fuente. |
| **M03 — Gestión de dependencias** | Construir DAG de operaciones, validar ciclos y dependencias, resolver capacidades registradas y ejecutar grafos autorizados de adaptadores UF compatibles. Transferir salidas tipadas mediante bindings declarados y recibos por nodo. |
| **M04 — Manufactura de software** | Fabricar utilidades, adaptadores, analizadores y harnesses Python de C05; compilar fuentes y construir paquetes reproducibles. Para suites Python compatibles, utilizar el pipeline F02 y su runner Docker fijado por digest. |
| **M05 — Manufactura de sistemas operativos** | Preparar y verificar artefactos initramfs/newc cuando un caso trate imágenes o estructuras de sistema; producir inventarios y hashes para los casos de análisis de sistemas. |
| **M06 — Manufactura de IA** | Verificar integridad de artefactos de modelos/configuraciones que formen parte de fixtures o pruebas de C05; vincular cada artefacto con su digest y metadatos de entrada. |
| **M07 — Manufactura de agentes** | Aplicar políticas default-deny y componer herramientas internas permitidas para flujos deterministas de análisis, preparación y revisión. Mantener las autorizaciones explícitas por misión y operación. |
| **M08 — Entrenamiento y evaluación** | Ejecutar las operaciones de evaluación numérica disponibles cuando C05 incluya métricas, clasificación o predicciones; comparar métricas y generar matrices reproducibles de resultados. |
| **M09 — Datos y conocimiento** | Normalizar registros, validar JSON y esquemas, detectar claves duplicadas y valores no válidos, construir datasets de casos y comprobar integridad estructural de entradas y salidas. |
| **M10 — Compilación y ejecución** | Compilar fuentes Python de soporte, producir bytecode verificable y diagnósticos de sintaxis; usar los resultados como etapa de preparación, no como sustituto del ejecutor de producto. |
| **M11 — Integración e internalización** | Verificar contratos de interfaz, versiones, campos, requisitos y compatibilidad entre el adaptador C05, los pipelines UF y los ejecutores especializados. |
| **M12 — Diagnóstico y reparación** | Clasificar fallos, analizar logs y recibos, localizar firmas conocidas, proponer correcciones concretas y alimentar el ciclo de reparación del código/harness. Toda reparación vuelve a pruebas antes de incorporarse. |
| **M13 — Optimización y refinamiento** | Comparar línea base y candidato, revisar métricas y presupuestos de regresión, detectar degradaciones y priorizar mejoras sin alterar el resultado esperado de C05. |
| **M14 — Pruebas y validación** | Evaluar matrices completas de criterios con evidencia cuyo contenido y SHA-256 se recalculan. Usar esta validación técnica como una capa adicional, manteniendo el validador contractual C05. |
| **M15 — Seguridad y cadena de suministro** | Revisar fuentes, configuraciones, permisos, límites, rutas, procedencia y riesgos de los artefactos/harnesses; generar hallazgos trazables y bloquear la promoción de cambios no resueltos. |
| **M16 — Empaquetado y distribución** | Crear paquetes ZIP deterministas de harnesses, fixtures autorizados, expedientes y lotes de evidencia; producir manifiestos de contenido y hashes para transferencia y archivo. |
| **M17 — Evidencia y certificación** | Comprobar cobertura afirmación-evidencia, hashes, readback y consistencia de los recibos. Proporcionar una compuerta de elegibilidad documental; la decisión contractual de C05 permanece en C05. |
| **M18 — Observabilidad y mantenimiento** | Registrar eventos append-only de cada etapa, secuencias, tiempos, identidad de misión/caso/autorización, hashes y fallos. Verificar la cadena del ledger y detectar ciclos interrumpidos. |
| **M19 — Cuantización** | Aplicar cuantización numérica solo cuando un caso requiera comprobar representación, límites o error de cuantización; medir error y contrastarlo con el umbral de la prueba. |
| **M20 — Compresión** | Comprimir y descomprimir artefactos/datasets, comprobar round-trip e integridad, y reducir el volumen de lotes sin perder evidencia original. |
| **M21 — Adelgazamiento** | Analizar grafos de dependencias y componentes alcanzables para identificar elementos prescindibles en herramientas de soporte; conservar el conjunto original y no eliminar elementos contractuales. |
| **M22 — Ingeniería de lenguajes** | Tokenizar formatos, gramáticas y estructuras textuales acotadas que aparezcan en casos; producir offsets y diagnósticos para analizadores especializados. |
| **M23 — Ingeniería de compiladores** | Ejecutar el DSL aritmético restringido para evaluar expresiones y fórmulas de criterios, métricas y límites con semántica acotada y reproducible. |
| **M24 — Interoperabilidad políglota** | Mapear explícitamente esquemas y campos entre expedientes C05, recibos UF, resultados de runners y manifiestos; rechazar campos ausentes o colisiones. |
| **M25 — Ingeniería de imagen** | Inspeccionar y procesar los formatos de imagen admitidos por la operación existente; comprobar dimensiones, estructura, transformaciones PPM soportadas y hashes. |
| **M26 — Ingeniería de audio** | Validar contenedores WAV/PCM, límites, alineación, duración, peak/RMS y normalización cuando los casos incluyan artefactos de audio. |
| **M27 — Ingeniería de vídeo** | Inspeccionar estructura de contenedores MP4/WebM, límites y cabeceras cuando existan casos audiovisuales; generar informes y hashes estructurales. |

La selección de motor se registra por caso. Los motores transversales M01, M02, M03, M09, M11, M12, M14, M15, M16, M17, M18 y M24 se consideran en la cadena general; los demás se incorporan por la naturaleza del artefacto o de la operación.

## 6. Aprovechamiento de las 14 familias de producto

| Familia | Aplicación al trabajo C05 |
|---|---|
| **F01 — Sistemas operativos** | Workspaces, imágenes, initramfs y estructuras de sistema relacionadas con casos. |
| **F02 — Software** | Adaptadores, harnesses, analizadores, pruebas, compilación, ejecución aislada de suites Python y empaquetado. |
| **F03 — Inteligencia artificial** | Clasificación semántica de casos, evaluación numérica y artefactos de modelos usados en procesos de análisis. |
| **F04 — Agentes inteligentes** | Flujos deterministas con herramientas internas permitidas para ejecutar secuencias de trabajo y transferir salidas tipadas. |
| **F05 — Chatbots** | Interfaz declarativa para consulta de expedientes, estados, bloqueos y resultados de lotes, si se incorpora al flujo operativo. |
| **F06 — Datos y conocimiento** | Registro canónico, normalización, validación de esquemas, inventarios, datasets y conciliación de los 1.000 casos. |
| **F07 — Lenguajes** | Gramáticas, tokenización y evaluación de expresiones restringidas en casos que lo requieran. |
| **F08 — Infraestructura** | Descripción reproducible de topologías y parámetros de entornos de prueba, recursos y configuración de ejecución. |
| **F09 — Seguridad** | Análisis estático SARIF de herramientas y adaptadores, revisión de límites, permisos y superficies de ataque. |
| **F10 — Productos documentales** | Expedientes, informes de ejecución, manifiestos, reportes de cobertura, dictámenes y paquetes documentales. |
| **F11 — Automatización** | Workflows declarativos para preparar, invocar, observar, validar y consolidar operaciones autorizadas. |
| **F12 — Productos compuestos** | Integración del puente C05-UF, contratos de interfaz, dependencias y paquete de integración. |
| **F13 — Hardware especializado** | Inventarios/BOM y descriptores de hardware cuando un caso dependa de arquitectura o recursos físicos. |
| **F14 — Creación multimedia** | Inspección y transformación de fixtures de imagen/audio/vídeo dentro de las operaciones soportadas. |

Las familias se combinan cuando el caso lo requiera; no se limita cada INF a una única familia.

## 7. Dominios, contratos y modalidades

### 7.1 Dominios D01–D08

Cada caso se etiqueta con uno o varios dominios de UF y conserva además su clasificación original C05. El registro de conocimiento transversal se usa para relacionar conceptos, capacidades, fixtures, oráculos, dependencias y resultados. La asignación se deriva del contenido fuente y se almacena con evidencia; no se reemplazan las categorías contractuales existentes de C05.

### 7.2 Contratos universales C01–C12

- **C01 ARTIFACT:** identidad, estructura, versión y metadatos de cada fixture, herramienta, recibo y expediente.
- **C02 EXECUTION:** parámetros, entorno, autorización, repetición, RUN_ID y contexto de cada ejecución.
- **C03 DEPENDENCY:** dependencias y compatibilidad del DAG de operaciones.
- **C04 EVIDENCE:** contenido, procedencia, trazabilidad, hashes y readback.
- **C05 REPAIR:** diagnóstico, corrección, reejecución y verificación posterior.
- **C06 INTEGRATION:** interfaces y adaptación entre UF y C05.
- **C07 REFINEMENT:** preservación de identidad, controles y criterios durante mejoras.
- **C08 TRANSFORMATION:** compresión y transformaciones de artefactos cuando sean aplicables.
- **C09 LANGUAGE:** formatos, gramáticas, analizadores y toolchains.
- **C10 RESOURCE:** cuotas de CPU, memoria, tamaño, tiempo y almacenamiento.
- **C11 MULTIMEDIA:** formatos y metadatos audiovisuales aplicables.
- **C12 INTERDISCIPLINARY:** colaboración trazable de motores y dominios.

### 7.3 Modalidades O01–O05

- **O01 MANUFACTURE:** fabricar el puente, herramientas, planes tipados, fixtures autorizados y expedientes.
- **O02 REPAIR:** corregir los defectos encontrados en adaptadores, harnesses, validadores auxiliares y pipelines de trabajo.
- **O03 OPTIMIZE:** reducir tiempos/costos de procesamiento y empaquetado manteniendo resultados equivalentes.
- **O04 REFINE:** mejorar cobertura, legibilidad, trazabilidad y consistencia sin modificar la semántica de C05.
- **O05 INTEGRATE:** conectar los productos y pipelines UF con el protocolo C05.

## 8. Pipelines y componentes UF que se integran

Se emplean los módulos ya presentes en el repositorio:

1. `runtime/engine_execution.py`: adaptadores M01–M27 con autorización vinculada a misión, motor y payload.
2. `runtime/engine_runtime.py` y `runtime/engine_processors.py`: despacho, procesamiento determinista y órdenes de trabajo.
3. `runtime/capability_registry.py`: resolución de capacidades y compatibilidad de interfaces.
4. `runtime/orchestrator.py`: preflight, coordinación de pipelines, recibos, sellado y validación de workspace.
5. `runtime/agent_pipeline.py` (F04): workflows deterministas con herramientas UF registradas.
6. `runtime/automation_pipeline.py` (F11): automatización declarativa de operaciones internas.
7. `runtime/data_pipeline.py` y `runtime/data_profiling_pipeline.py` (F06): ingestión, normalización y perfilado.
8. `runtime/software_pipeline.py` y `runtime/isolated_acceptance.py` (F02): compilación, ejecución de suites Python en contenedor fijado por digest, recibos y empaquetado.
9. `runtime/security_pipeline.py` (F09): análisis estático y salida SARIF.
10. `runtime/document_pipeline.py` (F10): documentos estructurados y paquetes reproducibles.
11. `runtime/integration_pipeline.py` (F12): contratos, dependencias e integración.
12. `runtime/language_pipeline.py` (F07), `runtime/model_pipeline.py` (F03), `runtime/os_pipeline.py` (F01), `runtime/infrastructure_pipeline.py` (F08), `runtime/hardware_pipeline.py` (F13) y `runtime/media_pipeline.py` / `runtime/video_pipeline.py` (F14): operaciones especializadas por tipo de caso.
13. Herramientas `tools/validate_m01_m27_executed_acceptance.py` y validadores de cadenas M01–M27: evidencia técnica de pruebas de motores y encadenamientos.
14. M18: ledger append-only de operaciones, readback y verificación de continuidad.

La integración debe invocar las APIs reales de cada módulo y registrar su salida. No se considera integración suficiente importar nombres o copiar resultados: cada llamada debe producir recibo verificable y quedar enlazada al expediente.

## 9. Puente de integración C05-side

Se implementará un adaptador dentro de `missions/training-alta-resolucion-20261123/s3/`, sin modificar el código ni los manifiestos de UF para ampliar capacidades.

Responsabilidades del puente:

- cargar la misión C05 y el expediente de caso;
- validar el ID y el fragmento de fuente;
- construir el contexto de misión UF y su autorización específica;
- invocar los motores/pipelines UF seleccionados;
- capturar salida, stdout/stderr cuando aplique, código de salida, recibo y hashes;
- convertir las salidas a un esquema de intercambio versionado mediante M24;
- conservar la salida nativa UF junto con su proyección C05;
- invocar el ejecutor C05 especializado para la operación real;
- entregar a M14 una matriz técnica complementaria;
- registrar los resultados de aceptación contractual en C05, sin que UF los sobrescriba;
- escribir eventos en el ledger M18 y generar un expediente empaquetable por M16.

El puente será idempotente respecto de entradas ya procesadas: no sobrescribirá expedientes ni evidencia histórica. Cada nueva ejecución recibe un RUN_ID nuevo. Las repeticiones normales se ejecutan desde estados limpios independientes.

## 10. Las 26 oleadas de ejecución

El trabajo se organiza en **26 oleadas operativas** para ejecutar, reparar, ampliar cobertura y consolidar la población restante. La asignación de INF a cada oleada se determina mediante el inventario vigente del compilador C05 y el mapa de dependencias; no se inventan rangos ni se fuerza una distribución uniforme.

| Oleada | Objetivo operativo | Producto verificable |
|---|---|---|
| 01 | Congelar línea base y conciliar inventario de los 1.000 INF | Censo exacto, hashes y matriz de estado por ID |
| 02 | Clasificación semántica y técnica de pendientes | Etiquetas M01, dominio, familia, entradas y operación |
| 03 | Descomposición de trabajo y criterios | Plan M02 vinculado a fuente por caso |
| 04 | Dependencias y capacidades requeridas | DAG M03 validado y mapa de adaptadores |
| 05 | Normalización de fuentes, fixtures y esquemas | Inventario F06/M09 con procedencia |
| 06 | Materialización de fixtures autorizados | Fixtures byte-bound y manifiestos |
| 07 | Materialización de planes NORMAL | Planes tipados listos para compilación C05 |
| 08 | Materialización de controles NEGATIVE | Controles vinculados a las definiciones C05 existentes |
| 09 | Materialización de controles BOUNDARY | Controles vinculados a las definiciones C05 existentes |
| 10 | Conciliación de capacidades y compilador | Cobertura exacta de IDs compilables y razones de bloqueo |
| 11 | Integración de harnesses especializados | Adaptadores C05-side por familia técnica |
| 12 | Pruebas de herramientas y suites auxiliares | F02/runner y pruebas aisladas compatibles |
| 13 | Seguridad y procedencia | Informes F09/M15 y verificación de artefactos |
| 14 | Ejecuciones NORMAL, repetición 1 | RUN_ID y expediente de cada caso |
| 15 | Ejecuciones NORMAL, repetición 2 | Segundo RUN_ID independiente por caso |
| 16 | Ejecuciones NORMAL, repetición 3 | Tercer RUN_ID independiente por caso |
| 17 | Ejecuciones NEGATIVE | RUN_ID y observación por control |
| 18 | Ejecuciones BOUNDARY | RUN_ID y observación por control |
| 19 | Diagnóstico de fallos y bloqueos | Reportes M12, causa reproducible y acción de reparación |
| 20 | Reparación de harnesses y regresión | Cambios probados, M13 y pruebas de no regresión |
| 21 | Validación técnica cruzada | Matrices M14 y verificaciones independientes auxiliares |
| 22 | Conciliación de expedientes | 5 registros por caso, consistencia y ausencia de duplicados |
| 23 | Observabilidad y trazabilidad | Ledger M18 íntegro y eventos enlazados |
| 24 | Empaquetado de evidencias | Paquetes M16/M20 y SHA256SUMS verificados |
| 25 | Validación contractual C05 de población completa | Informe del validador C05 para los 1.000 casos |
| 26 | Revisión independiente, cierre y publicación | Dictamen, artefactos finales, auditoría y estado de cierre |

Las oleadas 14–18 se repiten por lotes paralelos de casos cuando sea necesario. La concurrencia se limita por recursos y por aislamiento, sin compartir estado mutable entre ejecuciones independientes. Un lote puede producir progreso parcial, pero no se presenta como cierre de C05.

## 11. Familias de trabajo y asignación de herramientas

La asignación final se realiza con el inventario fuente de cada INF. Como guía de enrutamiento:

- **Binarios, ejecutables, formatos y archivos:** M01/M02/M03, F02/F06/F09/F10/F12, M09/M10/M11/M14/M15/M16/M18/M20/M22/M24; M05/M25/M27 según formato.
- **Sistemas, runtime y aislamiento:** F01/F02/F08/F09/F12, M03/M04/M05/M07/M10/M11/M14/M15/M18/M24.
- **Datos, bases, esquemas y serialización:** F06/F10/F11/F12, M09/M11/M14/M18/M20/M24.
- **Red, protocolos y servicios distribuidos:** F02/F08/F09/F11/F12, M03/M04/M07/M09/M11/M12/M14/M15/M18/M24; el ejecutor C05 específico conserva la ejecución de red.
- **Seguridad, firmas, hashes y cadena de suministro:** F02/F06/F09/F10/F12, M06/M09/M11/M14/M15/M16/M17/M18/M20/M24.
- **Lenguajes, compilación y formatos estructurados:** F02/F07/F10/F12, M10/M11/M14/M22/M23/M24.
- **Imagen, audio y vídeo:** F14/F10/F06, M09/M14/M16/M18/M20/M24/M25/M26/M27.
- **Hardware y arquitectura de bajo nivel:** F01/F08/F13/F02, M03/M04/M05/M11/M14/M15/M18/M24.

Esta matriz no reemplaza el enrutamiento por caso: orienta la selección y permite composición interdisciplinaria.

## 12. Ciclo de fabricación, ejecución y reparación por caso

Para cada INF:

1. **Interpretar:** M01 obtiene la estructura semántica y los términos técnicos del fragmento fuente.
2. **Planificar:** M02 descompone el criterio en operaciones, fixtures, tres repeticiones normales, controles y verificaciones.
3. **Resolver:** M03 valida el DAG y las capacidades disponibles.
4. **Fabricar:** F02/F06/F10/F11/F12 y los pipelines especializados producen herramientas, datos y artefactos de trabajo.
5. **Validar la preparación:** M09, M11, M14 y M15 comprueban esquema, interfaces, criterios y seguridad de los artefactos.
6. **Compilar el plan:** el compilador C05 decide si el plan satisface el contrato actual y puede ejecutarse.
7. **Ejecutar:** el runner C05 adecuado ejecuta las cinco operaciones con RUN_ID únicos y estados limpios.
8. **Diagnosticar:** M12 procesa logs, recibos y resultados; genera hipótesis y pasos reproducibles.
9. **Reparar:** se corrigen herramientas/harnesses en el lado C05 y se repiten las pruebas pertinentes.
10. **Comparar:** M13 verifica regresión y estabilidad.
11. **Evaluar:** M14 contrasta matrices y evidencias; el oráculo C05 mantiene su propia autoridad.
12. **Registrar:** M18 enlaza todos los eventos y permite detectar interrupciones.
13. **Consolidar:** M24 normaliza la proyección de resultados; M16/M20 empaquetan y comprueban integridad.
14. **Validar independientemente:** se verifica el expediente desde los artefactos almacenados, no desde valores en memoria.
15. **Actualizar:** el expediente C05 avanza solo al estado que permita su evidencia real.

## 13. Estrategia de reparación continua

Todo fallo se convierte en una unidad de reparación con:

- ID de caso y etapa;
- RUN_ID y hash de entrada;
- evidencia observada;
- resultado esperado y resultado real;
- diagnóstico M12;
- componente responsable;
- cambio mínimo propuesto;
- pruebas negativas, de frontera y de regresión;
- readback de los artefactos;
- aprobación técnica antes de volver al lote.

La reparación se aplica al componente de trabajo que corresponda. Si el defecto está en un harness C05, se corrige el harness; si está en el puente, se corrige el puente; si es un problema de integración, se corrige el adaptador. Los controles contractuales y la semántica de aceptación no se reescriben para hacer pasar una ejecución.

## 14. Evidencia, identidad y trazabilidad

Cada expediente debe poder reconstruirse sin depender del estado de memoria del proceso. Como mínimo, conservará:

- misión, ID, fuente y fragmento exacto;
- plan y hash;
- fixture, procedencia y hash;
- autorización y entorno;
- RUN_ID, repetición y clase de ejecución;
- stdout/stderr, exit code y resultado observado;
- oráculo, métricas y decisión;
- recibos nativos UF y proyección C05;
- hashes individuales y SHA256SUMS;
- eventos M18 y su cadena;
- resultado de M14;
- validación independiente;
- estado contractual final.

Los paquetes son copias de distribución; la evidencia individual original permanece accesible y no se reemplaza por el ZIP.

## 15. Gates de avance

| Gate | Condición de aprobación |
|---|---|
| G0 — Baseline | 1.000 IDs conciliados; fuente y artefactos históricos congelados |
| G1 — Interpretación | Todos los pendientes tienen clasificación vinculada a fuente o bloqueo explícito |
| G2 — Planificación | Trabajo tipado y dependencias identificadas |
| G3 — Preparación | Fixtures y controles completos conforme a definiciones vigentes |
| G4 — Compilación C05 | El compilador C05 acepta el plan como ejecutable |
| G5 — Ejecución | Cinco RUN_ID auténticos por caso, con las tres repeticiones normales y ambos controles |
| G6 — Integridad | Artefactos y hashes verificados desde disco |
| G7 — Aceptación | Oráculo y criterio contractual C05 satisfechos |
| G8 — Independencia | Readback y revisión independiente satisfactorios |
| G9 — Población | 1.000/1.000 expedientes completos; 5.000/5.000 ejecuciones |
| G10 — Cierre | Validador C05 final PASS y auditoría de no regresión |

## 16. Métricas operativas

El tablero de ejecución reportará, por commit y por lote:

- casos totales, planes listos, planes incompletos y casos sin plan;
- casos con fixture y controles completos;
- ejecuciones NORMAL 1/2/3, NEGATIVE y BOUNDARY;
- RUN_ID únicos y duplicados;
- resultados PASS/FAIL/BLOCKED/INCONCLUSIVE/NOT_RUN;
- artefactos faltantes, hashes inválidos y oráculos divergentes;
- casos validados técnica e independientemente;
- tiempo por etapa, throughput, fallos por familia y tasa de reparación;
- estado de cada gate y delta respecto del lote anterior.

La cifra de planes compilables nunca se presenta como cifra de casos ejecutados. La cifra de pruebas CI de UF nunca se presenta como cifra de ejecuciones C05.

## 17. Secuencia inmediata de implementación

1. Crear el inventario consolidado de los 1.000 casos desde la fuente y los registros C05 actuales.
2. Extraer el mapa de capacidades reales del runtime UF y de cada pipeline existente.
3. Construir la matriz `INF → dominio C05 → dominio UF → motores → familia → pipeline → ejecutor C05 → oráculo → evidencia`.
4. Implementar el puente C05-side con autorización por misión/caso/operación.
5. Integrar M01/M02/M03 para clasificación, planificación y dependencias.
6. Integrar F06/M09/M24 para normalización e interoperabilidad.
7. Integrar F04/F11 para coordinación determinista y ejecución de tareas autorizadas.
8. Integrar F02 y `isolated_acceptance.py` para las suites Python compatibles.
9. Integrar F09/M15/M12/M13/M14/M18 para seguridad, diagnóstico, regresión, evaluación y trazabilidad.
10. Integrar las familias y motores específicos según cada fixture y operación.
11. Materializar los planes fuente-vinculados y compilar con C05.
12. Ejecutar las 26 oleadas, reconciliando progreso y reparando continuamente.
13. Ejecutar validación contractual e independiente de la población completa.
14. Publicar el expediente de cierre con hashes y auditoría.

## 18. Criterio de terminación

El trabajo termina cuando el repositorio contiene evidencia verificable de:

- los 1.000 IDs conservados y conciliados;
- 1.000 expedientes completos;
- 5.000 ejecuciones auténticas con cinco RUN_ID únicos por caso;
- fixtures, entorno, procedimiento, observaciones y oráculos vinculados;
- controles negativos y de frontera ejecutados;
- artefactos y SHA256SUMS verificados;
- ausencia de casos ocultos, duplicados o promovidos sin evidencia;
- validación técnica, contractual e independiente;
- CI de código verde en el commit exacto;
- auditoría final de no regresión y registro de cierre.

**La meta es C05 cerrado con evidencia real.** UF se emplea como infraestructura de trabajo para producir, coordinar, ejecutar operaciones compatibles, diagnosticar, reparar, verificar y consolidar el volumen de trabajo necesario, manteniendo la autoridad contractual de C05.

---

## 19. Referencias de implementación

Documentos y componentes UF consultados en el repositorio:

- `UNIVERSAL_TECHNOLOGY_FACTORY/STATUS.md`
- `UNIVERSAL_TECHNOLOGY_FACTORY/ENGINE_REGISTRY.md`
- `UNIVERSAL_TECHNOLOGY_FACTORY/ENGINE_EXECUTION.md`
- `UNIVERSAL_TECHNOLOGY_FACTORY/PRODUCT_TAXONOMY.md`
- `UNIVERSAL_TECHNOLOGY_FACTORY/UNIVERSAL_CONTRACTS.md`
- `UNIVERSAL_TECHNOLOGY_FACTORY/LIFECYCLE.md`
- `UNIVERSAL_TECHNOLOGY_FACTORY/runtime/engine_execution.py`
- `UNIVERSAL_TECHNOLOGY_FACTORY/runtime/orchestrator.py`
- `UNIVERSAL_TECHNOLOGY_FACTORY/runtime/agent_pipeline.py`
- `UNIVERSAL_TECHNOLOGY_FACTORY/runtime/automation_pipeline.py`
- `UNIVERSAL_TECHNOLOGY_FACTORY/runtime/data_pipeline.py`
- `UNIVERSAL_TECHNOLOGY_FACTORY/runtime/software_pipeline.py`
- `UNIVERSAL_TECHNOLOGY_FACTORY/runtime/isolated_acceptance.py`
- `UNIVERSAL_TECHNOLOGY_FACTORY/runtime/security_pipeline.py`
- `UNIVERSAL_TECHNOLOGY_FACTORY/runtime/document_pipeline.py`
- `UNIVERSAL_TECHNOLOGY_FACTORY/runtime/integration_pipeline.py`
- `UNIVERSAL_TECHNOLOGY_FACTORY/tools/validate_m01_m27_executed_acceptance.py`
- `missions/training-alta-resolucion-20261123/s3/scripts/build_c05_executable_plans.py`
- `missions/training-alta-resolucion-20261123/s3/scripts/execute_c05_population.py`
- `missions/training-alta-resolucion-20261123/s3/scripts/validate_c05_population.py`
- `missions/training-alta-resolucion-20261123/s3/src/metagente_luna_s4/controls.py`
- `missions/training-alta-resolucion-20261123/s3/src/metagente_luna_s4/c05_validator.py`

**Estado de este documento:** plan de ejecución integrado creado; implementación del puente y ejecución de las oleadas son los siguientes trabajos de repositorio. Este documento, por sí solo, no declara ningún caso ejecutado ni C05 cerrado.
