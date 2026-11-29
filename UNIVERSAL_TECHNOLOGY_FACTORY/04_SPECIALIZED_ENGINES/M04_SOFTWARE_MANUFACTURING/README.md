# M04 — Manufactura de software

Estado: **FUNCTIONAL_ACCEPTANCE_PASS_FOR_PYTHON_PRODUCT_PIPELINE**  
Certificación: **NOT_CERTIFIED**

## Ruta operativa demostrada

1. `manufacture_python_software` genera un workspace F02 con `src/`, `tests/`, `pyproject.toml`, `README.md`, misión y plan.
2. `execute_engine("M04")` valida rutas y límites, compila los archivos Python mediante M10 y genera un ZIP determinista con manifiesto y hashes.
3. `run_product_pipeline("VERIFY_PYTHON_PRODUCT")` ejecuta las pruebas generadas dentro del contenedor Docker fijado por digest, sin fallback de ejecución en el host.
4. El pipeline produce el paquete instalable, recibo funcional, lectura independiente de evidencias y validación de integridad del workspace.

## Evidencia CI

GitHub Actions run **#1209**, commit `76bfe377be07a9f3dfc2206793f2ff9c30a6149c`.

- Suite: **298/298 pruebas aprobadas**.
- M04 source build y compilación M10: **PASS**.
- Bundle determinista SHA-256: `36e2b5ca07168f07483fb814da89e69e9a00b6aed44b0ff33e0f1ee9af2c0f01`.
- Pruebas de producto en contenedor: **1/1 PASS**.
- Imagen: `python:3.12.16-slim@sha256:5b5fe805d367f8f5a359ded6ab2652b7f9a206453ee6ee789c0045ba6ec15016`.
- Paquete final SHA-256: `a98b7a20bde21128ccb2fc240e3298efeea671e7a130b71350044429e05dddfc`.
- Lectura independiente: **PASS**; integridad del workspace: **PASS**.
- Evidencia `uf-m04-software-manufacturing-acceptance`, SHA-256: `070500b51f606f0ca664b05a044ba75aabd6affc709606f5e58794a26112a74a`.

## Límites pendientes

Esta aceptación cubre un producto Python F02 generado por la fábrica. No demuestra todos los lenguajes, toolchains, dependencias de terceros, matrices de plataforma ni aceptación de los 27 motores. La ejecución en contenedor tampoco demuestra resistencia frente a compromiso del daemon Docker o del kernel anfitrión. La validación independiente es específica del producto generado; no equivale a certificación independiente de UF.
