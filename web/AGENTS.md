# web/AGENTS.md — Reglas locales de UI para Bond

Estas reglas complementan `AGENTS.md` de la raíz cuando trabajas dentro de `web/` (tanto en Antigravity como en Claude Code).

## Flujo obligatorio de diseño e implementación (`ui-redesign-flow`)
1. **Sistema de diseño congelado (`web/DESIGN.md` v2.0 — Linear + Vercel):**
   - Lee `web/DESIGN.md` completo antes de crear o rediseñar cualquier vista o componente.
   - Usa exclusivamente los tokens de `web/src/globals.css` y `web/src/theme.ts`: lienzo `#010102`, superficies charcoal (`#0f1011`, `#141516`, `#18191a`, `#1e2022`), acento lavanda-azul `#5e6ad2` + señal cyan `#50e3c2`, bordes translúcidos sutiles y radios reales (`6px` / `8px` / `12px` / `16px` / `9999px`).
   - **Prohibido** regresar a la paleta verde-bosque anterior (`#0A0F0D`, `#8FB5A0`) o a `border-radius: 0`.
   - **Pantalla piloto de referencia:** revisa `web/src/screens/home/` (`HomeScreen.tsx`, `HomeScreen.module.css`, `AgentConstellation.tsx`) para igualar escala, ritmo vertical (`64px` entre secciones, `24px` en heroes), glow atmosférico y acabado de tarjetas.
2. **Dirección de arte (`design-taste-frontend`):**
   - Activa el skill `design-taste-frontend` (en `.agents/skills/` o `.claude/skills/`) respetando `PAGE_KIND: tech/software` y `MOTION_INTENSITY: 8`.
   - Micro-interacciones en CSS (`160ms`); escenas y secuencias coreografiadas (conexión de nodos, barridos de hallazgos, conteos numéricos) con `gsap` + `useGSAP()` + `gsap.matchMedia()` verificando `(prefers-reduced-motion: no-preference)`.
3. **Auditoría de calidad (`web-design-guidelines`):**
   - Antes de cerrar tu tarea, audita todos los archivos modificados con `web-design-guidelines` (accesibilidad, contraste AA, `focus-visible`, teclado, `touch-action: manipulation`, `text-wrap: balance`, `prefers-reduced-motion` y `tabular-nums` en montos).
4. **Trabajo en paralelo sin conflictos (Cauce):**
   - Toca **únicamente** los archivos declarados en tu `scope`. No edites `web/src/globals.css`, `web/src/theme.ts`, `web/src/App.tsx` ni `web/src/components/ui/*` salvo que tu tarea los incluya explícitamente en `scope`.

## Verificación mínima en `web/`
- `npm --prefix web run build` (`tsc --noEmit && vite build`) en verde.
- `npm --prefix web run test -- --run <tus archivos de prueba>` en verde (siempre con `--run`).
- Revisión con `VITE_BOND_MOCK=1 npm --prefix web run dev` en modo oscuro y claro, escritorio y móvil.
