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
