# UF — ejecución autónoma individual M01–M27

Cada motor puede invocarse directamente, sin pasar por el orquestador ni despachar un lote. La interfaz de línea de comandos acepta una solicitud JSON y devuelve un recibo JSON vinculado al motor, misión y entrada.

Desde la raíz del repositorio:

```bash
python -m UNIVERSAL_TECHNOLOGY_FACTORY.runtime.engine_cli --list
python -m UNIVERSAL_TECHNOLOGY_FACTORY.runtime.engine_cli M23 --input request.json
cat request.json | python -m UNIVERSAL_TECHNOLOGY_FACTORY.runtime.engine_cli M23
```

Formato de solicitud:

```json
{
  "mission_id": "UF-PROJ-2700",
  "payload": {},
  "authorization": {
    "approved": true,
    "mission_id": "UF-PROJ-2700",
    "engine_ids": ["M23"],
    "authorization_id": "approval-reference"
  }
}
```

El payload debe satisfacer el contrato específico del motor seleccionado. La autorización debe ser explícita, corresponder a la misma misión e incluir el ID exacto del motor. El CLI no crea ni presume aprobaciones. Una solicitud inválida, un motor desconocido o una autorización insuficiente termina con código distinto de cero y sin ejecutar el adaptador.

## Límite funcional

Esta interfaz hace independientes la selección, invocación y obtención del recibo de cada motor. No amplía por sí sola las operaciones de dominio ya implementadas: cada motor conserva los límites funcionales documentados en ENGINE_EXECUTION.md. Un recibo de ejecución no equivale a certificación del producto.