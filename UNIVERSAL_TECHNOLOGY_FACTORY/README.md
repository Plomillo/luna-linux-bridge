# UNIVERSAL TECHNOLOGY FACTORY (UF)

**UF · Arquitectura taxonómica y axiomatizada V1.0**

Estado: **BASE DE ESPECIFICACIÓN APROBADA · IMPLEMENTACIÓN EN CURSO**  
Rama de trabajo: `uf/axiomatic-foundation-v1`  
Ubicación: `UNIVERSAL_TECHNOLOGY_FACTORY/`

UF es una plataforma universal, interdisciplinaria, modular y extensible para la manufactura, ingeniería, investigación, transformación, creación, optimización, integración, reparación, validación y mantenimiento de productos tecnológicos y creativos.

No es una fábrica exclusivamente de software, inteligencia artificial o sistemas operativos. Su alcance comprende artefactos digitales, sistemas complejos, infraestructura, hardware especializado, productos documentales y contenidos multimedia.

## Parámetros de diseño aprobados

| Elemento | Cantidad / alcance |
|---|---:|
| Subsistemas raíz | 13 |
| Familias de productos | 14 |
| Motores especializados e interdisciplinarios | 27 |
| Dominios de conocimiento | 8 |
| Contratos universales | 12 |
| Modalidades del ciclo de vida | 5 |
| Cobertura lingüística inicial objetivo | 560 lenguajes |

Las 560 entradas son una meta de cobertura inicial basada en GitHub Linguist como referencia de partida. No significan que los 560 lenguajes estén implementados o plenamente soportados.

## Estado epistemológico y de implementación

La aprobación de esta arquitectura aprueba la base de especificación. No constituye evidencia de que los motores, herramientas, servicios o capacidades estén implementados, probados o certificados.

Cada capacidad deberá declarar su estado: propuesta, especificada, implementada, probada, validada, certificada u operativa.

## Documentos normativos

- [Especificación raíz](SPECIFICATION.md)
- [Axiomas](AXIOMS.md)
- [Taxonomía de productos](PRODUCT_TAXONOMY.md)
- [Registro de motores](ENGINE_REGISTRY.md)
- [Runtime de despacho M01–M27](ENGINE_RUNTIME.md)
- [Procesadores funcionales limitados M01–M27](ENGINE_PROCESSORS_M01_M03.md)
- [Dominios de conocimiento](KNOWLEDGE_DOMAINS.md)
- [Contratos universales](UNIVERSAL_CONTRACTS.md)
- [Ciclo de vida](LIFECYCLE.md)
- [Gobernanza y certificación](GOVERNANCE_AND_ASSURANCE.md)
- [Plan de implementación](IMPLEMENTATION_PLAN.md)
- [Registro de estado](STATUS.md)

## Principio de aislamiento

UF se desarrolla en este directorio como un proyecto arquitectónico independiente. Su presencia en el repositorio anfitrión no la convierte en subsistema de otros proyectos ni transfiere autoridad, identidad o dependencias desde ellos. No se modifican ni se sustituyen los artefactos preexistentes del repositorio.

## Regla de cambio

La arquitectura se amplía de forma explícita, versionada y trazable. No se permiten reasignaciones silenciosas de identificadores, sustituciones encubiertas, pérdida de procedencia ni certificación automática por herencia.

## Primera capacidad de manufactura de productos

UF incorpora un adaptador ejecutable inicial para manufacturar proyectos de software Python (familia F02). Genera un paquete instalable, CLI, punto de entrada de módulo, configuración de construcción, prueba smoke y manifiesto del producto:

```bash
python UNIVERSAL_TECHNOLOGY_FACTORY/runtime/uf_factory.py manufacture-python \
  UNIVERSAL_TECHNOLOGY_FACTORY/examples/python_software_mission.json \
  --workspace-root workspaces
```

Esta es la primera vertical de manufactura implementada; no representa soporte funcional de las 14 familias ni de los 27 motores.

## Runtime ejecutable inicial

UF incorpora ahora un primer plano de control ejecutable para validar solicitudes y producir planes de misión:

```bash
python UNIVERSAL_TECHNOLOGY_FACTORY/runtime/uf_factory.py plan \
  UNIVERSAL_TECHNOLOGY_FACTORY/examples/multimedia_mission.json \
  --out build/uf-plan.json
python UNIVERSAL_TECHNOLOGY_FACTORY/runtime/uf_factory.py verify build/uf-plan.json
```

El planificador valida identificadores y criterios de aceptación, selecciona motores y contratos pertinentes, genera una huella SHA-256 y mantiene bloqueada la ejecución. No ejecuta proyectos ni declara certificación. Véase [runtime V1](runtime/README.md). Los 27 motores disponen ahora de procesadores deterministas limitados que generan planes y especificaciones tipadas; la ejecución especializada, el aislamiento y la certificación permanecen pendientes.


## Adaptadores de arranque para las 14 familias

Además del fabricante Python F02 y del fabricante de datos/conocimiento F06, el runtime incorpora `manufacture-template` para F01, F03–F05 y F07–F14. Genera artefactos de ingeniería específicos por familia (por ejemplo, arquitectura de SO, model card de IA, especificación de agente, gramática de lenguaje, topología de infraestructura, modelo de amenazas, workflow, BOM de hardware y storyboard multimedia), registra sus hashes SHA-256 y conserva ejecución bloqueada.

Esto proporciona un punto de partida manufacturable y trazable para las 14 familias, no significa que las 14 clases de producto estén completas ni que los 27 motores dispongan de ejecución especializada completa. La implementación de cada producto requiere completar sus especificaciones, herramientas, construcción, pruebas y validación independiente.
## Bounded engine execution

UF now includes real, in-process data validation (M09), acceptance-evidence evaluation (M14) and evidence-gate evaluation (M17). Calls require mission-scoped explicit authorization and produce SHA-256-bound receipts. These bounded adapters do not execute caller code, spawn processes, install packages, access networks or certify products. See [ENGINE_EXECUTION.md](ENGINE_EXECUTION.md).
