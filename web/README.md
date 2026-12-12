# Bond Web (`web/`)

Frontend de Bond construido con Vite, React 18, TypeScript, Zustand y Vitest.
Diseño móvil primero (375 px) y escritorio, sin UI kits pesados.

## Comandos

```bash
cd web
npm install          # instala dependencias
npm run dev          # levanta el servidor de desarrollo en http://localhost:5173
npm run build        # verifica tipos y genera el bundle en dist/
npm test -- --run    # corre los tests con Vitest + jsdom
npm run lint         # verificación de tipos con tsc --noEmit
```

El servidor de desarrollo hace proxy de `/api/*` hacia `http://localhost:8000` (eliminando el prefijo `/api`).

## Estructura de carpetas (v2)

```text
web/src/
  App.tsx            # Shell: barra lateral, barra superior y pantalla de la ruta actual
  router.ts          # Ruteo por hash (parseHash, buildHash, navigate, useRoute)
  theme.ts           # Tokens en TypeScript (espejo de globals.css)
  globals.css        # Tokens CSS v2 (noche por defecto, claro con [data-theme="claro"])
  store/
    period.ts        # Periodo global (Mes/Trimestre/Año) con zustand
    run.ts           # Lanzar y seguir análisis (sigue vigente)
  api/v2/            # Único acceso a datos de las pantallas nuevas (cliente, mock, fixtures)
  components/        # ui/, charts/ y componentes compartidos
  screens/
    home/HomeScreen.tsx        # Inicio: Consultor, propuestas, historial y widgets
    fugas/FugasScreen.tsx      # Fugas: estados, filtros, orden y detalle
    dinero/DineroScreen.tsx    # Dinero: resumen, fuentes, tendencias e insights
    apps/AppsScreen.tsx        # Apps: galería, plantillas y detalle
    agentes/index.tsx          # Agentes con pestañas
      team/TeamTab.tsx · activity/ActivityTab.tsx · create/CreateTab.tsx
      privacy/PrivacyTab.tsx · connect/ConnectTab.tsx
```

El cliente v2 usa la API local real por defecto. Los fixtures se activan únicamente
con `VITE_BOND_MOCK=1`. `store/run.ts` y el cliente v1 siguen activos para subir y
analizar estados de cuenta; las pantallas planas del flujo anterior de siete pasos
y su `StepIndicator` se retiraron porque la navegación vive en las cinco secciones.

## Ruteo

Por hash, con parámetros. `useRoute()` devuelve `{ section, id, tab, conversationId }`.

| Hash | Pantalla |
| --- | --- |
| `#/inicio`, `#/inicio/c/:conversationId` | Inicio (y una conversación) |
| `#/fugas`, `#/fugas/:id` | Fugas (y el panel de una fuga) |
| `#/dinero`, `#/dinero/:tab` | Dinero (`resumen`, `fuentes`) |
| `#/apps`, `#/apps/:id` | Apps (y una app) |
| `#/agentes`, `#/agentes/:tab` | Agentes (`equipo`, `actividad`, `crear`, `permisos`, `conectar`) |

Un hash desconocido cae en `#/inicio`. Para navegar desde código: `navigate({ section: "fugas", id: "LK-001" })` o un `<a href={buildHash(...)}>`.

## Shell

- **Barra lateral:** 200 px, o 56 px colapsada (botón, y automático bajo 1024 px). La preferencia se guarda en `localStorage` (`bond.sidebar`) con try/catch. Fugas muestra el contador de fugas abiertas.
- **Pie de la barra:** estado `Esta compu: local · dry · N tachados`, Buscar `⌘K` y modo noche/claro (`bond.theme`, noche por defecto).
- **Buscar:** el botón y ⌘K / Ctrl+K disparan `window.dispatchEvent(new CustomEvent("bond:search"))` (`SEARCH_EVENT` en `App.tsx`); otra tarea lo atiende.
- **Barra superior:** selector Mes/Trimestre/Año con flechas y etiqueta (`T4 2026`), campana con propuestas, indicador IA local / modo avión y un hueco para controles de presentación (`presentationSlot`).
- **Periodo global:** `usePeriod()` (`store/period.ts`) devuelve `{ kind, ref }` listo para pasar al cliente v2.

## Usar el mock

```bash
VITE_BOND_MOCK=1 npm --prefix web run dev
```

Con `VITE_BOND_MOCK=1`, `import { api } from "../api/v2"` usa el cliente con fixtures y no necesita backend. Sin esa variable usa `createV2Client()` y el proxy local de Vite. Las pantallas piden sus datos por `web/src/api/v2`; el flujo de carga y análisis inicial conserva `web/src/api` y `store/run.ts`. En tests, pasa un cliente a `App` con `createV2MockClient({ latencyMs: 0 })`.

## Estilo v2

Sistema Linear + Vercel: lienzo `#010102`, superficies charcoal, acento lavanda-azul
`#5e6ad2` y señal cyan `#50e3c2`, con tema claro bajo `[data-theme="claro"]`.
Usa radios de `--bond-radius-sm`, `--bond-radius`, `--bond-radius-lg`,
`--bond-radius-xl` y `--bond-radius-pill`; no uses `border-radius: 0` ni la antigua
paleta verde-bosque. Fugas, Dinero, Apps y Agentes comparten encabezados de 32–44 px;
Inicio conserva su hero dominante. El ritmo vertical usa 24–64 px, las micro-interacciones
duran 160 ms, las cifras usan `tabular-nums` y GSAP respeta
`prefers-reduced-motion`. El shell colapsa la barra lateral por debajo de 1024 px.

El flujo viejo de 7 pantallas ya no es la navegación; `store/run.ts` y el cliente v1 se mantienen para lanzar análisis. Si un análisis falla o está en curso, Inicio y el shell muestran un aviso con reintento o la presencia del agente.

## Convención de CSS Modules

- Cada pantalla o componente que necesite estilos propios usa un archivo `*.module.css` junto al `.tsx` (por ejemplo, `UploadScreen.tsx` + `UploadScreen.module.css`).
- No instalar UI kits pesados (MUI, Chakra, AntD). Usar CSS Modules + variables CSS / tokens definidos en `src/theme.ts`.
- Nombres de clases en `camelCase` dentro de `*.module.css` para acceso directo (`styles.cardHeader`).
- Priorizar diseño móvil primero (`375px` base) y media queries progresivas para escritorio.
