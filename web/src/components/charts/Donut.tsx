/**
 * Donut: ring chart with a center total and an interactive legend. Hovering or
 * focusing a legend entry or slice highlights it and shows its share in the center.
 * Entry animation fades in (off under prefers-reduced-motion); hidden table for
 * screen readers. Colors from tokens.
 */
import { useState } from "react";
import styles from "./charts.module.css";
import { SrTable, colorAt, fmtMoney, useReducedMotion } from "./shared";

export interface DonutSlice {
  label: string;
  value: number;
  color?: string;
}

export interface DonutProps {
  slices: DonutSlice[];
  size?: number;
  title: string;
  /** Small caption under the center value. Default "Total". */
  centerLabel?: string;
  emptyText?: string;
}

function arc(cx: number, cy: number, r: number, a0: number, a1: number): string {
  const p = (a: number) => `${cx + r * Math.sin(a)},${cy - r * Math.cos(a)}`;
  const large = a1 - a0 > Math.PI ? 1 : 0;
  return `M${p(a0)}A${r},${r} 0 ${large} 1 ${p(a1)}`;
}

export function Donut({
  slices,
  size = 180,
  title,
  centerLabel = "Total",
  emptyText = "Aún no hay datos para graficar.",
}: DonutProps) {
  const reduced = useReducedMotion();
  const [active, setActive] = useState<number | null>(null);
  const data = slices.filter((s) => s.value > 0);
  const total = data.reduce((s, d) => s + d.value, 0);
  if (total <= 0) return <div className={styles.empty}>{emptyText}</div>;

  const stroke = size * 0.17;
  const r = (size - stroke) / 2 - 2;
  const cx = size / 2;
  let angle = 0;
  const arcs = data.map((d, i) => {
    // A single full slice cannot be drawn as one arc: split just under 2π.
    const span = Math.min((d.value / total) * Math.PI * 2, Math.PI * 2 - 0.0001);
    const a0 = angle;
    angle += (d.value / total) * Math.PI * 2;
    const gap = data.length > 1 ? Math.min(0.035, span * 0.25) : 0;
    return { d, i, a0: a0 + gap / 2, a1: a0 + span - gap / 2 };
  });
  const sel = active === null ? null : data[active];

  return (
    <div className={styles.donutRow}>
      <svg
        width={size}
        height={size}
        role="img"
        aria-label={title}
        style={{ flex: "0 0 auto" }}
      >
        {arcs.map(({ d, i, a0, a1 }) => (
          <path
            key={d.label}
            d={arc(cx, cx, r, a0, a1)}
            fill="none"
            stroke={d.color ?? colorAt(i)}
            strokeWidth={stroke}
            strokeLinecap="butt"
            pathLength={1}
            className={reduced ? undefined : styles.donutSeg}
            style={{ animationDelay: `${i * 90}ms`, transition: "opacity 160ms ease" }}
            opacity={active === null || active === i ? 1 : 0.35}
            tabIndex={0}
            aria-label={`${d.label}: ${fmtMoney(d.value, true)} (${Math.round((d.value / total) * 100)} %)`}
            onMouseEnter={() => setActive(i)}
            onMouseLeave={() => setActive(null)}
            onFocus={() => setActive(i)}
            onBlur={() => setActive(null)}
          />
        ))}
        <text className={styles.centerValue} x={cx} y={cx} dominantBaseline="middle">
          {sel ? `${Math.round((sel.value / total) * 100)} %` : fmtMoney(total)}
        </text>
        <text className={styles.centerLabel} x={cx} y={cx + 18}>
          {sel ? sel.label : centerLabel}
        </text>
      </svg>
      <ul className={styles.legend}>
        {data.map((d, i) => (
          <li key={d.label}>
            <button
              type="button"
              className={styles.legendBtn}
              onMouseEnter={() => setActive(i)}
              onMouseLeave={() => setActive(null)}
              onFocus={() => setActive(i)}
              onBlur={() => setActive(null)}
            >
              <i className={styles.swatch} style={{ background: d.color ?? colorAt(i) }} />
              {d.label} · {fmtMoney(d.value)}
            </button>
          </li>
        ))}
      </ul>
      <SrTable
        caption={title}
        head={["Categoría", "Monto", "Porcentaje"]}
        rows={data.map((d) => [d.label, fmtMoney(d.value, true), `${Math.round((d.value / total) * 100)} %`])}
      />
    </div>
  );
}
