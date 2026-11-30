# M17 — Evidencia y certificación

Gestionar evidencia, evaluación y procesos de certificación.

Interdisciplinariedad obligatoria: puede colaborar con cualquiera de los otros motores y recurrir a D01–D08 según la misión.

## Gate ejecutable de evidencia

M17 opera como un gate de integridad y completitud, no como emisor de certificaciones. Requiere:

- `mission_id` explícitamente ligado a la misión que ejecuta el motor.
- Claims únicos y evidencia individual con SHA-256 verificable.
- El informe completo de `UF-INDEPENDENT-READBACK-V1`, no un booleano que afirme que hubo validación independiente.
- Correspondencia del informe con la misma misión, resultado de lectura `PASS`, estado `NOT_CERTIFIED`, recibo funcional y outputs comprobados.
- Recuento consistente de outputs y SHA-256 canónico del informe verificable.
- `attestation_status=ATTESTED` y `attestation_provider=GITHUB_ACTIONS_ARTIFACT_ATTESTATIONS`.
- Una prueba de verificación obtenida por el lanzador confiable `tools/verify_uf_g23_with_m17.py` mediante `gh attestation verify`, vinculada al SHA-256 exacto del informe, al repositorio y a `.github/workflows/uf-g23-m17-authority.yml`.
- Ref de origen `refs/heads/main` y predicate `https://slsa.dev/provenance/v1`.
- Esquema `1.0` y alcance de validación declarados.
- Ruta del recibo confinada a `evidence/`; rutas de outputs confinadas a `artifacts/`; sin rutas absolutas, traversal, separadores alternativos ni rutas duplicadas.

La decisión `ELIGIBLE_FOR_INDEPENDENT_REVIEW` solo se emite cuando todas las claims tienen evidencia, el resultado funcional es `PASS`, el hash canónico verifica y el launcher ha verificado la atestación del sujeto exacto. Un resultado funcional `FAIL`, evidencia incompleta, prueba ausente o identidad de workflow incorrecta mantiene el gate bloqueado.

## Límite de autoridad

- M17 nunca cambia `certification_status` a `CERTIFIED`.
- La elegibilidad significa únicamente que el expediente puede pasar a una revisión independiente posterior.
- El SHA-256 detecta divergencias, pero no autentica al emisor. La atestación Sigstore verificada por GitHub vincula el sujeto con un repositorio y una identidad de workflow.
- La identidad G23 procede del workflow separado `.github/workflows/uf-g23-m17-authority.yml`; la identidad G24 procede de `.github/workflows/uf-g24-independent-certification.yml`. La distinción de workflows es parte de la verificación criptográfica; la independencia organizacional también requiere que las identidades responsables sean distintas.
- El workflow G23 genera una atestación separada para el recibo M17. G24 verifica tanto la atestación G23 como la atestación M17 antes de emitir y atestar el certificado de alcance.
- No se utilizan claves privadas persistentes, trust stores RSA, secretos de repositorio, AWS, KMS ni roles de terceros.
- La atestación no demuestra por sí sola la veracidad semántica, la seguridad, la idoneidad operacional ni la calidad del producto. Esos criterios requieren la evidencia y validaciones correspondientes.

Estado del motor: IMPLEMENTED — bounded evidence gate with GitHub keyless attestation verification; NOT CERTIFIED until the exact G23/M17/G24 chain is executed and the G24 attestation verifies.
