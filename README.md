# Bond: agentes encubiertos para tu dinero

Bond es un equipo de agentes de IA que revisa tus estados de cuenta **en tu propia computadora**, encuentra en qué se te está yendo el dinero y te entrega el trabajo terminado: la baja redactada, la queja formal lista y, si pagas un software sencillo, una app propia que lo reemplaza. No es un chat: sueltas tu estado de cuenta y los agentes hacen el resto. Tú solo apruebas.

**Para quién:** personas y PyMEs que pagan suscripciones, comisiones y software sin revisar sus estados de cuenta, es decir, casi todos.

▶ **Video de 2 minutos:** _(enlace de YouTube)_

## El problema

Las fugas de dinero no se ven: un gimnasio al que ya no vas, un streaming que sube de precio sin aviso, un cobro duplicado, una comisión por manejo de cuenta. Encontrarlas exige revisar meses de movimientos, y actuar sobre ellas (cancelar, reclamar, buscar alternativas) consume todavía más tiempo. Además, subir tus estados de cuenta a cualquier servicio expone tus datos financieros.

## Qué te entrega Bond

Con los estados de cuenta de ejemplo (seis meses de datos ficticios), Bond termina con:

- **7 fugas detectadas, con evidencia**, que suman **$19,941 al año**: 3 suscripciones que no se usan, un aumento de precio, un cobro duplicado y 2 comisiones evitables.
- **Correos de baja redactados** para cada suscripción, listos para enviarse con un clic de aprobación.
- **Quejas formales** ante el banco (UNE) o PROFECO para cobros duplicados y comisiones, listas para presentar.
- **Una mini-app propia**, por ejemplo un cotizador que reemplaza a Alegra ($699 al mes). Se publica y se edita con una frase como "agrega campo de descuento".
- **Respuestas con cifras exactas** a preguntas como "¿cuánto gasté en comida este trimestre?", con la traza de cómo se calcularon.

## Cómo se usa

1. **Suelta tu estado de cuenta** (CSV o PDF) en la carpeta "bandeja" o en la pantalla de inicio. No hay formularios ni chat.
2. **Mira a los agentes trabajar.** Bond tacha tus datos personales y el equipo de agentes analiza, decide y prepara cada acción, mostrando cada paso.
3. **Aprueba lo que quieras.** Nada se envía ni se publica sin tu confirmación.

La interfaz tiene cinco secciones: **Inicio** (resumen y propuestas proactivas), **Fugas**, **Dinero** (ingresos, gastos, pronóstico y calendario de cargos), **Apps** y **Agentes** (mapa del equipo en vivo, actividad, permisos y privacidad). Incluye un **modo presentación** que recorre la demo completa en un clic.

## Cómo trabajan los agentes

Un coordinador reparte la misión entre agentes especializados. Cada uno solo puede usar sus propias herramientas tipadas, y todas sus llamadas, resultados y decisiones aparecen en pantalla en tiempo real.

| Agente | Rol | Qué hace | Herramientas |
|---|---|---|---|
| **Coordinador** | Jefe de misión | Reparte el trabajo, ejecuta en paralelo y explica cada decisión en español claro | Orquesta a los demás |
| **Auditor** | El rastreador | Detecta fugas en los movimientos y estima el ahorro | `detect_leaks`, `estimate_savings` |
| **Negociador** | El operador | Decide si cancelar, reclamar, reemplazar o ignorar, y redacta los documentos | `lookup_cancel_steps`, `draft_cancel_email`, `draft_claim_email` |
| **Constructor** | El ingeniero | Evalúa si un software se puede reemplazar, propone la mini-app y la publica | `evaluate_replacement`, `propose_miniapp`, `publish_miniapp` |
| **Consultor** | El analista | Responde preguntas con cifras calculadas localmente; el modelo nunca inventa números | Consultas locales de gasto, comparaciones y pronósticos |

También puedes crear agentes propios desde lenguaje natural y conectar Bond a otros agentes mediante un [servidor MCP de solo lectura](docs/mcp.md). Detalles en [Agentes](docs/agentes.md) y [Consultor](docs/consultor.md).

## Privacidad

- **Lo crudo nunca sale de tu computadora.** Antes de cualquier análisis, la cadena local descarta encabezados, tacha nombres, cuentas, teléfonos y correos, y verifica que no quede nada.
- **Solo texto ya tachado puede llegar a Claude.** Ollama corre localmente y refuerza la detección de nombres.
- **Monitor de salida:** cada envío queda registrado en *Agentes → Privacidad*, y el **modo avión** obliga a trabajar sin red.
- **Funciona sin claves.** El modo `dry` da respuestas deterministas sin internet ni cuentas.

Límites exactos en [Privacidad](docs/privacidad.md).

## Cómo correrlo

Requisitos: macOS, Linux o WSL; Python 3.11 o superior; Node.js 20 y npm; Git.

```bash
git clone https://github.com/Diego-do-na/Bond.git && cd Bond
make install && npm ci --prefix web
cp .env.example .env
make demo
```

La interfaz se abre en `http://localhost:5173`. Si no se abre sola, ábrela en el navegador. En la pantalla de inicio, pulsa **Probar con datos de ejemplo**. Sin claves, todo corre en modo `dry`: no se necesita Ollama, Claude ni un servidor externo. El [lanzador](scripts/demo.sh) genera los datos ficticios si faltan y detiene sus servicios con Ctrl+C. Requisitos y puertos en [Demo](docs/demo.md).

Para la versión del video, con historial sembrado y un estado de cuenta listo para soltar en la bandeja, usa `make demo-video`.

## Cómo funciona por dentro

`bond-core` (Python y FastAPI) ingiere los estados de cuenta, los tacha, detecta fugas, coordina a los agentes y sirve la API. La interfaz está hecha en React con Vite. Las mini-apps se publican en un runtime local o en `bond-host`. Claude se usa a través de un solo adaptador que solo acepta texto tachado. El [diagrama y las decisiones de arquitectura](docs/arquitectura.md) detallan los componentes y los límites de datos.

## Cómo lo construimos con agentes

Además de los agentes del producto, construimos Bond en tres días con un equipo de agentes de código coordinados por **Cauce** (`orchestration/`), nuestra herramienta de orquestación. A partir de una especificación ([SPEC.md](SPEC.md) y [spec-v2](docs/spec-v2.md)), Cauce armó un tablero de **133 tareas** con dependencias, alcance de archivos y tests escritos de antemano. Claude (72 tareas), Gemini (32) y GitHub Copilot (27) tomaron tareas en paralelo, cada una en su propia rama, y Cauce solo integró a `main` las que pasaban sus tests. El resultado incluye unos 900 tests de Python y 200 de la interfaz.

## Limitaciones

- CSV es la entrada principal. El soporte de PDF depende de que el parser reconozca su tabla.
- En modo `dry`, los correos se preparan en `outbox/`. El envío real requiere configurar un proveedor, una lista blanca y los datos del usuario.
- Solo algunas familias de software se pueden convertir en mini-apps: cotizador, inventario, agenda, gastos compartidos, suscripciones y presupuesto.
- Ollama refuerza el tachado de nombres, pero Bond funciona sin él y no promete detectar el 100 % de los nombres propios.
- La demo publica las mini-apps en `localhost`. Publicar en `bond-host` requiere desplegarlo y configurar sus credenciales.
- Todos los datos son ficticios y sirven para la demostración, no para medir resultados financieros reales.

## Equipo

- **Diego** ([@Diego-do-na](https://github.com/Diego-do-na))
- **Aaron** ([@AaronHero03](https://github.com/AaronHero03))
- **Angel Landin**
- **Genaro Mercado**

## Más información

- [Entrega para el Deskathon](docs/entrega.md)
- [API](docs/api.md) · [API v2](docs/api-v2.md) · [Solicitudes listas para ejecutar](docs/bond.http)
- [Fugas](docs/fugas.md) · [Acciones](docs/acciones.md) · [Mini-apps](docs/miniapps.md) · [Seguridad](docs/seguridad.md)
