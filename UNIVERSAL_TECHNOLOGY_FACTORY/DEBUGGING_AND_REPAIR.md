# Diagnóstico y depuración universal

## Objetivo

La UF incorpora una capacidad de diagnóstico técnico transversal para analizar registros de ejecución, fallos de pruebas, errores de compilación, excepciones, problemas de dependencias, permisos, red y agotamiento de recursos. La capacidad inicial es un triage heurístico, reproducible y de solo lectura.

## Flujo obligatorio

1. **Captura:** conservar los logs originales, su procedencia, timestamp, versión del artefacto y contexto de ejecución.
2. **Normalización:** identificar formato, codificación y límites; redactar credenciales evidentes antes de emitir extractos.
3. **Clasificación:** categorizar síntomas y severidad sin confundir correlación con causalidad.
4. **Localización:** referenciar archivo de log y línea exacta; calcular fingerprint estable para agrupar firmas repetidas.
5. **Hipótesis:** proponer causas candidatas y comprobaciones concretas, etiquetadas como hipótesis.
6. **Reproducción:** definir entrada, entorno, versiones, pasos y resultado esperado/observado.
7. **Causa raíz:** confirmar o descartar hipótesis con evidencia reproducible.
8. **Reparación controlada:** producir un parche aislado, explicar su alcance y conservar checkpoint/rollback.
9. **Verificación:** ejecutar pruebas focalizadas, suite pertinente y no regresión.
10. **Cierre:** registrar evidencia, limitaciones, decisión y estado; no declarar resuelto si no existe prueba.

## Implementación inicial

La herramienta tools/diagnose.py ofrece:
- análisis de logs de texto sin ejecutar el artefacto;
- detección de trazas Python, excepciones, fallos de tests, errores de compilación/linker, OOM, dependencias ausentes, permisos, red y warnings;
- severidad, referencia de línea, fingerprint, hipótesis y siguiente comprobación;
- salida legible y reporte JSON;
- redacción básica de patrones comunes de credenciales.

Ejemplo:

\`\`\`bash
python UNIVERSAL_TECHNOLOGY_FACTORY/tools/diagnose.py build.log tests.log --json diagnostic-report.json
\`\`\`

## Límites de seguridad y epistemología

- El analizador no ejecuta comandos, no importa el proyecto objetivo y no modifica archivos fuente.
- La clasificación es heurística. Una coincidencia no demuestra causa raíz.
- No se autoriza reparación automática ni despliegue automático.
- La reparación requiere autorización del proyecto, diff revisable, pruebas y rollback.
- Los logs pueden contener secretos no reconocidos por los patrones de redacción; deben tratarse como datos sensibles.
- Cero hallazgos no equivale a ausencia de defectos.

## Próxima etapa funcional

Conectar este triage al orquestador mediante contratos de entrada/salida; incorporar parsers por lenguaje y formato; construir reproducción aislada; integrar herramientas específicas (debuggers, sanitizers, linters y test runners) detrás de adaptadores con allowlist; y exigir evidencia independiente antes de certificar una reparación.
