# Bond como servidor MCP (solo lectura)

Bond puede conectarse a Claude Desktop y a otros agentes mediante el
[Model Context Protocol](https://modelcontextprotocol.io). El servidor es **de
solo lectura**: consulta tu dinero, no ejecuta bajas, reclamos ni cambios.

## Herramientas

| Herramienta | Qué hace |
|---|---|
| `resumen_dinero(periodo?)` | Ingresos, gastos, balance y fugas abiertas del periodo. |
| `gasto(categoria? \| comercio?, periodo?)` | Gasto de una categoría **o** de un comercio. |
| `listar_fugas(estado?)` | Fugas detectadas (`open` o un estado concreto). |
| `proximos_cargos(dias=30)` | Cargos recurrentes esperados en 1 a 120 días. |
| `preguntar(pregunta)` | Pregunta libre al Consultor; devuelve el texto de su respuesta. |

`periodo` acepta `AAAA-MM`, `AAAA-Qn` o `AAAA`. Sin periodo se usa el mes más reciente.

## Privacidad

- Cada resultado se tacha y pasa por `privacy.verify`; si algo sobrevive, se reemplaza completo.
- Cada respuesta queda en el monitor de salida con destino `mcp_client`
  (Privacidad → Qué sale de tu equipo). Solo se guarda longitud y vista previa tachada.
- Los datos no salen de tu equipo hacia Bond: el servidor corre en tu máquina por stdio.
  Lo que devuelve sí lo lee el agente que lo conecte (p. ej. Claude Desktop).

## Instalación en Claude Desktop

1. Instala Bond: `make install` en la raíz del repo (instala también el SDK `mcp`).
2. Carga tus estados de cuenta en Bond (o usa los datos sintéticos de `data/synthetic/`).
3. Obtén tu configuración: abre `http://localhost:8000/v2/mcp/status` y copia
   `config_snippet`. Se ve así:

   ```json
   {
     "mcpServers": {
       "bond": {
         "command": "/ruta/a/Bond/.venv/bin/python",
         "args": ["-m", "bond.mcp"]
       }
     }
   }
   ```

4. En Claude Desktop abre **Settings → Developer → Edit Config**. Se abre
   `claude_desktop_config.json` (en macOS: `~/Library/Application Support/Claude/`).
   Pega el bloque `mcpServers` (si ya tienes otros servidores, agrega `bond` junto a ellos).
5. Si el servidor necesita la base de Bond, agrega `"env": {"BOND_DB_URL": "…"}` con la misma URL que usa la API.
6. Cierra Claude Desktop por completo y ábrelo otra vez. Verás las herramientas de `bond` en el ícono de herramientas.
7. Comprueba la conexión: `GET /v2/mcp/status` debe mostrar `last_call_at` después de tu primera pregunta.

Para probarlo sin Claude Desktop: `python -m bond.mcp` espera mensajes MCP por stdin.

## Ejemplos de preguntas

- «¿Cómo voy este mes con mi dinero?» → `resumen_dinero`
- «¿Cuánto gasté en comida en el tercer trimestre de 2026?» → `gasto`
- «¿Cuánto le he pagado a Netflix este año?» → `gasto`
- «¿Qué fugas de dinero tengo abiertas?» → `listar_fugas`
- «¿Qué cargos vienen en las próximas dos semanas?» → `proximos_cargos`
- «Compara mis gastos de octubre contra noviembre» → `preguntar`

## Límites

- Sin herramientas de escritura: no hay forma de cancelar, pagar ni editar desde MCP.
- Con modo avión activado, `preguntar` responde con reglas locales.
