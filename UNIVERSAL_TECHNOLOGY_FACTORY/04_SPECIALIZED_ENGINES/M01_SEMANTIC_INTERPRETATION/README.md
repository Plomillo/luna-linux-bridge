# M01 — Interpretación semántica

Comprende solicitudes, contexto, intención, restricciones y criterios de aceptación mediante un encoder de distribución semántica SGNS entrenado localmente.

Estado de implementación: **BOUNDED_SEMANTIC_INFERENCE_AVAILABLE**  
Estado de certificación: **NOT_CERTIFIED**

## Implementación

- Corpus bilingüe inglés/español versionado dentro del repositorio.
- Entrenamiento determinista SGNS con semilla fija y límites de memoria/volumen.
- Separación TRAIN/VALIDATION y métricas held-out para intención, familia y exactitud conjunta.
- Prototipos de intención (CREATE, VALIDATE, TRANSFORM, INTEGRATE, DIAGNOSE, TRAIN, ANALYZE, DEPLOY).
- Prototipos de las 14 familias F01–F14.
- Clasificación por similitud coseno, umbral mínimo, margen y cobertura de vocabulario.
- Evidencia por cláusula para solicitudes con varias acciones.
- Artefacto content-addressed con SHA-256 y procedencia del corpus.

## Límites

El encoder es un modelo de distribución semántica acotado al corpus; no es un LLM ni un transformador multilingüe general. Los tokens fuera de vocabulario se excluyen y una cobertura insuficiente produce UNCLASSIFIED. La validación interna no equivale a atestación independiente. M01 no autoriza ejecución ni certificación de productos.
