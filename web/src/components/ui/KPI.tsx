/**
 * KPI — Straight-edged metric card (radius 0) displaying a tabular Geist Mono
 * figure, uppercase mono label, optional delta variation badge, and hint.
 *
 * Props:
 * - `label`: metric title (e.g. `"Ahorro detectado"`).
 * - `value`: formatted string, number, or MXN amount when `format="money"`.
 * - `format`: `"raw" | "money"` (default `"raw"`).
 * - `suffix`: optional suffix appended to the value (e.g. `"/año"`).
 * - `tone`: `"default" | "savings" | "attention" | "danger"`.
 * - `delta`: variation text (e.g. `"+12.4%"` or `"-$310.20"`).
 * - `deltaTone`: `"neutral" | "savings" | "attention" | "danger"` (default `"neutral"`).
 * - `deltaLabel`: comparison context (e.g. `"contra T3 2026"`).
 * - `hint`: optional secondary note.
 * - `surface`: `"glass" | "solid"` (default `"glass"`).
 * - `compact`: tighter spacing and smaller figure.
 *
 * Example:
 * ```tsx
 * <KPI
 *   label="Ahorro detectado"
 *   value="29044.00"
 *   format="money"
 *   suffix="/año"
 *   tone="savings"
 *   delta="+3 fugas"
 *   deltaTone="attention"
 *   deltaLabel="este mes"
 * />
 * ```
 */
import type { HTMLAttributes } from "react";
import { formatMoney } from "./Money";
import styles from "./KPI.module.css";

export type KPITone = "default" | "savings" | "attention" | "danger";
export type KPIDeltaTone = "neutral" | "savings" | "attention" | "danger";

export interface KPIProps extends HTMLAttributes<HTMLDivElement> {
  label: string;
  value: string | number;
  format?: "raw" | "money";
  currency?: string;
  suffix?: string;
  tone?: KPITone;
  delta?: string;
  deltaTone?: KPIDeltaTone;
  deltaLabel?: string;
  hint?: string;
  surface?: "glass" | "solid";
  compact?: boolean;
}

const VALUE_TONE_CLASS: Record<KPITone, string> = {
  default: "",
  savings: styles.valueSavings,
  attention: styles.valueAttention,
  danger: styles.valueDanger,
};

const DELTA_TONE_CLASS: Record<KPIDeltaTone, string> = {
  neutral: styles.deltaNeutral,
  savings: styles.deltaSavings,
  attention: styles.deltaAttention,
  danger: styles.deltaDanger,
};

export function KPI({
  label,
  value,
  format = "raw",
  currency = "MXN",
  suffix,
  tone = "default",
  delta,
  deltaTone = "neutral",
  deltaLabel,
  hint,
  surface = "glass",
  compact = false,
  className,
  ...rest
}: KPIProps) {
  const displayValue =
    format === "money" ? formatMoney(value, { currency }) : String(value);

  return (
    <div
      className={[
        styles.kpi,
        styles[surface],
        compact ? styles.compact : "",
        className ?? "",
      ]
        .filter(Boolean)
        .join(" ")}
      {...rest}
    >
      <span className={styles.label}>{label}</span>
      <span className={`${styles.value} ${VALUE_TONE_CLASS[tone]}`}>
        {displayValue}
        {suffix && <span className={styles.deltaLabel}> {suffix}</span>}
      </span>
      {(delta || deltaLabel) && (
        <div className={styles.deltaRow}>
          {delta && (
            <span className={`${styles.delta} ${DELTA_TONE_CLASS[deltaTone]}`}>
              {delta}
            </span>
          )}
          {deltaLabel && <span className={styles.deltaLabel}>{deltaLabel}</span>}
        </div>
      )}
      {hint && <span className={styles.hint}>{hint}</span>}
    </div>
  );
}
