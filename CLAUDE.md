# CLAUDE.md — Instrucciones para Claude Code en Bond

1. **Reglas globales del proyecto:** lee y respeta siempre `AGENTS.md` y `SPEC.md` (sección 4 y la de tu módulo) antes de tocar código.
2. **Trabajo en frontend (`web/`):** cada vez que trabajes en `web/`, lee obligatoriamente:
   - `web/AGENTS.md` (flujo obligatorio de UI y verificación).
   - `web/DESIGN.md` (sistema de diseño **Linear + Vercel** v2.0, tokens, radios `8/12/16/pill`, jerarquía visual y coreografía con GSAP).
3. **Skills compartidos (`.claude/skills/` ↔ `.agents/skills/`):**
   - `ui-redesign-flow`: flujo en 4 fases para rediseñar o construir pantallas en `web/`.
   - `design-taste-frontend`: dirección de arte anti-slop (Taste Skill).
   - `web-design-guidelines`: auditoría de calidad UX y accesibilidad (Vercel Web Design Guidelines).
4. **Commits:** sin atribución a IA (`Co-Authored-By`, enlaces o menciones a asistentes), en inglés con formato `tipo(modulo): qué cambió`.
