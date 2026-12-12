/**
 * BarChart: vertical bars, grouped or stacked, hand-made SVG (no libraries).
 * Responsive via ResizeObserver, $ axis, hover/focus tooltip, rise-in animation
 * (off under prefers-reduced-motion) and a hidden table for screen readers.
 * Colors come from design tokens.
 */
import { useState } from "react";
import styles from "./charts.module.css";
import {
  SrTable,
  Tooltip,
  colorAt,
  fmtAxis,
  fmtMoney,
  linear,
  niceTicks,
  useReducedMotion,
  useWidth,
} from "./shared";

export interface BarSeries {
  name: string;
  values: number[];
  color?: string;
}

export interface BarChartProps {
  /** One label per x slot (e.g. months). */
  categories: string[];
  series: BarSeries[];
  mode?: "grouped" | "stacked";
  height?: number;
  /** Accessible title / table caption. */
  title: string;
  emptyText?: string;
}

const M = { top: 12, right: 12, bottom: 28, left: 52 };

export function BarChart({
  categories,
  series,
  mode = "grouped",
  height = 240,
  title,
  emptyText = "Aún no hay datos para graficar.",
}: BarChartProps) {
  const [ref, width] = useWidth<HTMLDivElement>();
  const reduced = useReducedMotion();
  const [hover, setHover] = useState<number | null>(null);

  if (categories.length === 0 || series.length === 0) {
    return <div className={styles.empty}>{emptyText}</div>;
  }

  const totals = categories.map((_, i) =>
    mode === "stacked"
      ? series.reduce((s, x) => s + Math.max(0, x.values[i] ?? 0), 0)
      : Math.max(...series.map((x) => x.values[i] ?? 0), 0)
  );
  const ticks = niceTicks(0, Math.max(...totals, 1));
  const top = ticks[ticks.length - 1];
  const iw = Math.max(40, width - M.left - M.right);
  const ih = height - M.top - M.bottom;
  const y = linear(0, top, M.top + ih, M.top);
  const slot = iw / categories.length;
  const pad = Math.min(16, slot * 0.2);
  const groupW = slot - pad * 2;
  const barW = mode === "stacked" ? groupW : groupW / series.length;
  const labelStep = Math.max(1, Math.ceil(categories.length / Math.max(2, Math.floor(iw / 64))));
  const uid = title.replace(/[^a-z0-9]/gi, "").slice(0, 16) || "bar";

  return (
    <div className={styles.wrap} ref={ref}>
      <svg
        className={styles.svg}
        width={width}
        height={height}
        role="img"
        aria-label={title}
        onMouseLeave={() => setHover(null)}
      >
        <defs>
          {series.map((sr, k) => (
            <linearGradient key={sr.name} id={`bar-${uid}-${k}`} x1="0" y1="0" x2="0" y2="1">
              <stop offset="0%" stopColor={sr.color ?? colorAt(k)} stopOpacity={1} />
              <stop offset="100%" stopColor={sr.color ?? colorAt(k)} stopOpacity={0.55} />
            </linearGradient>
          ))}
        </defs>
        <g className={styles.axis}>
          {ticks.map((t) => (
            <g key={t}>
              <line className={styles.grid} x1={M.left} x2={width - M.right} y1={y(t)} y2={y(t)} />
              <text x={M.left - 8} y={y(t)} textAnchor="end" dominantBaseline="middle">
                {fmtAxis(t)}
              </text>
            </g>
          ))}
          {categories.map((c, i) =>
            i % labelStep === 0 || i === categories.length - 1 ? (
              <text key={i} x={M.left + slot * i + slot / 2} y={height - 8} textAnchor="middle">
                {c}
              </text>
            ) : null
          )}
        </g>
        {categories.map((c, i) => {
          const x0 = M.left + slot * i + pad;
          let acc = 0;
          return (
            <g key={i} opacity={hover === null || hover === i ? 1 : 0.45} style={{ transition: "opacity 160ms ease" }}>
              {series.map((s, k) => {
                const v = Math.max(0, s.values[i] ?? 0);
                const base = mode === "stacked" ? acc : 0;
                if (mode === "stacked") acc += v;
                const yTop = y(base + v);
                const h = Math.max(0, y(base) - yTop);
                return (
                  <rect
                    key={s.name}
                    className={reduced ? undefined : styles.rise}
                    style={reduced ? undefined : { animationDelay: `${i * 70 + k * 40}ms` }}
                    x={mode === "stacked" ? x0 : x0 + barW * k}
                    y={yTop}
                    width={Math.max(1, barW - (mode === "grouped" ? 2 : 0))}
                    height={h}
                    rx={Math.min(4, barW / 2, h / 2)}
                    fill={`url(#bar-${uid}-${k})`}
                  />
                );
              })}
              <rect
                className={styles.hit}
                x={M.left + slot * i}
                y={M.top}
                width={slot}
                height={ih}
                tabIndex={0}
                aria-label={`${c}: ${series.map((s) => `${s.name} ${fmtMoney(s.values[i] ?? 0, true)}`).join(", ")}`}
                onMouseEnter={() => setHover(i)}
                onFocus={() => setHover(i)}
                onBlur={() => setHover(null)}
              />
            </g>
          );
        })}
      </svg>
      {hover !== null && (
        <Tooltip x={M.left + slot * hover + slot / 2} y={y(totals[hover])}>
          <strong>{categories[hover]}</strong>
          {series.map((s, k) => (
            <span key={s.name} style={{ display: "block" }}>
              <i className={styles.swatch} style={{ background: s.color ?? colorAt(k), marginRight: 6 }} />
              {s.name}: {fmtMoney(s.values[hover] ?? 0, true)}
            </span>
          ))}
        </Tooltip>
      )}
      {series.length > 1 && (
        <ul className={styles.legend}>
          {series.map((s, k) => (
            <li key={s.name}>
              <i className={styles.swatch} style={{ background: s.color ?? colorAt(k) }} />
              {s.name}
            </li>
          ))}
        </ul>
      )}
      <SrTable
        caption={title}
        head={["Periodo", ...series.map((s) => s.name)]}
        rows={categories.map((c, i) => [c, ...series.map((s) => fmtMoney(s.values[i] ?? 0, true))])}
      />
    </div>
  );
}
