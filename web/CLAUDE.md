# web/CLAUDE.md — Reglas de UI para Claude Code en `web/`

Lee y sigue estrictamente `web/AGENTS.md` y `web/DESIGN.md` antes de editar cualquier archivo en `web/`.

- **Sistema visual congelado:** `web/DESIGN.md` (fusión **Linear + Vercel**: lienzo `#010102`, superficies `#0f1011` / `#141516` / `#18191a`, acento `#5e6ad2` + señal `#50e3c2`, radios `8px` / `12px` / `16px` / `9999px` — **nunca** volver al verde-bosque anterior ni a `border-radius: 0`).
- **Pantalla piloto de referencia:** `web/src/screens/home/` (`HomeScreen.tsx`, `HomeScreen.module.css`, `AgentConstellation.tsx`).
- **Skills activos en `.claude/skills/`:** usa `ui-redesign-flow` (`web/DESIGN.md` → `design-taste-frontend` → `web-design-guidelines`).
- **Animaciones:** micro-interacciones en CSS (`160ms`); escenas coreografiadas (nodos, barridos, conteos) con `gsap` + `useGSAP()` + `gsap.matchMedia()` respetando `(prefers-reduced-motion: no-preference)`.
- **No tocar archivos globales fuera de tu `scope`:** no edites `web/src/globals.css`, `web/src/theme.ts` ni `web/src/components/ui/*` salvo que estén explícitamente declarados en tu `scope`.
