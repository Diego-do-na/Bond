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

## Estructura de carpetas prevista

```text
web/src/
  screens/      # Pantallas del flujo: Subir, Tachado, Agentes, Reporte, Acciones, Mini-app, Resumen
  components/   # Componentes reutilizables (tarjetas, botones, badges, barras de progreso)
  store/        # Estado global ligero con Zustand
  api/          # Cliente HTTP y suscripción SSE hacia bond-core (/api)
  theme.ts      # Tokens de paleta, tipografía, espaciado y radios
  App.tsx       # Contenedor principal y navegación por pasos
  main.tsx      # Punto de entrada React
```

## Convención de CSS Modules

- Cada pantalla o componente que necesite estilos propios usa un archivo `*.module.css` junto al `.tsx` (por ejemplo, `UploadScreen.tsx` + `UploadScreen.module.css`).
- No instalar UI kits pesados (MUI, Chakra, AntD). Usar CSS Modules + variables CSS / tokens definidos en `src/theme.ts`.
- Nombres de clases en `camelCase` dentro de `*.module.css` para acceso directo (`styles.cardHeader`).
- Priorizar diseño móvil primero (`375px` base) y media queries progresivas para escritorio.
