/**
 * Bond design tokens and component usage guide.
 *
 * Tokens:
 * - colors: light background (`bg`, `surface`, `surfaceMuted`), high-contrast AA
 *   text (`text`, `textSecondary`, `textMuted`), green "ahorro" accent
 *   (`savings*`), amber "atención" accent (`attention*`), red destructive/alert
 *   (`danger*`), and blue informational (`info*`).
 * - typography: system font stack (`sans`, `mono`) with modular scale
 *   14 / 16 / 20 / 28 / 40 px (`sm`, `base`, `lg`, `xl`, `xxl`).
 * - radii: 12 px base card/control radius (`md`), plus `sm` (8 px), `lg` (16 px),
 *   and `pill` (9999 px).
 * - shadows: soft elevation scale (`sm`, `md`, `lg`).
 * - spacing: 4-8-16-24-32 px scale (`xs`, `sm`, `md`, `lg`, `xl`).
 *
 * When to use each base component (`src/components/ui/`):
 * - Button: primary call-to-action per screen (`primary`), secondary/back
 *   actions (`secondary`), destructive or high-risk actions (`danger`). Pass
 *   `loading` during async API requests to prevent double submission.
 * - Card: group related content (a leak, an action, a privacy summary, or a
 *   mini-app section). Use `tone` sparingly to highlight savings or warnings.
 * - Badge: label a leak kind (`ghost_subscription`, `price_increase`,
 *   `duplicate_charge`, `avoidable_fee`) or compact status/count metadata.
 * - Progress: show determinate progress (`value` 0..100) for uploads or steps,
 *   or indeterminate progress (omit `value`) while agents or publishers run.
 * - Money: render any MXN monetary amount (accepts `number` or JSON `Decimal`
 *   strings like `"219.00"`). Uses `Intl.NumberFormat("es-MX")` and tabular
 *   digits; pass `showSign` when displaying deltas or signed transactions.
 * - StepIndicator: show position across Bond's 7-step flow (Subir -> Tachado
 *   -> Agentes -> Reporte -> Acciones -> Mini-app -> Resumen) at the top of
 *   the app.
 */

export type LeakKind =
  | "ghost_subscription"
  | "price_increase"
  | "duplicate_charge"
  | "avoidable_fee";

export type StepId =
  | "upload"
  | "privacy"
  | "agents"
  | "report"
  | "actions"
  | "miniapp"
  | "summary";

export interface BondStep {
  readonly id: StepId;
  readonly label: string;
}

export const BOND_STEPS: readonly BondStep[] = [
  { id: "upload", label: "Subir" },
  { id: "privacy", label: "Tachado" },
  { id: "agents", label: "Agentes" },
  { id: "report", label: "Reporte" },
  { id: "actions", label: "Acciones" },
  { id: "miniapp", label: "Mini-app" },
  { id: "summary", label: "Resumen" },
] as const;

export const LEAK_KIND_META: Record<
  LeakKind,
  {
    readonly label: string;
    readonly bg: string;
    readonly text: string;
    readonly border: string;
  }
> = {
  ghost_subscription: {
    label: "Suscripción fantasma",
    bg: "#FFFBEB",
    text: "#92400E",
    border: "#FDE68A",
  },
  price_increase: {
    label: "Aumento de precio",
    bg: "#EFF6FF",
    text: "#1E40AF",
    border: "#BFDBFE",
  },
  duplicate_charge: {
    label: "Cargo duplicado",
    bg: "#FEF2F2",
    text: "#991B1B",
    border: "#FECACA",
  },
  avoidable_fee: {
    label: "Comisión evitable",
    bg: "#F1F5F9",
    text: "#334155",
    border: "#CBD5E1",
  },
};

export const theme = {
  colors: {
    bg: "#F8FAFC",
    surface: "#FFFFFF",
    surfaceMuted: "#F1F5F9",
    border: "#E2E8F0",
    borderStrong: "#CBD5E1",

    text: "#0F172A",
    textSecondary: "#475569",
    textMuted: "#64748B",
    textInverse: "#FFFFFF",

    // Green accent: "ahorro" (WCAG AA with white text: 5.48:1)
    savings: "#047857",
    savingsHover: "#065F46",
    savingsSoft: "#ECFDF5",
    savingsBorder: "#A7F3D0",
    savingsText: "#065F46",

    // Amber accent: "atención" (WCAG AA with white text: 5.02:1)
    attention: "#B45309",
    attentionHover: "#92400E",
    attentionSoft: "#FFFBEB",
    attentionBorder: "#FDE68A",
    attentionText: "#92400E",

    // Red accent: destructive / duplicate charges (WCAG AA with white text: 6.47:1)
    danger: "#B91C1C",
    dangerHover: "#991B1B",
    dangerSoft: "#FEF2F2",
    dangerBorder: "#FECACA",
    dangerText: "#991B1B",

    // Blue accent: informational / price increase
    info: "#1D4ED8",
    infoSoft: "#EFF6FF",
    infoBorder: "#BFDBFE",
    infoText: "#1E40AF",

    focusRing: "#047857",
  },
  typography: {
    fontFamily: {
      sans: '-apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, "Helvetica Neue", Arial, sans-serif',
      mono: 'ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, "Liberation Mono", monospace',
    },
    scale: {
      sm: "14px",
      base: "16px",
      lg: "20px",
      xl: "28px",
      xxl: "40px",
    },
    lineHeight: {
      tight: 1.2,
      snug: 1.35,
      normal: 1.5,
    },
    weight: {
      regular: 400,
      medium: 500,
      semibold: 600,
      bold: 700,
    },
  },
  radii: {
    sm: "8px",
    md: "12px",
    lg: "16px",
    pill: "9999px",
  },
  shadows: {
    sm: "0 1px 2px rgba(15, 23, 42, 0.06)",
    md: "0 4px 12px rgba(15, 23, 42, 0.08)",
    lg: "0 10px 24px rgba(15, 23, 42, 0.12)",
  },
  spacing: {
    xs: "4px",
    sm: "8px",
    md: "16px",
    lg: "24px",
    xl: "32px",
  },
  breakpoints: {
    mobile: "375px",
    tablet: "640px",
    desktop: "960px",
  },
} as const;

export type Theme = typeof theme;
