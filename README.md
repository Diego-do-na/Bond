<p align="center">
  <img src="docs/assets/bond-banner.png" alt="Bond: agentes encubiertos para tu dinero" width="100%">
</p>

[![CI](https://github.com/Diego-do-na/Bond/actions/workflows/ci.yml/badge.svg)](https://github.com/Diego-do-na/Bond/actions/workflows/ci.yml)
![Python 3.11](https://img.shields.io/badge/Python-3.11-3776AB?logo=python&logoColor=white)
![React](https://img.shields.io/badge/React-Vite%2BTypeScript-61DAFB?logo=react&logoColor=white)
![Ollama local](https://img.shields.io/badge/Ollama-local-orange)
![MCP](https://img.shields.io/badge/MCP-solo%20lectura-555)

> Tus estados de cuenta nunca salen de tu computadora. Bond encuentra a dónde se va tu dinero, te explica cada número y solo actúa cuando tú confirmas.

**Deskathon 2026 · Agentes para todos.** ▶ **[Video de 2 minutos en YouTube](https://youtu.be/miAakMmO6hA)**

## Qué hace

Bond es un equipo de agentes de IA que revisa tus estados de cuenta en tu propia máquina. Detecta **fugas de dinero** (suscripciones olvidadas, aumentos de precio, cargos duplicados, comisiones evitables), prepara la acción para recuperarlo y contesta cualquier pregunta sobre tu dinero con tus propios datos. Cada cifra trae su explicación y los movimientos que la respaldan.

**Para quién:** personas y PyMEs que pagan de más sin darse cuenta y no quieren subir su información bancaria a la nube.

### Pantallas

* **Inicio · Consultor.** Un chat financiero: "¿cuánto gasté en comida este trimestre?", "¿qué fugas tengo abiertas?". Responde con cifra, gráfica y "¿Cómo lo calculé?". Cualquier respuesta se puede **fijar en Inicio** como tarjeta viva que se recalcula sola con tus datos.
* **Historial.** Todas tus conversaciones con el Consultor; abre una para retomarla.
* **Fugas.** Las fugas detectadas con 4 indicadores (cuánto se te va al año, cuánto ya recuperaste, la fuga más cara y el tipo más común) y la bandeja **Bond notó** con las propuestas de los agentes. Cada fuga abre su expediente: línea de tiempo de cargos, confianza calibrada con tus decisiones previas, correo de baja o aclaración listo para enviar con tu confirmación y escrito formal para **PROFECO / CONDUSEF** como borrador local.
* **Dinero.** Ingresos contra gastos por mes, pronóstico a 3 meses con rango, gastos por categoría (corregibles, Bond aprende tus comercios), calendario de próximos cargos con saldo proyectado y día de menor margen, comercios normalizados, anomalías y cambios de hábito. La pestaña **Fuentes** recibe tus estados de cuenta.
* **Apps.** Mini-apps locales (por ejemplo, un cotizador) que el Constructor arma cuando una herramienta propia te ahorra pagar un servicio, con comparativa honesta contra el SaaS que reemplazan.
* **Agentes.** Tablero del equipo: estado, tokens del mes, decisiones y dinero detectado; mapa del equipo; ficha de cada agente con su flujo de trabajo, límite de tokens y lo que nunca hace; bitácora por corrida con repetición paso a paso; **creación de agentes propios** con reglas en lenguaje natural probadas contra tu historial; permisos por agente y monitor de privacidad.
* **Paleta ⌘K**, notificaciones de propuestas, modo **Presentar** para demos y tema **Claro / Noche**.

### Tipos de fuga que detecta

| Tipo | Ejemplo |
|:---|:---|
| Suscripción fantasma | Un servicio que sigues pagando y ya no usas |
| Aumento de precio | Spotify pasó de $115 a $129 sin aviso |
| Cargo duplicado | Dos cargos idénticos de Telcel el mismo día |
| Comisión evitable | Anualidad o manejo de cuenta que se puede quitar |
| Prueba convertida | Una prueba gratis que empezó a cobrar |
| Comisión FX | Cobros por conversión de dólares en pagos internacionales |
| Servicio duplicado | Dos servicios que hacen lo mismo |

## Cómo se alimenta

1. **Sube tus estados de cuenta** (`.csv` o `.pdf`) en el botón **Agregar estados de cuenta** de la barra lateral (Dinero → Fuentes).
2. **O déjalos en la carpeta vigilada** `./bandeja` (`BOND_WATCH_DIR`): Bond los procesa solo y vuelve a analizar cada `BOND_REANALYZE_MINUTES`.
3. **O prueba sin datos propios:** en Inicio, **Probar con datos de ejemplo** usa el corpus sintético de `data/synthetic/`.

Antes de cualquier análisis, el pipeline de privacidad tacha nombres, CLABEs, tarjetas, correos, teléfonos y RFCs en tu equipo.

## Arquitectura

```mermaid
flowchart LR
    User[Persona usuaria] --> Web[React web local]
    subgraph Local["Tu computadora"]
        Web --> Core[bond-core · FastAPI]
        Core --> Ingest[Ingesta CSV/PDF]
        Ingest --> Privacy[Tachado local]
        Privacy --> Leaks[Detección de fugas]
        Leaks --> Coordinator[Coordinador]
        Coordinator --> Agents[Auditor · Negociador · Constructor · Consultor]
        Agents --> Actions[Acciones con tu confirmación]
        Core --> DB[(SQLite local)]
        Core --> MCP[Servidor MCP · solo lectura]
    end
    Ollama[Ollama · en tu equipo o tu red privada]
    Claude[Claude API · opcional]
    Privacy -. solo texto ya pasado por regex .-> Ollama
    Privacy -. solo texto ya tachado .-> Claude
```

`bond-core` (FastAPI, `src/bond/`) ingiere, tacha, detecta fugas y orquesta a los agentes; la web (`web/`, React + Vite + TypeScript) muestra cada paso en vivo por SSE. Todo se guarda en SQLite local. Detalle en [docs/arquitectura.md](docs/arquitectura.md); contrato de la API en [docs/api-v2.md](docs/api-v2.md).

## Los agentes

| Agente | Qué hace | Lo que nunca hace |
|:---|:---|:---|
| **Coordinador** | Recibe los movimientos tachados, reparte el trabajo y junta los hallazgos | Enviar nada o tocar tu dinero |
| **Auditor** | Detecta fugas por recurrencia, montos y cambios de precio, con confianza calibrada | Contactar comercios |
| **Negociador** | Redacta el correo de baja o aclaración y el escrito formal | Enviar sin tu confirmación explícita |
| **Constructor** | Arma mini-apps locales y las compara contra el servicio que reemplazan | Publicar sin tu permiso |
| **Consultor** | Contesta preguntas con herramientas locales y muestra cómo calculó | Inventar cifras: todo sale de tus datos |
| **Agentes propios** | Reglas tuyas ("avísame si Uber pasa de $1,500 al mes") probadas contra tu historial antes de activarse | Ejecutar acciones: solo avisan o proponen |

Cada agente tiene presupuesto mensual de tokens (`BOND_AGENT_BUDGET_TOKENS`); al agotarlo pasa solo a modo `dry`. Cada decisión queda en la bitácora con su explicación en 3 niveles (frase corta, detalle y método, traza técnica). Más en [docs/agentes.md](docs/agentes.md) y [docs/agentes-propios.md](docs/agentes-propios.md).

## Por qué es distinto

* **Privacidad por diseño.** El estado de cuenta crudo nunca sale de tu equipo. El tachado corre en local y se verifica; el monitor de salida registra todo lo que sale (longitud y vista previa tachada) y el **Modo avión** corta cualquier salida externa al instante.
* **Explicable.** Ningún número aparece sin "¿Cómo lo calculé?" ni sin los movimientos que lo respaldan.
* **Tú decides.** Los agentes proponen; enviar un correo o marcar una fuga como resuelta siempre requiere tu confirmación. Los reclamos formales nunca se envían solos.
* **Funciona sin claves.** Sin Claude ni Ollama, el modo `dry` recorre el mismo flujo con respuestas deterministas.
* **Se conecta a otros agentes.** El servidor **MCP de solo lectura** expone `resumen_dinero`, `gasto`, `listar_fugas`, `proximos_cargos` y `preguntar` a Claude Desktop u otros clientes ([docs/mcp.md](docs/mcp.md)).

## Calidad

* **900 pruebas de Python** (`pytest`) y **~200 pruebas de la web** (Vitest + Testing Library).
* **CI** en cada push: escaneo de secretos y datos financieros (`scripts/check_secrets.py --all`), `pytest` y build de la web.
* Corpus **100 % sintético** en `data/synthetic/`, con valores esperados en `expected.json`.

## Cómo correrlo

Requisitos: macOS, Linux o WSL; Python 3.11 o superior; Node.js 20 y npm; Git. Ollama es opcional.

```bash
git clone https://github.com/Diego-do-na/Bond.git && cd Bond
make install && npm ci --prefix web
cp .env.example .env
make demo
```

Abre http://localhost:5173 (API en http://localhost:8000). El lanzador genera datos sintéticos si faltan y detiene sus servicios con Ctrl+C. Requisitos y puertos en [docs/demo.md](docs/demo.md).

Para la demo del video, con historial sembrado y un estado de cuenta listo para soltar en la bandeja:

```bash
make demo-video
```

Para ver la interfaz sin backend:

```bash
cd web && VITE_BOND_MOCK=1 npm run dev
```

Otras tareas: `make test` (pytest), `make check` (todas las verificaciones), `cd web && npx vitest run` (pruebas de la web).

### Variables de entorno principales

| Variable | Para qué |
|:---|:---|
| `ANTHROPIC_API_KEY` | Opcional. Sin ella, todo corre en modo `dry` |
| `OLLAMA_URL`, `OLLAMA_MODEL` | Modelo local para reforzar el tachado y razonar sin salir de tu equipo |
| `BOND_WATCH_DIR`, `BOND_REANALYZE_MINUTES` | Carpeta vigilada y frecuencia de reanálisis |
| `BOND_AIRPLANE` | Fuerza ejecución 100 % local aunque haya claves |
| `BOND_AGENT_BUDGET_TOKENS` | Presupuesto mensual de tokens por agente |
| `EMAIL_PROVIDER`, `EMAIL_ALLOWLIST` | Envío real de correos (en `dry` se guardan en `outbox/`) |

La lista completa está en [.env.example](.env.example).

## Limitaciones honestas

- CSV es la entrada principal; el PDF depende de que el parser reconozca la tabla del banco ([docs/bancos.md](docs/bancos.md)).
- Sin Ollama, el tachado de nombres propios dentro de conceptos no promete 100 % de recall.
- En modo `dry` los correos se preparan en `outbox/`; el envío real requiere proveedor, lista blanca y tus datos.
- Solo ciertas familias de software se pueden convertir en mini-apps; `/apps/propose` puede responder `422 not_replaceable`.
- Las anomalías hoy se comparan contra la categoría y no contra el historial del mismo comercio, así que algunos puntajes `z` salen inflados.
- El corpus es ficticio: sirve para demostrar el flujo, no para medir ahorros reales.

## Cómo se usó la IA

En el producto, los cinco agentes son prompts especializados con herramientas de negocio acotadas sobre Claude o un modelo local en Ollama, con un flujo determinista de respaldo en modo `dry`. Para construir el repositorio, el equipo dividió el trabajo en tareas acotadas en un orquestador propio (Cauce, en `orchestration/`) y usó asistentes de programación en paralelo; cada tarea se integró con pruebas, revisión humana y CI.

## Privacidad y alcance

* Tus estados de cuenta, transacciones y conversaciones viven en tu equipo (SQLite local).
* Solo texto ya tachado puede llegar a un modelo en la nube, y solo si configuras una clave.
* Bond prepara acciones y reclamos; no es asesoría financiera ni legal.

Detalle y límites exactos en [docs/privacidad.md](docs/privacidad.md) y [docs/seguridad.md](docs/seguridad.md).

## Estructura del repositorio

```
bond/
  src/bond/        core: api, ingest, privacy, leaks, agents, actions, insights, mcp, replace, product
  web/src/         React: screens (home, historial, fugas, dinero, apps, agentes), components, api/v2
  host/            bond-host para publicar mini-apps fuera de tu equipo (opcional)
  data/            corpus sintético, pasos de cancelación y ejemplos
  docs/            arquitectura, API, agentes, privacidad, MCP, demo y video
  scripts/         demo, sembrado de datos y verificaciones (check_secrets, check_all)
  tests/           pruebas de Python
  orchestration/   Cauce, el orquestador de tareas del equipo
```

## Equipo

- **Diego** ([@Diego-do-na](https://github.com/Diego-do-na))
- **Aaron** ([@AaronHero03](https://github.com/AaronHero03))
- **Angel Landin**
- **Genaro Mercado**

## Más información

- [API v2](docs/api-v2.md) · [Solicitudes listas para ejecutar](docs/bond.http)
- [Explicaciones en 3 niveles](docs/explicaciones.md) · [Propuestas de los agentes](docs/propuestas.md)
- [Entrega para el Deskathon](docs/entrega.md) · [Video](docs/video.md)
