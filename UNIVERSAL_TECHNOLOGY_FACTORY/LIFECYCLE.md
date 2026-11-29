# UF — Ciclo de vida universal

## Modalidades operativas

| ID | Modalidad | Descripción |
|---|---|---|
| O01 | MANUFACTURE | Crear productos, modelos, agentes, lenguajes y sistemas |
| O02 | REPAIR | Diagnosticar, corregir y volver a probar |
| O03 | OPTIMIZE | Cuantizar, comprimir, adelgazar y acelerar |
| O04 | REFINE | Mejorar productos preservando identidad e invariantes |
| O05 | INTEGRATE | Incorporar componentes en otros sistemas |

Una misión puede combinar modalidades. La combinación debe declarar orden, dependencias, línea base, riesgos y criterios de aceptación.

## Pipeline de misión

1. REQUEST — registrar objetivo, contexto y restricciones.
2. INTERPRETATION — comprender la solicitud y resolver ambigüedades.
3. SPECIFICATION — definir requisitos, arquitectura y criterios de aceptación.
4. INTERDISCIPLINARY_PLANNING — seleccionar motores, dominios y métodos.
5. PREPARATION — resolver dependencias y preparar entornos.
6. EXECUTION — fabricar o transformar.
7. OPTIMIZATION — aplicar mejoras pertinentes.
8. TESTING — ejecutar pruebas técnicas y de calidad.
9. INDEPENDENT_VALIDATION — verificar resultados con independencia adecuada.
10. CERTIFICATION — decidir con base en evidencia.
11. DISTRIBUTION — versionar y entregar.
12. MAINTENANCE — observar, corregir y evolucionar.

## Reglas

- Los criterios de aceptación se especifican antes de ejecutar.
- La ejecución respeta el grafo de dependencias.
- La certificación nunca precede a la validación.
- Un fallo bloqueante detiene la progresión y conserva evidencia.
- La misión puede terminar como aceptada, rechazada, bloqueada o parcialmente completada; no se fuerza un estado positivo.
