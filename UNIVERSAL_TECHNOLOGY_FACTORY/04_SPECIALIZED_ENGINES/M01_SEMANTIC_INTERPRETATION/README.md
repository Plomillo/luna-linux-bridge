# M01 — Interpretación semántica

Clasifica solicitudes, contexto, intención y familia de producto mediante semántica distribucional local: TF-IDF, análisis semántico latente (LSA) y similitud coseno sobre un corpus bilingüe versionado.

Estado de implementación: **BOUNDED_SEMANTIC_INFERENCE_AVAILABLE**  
Estado de certificación: **NOT_CERTIFIED**

## Implementación

- Corpus bilingüe inglés/español con particiones TRAIN y VALIDATION sin solapamiento.
- Vocabulario e IDF derivados exclusivamente de registros TRAIN.
- Factorización SVD truncada para proyectar documentos y solicitudes en un espacio semántico latente.
- Clasificadores softmax supervisados para intención y familia, entrenados únicamente con vectores TRAIN y regularización L2.
- Validación held-out sobre registros no usados en vocabulario, IDF, componentes ni prototipos.
- Clasificación por similitud coseno, margen, cobertura de vocabulario y evidencia por cláusula.
- Identidad del artefacto derivada del SHA-256 del corpus y la configuración del modelo.
- Sin transformador, pesos externos, descarga de modelos ni inferencia de red.
- Límite de aceptación de memoria: pico RSS inferior a 256 MiB.

## Límites

LSA es un método de semántica distribucional, no un LLM ni un generador. Su cobertura depende del corpus bilingüe y del vocabulario conocido; las solicitudes con cobertura insuficiente quedan UNCLASSIFIED. La validación interna no equivale a atestación independiente. M01 no autoriza ejecución ni certificación de productos.

## Evidencia funcional registrada

Última ejecución aceptada: GitHub Actions run **#1199**, source commit `96e069798bce172012d1ddc070b32dc4f2e9040c` (branch head `0b647dd5e443e00b8996133d0f0f0dbf077dc1c7`).

- Suite: **297/297 pruebas aprobadas**.
- Corpus held-out: **114 muestras**.
- Exactitud conjunta intención/familia: **73,6842 %**.
- Cobertura de intención: **92,1053 %**.
- Cobertura de familia: **85,9649 %**.
- Pico RSS: **46.514.176 bytes**, límite: **268.435.456 bytes**.
- Artefacto semántico SHA-256: `09ca46304e7f6afd039975ac704e2505d3f9d0762433bf3bc73c5a57915817c8`.
- Corpus SHA-256: `72b0abc39440182f19af8c76b45cc50fd0b9f0477604e84b03e575ac23e3fa1c`.

Esta evidencia demuestra aceptación funcional interna del clasificador y su presupuesto de memoria. No constituye validación independiente, atestación externa ni certificación de M01 o de UF completo.

Artefacto de evidencia del run #1199: `uf-m01-semantic-acceptance`, SHA-256 `c92374083199a490aa1b2829b5462ff2e5db2888c183052bc5b74865be96cac0`.
