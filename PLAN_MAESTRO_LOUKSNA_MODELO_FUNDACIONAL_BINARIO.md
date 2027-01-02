# PLAN MAESTRO DEFINITIVO — LOUKSNA UNIFIED BINARY MULTIMODAL FOUNDATION MODEL

**ID:** LOUKSNA-UBM-PM-001  
**Versión:** 1.0.0  
**Estado:** ESPECIFICACIÓN PROPUESTA — NO IMPLEMENTADA — NO CERTIFICADA  
**Repositorio:** Plomillo/luna-linux-bridge  
**Rama única del proyecto:** research/louksna-unified-binary-multimodal  
**Rama base de creación:** work/c05-v4-d15-control-repair-20261202  
**Regla de rama:** permanecer en la rama única indicada desde el inicio hasta el cierre; no renombrar, borrar, sustituir ni cambiar de rama durante el proyecto.

---

## 0. PROPÓSITO Y DECISIÓN ARQUITECTÓNICA

Desarrollar un único modelo fundacional neuronal, omn¡modal, generativo y de propósito general, con capacidad objetivo any-to-any, cuya red neuronal y cuyo entrenamiento estén implementados íntegramente en Assembly y cuyos parámetros aprendidos tengan exactamente un bit por parámetro.

El proyecto no construirá una colección de LLM especializados. Construirá un único cerebro neuronal compartido que cubra las funciones que normalmente se repartirían entre modelos generales, de razonamiento, programación, visión, audio, traducción y otras modalidades.

La reducción afecta al número de modelos, no a la identidad ni a la cantidad de agentes gobernados por Louksna. Los agentes autorizados conservan sus identidades, funciones, permisos, ámbitos de memoria y trazabilidad. Todos consultan el mismo modelo canónico mediante contratos y perfiles de tarea distintos. No se crea un modelo neuronal por agente.

**Nombre de trabajo:** LOUKSNA — UNIFIED BINARY MULTIMODAL FOUNDATION MODEL.  
**Identificador del modelo:** LOUKSNA-UBM-001.  
**Arquitectura neuronal objetivo:** red binaria propia, recurrente, asociativa y multimodal; no basada en Transformers.  
**Implementación neuronal:** Assembly nativo.  
**Parámetros aprendidos:** un bit exacto por parámetro.  
**Modelos neuronales paralelos:** ninguno dentro del alcance del modelo unificado.

La palabra omn¡modal expresa el objetivo de integrar las modalidades declaradas en una sola arquitectura. No constituye una afirmación de capacidad ya demostrada. Cada modalidad y cada transformación entre modalidades deberá superar sus pruebas antes de considerarse soportada.

## 1. AUTORIDAD, FUENTES Y LÍMITES

### 1.1 Fuentes rectoras y subordinación

1. **Louksna.md:** autoridad canónica de Louksna. Sus invariantes, identidad, agentes, permisos, memoria, proyectos, gobierno, procedencia, trazabilidad, auditoría, no regresión y rollback no se sustituyen.
2. **LOUKSNA PLATAFORM - PCREADME.txt:** especificación técnica de la plataforma PC de 78 bloques. Define el sistema que gobierna y aloja cerebros reemplazables; no define por sí mismo el algoritmo neuronal binario propuesto aquí.
3. **PROGRAMA_DE_ENTRENAMIENTO_DE_ALTA_RESOLUCION.txt:** programa reproducible de casos informáticos, evaluación y acreditación de quinto orden. Se utilizará como currículo de verificación y evolución metacognitiva, no se tratará erróneamente como un corpus de pesos ni como un algoritmo de backpropagation.
4. **Este plan:** especificación subordinada y aditiva del candidato LOUKSNA-UBM-001. No modifica los archivos fuente anteriores.

### 1.2 Identidad de las fuentes verificadas en GitHub

Repositorio: Plomillo/luna-linux-bridge  
Rama fuente: work/c05-v4-d15-control-repair-20261202

- PCREADME: 4.084 líneas con contenido; el archivo termina con un salto de línea que produce una línea final vacía en el conteo de lectura. SHA-1 Git blob: 020c8d4a82249ea931a18347d12d7cab794e932f.
- Programa de entrenamiento: 5.126 líneas con contenido. SHA-1 Git blob: ab2daae541365d83e7f51d8b139e3e2b3eb80341.

Los SHA-1 anteriores identifican los blobs devueltos por GitHub. En la fase de congelación se calcularán también SHA-256 sobre los bytes exactos descargados y se registrarán junto con tamaño, codificación, número de líneas, commit de origen y fecha UTC.

### 1.3 Alcance real del PCREADME

El PCREADME declara una plataforma multimodal, local-first, offline-capable, elástica, model-agnostic, provider-optional, brain-replaceable, multi-agent, persistente y gobernada. Declara también que implementación, validación, auditoría, G23 y G24 están pendientes y que la certificación y publicación no están autorizadas.

Por tanto:
- Este modelo es una nueva implementación de cerebro compatible con la plataforma.
- No se puede declarar implementado, validado ni certificado por el estado del PCREADME.
- No se modifica la autoridad de Louksna.
- No se elimina la capacidad arquitectónica de reemplazar un cerebro en el futuro; el alcance de este proyecto, sin embargo, utiliza un solo candidato neuronal unificado.
- Las pruebas y certificaciones de este modelo no sustituyen G01–G24 de la plataforma.

### 1.4 Mapa de trazabilidad del PCREADME

La derivación de este plan se vincula con las siguientes secciones del archivo fuente:

- Bloques 01–03: autoridad, invariantes, auditoría de fuentes upstream y procedencia.
- Bloques 04–05: núcleo de orquestación, metacognición y esfuerzo cognitivo independiente del modo de recursos.
- Bloques 06–07: identidades de agentes, permisos, deliberación, desacuerdo y consenso.
- Bloques 08–10: cerebro compartido, router y ciclo de vida del cerebro.
- Bloques 11–13: adaptadores, memoria persistente y consolidación.
- Bloques 14–18: proyectos, conciencia de proyecto, checkpoints, biblioteca y admisión/auditoría de corpus.
- Bloques 19–20: razonamiento disciplinar, multidisciplinar, interdisciplinar y transdisciplinar; separación pastoral, teológica, hermenéutica y psicológica.
- Bloques 21–27: archivos, código, herramientas, consola, red, navegador y conectores.
- Bloques 28–32: percepción de pantalla, grabación, puente de dispositivos, colaboración PC-teléfono y continuidad entre dispositivos.
- Bloques 33–42: voz, grabación de audio, transcripción, traducción, imagen, vídeo, sonido, música, podcast y pipeline multimodal.
- Bloques 43–48: seguridad, seguridad adaptativa, recursos, caché, almacenamiento y observabilidad.
- Bloques 49–60: contratos de modelo, agente, herramienta, memoria, proyecto, proveedor, dispositivo, seguridad, evidencia, fallo y recuperación.
- Bloques 61–71: calidad de vida, privacidad, operación offline, actualizaciones, portabilidad, presentación, UI, permisos, notificaciones y extensiones.
- Bloques 72–74: adaptadores de plataforma, archivado y compresión consciente del código.
- Bloques 75–78: compactación, invariantes de publicación, ejecución elástica y motor de escritura.
- Secciones posteriores a los bloques: Elastic Supercore Principle, Compaction Doctrine, .LK Packaging Policy, Source Absorption Program, Reference Corpus Policy, Phone/PC Relationship, Self-Improvement Boundary, Validation Matrix V01–V60, Certification State Machine, Gates G01–G24, Post-Certification Compression Gates C01–C16, Resource Performance Principle y Master Implementation Order.

**Límite de atribución:** el PCREADME respalda el marco de integración y gobierno anterior; no contiene las decisiones de Assembly puro, un bit, ausencia de Transformers ni el algoritmo de aprendizaje. Esas decisiones son requisitos nuevos del presente plan.

## 2. INVARIANTES NO NEGOCIABLES DEL MODELO

### 2.1 Parámetros

Cada parámetro aprendido del modelo se representa con exactamente un bit:

- Codificación binaria canónica: 0/1.
- Interpretación matemática: -1/+1, con una correspondencia fija y versionada.
- Incluye pesos de conexiones, matrices, sesgos, embeddings aprendidos, proyecciones de modalidad, compuertas aprendidas, parámetros recurrentes, parámetros de memoria neuronal y cabezales de salida.
- No se permiten pesos sombra de 8, 16, 32 o 64 bits.
- No se permiten pesos latentes de alta precisión que luego se cuantizan a un bit.
- No se permiten adaptadores LoRA, matrices auxiliares ni escalas aprendidas de precisión superior que eludan la regla.
- No se permite un segundo conjunto oculto de parámetros entrenables.

Los parámetros no aprendidos de configuración —por ejemplo, dimensiones, offsets, tablas de formato, límites y metadatos— no se clasifican como pesos. Deben identificarse por separado y no pueden contener valores entrenables encubiertos.

### 2.2 Estados de cálculo

La restricción de un bit se aplica a los parámetros aprendidos, no automáticamente a todo estado transitorio de cálculo. Las activaciones, acumuladores, contadores, índices, pérdidas y métricas pueden requerir más de un bit. Estos estados no pueden convertirse en copias latentes de los pesos ni persistir como parámetros alternativos.

Si una implementación necesita estados persistentes por parámetro con precisión superior para aprender, deberá demostrar que no son pesos sombra. Si no puede demostrarlo, queda bloqueada.

### 2.3 Assembly

Todo código que implemente:
- operaciones neuronales;
- propagación hacia delante;
- propagación de señales de aprendizaje;
- cálculo de actualización de pesos;
- optimizador binario;
- memoria neuronal interna;
- codificadores y decodificadores neuronales;
- inferencia y generación;

se escribirá en Assembly nativo.

No se autoriza una implementación neuronal paralela en C, C++, Rust, Python ni un framework de redes neuronales. Esas tecnologías no podrán sustituir ni ocultar el núcleo neuronal Assembly. Las herramientas de construcción, análisis de datos, automatización, integración y pruebas externas podrán utilizar herramientas auxiliares, pero no ejecutarán la red en lugar del Assembly.

### 2.4 Arquitectura

- Arquitectura neuronal propia.
- Transformers no son la arquitectura del modelo.
- No se exige ni se incorpora un framework neuronal externo.
- No se requieren pesos preentrenados de otros LLM.
- El entrenamiento del modelo parte de parámetros binarios propios y datos admitidos mediante auditoría.
- No se crearán modelos separados para lenguaje, razonamiento, código, visión, audio o traducción.
- No se fusionarán identidades de agentes con el modelo.

### 2.5 Optimización

La optimización no puede reducir cobertura, calidad, fiabilidad, seguridad ni capacidades declaradas. No se aceptará una reducción de parámetros aprendidos, eliminación de modalidades, aproximación inferior o degradación para ahorrar RAM, CPU, almacenamiento o latencia.

No es científicamente posible demostrar ausencia absoluta de regresión en toda tarea concebible. El criterio operativo será no aceptar una optimización que falle la batería congelada, las pruebas adversariales, los umbrales preregistrados o la evaluación de capacidades. Las limitaciones no cubiertas deberán declararse; nunca se presentará el resultado como garantía universal.

## 3. ARQUITECTURA NEURONAL PROPUESTA

### 3.1 Núcleo único

LOUKSNA-UBM-001 tendrá una única red neuronal y un único conjunto canónico de parámetros binarios. Sus componentes internos serán subsistemas de la misma red, no modelos autónomos.

Arquitectura de investigación: **Red Binaria Recurrente, Asociativa y Multimodal (RBRAM)**. Es una hipótesis arquitectónica que debe validarse; el nombre no implica que ya exista una implementación demostrada.

### 3.2 Taxonomía de subsistemas

- UBM-01 — Binary Neural Core: ejecución central de la red.
- UBM-02 — Binary Neuron and Activation System: unidades neuronales y activaciones.
- UBM-03 — Binary Topology and Layer System: grafo, capas, conexiones y rutas.
- UBM-04 — Binary Matrix Engine: operaciones XNOR, POPCOUNT y acumulación.
- UBM-05 — Shared Representation Space: representación interna común.
- UBM-06 — Associative Memory: recuperación y asociación neuronal.
- UBM-07 — Recurrent and Temporal Processing: estado recurrente y secuencias.
- UBM-08 — Binary Learning Engine: aprendizaje discreto de parámetros.
- UBM-09 — Language and Reasoning: lenguaje, instrucciones, inferencia y razonamiento.
- UBM-10 — Code and Formal Systems: código, algoritmos, lógica y estructuras formales.
- UBM-11 — Vision: percepción y generación visual.
- UBM-12 — Audio and Speech: percepción, comprensión y generación de voz/audio.
- UBM-13 — Video and Temporal Media: secuencias audiovisuales y temporalidad.
- UBM-14 — Music and Sound: estructura musical, audio y sonido.
- UBM-15 — Translation: traducción y transferencia interlingüística.
- UBM-16 — Spatial and Sensorial Representation: espacio y datos sensoriales.
- UBM-17 — Document and Screen Understanding: documentos, interfaces y pantallas.
- UBM-18 — Any-to-Any Integration: transformación entre modalidades.
- UBM-19 — Unified Generation: generación desde el mismo cerebro.
- UBM-20 — Assembly Runtime and Backend Conformance: ejecución nativa y equivalencia.

Cada subsistema tendrá contrato, entradas, salidas, dependencias, recursos, pruebas, hash de artefactos, estado epistemológico y evidencia. No tendrá pesos independientes fuera del único archivo canónico.

### 3.3 Operación binaria

Para vectores binarios interpretados como signos, el producto escalar puede implementarse mediante XNOR y POPCOUNT:

dot(x,w) = 2 × popcount(XNOR(x,w)) − n

La acumulación resultante requiere un entero con rango suficiente. El acumulador no es un parámetro aprendido. La fórmula es una operación candidata del núcleo, no prueba de que toda la arquitectura se reduzca a XNOR/POPCOUNT.

### 3.4 Modalidades y generación

El mismo modelo deberá integrar:
- texto → texto;
- imagen → texto y texto → imagen;
- audio → texto, texto → audio y audio → audio;
- vídeo → descripción, análisis y generación;
- texto/audio → música y sonido;
- traducción entre idiomas y modalidades;
- documentos/pantallas → comprensión, respuesta y acciones mediadas por Louksna;
- combinaciones multimodales de entrada y salida.

La matriz any-to-any se probará por pares de modalidades y por dirección. No se declarará una modalidad completa por haber superado una sola tarea. Los códecs, controladores, cámaras, micrófonos, formatos y APIs del sistema pueden ser componentes no neuronales; no constituyen un segundo modelo fundacional.

## 4. FORMATO CANÓNICO DEL MODELO

Se definirá un formato versionado de artefacto, provisionalmente LUBM:

- cabecera: magic, versión, arquitectura, dimensiones, endianess y flags;
- manifiesto: identificador, versión, hash, licencia y procedencia;
- mapa de topología: conexiones, offsets y dimensiones;
- parámetros: bit-packed, un bit por parámetro, orden canónico;
- tabla de modalidades y contratos;
- configuración no entrenable claramente separada;
- tabla de compatibilidad de backend;
- sumas de comprobación y hash criptográfico;
- firma de release cuando corresponda.

El empaquetado .LK queda sujeto a la doctrina del PCREADME: no se comprime ni empaqueta como release antes de la certificación y las puertas posteriores correspondientes. La reconstrucción debe recuperar exactamente el artefacto canónico y verificar su hash.

## 5. ENTRENAMIENTO BINARIO Y QUINTO ORDEN

### 5.1 Principio

El modelo se entrenará desde cero con parámetros binarios. El algoritmo de aprendizaje es una incógnita de investigación crítica y una puerta bloqueante. No se asumirá que STE, pesos latentes flotantes, cuantización posterior o entrenamiento convencional seguido de binarización satisfacen el requisito.

Se investigarán algoritmos de actualización discreta que operen directamente sobre bits —por ejemplo, decisiones de inversión de bit condicionadas por señal de error, evaluación de pérdida, búsqueda discreta y reglas locales—. Son líneas de investigación, no soluciones ya validadas. El algoritmo elegido deberá demostrar estabilidad, escalabilidad, reproducibilidad y calidad suficiente sin parámetros sombra.

Los cálculos transitorios de error y acumulación podrán usar precisión mayor si no constituyen parámetros aprendidos ni estado latente persistente por peso. Todo estado de entrenamiento se clasificará y auditará.

### 5.2 Programa de alta resolución: uso exacto

El archivo PROGRAMA_DE_ENTRENAMIENTO_DE_ALTA_RESOLUCION.txt v2.0 declara:
- 1.000 casos MGL5-INF, distribuidos en 20 dominios de 50 casos;
- 50 casos MGL5-TEO;
- duplicados de origen deduplicados: 45;
- estado inicial de los casos: NOT_RUN;
- certificación no reclamada;
- fixtures deterministas, hashes, entorno, procedimiento, stdout/stderr, códigos de salida, métricas, oráculo separado y evidencia;
- estados PASS, FAIL, BLOCKED, INCONCLUSIVE y NOT_RUN, sin contar los últimos tres como PASS.

Este programa se integrará como batería de evaluación reproducible. Sus casos no se utilizarán indiscriminadamente como ejemplos de entrenamiento: se separarán entrenamiento, validación y prueba reservada para evitar contaminación y memorización de respuestas. Cada caso conservará su ID, criterio, fixture, oráculo, estado y evidencia. No se cambiarán criterios retrospectivamente.

Los casos MGL5-TEO permanecerán identificados como dominio teológico y exigirán fuentes, contexto, controles hermenéuticos y revisión humana competente. No se mezclarán con los casos informáticos ni se presentarán como prueba general de razonamiento.

### 5.3 Acreditación de quinto orden

Según el programa, quinto orden no significa simplemente cambiar un prompt, un modelo, una herramienta, un agente, código o workflow. Significa evolucionar la maquinaria que genera, selecciona, evalúa, valida y evoluciona metamodelos.

Se conservarán:
- O1: ejecución;
- O2: aprendizaje;
- O3: aprendizaje estratégico;
- O4: adaptación de metamodelos.

La acreditación Q5 exige:
- Q5-01: M0 documentada;
- Q5-02: limitación reproducida;
- Q5-03: hipótesis preregistrada;
- Q5-04: mecanismo adaptativo transformado;
- Q5-05: diferencia M0/M1 medida;
- Q5-06: comparación controlada;
- Q5-07: ablación;
- Q5-08: test reservado;
- Q5-09: no regresión;
- Q5-10: validación independiente de M1;
- Q5-11: transferencia nueva;
- Q5-12: M1 genera y evalúa M2;
- Q5-13: validación independiente de M2;
- Q5-14: conservación de O1–O4;
- Q5-15: trazabilidad y reproducibilidad.

No se afirmará que el modelo es de quinto orden hasta completar y evidenciar toda la cadena M0 → M1 → M2 y la validación independiente. La autocertificación está prohibida.

## 6. PLATAFORMAS Y BACKENDS ASSEMBLY

Habrá una arquitectura matemática y un artefacto canónico de parámetros. Los backends serán implementaciones nativas de esa misma arquitectura, no modelos ni entrenamientos separados.

1. Linux x86-64: backend Assembly nativo; ABI Linux; pruebas en el HP Pavilion.
2. Windows x86-64: backend Assembly nativo; ABI Windows x64; mismas operaciones y formato canónico.
3. Android ARM64: backend Assembly AArch64, con NEON cuando corresponda; integración Android y pruebas en el dispositivo ARM64 objetivo.

Linux y Windows comparten ISA x86-64, pero no se presume que compartan el mismo binario o ABI. Android requiere backend ARM64 real. No basta con añadir una etiqueta Android a la matriz: se exige compilación, ejecución, pruebas de memoria, lifecycle, temperatura, batería, concurrencia, almacenamiento, permisos y recuperación en dispositivo o entorno representativo.

Cada backend consumirá los mismos pesos y vectores de conformidad. No se entrenarán tres cerebros. La equivalencia se comprobará con tolerancias preregistradas para operaciones deterministas y criterios estadísticos para salidas generativas.

## 7. CONTRATOS E INTEGRACIÓN CON LOUKSNA

El modelo es el cerebro; Louksna es el sistema. Louksna conserva:
- identidad y autoridad;
- agentes, roles, permisos y deliberación;
- memoria persistente y consolidación;
- proyectos, checkpoints e historial;
- contratos de herramientas y proveedores;
- seguridad, privacidad y operación offline;
- observabilidad, evidencia, recuperación y rollback.

El router de B09 no escogerá entre múltiples LLM dentro del alcance de este candidato. Seleccionará el backend compatible, perfil de ejecución, esfuerzo cognitivo, presupuesto de recursos, contexto, caché, paralelismo y política de privacidad del mismo modelo. Si el modelo no puede realizar una tarea, deberá declararlo o activar un componente externo permitido por Louksna mediante contrato explícito; no fingirá que existe una capacidad neuronal no validada.

Los agentes mantienen su identidad y pueden usar instrucciones, memorias y permisos distintos. Esas diferencias no crean pesos ni cerebros nuevos. La relación exacta entre las identidades listadas en B06 del PCREADME y las identidades autorizadas por Louksna.md deberá resolverse en la fase de inventario sin añadir, eliminar, fusionar ni reasignar agentes silenciosamente.

## 8. RECURSOS Y ELASTICIDAD

Se respetará B45, B46, B63 y B77:
- medir CPU, RAM, GPU, VRAM/memoria compartida, almacenamiento, I/O, temperatura, batería y red;
- separar capacidad instalada de capacidad residente;
- cargar componentes pesados solo cuando se justifique;
- permitir operación offline donde la función lo admita;
- no consumir recursos solo porque estén disponibles;
- conservar modos de ejecución y degradación segura.

El equipo local de desarrollo y los dispositivos móviles sirven para desarrollo de backend, inferencia y validación dentro de sus límites. No se presume que puedan entrenar por sí solos un modelo fundacional omn¡modal. La escala de entrenamiento deberá justificarse mediante perfiles, pruebas de viabilidad y presupuesto aprobado. No se cambiarán límites de RAM/CPU, swap, ZRAM ni configuración de hardware como precondición silenciosa.

## 9. PLAN DE EJECUCIÓN POR FASES

### FASE 00 — Control de fuentes, rama y congelación

Acciones:
1. Mantener como rama única research/louksna-unified-binary-multimodal.
2. Registrar commit base, commit inicial de la rama y todos los commits posteriores.
3. Descargar los tres documentos fuente, calcular SHA-256 y conservar copias inmutables.
4. Elaborar una matriz de trazabilidad de las 4.084 líneas con rango, afirmación, destino del plan, clasificación (requisito, contexto, prohibición o no aplicable) y evidencia.
5. Registrar discrepancias entre PCREADME y autoridad Louksna.md; no resolverlas por inferencia.
6. Congelar el alcance y registrar checkpoint.

Entregables: SOURCE_MANIFEST, LINE_TRACEABILITY_MATRIX, DISCREPANCY_REGISTER, BASELINE_CHECKPOINT.  
Salida: todos los documentos identificados y discrepancias bloqueantes registradas.

### FASE 01 — Requisitos, contratos y criterios de aceptación

Definir contratos del modelo, subsistemas, parámetros, memoria, entradas/salidas, modalidad, backend, recursos, privacidad, fallos y evidencia. Definir qué significa soportar cada capacidad y sus umbrales.  
Entregables: MODEL_CONTRACT, SUBSYSTEM_CONTRACTS, CAPABILITY_MATRIX, ACCEPTANCE_CRITERIA.  
Salida: requisitos completos, sin ambigüedades críticas.

### FASE 02 — Especificación matemática de la RBRAM

Formalizar neuronas, topología, activaciones, recurrencia, memoria asociativa, representación común, operaciones binarias, propagación y generación. Demostrar invariantes matemáticos y analizar complejidad.  
Entregables: MATHEMATICAL_SPEC, GRAPH_SCHEMA, OPERATION_CATALOG, COMPLEXITY_REPORT.  
Salida: arquitectura revisable y falsable; no se acepta solo un diagrama conceptual.

### FASE 03 — Contrato de un bit y formato LUBM

Definir codificación de cada clase de parámetro, empaquetado, offsets, endianess, integridad, serialización, migraciones y separación de metadatos/estados transitorios. Crear verificadores que detecten pesos sombra y precisión prohibida.  
Entregables: ONE_BIT_INVARIANT, LUBM_FORMAT, BIT_AUDITOR, GOLDEN_VECTORS.  
Salida: todo parámetro entrenable demostrado como exactamente un bit.

### FASE 04 — Núcleo Assembly y pruebas matemáticas

Implementar primitivas Assembly, operaciones XNOR/POPCOUNT, acumulación, memoria, topología y ejecución básica. No crear implementación neuronal alternativa.  
Entregables: ASSEMBLY_CORE, UNIT_TESTS, PROPERTY_TESTS, DETERMINISTIC_VECTORS.  
Salida: equivalencia con especificación matemática y auditoría de parámetros.

### FASE 05 — Algoritmo de aprendizaje binario nativo

Investigar, implementar y comparar candidatos de actualización discreta. Prohibido recurrir a pesos latentes multi-bit o a cuantización posterior. Medir estabilidad, convergencia, coste, sensibilidad y reproducibilidad.  
Entregables: BINARY_LEARNING_SPEC, TRAINING_ASSEMBLY, EXPERIMENT_LOG, ABLATION_REPORT.  
Salida: algoritmo reproducible y viable. Si no alcanza umbrales, BLOCKED; no se rebaja el requisito de un bit.

### FASE 06 — Admisión y preparación de corpus

Aplicar B03 y B18: inventario, tamaño, hash, licencia, versión, procedencia, dominio, duplicados, calidad, seguridad, indexabilidad y política de retención. Separar corpus de entrenamiento, validación y test reservado.  
Entregables: CORPUS_MANIFEST, LICENSE_REGISTER, DATA_SPLITS, DATA_LINEAGE.  
Salida: datos admitidos, trazables y sin contaminación de pruebas reservadas.

### FASE 07 — Modelo M0 y línea base

Entrenar la primera versión funcional M0 con el algoritmo binario aprobado. Congelar configuración, datos, semillas, artefacto, métricas, recursos y fallos.  
Entregables: M0, TRAINING_CHECKPOINTS, BASELINE_METRICS, REPRODUCTION_PACKAGE.  
Salida: línea base reproducible; M0 no se considera certificada.

### FASE 08 — Integración de modalidades

Incorporar progresivamente lenguaje/razonamiento, código, visión, audio/voz, vídeo, música/sonido, traducción, espacio, documentos/pantallas y any-to-any dentro de la misma red. No crear un modelo separado por modalidad.  
Entregables: MODALITY_CONTRACTS, SHARED_REPRESENTATION, GENERATION_PATHS, MODALITY_TESTS.  
Salida: capacidades probadas por modalidad y dirección de transformación.

### FASE 09 — Evaluación de alta resolución

Ejecutar los casos MGL5-INF y MGL5-TEO conforme al programa fuente, respetando estados y oráculos. Cada ejecución registra RUN_ID, fixture, hashes, entorno, procedimiento, logs, salida, métricas, oráculo y dictamen. Los casos reservados permanecen ocultos a quienes diseñan el cambio.  
Entregables: CASE_LEDGER, FIXTURES, ORACLE_RESULTS, FAILURE_REGISTER, EVALUATION_REPORT.  
Salida: resultados reales por estado; NOT_RUN, BLOCKED e INCONCLUSIVE nunca se contabilizan como PASS.

### FASE 10 — Evolución de quinto orden M0 → M1 → M2

Documentar limitación reproducible de M0; preregistrar hipótesis; transformar el mecanismo generador/selector/evaluador/validador; comparar M0/M1; realizar ablación y test reservado; validar independientemente M1; probar transferencia; hacer que M1 genere/evalúe M2; validar M2 independientemente; demostrar O1–O4 y Q5-01–Q5-15.  
Entregables: M0_M1_DIFF, PREREGISTRATION, ABLATION, HELDOUT_RESULTS, M1, M2, INDEPENDENT_REPORTS.  
Salida: acreditación Q5 solo con evidencia completa; de lo contrario, pendiente o no acreditado.

### FASE 11 — Backends Assembly nativos

Implementar y probar Linux x86-64, Windows x86-64 y Android ARM64. Mantener el mismo formato, topología y parámetros.  
Entregables: BACKEND_LINUX, BACKEND_WINDOWS, BACKEND_ANDROID, ABI_REPORTS, CONFORMANCE_SUITE.  
Salida: los tres backends ejecutan el mismo modelo canónico.

### FASE 12 — Integración gobernada con Louksna

Integrar mediante B04, B06–B10 y B49–B60. Conservar identidad, agentes, memoria, permisos, checkpoints, contratos, seguridad y rollback. El modelo no adquiere autoridad canónica ni permiso autónomo para modificar Louksna.  
Entregables: LOUKSNA_MODEL_ADAPTER, ROUTER_PROFILE, AGENT_BINDINGS, MEMORY_BOUNDARY, INTEGRATION_TESTS.  
Salida: integración sin pérdida de identidad ni autoridad.

### FASE 13 — Validación común y específica de plataforma

Validación común: parámetros de un bit, matemática, entrenamiento, calidad, cobertura, seguridad, privacidad, memoria, reproducibilidad y no regresión.  
Linux: ABI, instrucciones, concurrencia, almacenamiento, operación offline y recursos.  
Windows: ABI, carga, seguridad, firma, actualización y rollback.  
Android: ARM64/NEON, NDK/ABI, instalación, ciclo de vida, permisos, memoria, batería, temperatura, concurrencia, almacenamiento, interrupciones, reanudación y comunicación PC-teléfono.  
Entregables: COMMON_VALIDATION, LINUX_REPORT, WINDOWS_REPORT, ANDROID_REPORT, CROSS_BACKEND_REPORT.  
Salida: todos los gates obligatorios de cada plataforma pasan.

### FASE 14 — Seguridad, privacidad, recuperación y no regresión

Pruebas positivas, negativas, de límites, determinismo, integridad, aislamiento, permisos, datos sensibles, operación offline, interrupción, checkpoint, restauración y rollback. Toda modificación fallida aborta y restaura el checkpoint verificado.  
Entregables: SECURITY_REPORT, PRIVACY_REPORT, RECOVERY_REPORT, ROLLBACK_PROOF, NON_REGRESSION_REPORT.  
Salida: evidencia completa y ausencia de fallos críticos abiertos.

### FASE 15 — Auditoría, G23 y G24

Congelar el candidato; auditar hashes, procedencia, licencias, contratos, cobertura, resultados, fallos y trazabilidad. Un validador independiente examina evidencia primaria y reproduce pruebas. G23 no puede ser ejecutado ni sustituido por el mismo componente que desarrolló el candidato. G24 solo se solicita tras G23 PASS y todos los gates previos.  
Entregables: AUDIT_PACKAGE, G23_REPORT, G24_CERTIFICATE.  
Salida: CERTIFIED únicamente después de G24 PASS. No hay propagación automática de certificación.

### FASE 16 — Congelación, optimización y publicación

Primero congelar y hashear el master certificado. Después perfilar y optimizar código Assembly, empaquetado, caché y activos sin cambiar parámetros ni reducir capacidades. Repetir no regresión, reconstrucción, hash y rollback. La compactación y .LK packaging respetan C01–C16 y el orden del PCREADME.  
Entregables: FROZEN_MASTER, OPTIMIZATION_DIFF, RECONSTRUCTION_REPORT, RELEASE_CANDIDATE, ROLLBACK_PACKAGE.  
Salida: publicación autorizada solo con todas las pruebas y autorizaciones.

---

## 10. MATRIZ DE VALIDACIÓN DEL MODELO

Los gates M01–M30 son complementarios a V01–V60 y G01–G24; no los reemplazan.

- M01 integridad de la especificación y trazabilidad.
- M02 topología neuronal y operaciones matemáticas.
- M03 exactamente un bit por parámetro aprendido.
- M04 ausencia de pesos sombra y escalas entrenables de mayor precisión.
- M05 formato LUBM e integridad criptográfica.
- M06 ejecución Assembly exclusiva del núcleo neuronal.
- M07 propagación y generación.
- M08 algoritmo de aprendizaje binario.
- M09 estabilidad y reproducibilidad del entrenamiento.
- M10 lenguaje y razonamiento.
- M11 código y sistemas formales.
- M12 visión.
- M13 audio y voz.
- M14 vídeo.
- M15 música y sonido.
- M16 traducción.
- M17 espacio y datos sensoriales.
- M18 documentos y pantallas.
- M19 matriz any-to-any.
- M20 memoria asociativa y recurrencia.
- M21 calidad y cobertura global.
- M22 corpus, licencias y procedencia.
- M23 seguridad y privacidad.
- M24 recursos y elasticidad.
- M25 Linux x86-64.
- M26 Windows x86-64.
- M27 Android ARM64.
- M28 equivalencia entre backends.
- M29 recuperación, rollback y no regresión.
- M30 validación independiente y certificación.

Cada gate tendrá: ID, alcance, precondiciones, procedimiento, fixture, oráculo, umbral, resultado, evidencia, hash, responsable y estado. Los estados válidos son DECLARED, EVIDENCED, VALIDATED, INDEPENDENTLY_VALIDATED, CERTIFIED y ACTIVE. Se prohíben saltos de estado.

## 11. POLÍTICA DE OPTIMIZACIÓN SIN REGRESIÓN

La referencia de comparación será el último modelo congelado y validado. Cada optimización tendrá hipótesis preregistrada, diff, benchmark y rollback.

Aceptar solo si:
- la cobertura de capacidades no disminuye;
- los umbrales de calidad se mantienen o mejoran;
- la fiabilidad no cae por debajo del mínimo;
- los parámetros aprendidos continúan siendo de un bit;
- el artefacto reconstruido pasa integridad;
- todos los backends pasan conformidad;
- no aparecen regresiones críticas en pruebas reservadas y adversariales.

Reducir RAM, CPU, tamaño o latencia no basta para aprobar una optimización. Si hay una regresión, se rechaza o se restaura el checkpoint anterior.

## 12. GOBIERNO DE LA RAMA Y TRAZABILIDAD GITHUB

Rama única: research/louksna-unified-binary-multimodal.

Reglas:
1. Todos los commits del plan, especificación, código, datos de prueba, evidencias y versiones candidatas se realizan en esta rama.
2. No cambiar a otra rama para continuar el proyecto.
3. No renombrar, borrar, recrear ni sustituir la rama.
4. No usar force-push, rebase destructivo ni reset que reescriba historia publicada.
5. Cada fase comienza con checkpoint y termina con commit identificable.
6. Cada commit declara fase, artefactos, hashes, pruebas ejecutadas, pruebas pendientes y resultado.
7. Ningún PASS se registra sin evidencia primaria.
8. Las fuentes originales permanecen intactas; el plan y los nuevos artefactos son adiciones.
9. La rama debe protegerse en GitHub contra borrado, force-push y cambios no autorizados. La conexión utilizada para crearla no expone una operación de configuración de branch protection; por ello, la protección administrativa queda pendiente de activación en Settings → Rulesets/Branches por un administrador.
10. Si la rama no está disponible, el proceso se detiene y solicita intervención; no crea automáticamente una rama sustituta.

La rama ya creada es el identificador estable del trabajo. La inmutabilidad absoluta de un ref no existe si un administrador conserva permisos de escritura; la protección de GitHub y la política de no reescritura son controles complementarios.

## 13. CONDICIONES DE BLOQUEO

Detener la fase correspondiente si:
- no se puede demostrar que cada parámetro aprendido tiene un bit;
- el algoritmo requiere pesos sombra o cuantización posterior;
- el núcleo neuronal ejecuta código fuera de Assembly;
- no existe una ruta de aprendizaje reproducible;
- no se alcanzan criterios mínimos de calidad o estabilidad;
- un corpus carece de licencia, procedencia o integridad verificable;
- una modalidad se declara soportada sin pruebas;
- un backend no ejecuta el mismo artefacto canónico;
- una prueba reservada se contamina;
- faltan evidencias, oráculos independientes o checkpoints;
- existe regresión crítica;
- se intenta certificar sin G23 o G24;
- se intenta modificar la autoridad o identidad de Louksna;
- se pierde la rama única o se reescribe su historia.

Acción obligatoria: FAIL → ABORT → RESTORE_CHECKPOINT → VERIFY_RESTORATION → RECORD_FAILURE → AUDIT.

## 14. ESTADO INICIAL Y CRITERIO DE ÉXITO

Estado al aprobar este plan:
- especificación del modelo: propuesta;
- arquitectura neuronal binaria: por formalizar;
- algoritmo de aprendizaje: no demostrado;
- código Assembly: no implementado;
- corpus de entrenamiento admitido: pendiente de auditoría;
- casos del programa de alta resolución: NOT_RUN según fuente;
- M0/M1/M2: no materializados;
- backends Linux/Windows/Android: no implementados;
- integración Louksna: no implementada;
- M01–M30: pendientes;
- G23/G24 del candidato: pendientes;
- certificación: no reclamada.

El éxito no consiste en crear un archivo de pesos ni en compilar una demo. Consiste en demostrar un único modelo neuronal omn¡modal con parámetros aprendidos de un bit, red y entrenamiento Assembly, calidad suficiente, aprendizaje reproducible, capacidades medidas, ejecución en los tres backends, integración gobernada, evolución de quinto orden acreditada si supera Q5-01–Q5-15 y certificación independiente.

**DICTAMEN:** plan maestro de desarrollo propuesto, subordinado a Louksna.md y trazado al PCREADME de 78 bloques y al Programa de Entrenamiento de Alta Resolución v2.0. No implica implementación, PASS, acreditación de quinto orden ni certificación anticipada.
