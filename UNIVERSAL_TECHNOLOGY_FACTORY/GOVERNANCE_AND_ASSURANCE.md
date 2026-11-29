# UF — Gobernanza, seguridad, evidencia y certificación

## Principios de gobernanza

- Autoridad y alcance de cada proyecto explícitos.
- Aislamiento entre proyectos.
- Cambios versionados y trazables.
- No reasignación silenciosa de identificadores.
- No sustitución ni eliminación de artefactos sin autorización y registro.
- Seguridad incorporada desde el diseño.
- Fallo controlado cuando faltan condiciones críticas.

## Cadena de evidencia

`SPECIFICATION → INPUT → OPERATION → OUTPUT → TEST → VALIDATION → INDEPENDENT_VALIDATION → CERTIFICATION`

La cadena aplicable se adapta a la naturaleza y riesgo del producto. La ausencia de un eslabón requerido impide declarar la certificación correspondiente.

## Estados epistémicos y de capacidad

| Estado | Significado |
|---|---|
| PROPOSED | Idea o capacidad propuesta |
| SPECIFIED | Requisitos y comportamiento definidos |
| IMPLEMENTED | Implementación existente e identificable |
| TESTED | Pruebas ejecutadas y resultados registrados |
| VALIDATED | Criterios de validación satisfechos |
| CERTIFIED | Certificación formal emitida según el procedimiento |
| OPERATIONAL | Capacidad desplegada y operativa bajo condiciones declaradas |

No hay transiciones automáticas por mera documentación. Una capacidad puede permanecer bloqueada o volver a un estado anterior tras una regresión.

## Gestión de fallos

`FAIL → ABORT → RESTORE_CHECKPOINT → VERIFY_RESTORATION → RECORD_FAILURE → AUDIT`

La restauración debe verificarse; no se presume exitosa por haber ejecutado un comando de rollback.

## No regresión

Toda modificación identifica la línea base, ejecuta las pruebas pertinentes y registra diferencias. El alcance de la no regresión depende del componente afectado.
