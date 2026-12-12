---
applyTo: "web/**"
---

# Reglas de UI para `web/**` (Linear + Vercel + GSAP)

Lee obligatoriamente `web/AGENTS.md` y `web/DESIGN.md` antes de editar cualquier archivo en `web/`.

1. **Sistema de diseño congelado (`web/DESIGN.md` v2.0):**
   - Lienzo negro profundo `#010102`, superficies charcoal (`#0f1011`, `#141516`, `#18191a`, `#1e2022`), bordes translúcidos `rgba(255, 255, 255, 0.08)`, brillo superior `--bond-edge-highlight`, sombras apiladas, acento `#5e6ad2` + señal cyan `#50e3c2` y radios reales (`6px` / `8px` / `12px` / `16px` / `9999px`).
   - **Prohibido** usar `border-radius: 0` o regresar a la paleta verde-bosque anterior (`#0A0F0D`, `#8FB5A0`).
   - Toma `web/src/screens/home/` (`HomeScreen.tsx`, `HomeScreen.module.css`, `AgentConstellation.tsx`) como referencia de escala, ritmo vertical (`24px`–`64px`) y acabado.
2. **Flujo de skills (`ui-redesign-flow`):**
   - Fase 1: `web/DESIGN.md` + tokens de `web/src/globals.css`.
   - Fase 2: `.github/skills/design-taste-frontend/SKILL.md` (`PAGE_KIND: tech/software`, `MOTION_INTENSITY: 8`).
   - Fase 3: `.github/skills/web-design-guidelines/SKILL.md` (accesibilidad, contraste AA, `focus-visible`, `touch-action: manipulation`, `text-wrap: balance`, `tabular-nums` y `prefers-reduced-motion`).
3. **Animaciones (CSS + GSAP):**
   - Micro-interacciones en CSS (`160ms`).
   - Escenas y coreografías (conexión de nodos, barridos, conteos) con `gsap` + `useGSAP({ scope })` + `gsap.matchMedia()` verificando `(prefers-reduced-motion: no-preference)` y cuidando `typeof window.matchMedia === "function"` para Vitest/jsdom. Cualquier loop > 5 s lleva botón accesible para pausar/reanudar.
4. **Trabajo en paralelo (Cauce):**
   - Respeta estrictamente tu `scope`. No edites `web/src/globals.css`, `web/src/theme.ts`, `web/src/App.tsx`, `web/src/components/ui/*` ni `web/package.json` salvo que tu tarea los incluya explícitamente.
5. **Verificación obligatoria:**
   - `npm --prefix web run build` en verde.
   - `npm --prefix web run test -- --run <tus archivos de prueba>` en verde.
