# M17 — Evidencia y certificación

Gestionar evidencia, evaluación y procesos de certificación.

Interdisciplinariedad obligatoria: puede colaborar con cualquiera de los otros motores y recurrir a D01–D08 según la misión.

## Gate ejecutable de evidencia

M17 opera como un gate de integridad y completitud, no como emisor de certificaciones. Requiere:

- `mission_id` explícitamente ligado a la misión que ejecuta el motor.
- Claims únicos y evidencia individual con SHA-256 verificable.
- El informe completo de `UF-INDEPENDENT-READBACK-V1`, no un booleano que afirme que hubo validación independiente.
- Correspondencia del informe con la misma misión, resultado de lectura `PASS`, estado `NOT_CERTIFIED`, recibo funcional y outputs comprobados.
- Recuento consistente de outputs y SHA-256 del informe verificable.
- Esquema `1.0` y alcance de validación declarados.
- Ruta del recibo confinada a `evidence/`; rutas de outputs confinadas a `artifacts/`; sin rutas absolutas, traversal, separadores alternativos ni rutas duplicadas.
- Cada output debe incluir formato de comprobación, tamaño no negativo y SHA-256 sintácticamente válido.

La decisión `ELIGIBLE_FOR_INDEPENDENT_REVIEW` solo se emite cuando todas las claims tienen evidencia y el resultado funcional es `PASS`. Un resultado funcional `FAIL`, evidencia incompleta o ausencia de un informe válido mantiene el gate bloqueado.

## Límite de autoridad

- M17 nunca cambia `certification_status` a `CERTIFIED`.
- La elegibilidad significa únicamente que el expediente puede pasar a una revisión independiente posterior.
- El SHA-256 del informe detecta divergencias respecto del contenido suministrado, pero no autentica por sí solo quién produjo el informe ni sustituye una firma, una atestación externa o una auditoría independiente. Por tanto, la comprobación de M17 es de integridad estructural del expediente, no autenticación de procedencia.
- La lectura interna de artefactos no demuestra calidad semántica, seguridad, idoneidad operacional ni arranque de un producto.

Estado: IMPLEMENTED — bounded evidence gate with external RSA trust-anchor verification; NOT CERTIFIED. La integración operativa del servicio externo de atestación y la provisión segura de claves siguen siendo gates separados.
