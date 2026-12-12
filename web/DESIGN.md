---
version: 2.0
name: Bond-Linear-Vercel-Fusion
description: >-
  Sistema de diseño de Bond 100% basado en Linear (`web/linear.md`) y Vercel
  (`web/vercel.md`), sin rastro del diseño anterior verde-bosque ni esquinas 0px.
  Lienzo negro profundo (#010102), superficies charcoal en capas con radios
  redondeados (8/12/16px y pills), resplandor atmosférico controlado en el hero,
  acento principal lavanda-azul (#5e6ad2) + señal cyan (#50e3c2), tipografía
  Geist con alto contraste de escala y coreografía animada en GSAP.

colors:
  # Lienzo y superficies (100% Linear dark ladder)
  canvas: "#010102"
  surface-1: "#0f1011"
  surface-2: "#141516"
  surface-3: "#18191a"
  surface-4: "#1e2022"
  hairline-subtle: "rgba(255, 255, 255, 0.06)"
  hairline: "rgba(255, 255, 255, 0.09)"
  hairline-strong: "rgba(255, 255, 255, 0.18)"

  # Texto (alto contraste cristalino Linear)
  ink: "#f7f8f8"
  ink-secondary: "#d0d6e0"
  ink-muted: "#8a8f98"
  ink-tertiary: "#62666d"
  ink-inverse: "#08090a"

  # Acentos principales (Linear lavender-blue + Vercel cyan/blue signal)
  primary: "#5e6ad2"
  primary-hover: "#7c87f2"
  primary-focus: "#5e69d1"
  primary-soft: "rgba(94, 106, 210, 0.14)"
  primary-border: "rgba(94, 106, 210, 0.38)"
  primary-text: "#a5b0ff"

  signal-cyan: "#50e3c2"
  signal-blue: "#0070f3"
  signal-violet: "#7928ca"

  # Semánticos financieros (vivos y legibles sobre negro profundo)
  savings: "#27a644"
  savings-hover: "#34c759"
  savings-soft: "rgba(39, 166, 68, 0.14)"
  savings-border: "rgba(39, 166, 68, 0.35)"
  savings-text: "#5ee17d"

  attention: "#f5a623"
  attention-hover: "#ffbe4f"
  attention-soft: "rgba(245, 166, 35, 0.13)"
  attention-border: "rgba(245, 166, 35, 0.35)"
  attention-text: "#ffc466"

  danger: "#ee4444"
  danger-hover: "#ff6363"
  danger-soft: "rgba(238, 68, 68, 0.14)"
  danger-border: "rgba(238, 68, 68, 0.38)"
  danger-text: "#ff8080"

  info: "#0070f3"
  info-soft: "rgba(0, 112, 243, 0.14)"
  info-border: "rgba(0, 112, 243, 0.35)"
  info-text: "#66b2ff"

  focus-ring: "#7c87f2"

  # Tema claro opcional ([data-theme="claro"] — Vercel puro)
  light-canvas: "#fafafa"
  light-surface-1: "#ffffff"
  light-surface-2: "#f5f5f5"
  light-hairline: "#ebebeb"
  light-hairline-strong: "#a1a1a1"
  light-ink: "#171717"
  light-ink-secondary: "#4d4d4d"
  light-ink-muted: "#888888"
  light-primary: "#171717"

typography:
  display-xl:
    fontFamily: '"Geist", Inter, -apple-system, BlinkMacSystemFont, sans-serif'
    fontSize: "clamp(54px, 7.2vw, 84px)"
    fontWeight: 600
    lineHeight: 1.04
    letterSpacing: -0.045em
  display-lg:
    fontFamily: '"Geist", Inter, -apple-system, BlinkMacSystemFont, sans-serif'
    fontSize: 36px
    fontWeight: 600
    lineHeight: 1.15
    letterSpacing: -0.03em
  display-md:
    fontFamily: '"Geist", Inter, -apple-system, BlinkMacSystemFont, sans-serif'
    fontSize: 22px
    fontWeight: 500
    lineHeight: 1.25
    letterSpacing: -0.02em
  body-lg:
    fontFamily: '"Geist", Inter, -apple-system, BlinkMacSystemFont, sans-serif'
    fontSize: 18px
    fontWeight: 400
    lineHeight: 1.5
    letterSpacing: -0.01em
  body-md:
    fontFamily: '"Geist", Inter, -apple-system, BlinkMacSystemFont, sans-serif'
    fontSize: 15px
    fontWeight: 400
    lineHeight: 1.5
    letterSpacing: 0
  body-sm:
    fontFamily: '"Geist", Inter, -apple-system, BlinkMacSystemFont, sans-serif'
    fontSize: 14px
    fontWeight: 400
    lineHeight: 1.5
    letterSpacing: 0
  eyebrow:
    fontFamily: '"Geist Mono", ui-monospace, SFMono-Regular, Menlo, monospace'
    fontSize: 12px
    fontWeight: 500
    lineHeight: 1.3
    letterSpacing: 0.06em
  mono-data:
    fontFamily: '"Geist Mono", ui-monospace, SFMono-Regular, Menlo, monospace'
    fontSize: 13px
    fontWeight: 400
    lineHeight: 1.45
    letterSpacing: 0
  button:
    fontFamily: '"Geist", Inter, -apple-system, BlinkMacSystemFont, sans-serif'
    fontSize: 14px
    fontWeight: 500
    lineHeight: 1.2
    letterSpacing: 0

rounded:
  xs: 6px
  sm: 8px
  md: 12px
  lg: 16px
  xl: 20px
  pill: 9999px
  full: 9999px

spacing:
  xxs: 4px
  xs: 8px
  sm: 12px
  md: 16px
  lg: 24px
  xl: 32px
  2xl: 48px
  3xl: 64px

motion:
  page_kind: "tech/software"
  design_variance: 6
  visual_density: 5
  motion_intensity: 8
  ease_tactical: "cubic-bezier(0.22, 1, 0.36, 1)"
  duration_micro: "160ms"
  duration_enter: "420ms"
  duration_reveal: "700ms"
  stagger_row: "50ms"

components:
  button-primary:
    backgroundColor: "{colors.primary}"
    textColor: "#ffffff"
    typography: "{typography.button}"
    rounded: "{rounded.sm}"
    padding: "10px 16px"
  button-inverse:
    backgroundColor: "{colors.ink}"
    textColor: "{colors.ink-inverse}"
    typography: "{typography.button}"
    rounded: "{rounded.pill}"
    padding: "10px 18px"
  button-secondary:
    backgroundColor: "{colors.surface-2}"
    textColor: "{colors.ink}"
    borderColor: "{colors.hairline}"
    typography: "{typography.button}"
    rounded: "{rounded.sm}"
    padding: "10px 16px"
  card:
    backgroundColor: "{colors.surface-1}"
    hoverBackground: "{colors.surface-2}"
    borderColor: "{colors.hairline}"
    rounded: "{rounded.md}"
    padding: "{spacing.lg}"
  panel-hero:
    backgroundColor: "rgba(15, 16, 17, 0.78)"
    borderColor: "{colors.hairline}"
    rounded: "{rounded.lg}"
    padding: "{spacing.md}"
  chip:
    backgroundColor: "rgba(255, 255, 255, 0.03)"
    hoverBackground: "rgba(255, 255, 255, 0.07)"
    borderColor: "{colors.hairline}"
    rounded: "{rounded.pill}"
    padding: "7px 14px"
  status-badge:
    backgroundColor: "{colors.surface-2}"
    borderColor: "{colors.hairline}"
    rounded: "{rounded.pill}"
    padding: "3px 10px"
---

## 1. Visión general (Linear + Vercel puro para Bond)

Se descarta por completo la estética anterior (verde bosque apagado, esquinas `0px` y serif `Lora`). Bond adopta un lenguaje **software-craft de alto impacto** que combina:
- **De Linear (`web/linear.md`):** lienzo negro profundo `#010102`, escalera de superficies charcoal (`#0f1011` → `#141516` → `#18191a`), bordes ultra-sutiles translúcidos (`rgba(255,255,255,0.08)`), brillo superior tipo *pixel-rendered* (`inset 0 1px 0 rgba(255,255,255,0.08)`), acento lavanda-azul `#5e6ad2` y radios pulidos (`8px` botones/inputs, `12px` tarjetas, `16px` paneles).
- **De Vercel (`web/vercel.md`):** contraste tipográfico dramático con `Geist` + `Geist Mono`, títulos con degradado sutil blanco→plata y tracking negativo agresivo (`-0.04em`), resplandor atmosférico mesh (azul / lavanda / cyan) exclusivamente a escala de hero, pills (`9999px`) para chips/badges y sombras apiladas limpias.

---

## 2. Jerarquía visual (Reglas obligatorias)

1. **Un solo punto focal dominante por pantalla:** el Hero lidera con presencia real en altura (`min-height: clamp(460px, 64vh, 640px)` centrado verticalmente), tipografía grande (`clamp(54px, 7.2vw, 84px)`), resplandor atmosférico suave detrás y la caja de comando flotando con sombra apilada y borde luminoso al enfocar.
2. **Ritmo vertical generoso:** separación interna de `24px` entre elementos del Hero, `64px` entre secciones principales de página (`Hero` → `Bond notó` → `Fijados`), `20px` debajo de encabezados de sección y `16px` de gap en grillas de tarjetas. Nada de bloques apretados ni "cajas dentro de cajas" con bordes duros.
3. **Contraste de 3 niveles en texto:**
   - Primario `#f7f8f8` (títulos, montos clave, acciones).
   - Secundario `#d0d6e0` (cuerpo legible).
   - Terciario `#8a8f98` (metadatos, subtítulos, etiquetas).
4. **Acento escaso y llamativo:** `#5e6ad2` (lavanda-azul) + `#50e3c2` (cyan señal) aparecen en CTAs principales, foco, pulsos de agentes y el halo del hero — nunca pintando fondos completos.

---

## 3. Tipografía

- **`Geist`** (400 / 500 / 600) para toda la UI. Sin serif (`Lora` fuera).
- **`Geist Mono`** (400 / 500) únicamente para etiquetas técnicas (*eyebrows*), IDs, telemetría de agentes y **montos financieros** con `font-variant-numeric: tabular-nums`.
- Títulos con `text-wrap: balance` y degradado sutil `linear-gradient(180deg, #ffffff 0%, #a1a8b3 100%)` en el Hero.

---

## 4. Geometría y profundidad

- **Radios obligatorios:**
  - `8px`: botones estándar, inputs, items de lista.
  - `12px`: tarjetas de hallazgos, widgets, alertas.
  - `16px`: paneles protagonistas (AskBox, escena de nodos, modales).
  - `9999px` (pill): chips sugeridos, badges, tabs, orbes de agentes.
- **Sombras apiladas (estilo Vercel):**
  - Paneles elevados: `0 1px 0 inset rgba(255,255,255,0.08), 0 8px 24px -8px rgba(0,0,0,0.65), 0 2px 6px rgba(0,0,0,0.4)`.
  - Foco luminoso: `0 0 0 1px rgba(124,135,242,0.7), 0 0 28px -6px rgba(94,106,210,0.45)`.

---

## 5. Movimiento y coreografía (GSAP + CSS)

- **Stack híbrido:**
  - **CSS:** micro-interacciones (`hover`, `focus-visible`, `160ms` en `transform`, `border-color`, `background-color`).
  - **GSAP (`gsap` + `@gsap/react`):** secuencias coreografiadas (`gsap.timeline()`, `MotionPathPlugin` para pulsos luminosos viajando entre nodos SVG, revelaciones de resultados y conteos). Usar siempre `useGSAP()` + `gsap.matchMedia()` para respetar `prefers-reduced-motion`.
- **Escena de nodos (`AgentConstellation`):** sin caja pesada; flota sobre el lienzo con glow sutil, curvas suaves conectando nodos luminosos (lavanda-azul + cyan + ámbar), pulsos con halo de luz viajando por las conexiones y botón discreto para pausar/reanudar.
- **Resultados remarcados:** tarjetas redondeadas (`12px`) con glow semántico sutil en el borde izquierdo + barrido luminoso único al entrar + `tabular-nums` en montos.

---

## 6. Do's & Don'ts

### Hacer (Do)
- Usar `#010102` como lienzo principal y superficies `#0f1011` / `#141516` / `#18191a`.
- Usar radios `8px` / `12px` / `16px` / `9999px` consistentemente.
- Crear jerarquía real mediante tamaño tipográfico, luminosidad, resplandor atmosférico sutil y espacio negativo.
- Mantener accesibilidad completa (`focus-visible`, `prefers-reduced-motion`, `tabular-nums`, contraste AA).

### Evitar (Don't)
- **Nunca** volver a la paleta verde-bosque anterior (`#0A0F0D`, `#8FB5A0`, `#151B18`).
- **Nunca** usar `border-radius: 0` en tarjetas, botones, chips o inputs.
- **Nunca** encerrar cada elemento en una caja con borde duro opaco.
