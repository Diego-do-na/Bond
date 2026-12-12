/**
 * LineChart: line over categorical x with an optional interval band (low/high) and a
 * dotted forecast segment. Points with `actual` draw solid; points with `forecast`
 * draw dotted, joined to the last actual. Maps directly from `MoneyForecast.points`.
 * Responsive (ResizeObserver), $ axis, tooltip on hover/focus, draw-in animation
 * (off under prefers-reduced-motion), hidden table for screen readers.
 */
import { useState } from "react";
import styles from "./charts.module.css";
import {
  SrTable,
  Tooltip,
  fmtAxis,
  fmtMoney,
  linear,
  niceTicks,
  useReducedMotion,
  useWidth,
} from "./shared";

export interface LinePoint {
  label: string;
  actual?: number | null;
  forecast?: number | null;
  low?: number | null;
  high?: number | null;
}

export interface LineChartProps {
  points: LinePoint[];
  height?: number;
  title: string;
  emptyText?: string;
}

const M = { top: 12, right: 16, bottom: 28, left: 52 };
const has = (v: number | null | undefined): v is number => typeof v === "number" && !Number.isNaN(v);

export function LineChart({
  points,
  height = 240,
  title,
  emptyText = "Aún no hay datos para graficar.",
}: LineChartProps) {
  const [ref, width] = useWidth<HTMLDivElement>();
  const reduced = useReducedMotion();
  const [hover, setHover] = useState<number | null>(null);

  if (points.length === 0) return <div className={styles.empty}>{emptyText}</div>;

  const all = points.flatMap((p) => [p.actual, p.forecast, p.low, p.high].filter(has));
  const ticks = niceTicks(Math.min(0, ...all), Math.max(...all, 1));
  const iw = Math.max(40, width - M.left - M.right);
  const ih = height - M.top - M.bottom;
  const y = linear(ticks[0], ticks[ticks.length - 1], M.top + ih, M.top);
  const x = (i: number) =>
    points.length === 1 ? M.left + iw / 2 : M.left + (i / (points.length - 1)) * iw;

  const actualIdx = points.map((p, i) => (has(p.actual) ? i : -1)).filter((i) => i >= 0);
  const lastActual = actualIdx.length ? actualIdx[actualIdx.length - 1] : -1;
  const actualPath = actualIdx
    .map((i, n) => `${n ? "L" : "M"}${x(i)},${y(points[i].actual as number)}`)
    .join("");

  const fIdx = points.map((p, i) => (has(p.forecast) ? i : -1)).filter((i) => i >= 0);
  const fPts = [...(lastActual >= 0 && fIdx.length ? [lastActual] : []), ...fIdx];
  const fVal = (i: number) => (has(points[i].forecast) ? points[i].forecast : points[i].actual) as number;
  const forecastPath = fPts.map((i, n) => `${n ? "L" : "M"}${x(i)},${y(fVal(i))}`).join("");

  const bandIdx = points.map((p, i) => (has(p.low) && has(p.high) ? i : -1)).filter((i) => i >= 0);
  const band =
    bandIdx.length > 0
      ? [
          ...(lastActual >= 0 ? [{ i: lastActual, lo: points[lastActual].actual as number, hi: points[lastActual].actual as number }] : []),
          ...bandIdx.map((i) => ({ i, lo: points[i].low as number, hi: points[i].high as number })),
        ]
      : [];
  const bandPath = band.length
    ? `M${band.map((b) => `${x(b.i)},${y(b.hi)}`).join("L")}L${[...band]
        .reverse()
        .map((b) => `${x(b.i)},${y(b.lo)}`)
        .join("L")}Z`
    : "";

  const anim = reduced ? undefined : styles.draw;
  const valueOf = (p: LinePoint) => (has(p.actual) ? p.actual : has(p.forecast) ? p.forecast : null);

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
        <g className={styles.axis}>
          {ticks.map((t) => (
            <g key={t}>
              <line className={styles.grid} x1={M.left} x2={width - M.right} y1={y(t)} y2={y(t)} />
              <text x={M.left - 8} y={y(t)} textAnchor="end" dominantBaseline="middle">
                {fmtAxis(t)}
              </text>
            </g>
          ))}
          {points.map((p, i) => (
            <text key={i} x={x(i)} y={height - 8} textAnchor="middle">
              {p.label}
            </text>
          ))}
        </g>
        {bandPath && (
          <path
            d={bandPath}
            fill="var(--bond-savings)"
            fillOpacity={0.18}
            className={reduced ? undefined : styles.fade}
            data-testid="band"
          />
        )}
        {actualPath && (
          <path
            d={actualPath}
            fill="none"
            stroke="var(--bond-savings)"
            strokeWidth={2}
            className={anim}
            style={{ ["--len" as string]: 3000 }}
          />
        )}
        {forecastPath && (
          <path
            d={forecastPath}
            fill="none"
            stroke="var(--bond-savings)"
            strokeWidth={2}
            strokeDasharray="2 5"
            strokeLinecap="round"
            className={reduced ? undefined : styles.fade}
            data-testid="forecast"
          />
        )}
        {points.map((p, i) => {
          const v = valueOf(p);
          return v === null ? null : (
            <rect
              key={i}
              x={x(i) - 3}
              y={y(v) - 3}
              width={6}
              height={6}
              fill={has(p.actual) ? "var(--bond-savings)" : "var(--bond-surface)"}
              stroke="var(--bond-savings)"
              strokeWidth={2}
            />
          );
        })}
        {points.map((p, i) => {
          const w = points.length > 1 ? iw / (points.length - 1) : iw;
          const v = valueOf(p);
          return (
            <rect
              key={i}
              className={styles.hit}
              x={x(i) - w / 2}
              y={M.top}
              width={w}
              height={ih}
              tabIndex={0}
              aria-label={`${p.label}: ${v === null ? "sin dato" : fmtMoney(v, true)}${has(p.actual) ? "" : " (pronóstico)"}`}
              onMouseEnter={() => setHover(i)}
              onFocus={() => setHover(i)}
              onBlur={() => setHover(null)}
            />
          );
        })}
      </svg>
      {hover !== null && valueOf(points[hover]) !== null && (
        <Tooltip x={x(hover)} y={y(valueOf(points[hover]) as number)}>
          <strong>{points[hover].label}</strong>
          <span style={{ display: "block" }}>
            {has(points[hover].actual) ? "Real" : "Pronóstico"}:{" "}
            {fmtMoney(valueOf(points[hover]) as number, true)}
          </span>
          {has(points[hover].low) && has(points[hover].high) && (
            <span style={{ display: "block" }}>
              Rango: {fmtMoney(points[hover].low as number)} – {fmtMoney(points[hover].high as number)}
            </span>
          )}
        </Tooltip>
      )}
      <ul className={styles.legend}>
        <li>
          <i className={styles.swatch} style={{ background: "var(--bond-savings)" }} />
          Real
        </li>
        {fIdx.length > 0 && (
          <li>
            <i className={styles.swatch} style={{ border: "2px dotted var(--bond-savings)", boxSizing: "border-box" }} />
            Pronóstico{bandPath ? " con rango" : ""}
          </li>
        )}
      </ul>
      <SrTable
        caption={title}
        head={["Periodo", "Real", "Pronóstico", "Mínimo", "Máximo"]}
        rows={points.map((p) => [
          p.label,
          has(p.actual) ? fmtMoney(p.actual, true) : "—",
          has(p.forecast) ? fmtMoney(p.forecast, true) : "—",
          has(p.low) ? fmtMoney(p.low, true) : "—",
          has(p.high) ? fmtMoney(p.high, true) : "—",
        ])}
      />
    </div>
  );
}
