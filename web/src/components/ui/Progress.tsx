/**
 * Progress — Straight-edged progress bar (radius 0) supporting determinate
 * and indeterminate states with accessible `role="progressbar"` attributes.
 *
 * Props:
 * - `value`: current numeric value (`0..max`). Omit for indeterminate animation.
 * - `max`: upper bound (default `100`).
 * - `label`: accessible label, also rendered above the bar.
 * - `showValue`: displays the percentage in Geist Mono beside `label`.
 * - `tone`: `"savings" | "attention" | "danger"` (default `"savings"`).
 * - `size`: `"sm" | "md"` (default `"md"`).
 *
 * Example:
 * ```tsx
 * <Progress value={68} label="Analizando estados de cuenta" showValue />
 * ```
 */
import type { HTMLAttributes } from "react";
import styles from "./Progress.module.css";

export type ProgressTone = "savings" | "attention" | "danger";
export type ProgressSize = "sm" | "md";

export interface ProgressProps extends HTMLAttributes<HTMLDivElement> {
  /** Current value (0..max). Omit for indeterminate progress. */
  value?: number;
  /** Maximum value for determinate progress. Defaults to 100. */
  max?: number;
  /** Accessible label; also displayed above the bar when provided. */
  label?: string;
  /** Show numeric percentage beside the label (determinate only). */
  showValue?: boolean;
  tone?: ProgressTone;
  size?: ProgressSize;
}

export function Progress({
  value,
  max = 100,
  label,
  showValue = false,
  tone = "savings",
  size = "md",
  className,
  ...rest
}: ProgressProps) {
  const isDeterminate = typeof value === "number" && Number.isFinite(value);
  const safeMax = max > 0 ? max : 100;
  const clamped = isDeterminate
    ? Math.min(safeMax, Math.max(0, value))
    : undefined;
  const percentage =
    clamped !== undefined ? Math.round((clamped / safeMax) * 100) : undefined;

  const wrapperClasses = [styles.wrapper, className ?? ""]
    .filter(Boolean)
    .join(" ");

  return (
    <div className={wrapperClasses} {...rest}>
      {(label || (showValue && percentage !== undefined)) && (
        <div className={styles.meta}>
          {label && <span className={styles.label}>{label}</span>}
          {showValue && percentage !== undefined && (
            <span className={styles.percent}>{percentage}%</span>
          )}
        </div>
      )}
      <div
        role="progressbar"
        aria-label={label ?? "Progreso"}
        aria-valuemin={0}
        aria-valuemax={safeMax}
        aria-valuenow={clamped}
        className={`${styles.track} ${styles[size]}`}
      >
        <div
          className={[
            styles.bar,
            styles[tone],
            !isDeterminate ? styles.indeterminate : "",
          ]
            .filter(Boolean)
            .join(" ")}
          style={percentage !== undefined ? { width: `${percentage}%` } : undefined}
        />
      </div>
    </div>
  );
}
