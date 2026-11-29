# UF — Registro de estado

Fecha de inicio: 2026-11-28  
Versión de diseño: V1.0  
Rama: `uf/axiomatic-foundation-v1`

## Estado actual

| Componente | Estado |
|---|---|
| Base de diseño | APROBADA POR EL USUARIO |
| Especificación raíz | SPECIFIED |
| Registro de axiomas AX-UF-0001–0084 | SPECIFIED |
| Taxonomía F01–F14 | SPECIFIED |
| Motores M01–M27 | SPECIFIED |
| Dominios D01–D08 | SPECIFIED |
| Contratos C01–C12 | SPECIFIED |
| Modalidades O01–O05 | SPECIFIED |
| Implementación de motores | NOT IMPLEMENTED |
| Ejecución real de pipelines | NOT IMPLEMENTED |
| Certificación funcional de UF | NOT CERTIFIED |

## Límite de esta iteración

Esta iteración crea la base documental y la estructura inicial en el repositorio. No afirma que la plataforma completa esté operativa. Las capacidades ejecutables se incorporarán por fases con adaptadores reales, pruebas y evidencias.

## Registro de cambios

- V1.0 — creación inicial de la especificación axiomatizada y estructura raíz.


## Manufactura de espacios de proyecto — V1.1

- Comando ejecutable: `runtime/uf_factory.py scaffold`.
- Entrada: misión validada con identificador estable `UF-PROJ-NNNN`.
- Salida: workspace nuevo con `mission.json`, `plan.json`, `project.manifest.json` y `README.md`.
- Estado inicial del producto: `SPECIFIED`; ejecución bloqueada; certificación `NOT_APPLICABLE`.
- Integridad operacional: creación por staging y renombrado atómico; rechaza colisiones y no sobrescribe proyectos existentes; limpia staging ante fallos.
- Pruebas añadidas: creación de artefactos, bloqueo de ejecución, protección contra sobrescritura y rechazo de traversal en el identificador.
- Límite: esto implementa admisión y bootstrap de proyectos; todavía no fabrica el producto final ni ejecuta los 27 motores.

## Evidencia de la primera validación

- GitHub Actions: `UF specification validation`.
- Ejecución: [46204222967](https://github.com/Plomillo/luna-linux-bridge/actions/runs/46204222967).
- Resultado: PASS.
- Validador estructural: PASS para 84 axiomas, 13 áreas raíz, 14 familias, 27 motores, 8 dominios, 12 contratos y 5 modalidades.
- Pruebas unitarias: 1 ejecutada, 1 aprobada.
- Alcance de esta evidencia: integridad documental y estructural de la especificación únicamente.
- Pull request de integración: [#206](https://github.com/Plomillo/luna-linux-bridge/pull/206), abierto como borrador.
- Rama: `uf/axiomatic-foundation-v1`.

La aprobación de estas comprobaciones no certifica los motores ni la operación funcional de UF.

## Capacidad auxiliar de diagnóstico y depuración — V1 inicial

- Herramienta: `tools/diagnose.py`.
- Documentación: `DEBUGGING_AND_REPAIR.md`.
- Pruebas: `tests/test_diagnose.py`.
- Función disponible: triage de logs de solo lectura para trazas Python, excepciones, fallos de pruebas, compilación/linker, OOM, dependencias ausentes, permisos, red y warnings.
- Salida: severidad, línea de evidencia, fingerprint, hipótesis y siguiente comprobación; admite reporte JSON.
- Seguridad: no ejecuta ni modifica el objetivo; no aplica reparaciones automáticas.
- Validación GitHub Actions: [46205241678](https://github.com/Plomillo/luna-linux-bridge/actions/runs/46205241678), PASS.
- Pruebas: 6 ejecutadas, 6 aprobadas.
- Límite: triage heurístico; la causa raíz, reproducción, reparación y certificación funcional siguen requiriendo etapas y adaptadores adicionales.


## Runtime ejecutable UF V1 — en validación

- Plano de control: `runtime/uf_factory.py`.
- Contrato de misión de entrada: `examples/multimedia_mission.json`.
- Funciones: validación fail-closed, selección de motores/dominios/contratos, generación de plan con SHA-256 y verificación de integridad.
- Seguridad: el planificador no ejecuta comandos ni proyectos; `execution_authorized=false`; certificación `NOT_APPLICABLE`.
- Pruebas: `tests/test_factory_runtime.py` (7 casos añadidos).
- Documentación: `runtime/README.md`.
- Estado de esta ampliación: validación CI PASS en [run 46205651613](https://github.com/Plomillo/luna-linux-bridge/actions/runs/46205651613); 13 pruebas aprobadas.
- Límite: primer plano de control operativo, no implementación funcional de los 27 motores ni certificación de productos.

La capacidad de diagnóstico es auxiliar y no constituye la fábrica. La ruta funcional prioritaria es admisión de misiones → planificación → workspace de proyecto → ejecución controlada → pruebas/evidencias → validación independiente → decisión de certificación.
