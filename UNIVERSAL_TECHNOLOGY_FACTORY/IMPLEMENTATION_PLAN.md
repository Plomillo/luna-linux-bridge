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

## Implementación posterior: verticales funcionales y verificación cruzada

La implementación ha avanzado de los adaptadores tipados a operaciones ejecutables concretas en las catorce familias. El trabajo se mantiene como entregas parciales verificables; ninguna fase global se declara cerrada por cobertura de una sola operación.

| Familia | Vertical ejecutable demostrable | Límite explícito |
|---|---|---|
| F01 | Construcción y relectura de initramfs CPIO newc | Sin kernel, EFI/ISO ni boot/QEMU |
| F02 | Compilación sintáctica, tests autorizados y ZIP | Sin sandbox del sistema operativo ni resolución general de dependencias |
| F03 | Regresión lineal acotada y clasificador logístico binario con holdout | Sin entrenamiento neural, GPU ni gestión general de pesos |
| F04 | Workflows de agente declarativos sobre herramientas internas | Sin autonomía LLM ni herramientas externas |
| F05 | Chatbot determinista por intents/slots | Sin NLU semántico ni generación LLM |
| F06 | Ingestión validada y perfilado de calidad JSON | Sin streaming/distribución ni calidad semántica de dominio |
| F07 | DSL aritmético compilado a bytecode restringido | Sin lenguaje general ni backend nativo |
| F08 | Topología Compose fijada por digest y presupuestos | Sin provisionamiento ni despliegue |
| F09 | Análisis estático heurístico y SARIF | Sin SAST/DAST exhaustivo |
| F10 | Render Markdown/HTML escapado y paquete con referencias | Sin DOCX/PDF ni verificación del contenido de fuentes |
| F11 | Automatización por evento/DAG con ledger local | Sin colas, webhooks ni exactly-once distribuido |
| F12 | Integración de descriptores, DAG e interfaces versionadas | Sin linking binario ni despliegue de servicios |
| F13 | BOM costado, orden de ensamblaje y paquete | Sin adquisición ni fabricación física |
| F14 | Transformación PPM, normalización PCM WAV e inspección estructural MP4 | Sin decodificación/renderizado/transcodificación general de vídeo |

## Verificación transversal de artefactos

El orquestador realiza una segunda lectura separada del productor: valida el recibo persistido, su hash, la vinculación de misión/operación/autorización y los hashes de todos los outputs. Reabre ZIP, comprueba rutas, duplicados y CRC, aplica parsing JSON estricto y valida la estructura newc. Luego registra todos los outputs en el manifiesto, sella y vuelve a validar el workspace.

Esta etapa reduce fallos de integridad y empaquetado, pero no demuestra calidad semántica de producto, independencia de una auditoría externa ni certificación. La salida de release permanece bloqueada hasta completar los toolchains, pruebas funcionales específicas, aislamiento, rollback y validación independiente externa que exija cada producto.

## Ampliación F03/F14

- F03 añade entrenamiento logístico binario determinista con descenso de gradiente, regularización L2, evaluación holdout y métricas de clasificación.
- F14 añade inspección MP4 ISO-BMFF con validación de tamaños de caja, metadatos de pistas, codec sample-entry, coherencia stts/stsz y duración mdhd.
- Ambos recorridos exigen autorización ligada a misión, generan artefactos reproducibles y pasan por la segunda lectura de integridad común.
