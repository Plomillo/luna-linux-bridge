# M01 — Interpretación semántica

Clasifica solicitudes, contexto, intención y familia de producto mediante embeddings multilingües y prototipos supervisados derivados de un corpus bilingüe versionado.

Estado de implementación: **BOUNDED_SEMANTIC_INFERENCE_AVAILABLE**  
Estado de certificación: **NOT_CERTIFIED**

## Implementación

- Modelo multilingual E5-small cuantizado QUINT8 en ONNX, ejecutado localmente por FastEmbed.
- Identidad de modelo y tokenizer fijada por revisión y SHA-256.
- Corpus bilingüe inglés/español con particiones TRAIN y VALIDATION sin solapamiento.
- Prototipos semánticos construidos exclusivamente con ejemplos TRAIN; validación held-out sobre ejemplos excluidos.
- Cobertura de las ocho intenciones y las catorce familias F01–F14.
- Clasificación por similitud coseno, confianza, margen y evidencia por cláusula.
- Umbrales de exactitud conjunta y cobertura; si no se alcanzan, M01 falla cerrado.
- Inferencia CPU con un hilo, lotes pequeños y arena de memoria deshabilitada.

## Límites

El modelo es un encoder de embeddings, no un LLM ni un generador de soluciones. La validación interna del corpus no equivale a atestación independiente. Los resultados ambiguos o no cubiertos no se fuerzan a una categoría. M01 no autoriza ejecución ni certificación de productos.
