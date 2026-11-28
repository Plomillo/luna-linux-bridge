# UF — Especificación raíz V1.0

## 1. Definición

UNIVERSAL TECHNOLOGY FACTORY (UF) es una plataforma universal, interdisciplinaria, modular y extensible de manufactura tecnológica y creativa. Integra conocimiento, motores especializados, infraestructura, contratos, procesos de transformación y controles de validación para producir y mantener artefactos y sistemas de distinta naturaleza.

## 2. Alcance funcional

UF contempla: investigación, interpretación de requisitos, diseño, arquitectura, manufactura, entrenamiento, compilación, ejecución, creación multimedia, transformación, cuantización, compresión, adelgazamiento, reparación, refinamiento, integración, pruebas, validación, certificación, distribución y mantenimiento.

## 3. Arquitectura raíz: 13 subsistemas

| ID | Subsistema | Responsabilidad |
|---|---|---|
| S00 | Gobernanza | Autoridad, políticas, seguridad, procedencia, auditoría y rollback |
| S01 | Cerebro central | Interpretación, clasificación, razonamiento, planificación y decisión |
| S02 | Orquestación | Workflows, dependencias, concurrencia, checkpoints y recuperación |
| S03 | Taxonomía de productos | Clasificación de las 14 familias |
| S04 | Motores especializados | Coordinación de los 27 motores |
| S05 | Infraestructura | Cómputo, almacenamiento, bases de datos, contenedores, red y GPU |
| S06 | Transformación | Cuantización, compresión, pruning y optimización transversal |
| S07 | Ingeniería lingüística | Registro, toolchains, compiladores, intérpretes y fabricación de lenguajes |
| S08 | Creación multimedia | Imagen, audio, vídeo, animación, composición y renderizado |
| S09 | Conocimiento interdisciplinario | Ocho dominios y sus métodos |
| S10 | Ciclo de vida | Manufactura, reparación, optimización, refinamiento e integración |
| S11 | Validación y certificación | Pruebas, no regresión, validación independiente y certificación |
| S12 | Contratos universales | Interfaces y garantías entre componentes |
| S13 | Proyectos | Espacios de trabajo independientes |

Nota de numeración: la presentación conceptual contiene trece áreas numeradas 01–13, mientras que el árbol de directorios utiliza catorce directorios raíz numerados 00–13 porque Gobernanza se identifica como S00. No son catorce subsistemas funcionales: S00–S12 son trece subsistemas; S13 representa el espacio de proyectos. Para evitar ambigüedad, los IDs S00–S12 se consideran los trece subsistemas funcionales y S13 es el contenedor de proyectos.

## 4. Entidades raíz

UF se organiza mediante gobernanza, cerebro central, orquestación, familias de productos, motores, infraestructura, transformación, ecosistema lingüístico, estudio multimedia, dominios de conocimiento, operaciones de ciclo de vida, validación, contratos y proyectos.

## 5. Separación cognición–ejecución

El cerebro central interpreta la misión, decide qué componentes y conocimientos se requieren y produce un plan. La orquestación coordina la ejecución autorizada del plan. La distinción es obligatoria: planificar no equivale a ejecutar.

## 6. Interdisciplinariedad

Los 27 motores son interdisciplinarios por arquitectura. Conservan una responsabilidad principal, pero pueden colaborar con otros motores y combinar conocimientos, métodos y herramientas de cualquiera de los ocho dominios. La selección disciplinaria se justifica por misión; no se exige activar todos los dominios en cada tarea.

## 7. Independencia de proyectos

Cada proyecto mantiene identidad, requisitos, configuración, dependencias, artefactos, evidencias, estado y políticas propios. No puede sobrescribir silenciosamente recursos de otro proyecto.

## 8. Estados de capacidad

Una capacidad debe distinguir, como mínimo: PROPOSED, SPECIFIED, IMPLEMENTED, TESTED, VALIDATED, CERTIFIED y OPERATIONAL. El registro de una capacidad no prueba su disponibilidad funcional.

## 9. Criterio de cierre

Una misión se cierra cuando cumple sus criterios de aceptación predefinidos, conserva las evidencias requeridas y registra explícitamente las limitaciones o fallos pendientes.
