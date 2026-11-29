# UF — Plan inicial de implementación

Este plan organiza el trabajo posterior a la aprobación de la base de especificación. No declara que las fases estén completadas.

| Fase | Resultado esperado | Condición de salida |
|---|---|---|
| P00 | Inventario y aislamiento del espacio UF | No interferencia con el repositorio anfitrión |
| P01 | Especificación y registros normativos | Consistencia entre IDs, axiomas, familias, motores y contratos |
| P02 | Contratos ejecutables y esquemas de datos | Validadores y pruebas de conformidad |
| P03 | Cerebro central y planificador | Interpretación y planificación reproducibles |
| P04 | Orquestación y gestión de proyectos | Workflows, checkpoints y aislamiento |
| P05 | Adaptadores de motores | Interfaces versionadas y capacidades demostrables |
| P06 | Transformación y ecosistema lingüístico | Perfiles concretos, pruebas por lenguaje y transformación |
| P07 | Estudio multimedia | Pipelines de imagen, audio y vídeo con pruebas de calidad |
| P08 | Infraestructura y seguridad | Entornos reproducibles, control de recursos y controles de seguridad |
| P09 | Validación y certificación | Pruebas, evidencia, validación independiente y criterios de release |

## Regla de avance

Ninguna fase se considera completada por crear carpetas o documentación. Cada fase requiere entregables verificables, pruebas, evidencia y revisión de no regresión.

## Primer alcance técnico

La primera iteración materializa la especificación, manifiesto, registros y estructura de directorios. No simula motores operativos ni declara capacidades multimedia o lingüísticas funcionales antes de integrar herramientas reales y probarlas.


## Estado de P05 — primer corte de procesadores M01–M27

P05 tiene una primera entrega verificable: los 27 IDs disponen de contratos de despacho y procesadores deterministas limitados que producen salidas estructuradas. La conformidad de contratos se prueba mediante fixtures para los 27 motores.

**No equivale al cierre completo de P05.** Para completar la fase todavía se requiere, por cada motor, implementación de ejecución especializada, toolchain controlado, límites de recursos, evidencia de salida, pruebas funcionales de dominio, validación independiente y rollback cuando corresponda.

Evidencia de la primera capa: [UF specification validation #151](https://github.com/Plomillo/luna-linux-bridge/actions/runs/46209195892), validador PASS y 55/55 pruebas PASS.

## P05 — bounded execution tranche

The first execution tranche implements real in-process operations for M09 (bounded JSON record validation), M14 (acceptance-criterion/evidence matrix evaluation) and M17 (claim/evidence gate evaluation). Each call requires explicit mission- and engine-scoped authorization and produces a SHA-256-bound receipt. Unsupported execution adapters fail closed. This is a partial P05 implementation, not closure: 24 engines still lack domain execution adapters, and all engines still require appropriate toolchains, functional product tests, independent validation and rollback controls. The implementation does not run arbitrary user code or claim OS-level sandboxing.
