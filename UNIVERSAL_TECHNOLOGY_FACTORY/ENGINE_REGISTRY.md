# UF — Registro de motores especializados

Los 27 motores conservan especialización funcional y tienen capacidad arquitectónica de colaboración interdisciplinaria. Su estado inicial es **SPECIFIED**, no IMPLEMENTED.

| ID | Motor | Responsabilidad principal |
|---|---|---|
| M01 | Interpretación semántica | Comprender solicitudes y contexto |
| M02 | Arquitectura y planificación | Diseñar soluciones tecnológicas |
| M03 | Gestión de dependencias | Resolver requisitos y compatibilidad |
| M04 | Manufactura de software | Crear aplicaciones y bibliotecas |
| M05 | Manufactura de sistemas operativos | Construir sistemas y distribuciones |
| M06 | Manufactura de inteligencia artificial | Crear modelos, pesos y tokenizadores |
| M07 | Manufactura de agentes | Crear agentes inteligentes |
| M08 | Entrenamiento y evaluación | Entrenar, adaptar y evaluar |
| M09 | Datos y conocimiento | Gestionar datos y conocimiento |
| M10 | Compilación y ejecución | Compiladores, intérpretes y runtimes |
| M11 | Integración e internalización | Integrar componentes y sistemas |
| M12 | Diagnóstico y reparación | Encontrar y reparar defectos |
| M13 | Optimización y refinamiento | Mejorar productos existentes |
| M14 | Pruebas y validación | Verificar comportamiento |
| M15 | Seguridad y cadena de suministro | Seguridad y procedencia |
| M16 | Empaquetado y distribución | Crear paquetes y entregables |
| M17 | Evidencia y certificación | Asegurar y certificar resultados |
| M18 | Observabilidad y mantenimiento | Supervisar y mantener |
| M19 | Cuantización | Reducir precisión y huella computacional |
| M20 | Compresión | Comprimir modelos, datos y artefactos |
| M21 | Adelgazamiento | Eliminar componentes innecesarios |
| M22 | Ingeniería de lenguajes | Diseñar lenguajes nuevos |
| M23 | Ingeniería de compiladores | Crear compiladores e intérpretes |
| M24 | Interoperabilidad políglota | Trabajar entre lenguajes y ecosistemas |
| M25 | Ingeniería de imagen | Crear, editar y transformar imágenes |
| M26 | Ingeniería de audio | Crear, editar, sintetizar y procesar audio |
| M27 | Ingeniería de vídeo | Crear, editar, transformar y renderizar vídeo |

## Reglas de operación

- Cada motor conserva una responsabilidad primaria y una interfaz declarada.
- Cada motor puede solicitar capacidades de otros motores.
- La selección de motores depende de la misión, requisitos y evidencia disponible.
- No se presume que un motor esté operativo por estar registrado.
- Los motores multimedia pueden trabajar por separado o en una cadena audiovisual coordinada.
- La asignación concreta de dominios y toolchains se definirá mediante perfiles versionados y pruebas.


## Estado de implementación actualizado

El estado `SPECIFIED` de la tabla anterior conserva su significado de registro arquitectónico inicial. La implementación actual añade una capa limitada sin alterar los IDs ni las responsabilidades:

- M01–M27: procesador determinista de especificaciones implementado para cada motor.
- Cada procesador valida entradas JSON y devuelve exactamente los campos de salida declarados en `runtime/engine_runtime.py`.
- Los resultados son planes, inventarios, matrices, checklists y especificaciones; no son artefactos de producto terminados.
- M03, M09, M10, M14 y M17 disponen de adaptadores de ejecución acotada en proceso: resolución de grafos de dependencias, validación JSON, compilación de bytecode CPython sin ejecutar el código, evaluación de criterios con evidencia verificable y compuerta de evidencia.
- Los otros 22 motores permanecen en `SPECIFICATION_PROCESSING_ONLY`; M03/M09/M10/M14/M17 se identifican como `BOUNDED_IN_PROCESS_EXECUTION_AVAILABLE`.
- Los 27 permanecen `NOT_CERTIFIED`. Toolchains especializados, ejecución de productos, aislamiento seguro de cargas arbitrarias, validación independiente y certificación: pendientes.
- Evidencia de conformidad: CI [run 46209195892](https://github.com/Plomillo/luna-linux-bridge/actions/runs/46209195892), 55/55 pruebas aprobadas.
