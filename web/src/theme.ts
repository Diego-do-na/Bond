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
    bg: "#0A0F0D",
    surface: "#151B18",
    surfaceMuted: "#101512",
    border: "#26302B",
    borderStrong: "#3A463F",

    text: "#E9EDEB",
    textSecondary: "#B3BCB7",
    textMuted: "#8E9893",
    textInverse: "#0B1410",

    savings: "#8FB5A0",
    savingsHover: "#A5C4B3",
    savingsSoft: "#17231D",
    savingsBorder: "#34493E",
    savingsText: "#A9C9B8",

    attention: "#D9B26A",
    attentionHover: "#E4C285",
    attentionSoft: "#2A2316",
    attentionBorder: "#5A4826",
    attentionText: "#E0C088",

    danger: "#E5928A",
    dangerHover: "#EDA9A2",
    dangerSoft: "#2C1A18",
    dangerBorder: "#5D3531",
    dangerText: "#EBA59E",

    info: "#93B9D2",
    infoSoft: "#17222A",
    infoBorder: "#34495A",
    infoText: "#A8C8DD",

    focusRing: "#8FB5A0",
  },
  light: {
    bg: "#EDF1EF",
    surface: "#FFFFFF",
    surfaceMuted: "#F2F5F3",
    border: "#D6DDD9",
    borderStrong: "#B4BFB9",
    text: "#111815",
    textSecondary: "#3B4540",
    textMuted: "#58625D",
    textInverse: "#FFFFFF",
    savings: "#234A39",
    savingsHover: "#1A3A2C",
    savingsSoft: "#E6EDEA",
    savingsBorder: "#B9CBC2",
    savingsText: "#1F4233",
    attention: "#7A5410",
    danger: "#8F2F27",
    info: "#2D5670",
    focusRing: "#234A39",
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
    sm: "0",
    md: "0",
    lg: "0",
    pill: "0",
    /** Only for agent orbs and status dots. */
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
} as const;

export type Theme = typeof theme;
