# UF — Contratos universales

Los contratos definen las garantías e interfaces mínimas de colaboración. La existencia de un contrato no prueba que un componente lo implemente; la conformidad se verifica mediante pruebas.

| ID | Contrato | Responsabilidad |
|---|---|---|
| C01 | ARTIFACT | Identidad, estructura, versión y metadatos del producto |
| C02 | EXECUTION | Condiciones, parámetros y contexto de ejecución |
| C03 | DEPENDENCY | Dependencias, versiones y compatibilidad |
| C04 | EVIDENCE | Evidencias, procedencia y trazabilidad |
| C05 | REPAIR | Diagnóstico, corrección y verificación posterior |
| C06 | INTEGRATION | Interfaces, adaptación e integración |
| C07 | REFINEMENT | Preservación de identidad e invariantes |
| C08 | TRANSFORMATION | Cuantización, compresión y adelgazamiento |
| C09 | LANGUAGE | Lenguajes, compiladores y toolchains |
| C10 | RESOURCE | Recursos, presupuestos y límites |
| C11 | MULTIMEDIA | Imagen, audio, vídeo, formatos y metadatos |
| C12 | INTERDISCIPLINARY | Colaboración entre motores y dominios |

## Reglas contractuales

- Toda interfaz consumida por otro componente debe estar documentada.
- Los contratos tienen versión y pruebas de conformidad.
- Los cambios incompatibles requieren migración explícita.
- Los resultados transportan identificadores de origen, versión y evidencia cuando corresponda.
- El contrato aplicable se selecciona por tipo de operación y artefacto.
