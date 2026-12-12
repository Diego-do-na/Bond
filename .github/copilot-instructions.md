# GitHub Copilot Instructions — Bond

1. **Reglas globales:** lee y respeta siempre `AGENTS.md` y `SPEC.md` (sección 4 y la sección de tu módulo) antes de modificar archivos.
2. **Privacidad y contratos:** los contratos de `src/bond/core/models.py` están congelados; nada sin tachar llega al LLM; modo `dry` funciona sin red ni claves.
3. **Frontend (`web/`):** al tocar cualquier archivo bajo `web/`, sigue `.github/instructions/web.instructions.md`, `web/AGENTS.md` y `web/DESIGN.md` (v2.0 Linear + Vercel + GSAP).
4. **Skills compartidos:** usa `.github/skills/ui-redesign-flow`, `.github/skills/design-taste-frontend` y `.github/skills/web-design-guidelines`.
5. **Idioma y commits:** texto visible al usuario en español de México; código, identificadores y mensajes de commit en inglés (`tipo(modulo): qué cambió`), **sin ninguna atribución a IA** (`Co-Authored-By`, enlaces o menciones a asistentes).
