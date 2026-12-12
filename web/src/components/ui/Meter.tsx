/**
 * Meter — Straight-edged budget/quota gauge (`role="meter"`, radius 0) for
 * agent token budgets or spending limits. Automatically shifts tone at 75%
 * (attention) and 95% (danger) unless `tone` is explicitly provided.
 *
 * Props:
 * - `value`: current usage (number).
 * - `max`: budget ceiling (number > 0).
 * - `label`: accessible & visible title.
 * - `valueLabel`: optional formatted readout (e.g. `"58,900 / 200,000 tokens"`).
 * - `unit`: optional unit appended to default numeric readout (e.g. `"tokens"`).
 * - `caption`: optional explanatory footnote.
 * - `tone`: `"savings" | "attention" | "danger"` (auto-computed if omitted).
 * - `warnAt` / `dangerAt`: ratio thresholds (defaults `0.75` and `0.95`).
 *
 * Example:
 * ```tsx
 * <Meter
 *   label="Presupuesto de tokens · Auditor"
 *   value={58900}
 *   max={200000}
 *   unit="tokens"
 * />
 * ```
 */
import type { HTMLAttributes } from "react";
import styles from "./Meter.module.css";

export type MeterTone = "savings" | "attention" | "danger";

export interface MeterProps extends HTMLAttributes<HTMLDivElement> {
  value: number;
  max: number;
  label: string;
  valueLabel?: string;
  unit?: string;
  caption?: string;
  tone?: MeterTone;
  warnAt?: number;
  dangerAt?: number;
}

const NUM_FMT = new Intl.NumberFormat("es-MX");

export function Meter({
  value,
  max,
  label,
  valueLabel,
  unit,
  caption,
  tone,
  warnAt = 0.75,
  dangerAt = 0.95,
  className,
  ...rest
}: MeterProps) {
  const safeMax = max > 0 ? max : 1;
  const safeVal = Math.max(0, Number.isFinite(value) ? value : 0);
  const ratio = Math.min(1, safeVal / safeMax);
  const pct = Math.round(ratio * 100);

  const resolvedTone: MeterTone =
    tone ??
    (ratio >= dangerAt ? "danger" : ratio >= warnAt ? "attention" : "savings");

  const defaultReadout = unit
    ? `${NUM_FMT.format(safeVal)} / ${NUM_FMT.format(safeMax)} ${unit}`
    : `${NUM_FMT.format(safeVal)} / ${NUM_FMT.format(safeMax)}`;
  const readout = valueLabel ?? defaultReadout;

  return (
    <div className={`${styles.meter} ${className ?? ""}`} {...rest}>
      <div className={styles.header}>
        <span className={styles.label}>{label}</span>
        <span className={styles.figures}>{readout}</span>
      </div>
      <div
        role="meter"
        aria-label={label}
        aria-valuemin={0}
        aria-valuemax={safeMax}
        aria-valuenow={Math.min(safeVal, safeMax)}
        aria-valuetext={`${readout} (${pct}%)`}
        className={styles.track}
      >
        <div
          className={`${styles.fill} ${styles[resolvedTone]}`}
          style={{ width: `${pct}%` }}
        />
      </div>
      {caption && <span className={styles.caption}>{caption}</span>}
    </div>
  );
}
