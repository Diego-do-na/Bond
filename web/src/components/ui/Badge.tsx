/**
 * Badge / Tag — Straight-edged mono label (radius 0) for all 7 Bond v2 leak
 * kinds or semantic tones. Optional status dot is circular (`--bond-radius-round`).
 *
 * Props:
 * - `kind`: any v2 `LeakKind` (`ghost_subscription`, `price_increase`,
 *   `duplicate_charge`, `avoidable_fee`, `free_trial_converted`, `fx_fee`,
 *   `overlapping_service`). Sets default es-MX label and color.
 * - `tone`: `"neutral" | "savings" | "attention" | "danger" | "info"` (ignored when `kind` is set).
 * - `size`: `"sm" | "md"` (default `"md"`).
 * - `dot`: renders a circular status indicator before the label.
 *
 * Example:
 * ```tsx
 * <Badge kind="free_trial_converted" dot />
 * <Tag tone="savings">Confirmada</Tag>
 * ```
 */
import type { HTMLAttributes, ReactNode } from "react";
import type { LeakKind } from "../../api/v2/types";
import styles from "./Badge.module.css";

export type BadgeTone = "neutral" | "savings" | "attention" | "danger" | "info";
export type BadgeSize = "sm" | "md";

export const LEAK_KIND_LABELS: Record<LeakKind, string> = {
  ghost_subscription: "Suscripción fantasma",
  price_increase: "Aumento de precio",
  duplicate_charge: "Cargo duplicado",
  avoidable_fee: "Comisión evitable",
  free_trial_converted: "Prueba convertida",
  fx_fee: "Comisión FX",
  overlapping_service: "Servicio duplicado",
};

export interface BadgeProps extends HTMLAttributes<HTMLSpanElement> {
  /** Leak kind from Bond's v2 data contract; sets color and default es-MX label. */
  kind?: LeakKind;
  /** Semantic tone for non-leak badges. Ignored when `kind` is provided. */
  tone?: BadgeTone;
  size?: BadgeSize;
  /** Optional circular status dot before the label. */
  dot?: boolean;
  children?: ReactNode;
}

export function Badge({
  kind,
  tone = "neutral",
  size = "md",
  dot = false,
  className,
  children,
  ...rest
}: BadgeProps) {
  const variantClass = kind ? styles[kind] : styles[tone];
  const content = children ?? (kind ? LEAK_KIND_LABELS[kind] : null);

  const classes = [styles.badge, styles[size], variantClass, className ?? ""]
    .filter(Boolean)
    .join(" ");

  return (
    <span className={classes} data-leak-kind={kind} {...rest}>
      {dot && <span className={styles.dot} aria-hidden="true" />}
      {content}
    </span>
  );
}

/** Semantic alias for `Badge`. */
export const Tag = Badge;
