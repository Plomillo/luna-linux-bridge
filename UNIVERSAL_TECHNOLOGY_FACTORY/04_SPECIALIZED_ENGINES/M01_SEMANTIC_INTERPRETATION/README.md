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

Última ejecución aceptada: GitHub Actions run **#1226**, branch head `861d5f0341c6d13d123345727c12ec1832870eec`.

- Suite: **297/297 pruebas aprobadas**.
- Corpus held-out: **114 muestras**.
- Exactitud conjunta intención/familia: **73,6842 %**.
- Cobertura de intención: **92,1053 %**.
- Cobertura de familia: **85,9649 %**.
- Pico RSS: **47.558.656 bytes**, límite: **268.435.456 bytes**.
- Artefacto semántico SHA-256: `c4daa60adfd0a4fd23e126a6c3c46d9c773edaf35077e12c169368b510cd1fce`.
- Corpus SHA-256: `72b0abc39440182f19af8c76b45cc50fd0b9f0477604e84b03e575ac23e3fa1c`.

Esta evidencia demuestra aceptación funcional interna del clasificador y su presupuesto de memoria. No constituye validación independiente, atestación externa ni certificación de M01 o de UF completo.

Artefacto de evidencia del run #1199: `uf-m01-semantic-acceptance`, SHA-256 `5d39d67b7ced001c885aa93b551b8d5ccae5c22e578ea70987d8551e1187bbb2`.
