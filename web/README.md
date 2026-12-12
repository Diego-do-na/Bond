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
    home/HomeScreen.tsx        # Inicio (stub)
    fugas/FugasScreen.tsx      # Fugas (stub)
    dinero/DineroScreen.tsx    # Dinero (stub)
    apps/AppsScreen.tsx        # Apps (stub)
    agentes/index.tsx          # Agentes con pestañas
      team/TeamTab.tsx · activity/ActivityTab.tsx · create/CreateTab.tsx
      privacy/PrivacyTab.tsx · connect/ConnectTab.tsx   (stubs)
    *.tsx (Upload, Report, …)  # Pantallas del flujo viejo de 7 pasos; ya no son la navegación
```

Cada tarea de pantalla reemplaza su stub conservando el nombre del archivo y de la exportación.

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

Con `VITE_BOND_MOCK=1`, `import { api } from "../api/v2"` usa el cliente con fixtures y no necesita backend. Las pantallas piden datos solo por ahí. En tests, pasa un cliente a `App` con `createV2MockClient({ latencyMs: 0 })`.

## Estilo v2

Bordes rectos (`border-radius: 0`; solo orbes y puntos de estado son círculos, `--bond-radius-round`), modo oscuro por defecto y claro con contraste AA, vidrio con borde de 1 px, sombras mínimas, escala de espacio `--bond-space-*` y de tipografía `--bond-text-*`. Respeta `prefers-reduced-motion`.

El flujo viejo de 7 pasos ya no es la navegación; `store/run.ts` se mantiene para lanzar análisis. Si un análisis falla o está en curso, el shell muestra un aviso con reintento o la presencia del agente.

## Convención de CSS Modules

- Cada pantalla o componente que necesite estilos propios usa un archivo `*.module.css` junto al `.tsx` (por ejemplo, `UploadScreen.tsx` + `UploadScreen.module.css`).
- No instalar UI kits pesados (MUI, Chakra, AntD). Usar CSS Modules + variables CSS / tokens definidos en `src/theme.ts`.
- Nombres de clases en `camelCase` dentro de `*.module.css` para acceso directo (`styles.cardHeader`).
- Priorizar diseño móvil primero (`375px` base) y media queries progresivas para escritorio.
