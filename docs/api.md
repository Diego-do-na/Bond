# API de Bond

## Arranque

Desde la raíz del proyecto, inicia el servidor local con:

```bash
python -m bond.api
```

La API queda disponible en `http://localhost:8000`. La aplicación inicializa la
base de datos al arrancar. La interfaz web en `http://localhost:5173` está
permitida por CORS.

## Formato de error

Todos los errores usan JSON con la misma estructura:

```json
{
  "error": {
    "code": "not_found",
    "message": "El recurso solicitado no existe."
  }
}
```

Las solicitudes con datos inválidos responden `422` con el código
`validation_error` y un mensaje en español que identifica los campos con
problemas. Los errores internos responden `500` con un mensaje genérico, sin
trazas ni detalles de la excepción.
