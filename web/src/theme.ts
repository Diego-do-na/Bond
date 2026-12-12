/**
 * Bond v2 design tokens (mirror of the CSS variables in globals.css, which are the source of truth).
 *
 * - Night is the default theme; day is `[data-theme="claro"]`. `theme.colors` is night, `theme.light` is day.
 * - Radii are all 0 (straight edges). Only agent orbs and status dots are circles (`radii.round`).
 * - Shadows are minimal; hierarchy comes from 1 px borders, tone and space.
 * - Spacing scale: 2 / 4 / 8 / 12 / 16 / 24 / 32 / 48 px. Type scale: 11 / 13 / 14 / 16 / 18 / 26 / 36 px.
 *
 * Base components live in `src/components/ui/`; charts in `src/components/charts/`.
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
    bg: "#010102",
    surface: "#0f1011",
    surfaceMuted: "#141516",
    surface3: "#18191a",
    surface4: "#1e2022",
    borderSubtle: "rgba(255, 255, 255, 0.06)",
    border: "rgba(255, 255, 255, 0.09)",
    borderStrong: "rgba(255, 255, 255, 0.18)",

    text: "#f7f8f8",
    textSecondary: "#d0d6e0",
    textMuted: "#8a8f98",
    textInverse: "#08090a",

    savings: "#78dba8",
    savingsHover: "#9ae8bf",
    savingsSoft: "rgba(120, 219, 168, 0.14)",
    savingsBorder: "rgba(120, 219, 168, 0.38)",
    savingsText: "#9ae8bf",

    attention: "#f5a623",
    attentionHover: "#ffbe4f",
    attentionSoft: "rgba(245, 166, 35, 0.13)",
    attentionBorder: "rgba(245, 166, 35, 0.35)",
    attentionText: "#ffc466",

    danger: "#ee4444",
    dangerHover: "#ff6363",
    dangerSoft: "rgba(238, 68, 68, 0.14)",
    dangerBorder: "rgba(238, 68, 68, 0.38)",
    dangerText: "#ff8080",

    info: "#8fb8a6",
    infoSoft: "rgba(0, 112, 243, 0.14)",
    infoBorder: "rgba(0, 112, 243, 0.35)",
    infoText: "#b5d3c5",

    focusRing: "#9ae8bf",
  },
  light: {
    bg: "#fafafa",
    surface: "#ffffff",
    surfaceMuted: "#fafafa",
    surface3: "#f5f5f5",
    surface4: "#ebebeb",
    borderSubtle: "#f0f0f0",
    border: "#ebebeb",
    borderStrong: "#c9c9c9",
    text: "#171717",
    textSecondary: "#4d4d4d",
    textMuted: "#737373",
    textInverse: "#ffffff",
    savings: "#171717",
    savingsHover: "#333333",
    savingsSoft: "#f5f5f5",
    savingsBorder: "#d4d4d4",
    savingsText: "#171717",
    attention: "#ab570a",
    danger: "#c50000",
    info: "#8fb8a6",
    focusRing: "#78dba8",
  },
  typography: {
    fontFamily: {
      sans: '"Geist", -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif',
      mono: '"Geist Mono", ui-monospace, SFMono-Regular, Menlo, monospace',
      serif: '"Lora", Georgia, serif',
    },
    scale: {
      xs: "11px",
      sm: "13px",
      base: "14px",
      md: "16px",
      lg: "18px",
      xl: "26px",
      xxl: "36px",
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
    sm: "6px",
    md: "8px",
    lg: "12px",
    pill: "9999px",
    round: "50%",
  },
  shadows: {
    sm: "0 1px 2px rgba(0, 0, 0, 0.3)",
    md: "0 6px 18px rgba(0, 0, 0, 0.35)",
    lg: "0 14px 36px rgba(0, 0, 0, 0.5)",
  },
  spacing: {
    xxs: "2px",
    xs: "4px",
    sm: "8px",
    md: "16px",
    lg: "24px",
    xl: "32px",
    xxl: "48px",
  },
  sidebar: {
    width: "200px",
    collapsed: "56px",
  },
  breakpoints: {
    mobile: "375px",
    tablet: "640px",
    collapse: "1024px",
    desktop: "1280px",
  },
  motion: {
    easeTactical: "cubic-bezier(0.22, 1, 0.36, 1)",
    durationMicro: "160ms",
    durationEnter: "360ms",
    durationReveal: "650ms",
    staggerRow: "45ms",
  },
} as const;

export type Theme = typeof theme;
