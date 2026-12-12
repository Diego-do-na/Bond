/**
 * Sparkline: tiny inline line for KPI tiles. Fixed size (default 96x28), no axes,
 * end-point marker, optional text alternative. Draw-in animation is skipped under
 * prefers-reduced-motion.
 */
import styles from "./charts.module.css";
import { fmtMoney, linear, useReducedMotion } from "./shared";

export interface SparklineProps {
  values: number[];
  width?: number;
  height?: number;
  /** Accessible description; defaults to a summary of first and last value. */
  title?: string;
  color?: string;
}

export function Sparkline({
  values,
  width = 96,
  height = 28,
  title,
  color = "var(--bond-savings)",
}: SparklineProps) {
  const reduced = useReducedMotion();
  if (values.length === 0) return <svg width={width} height={height} aria-hidden="true" />;
  const min = Math.min(...values);
  const max = Math.max(...values);
  const pad = 3;
  const x = linear(0, Math.max(1, values.length - 1), pad, width - pad);
  const y = linear(min, max === min ? min + 1 : max, height - pad, pad);
  const d = values.map((v, i) => `${i ? "L" : "M"}${x(i)},${y(v)}`).join("");
  const last = values[values.length - 1];
  const label =
    title ?? `Tendencia: de ${fmtMoney(values[0])} a ${fmtMoney(last)} en ${values.length} puntos`;
  return (
    <svg width={width} height={height} role="img" aria-label={label} style={{ display: "inline-block" }}>
      <path
        d={d}
        fill="none"
        stroke={color}
        strokeWidth={1.5}
        strokeLinejoin="round"
        className={reduced ? undefined : styles.draw}
        style={{ ["--len" as string]: 600 }}
      />
      <rect x={x(values.length - 1) - 2} y={y(last) - 2} width={4} height={4} fill={color} />
    </svg>
  );
}
