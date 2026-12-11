# Bond v2 — de demo a producto

Este documento manda sobre SPEC.md en todo lo que toque la interfaz, la API v2 y
los módulos nuevos. Lo que no se menciona aquí sigue como en SPEC.md y AGENTS.md.

## 1. Visión

Bond es un equipo de agentes que cuida tu dinero **en tu compu**. No necesita que
le hables, pero puedes: le preguntas como a Gemini ("¿cuánto gasté en comida este
trimestre?") y responde con cifras, gráficas y la traza de cómo lo calculó.
Los agentes detectan fugas, proponen acciones, construyen apps que reemplazan
software y el usuario puede crear agentes propios. Nada se envía sin confirmación.

Principios:

1. **Todo se explica.** Cada número, decisión y respuesta tiene tres niveles:
   una línea en español claro, el detalle y la traza técnica (herramientas
   llamadas, entradas, resultados) que se abre en el panel de código.
2. **Nada sale sin tachar.** Solo texto que pasó por `bond.privacy.pipeline` o
   agregados numéricos sin texto libre pueden llegar a Claude. Todo envío queda
   en el monitor de salida (`privacy/outbound.py`).
3. **Nada se ejecuta sin aprobación.** Agentes propios y MCP son de solo lectura o
   "proponer"; enviar correos sigue requiriendo `confirm_token`.
4. **Nunca vacío.** Cada pantalla tiene estado vacío útil, cargando con presencia
   del agente, con datos, error con reintento y éxito.
5. **dry primero.** Todo funciona sin claves (respuestas deterministas). `live`
   usa Claude y Ollama. El modo avión fuerza dry/Ollama aunque haya clave.

## 2. Diseño visual (obligatorio para todo el frontend)

- **Modo oscuro por defecto**, con modo claro. Verde bosque + grises, fondo con
  degradado sutil entre tonos de verde, tarjetas de vidrio (glass) con borde de
  1 px. Contraste AA en ambos modos, también sobre el vidrio.
- **Bordes rectos: `border-radius: 0`** en cajas, barra lateral, botones,
  inputs, tablas, paneles y chips. Única excepción: avatares/orbes de agente y
  puntos de estado (círculos).
- **Barra lateral estrecha**: 200 px abierta, 56 px colapsada a iconos (y
  colapsada automáticamente bajo 1024 px). Logo reservado arriba (vacío/BondMark).
- Tipografía: Geist (texto), Geist Mono (cifras, IDs, etiquetas, código),
  Lora solo para el saludo de Inicio. Cifras siempre tabulares.
- Poca sombra; jerarquía por borde, tono y espacio. Densidad media-alta (tipo
  Linear/Vercel), nada de cajas gigantes con una sola cifra.
- Movimiento: presencia del agente (orbe/pulso), aparición escalonada de
  resultados, respeto a `prefers-reduced-motion`.
- Todo texto de UI en español de México. Montos `$1,099.00` MXN.

## 3. Navegación (5 secciones)

Barra lateral: **Inicio · Fugas · Dinero · Apps · Agentes**. Pie: estado
"Esta compu: local · dry/live · N tachados", Buscar `⌘K`, modo noche/claro.
Barra superior: selector de periodo (Mes · Trimestre · Año, con flechas para
moverse entre periodos), campana de propuestas, indicador IA local / modo avión,
botón modo presentación. Ruteo por hash: `#/inicio`, `#/fugas/LK-001`,
`#/dinero/fuentes`, `#/apps/<id>`, `#/agentes/crear` …

### 3.1 Inicio — el Consultor, estilo Gemini
- Saludo grande, caja de pregunta al centro, 4 chips de preguntas sugeridas.
- Respuestas en **bloques**: texto, métrica, gráfica, tabla, tarjeta de fuga,
  sugerencia. Cada respuesta muestra en vivo los pasos del agente y debajo
  "¿Cómo lo calculé?" (3 niveles). Cifras con `[N mov.]` que muestran los
  movimientos al pasar el cursor.
- **Preguntas encadenadas**: "¿y el trimestre pasado?" reutiliza el contexto.
- **Fijar en Inicio**: cualquier respuesta con consulta estructurada se guarda
  como widget vivo que se recalcula con los datos actuales.
- Franja **"Bond notó"**: propuestas proactivas (cargo próximo de una fuga,
  anomalía, fuga nueva, "¿creo un agente para esto?").
- Historial de conversaciones en columna secundaria de Inicio.
- Estado vacío: soltar archivos o "Probar con datos de ejemplo", y el agente
  narra el análisis mientras corre.

### 3.2 Fugas
Cifras: ahorro detectado, confirmado, conseguido (verificado). Pestañas por
estado (por aprobar, enviadas, resueltas, ignoradas) y filtro por tipo. Tabla
densa; panel lateral con línea de tiempo de cargos, explicación en 3 niveles,
confianza calibrada, correo (Enviar/Descartar) y reclamo formal PROFECO/banco
descargable (dry, nunca se envía). Orden alternativo "más fácil primero".

### 3.3 Dinero
Ingresos vs gastos, balance, categorías (corregibles; el clasificador aprende),
tendencia con pronóstico e intervalo, top comercios normalizados, calendario de
próximos cargos, saldo proyectado, anomalías, hábitos (cambios de régimen).
Pestaña **Fuentes**: estados de cuenta cargados, periodos, soltar archivos,
carpeta vigilada.

### 3.4 Apps
Galería (con la app del cotizador creada desde la fuga de Alegra), catálogo
"Bond puede construir" (cotizador, inventario, agenda de citas, gastos
compartidos, suscripciones de la familia, presupuesto alimentado por tus
categorías), comparativa honesta SaaS vs app, abrir, editar con lenguaje
natural mostrando el **diff de la spec en el panel de código** antes de
aplicar, versiones.

### 3.5 Agentes
Pestañas: **Equipo** (mapa: Coordinador al centro con Auditor, Negociador,
Constructor y Consultor + agentes propios; tarjetas con presencia, rol,
estado, herramientas, métricas, últimas decisiones, pausar, presupuesto de
tokens con medidor) · **Actividad** (bitácora y repetición de un análisis) ·
**Crear agente** (lenguaje natural → spec YAML en panel de código → prueba
contra el historial → activar) · **Permisos y privacidad** (matriz de
permisos, monitor de salida, antes/después del tachado, modo avión, borrar
todo) · **Conectar** (servidor MCP de solo lectura y configuración).

## 4. Datos y dominio nuevos

- **Workspace**: el "estado actual" es la unión deduplicada (por `id`) de las
  transacciones de todas las corridas `done`. Las cifras de Dinero, Fugas e
  Inicio salen de ahí, filtradas por periodo. Periodo de referencia por defecto:
  el mes/trimestre/año que contiene la transacción más reciente.
- **Convención de montos** (SPEC): positivo = cargo, negativo = abono/ingreso.
- **Estado de fuga**: `detected → proposed → sent → resolved | ignored`, y
  `resolved_verified` cuando un estado de cuenta posterior confirma que el cargo
  desapareció. Ahorro conseguido = suma anual de `resolved_verified`.
- **Nuevos tipos de fuga**: `free_trial_converted` (cargo ≤ $10 o $0 seguido de
  cargo completo del mismo comercio a 6–31 días), `fx_fee` (comisión por
  conversión o diferencial en cargos en moneda extranjera), `overlapping_service`
  (2+ servicios activos de la misma subcategoría: música, video, nube).
- **Categorías** (taxonomía fija): Comida, Súper, Transporte, Servicios,
  Suscripciones, Entretenimiento, Salud, Compras, Educación, Comisiones,
  Transferencias, Ingresos, Otros.
- **Agentes propios**: spec declarativa (ver contratos v2) con disparador
  (`on_upload`, `weekly`, `on_leak`), condición sobre métricas permitidas y
  efecto `notify` o `propose`. Nunca ejecutan acciones.
- **Presupuesto por agente**: tokens por mes; al agotarse el agente pasa a dry y
  lo dice en su actividad.

## 5. Estadística y ML (todo local, todo explicable)

| Módulo | Método | Se ve en |
|---|---|---|
| `insights/anomalies.py` | z robusto (mediana/MAD) por comercio y categoría | Dinero, Bond notó, Consultor |
| `insights/changepoints.py` | segmentación binaria sobre gasto mensual por categoría | Hábitos en Dinero |
| `insights/forecast.py` | Holt (tendencia) con intervalo 80 %; saldo proyectado con cargos recurrentes | Dinero, Consultor |
| `insights/income.py` | recurrencia de abonos (quincenal/mensual) | Dinero |
| `insights/upcoming.py` | próximas fechas de cargos recurrentes | Calendario, Bond notó |
| `insights/categorize.py` | reglas del catálogo + Naive Bayes multinomial (implementado a mano) entrenado con catálogo y correcciones | Dinero (corregir) |
| `insights/merchants_norm.py` | normalización + similitud (difflib) para agrupar variantes | Top comercios |
| `insights/calibration.py` | calibración por intervalos con las decisiones del usuario | Confianza en Fugas |

Cada función devuelve, además del resultado, `method` (una línea humana) y
`trace` (pasos) para el panel "¿Cómo lo calculé?". Sin scikit-learn ni numpy
obligatorios (stdlib + statistics); si hace falta numpy, justificarlo en el
handoff.

## 6. API v2 (resumen; el detalle normativo vive en docs/contratos-v2.md)

| Método | Ruta | Para |
|---|---|---|
| GET | `/v2/overview?period=&ref=` | cifras de Inicio y Fugas |
| GET | `/v2/leaks?status=&kind=` · GET `/v2/leaks/{id}` · PATCH `/v2/leaks/{id}` | bandeja y estado |
| GET | `/v2/money/summary` · `/v2/money/trend` · `/v2/money/upcoming` · `/v2/money/forecast` · `/v2/money/anomalies` · `/v2/money/habits` · `/v2/money/sources` | Dinero |
| PATCH | `/v2/transactions/{id}/category` · GET `/v2/categories` | corregir categorías |
| POST | `/v2/ask` (SSE de pasos + respuesta) · GET `/v2/conversations` · GET `/v2/conversations/{id}` | Consultor |
| GET/POST/DELETE | `/v2/widgets` · GET `/v2/widgets/{id}/data` | widgets fijados |
| GET | `/v2/proposals` · POST `/v2/proposals/{id}/accept` · `/dismiss` | Bond notó y campana |
| GET/POST | `/v2/agents` · PATCH/DELETE `/v2/agents/{id}` · POST `/v2/agents/draft` · POST `/v2/agents/{id}/backtest` · GET `/v2/agents/activity` | Agentes |
| GET | `/v2/apps` · `/v2/apps/templates` · POST `/v2/apps/from-template` · GET `/v2/apps/{id}/versions` · `/v2/apps/{id}/diff` · `/v2/apps/compare/{family}` | Apps |
| GET | `/v2/privacy/summary` · `/v2/privacy/outbound` · POST `/v2/privacy/airplane` · DELETE `/v2/data` | Privacidad |
| GET | `/v2/mcp/status` | Conectar |
| POST | `/v2/demo/reset` (solo con `BOND_DEMO=1`) | modo presentación |

La API v1 existente no se rompe.

## 7. Datos de demo

`data/synthetic` (6 meses) incluye además: Alegra (cotizaciones, reemplazable →
cotizador), una prueba gratis que se convierte en pago, cargos en USD con
comisión por tipo de cambio, dos servicios de música activos, nómina quincenal
e ingresos freelance, y una anomalía (recibo de luz). `scripts/seed_demo.py`
deja el producto "vivo": 5 meses cargados como historial, el sexto listo para
soltarse en la carpeta vigilada durante el video, 3 widgets fijados, 1 agente
propio, la app del cotizador publicada y una fuga `resolved_verified`.

## 8. Fuera de alcance (v2)

Agregadores bancarios, Gmail/OAuth, envío real a instituciones, multiusuario,
integración Deska.
