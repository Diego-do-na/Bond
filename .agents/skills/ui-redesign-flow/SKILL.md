---
name: ui-redesign-flow
description: >-
  Orquesta el flujo de diseño de UI en 4 fases combinando web/DESIGN.md
  (awesome-design-md), Taste Skill (design-taste-frontend) y Vercel Web Design
  Guidelines (web-design-guidelines). Úsalo al rediseñar pantallas, crear
  vistas nuevas o mejorar la calidad visual del frontend en web/.
---

# UI Redesign Flow (Bond)

Usa este flujo cada vez que se pida diseñar, rediseñar o pulir una pantalla o componente en `web/`.

## Fase 1 — Contexto y sistema de diseño (`DESIGN.md`)
1. Lee `web/DESIGN.md` completo.
2. Revisa los tokens vigentes en `web/src/globals.css` y `web/src/theme.ts`.
3. Si faltan tokens para el cambio solicitado, propón o actualiza las variables CSS antes de estilizar componentes individuales.

## Fase 2 — Dirección de arte y construcción (`design-taste-frontend`)
1. Carga y aplica el skill `design-taste-frontend` (Taste Skill).
2. Usa los dials definidos en `web/DESIGN.md` (`DESIGN_VARIANCE`, `VISUAL_DENSITY`, `MOTION_INTENSITY`).
3. Trabaja una pantalla o módulo a la vez: define primero la jerarquía de información y el copy en español de México, luego estructura el layout y los estados (carga, vacío, error, éxito).

## Fase 3 — Auditoría UX y accesibilidad (`web-design-guidelines`)
1. Carga y aplica el skill `web-design-guidelines` (Vercel Design Guidelines).
2. Audita únicamente los archivos modificados en la fase 2.
3. Corrige hallazgos de accesibilidad (semántica, `aria-*`, navegación por teclado, `focus-visible`, contraste), formularios, `prefers-reduced-motion` y formato numérico (`tabular-nums` en montos).

## Fase 4 — Verificación
1. Ejecuta `npm run build` y `npm test -- --run` dentro de `web/`.
2. Si el entorno lo permite, levanta `npm run dev` y verifica visualmente la vista en desktop y móvil.
