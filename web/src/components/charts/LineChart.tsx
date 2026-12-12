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

const M = { top: 16, right: 20, bottom: 30, left: 56 };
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

  const fIdx = points.map((p, i) => (has(p.forecast) ? i : -1)).filter((i) => i >= 0);
  const fPts = [...(lastActual >= 0 && fIdx.length ? [lastActual] : []), ...fIdx];
  const fVal = (i: number) => (has(points[i].forecast) ? points[i].forecast : points[i].actual) as number;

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

  const valueOf = (p: LinePoint) => (has(p.actual) ? p.actual : has(p.forecast) ? p.forecast : null);
  const uid = title.replace(/[^a-z0-9]/gi, "").slice(0, 16) || "line";

  // Curvas suaves (monotónicas) en lugar de segmentos rectos.
  const smooth = (pts: [number, number][]): string => {
    if (pts.length === 0) return "";
    if (pts.length < 3) return pts.map(([px, py], n) => `${n ? "L" : "M"}${px},${py}`).join("");
    let d = `M${pts[0][0]},${pts[0][1]}`;
    for (let k = 0; k < pts.length - 1; k++) {
      const [x0, y0] = pts[k === 0 ? 0 : k - 1];
      const [x1, y1] = pts[k];
      const [x2, y2] = pts[k + 1];
      const [x3, y3] = pts[k + 2 < pts.length ? k + 2 : k + 1];
      const c1x = x1 + (x2 - x0) / 6;
      const c1y = y1 + (y2 - y0) / 6;
      const c2x = x2 - (x3 - x1) / 6;
      const c2y = y2 - (y3 - y1) / 6;
      d += `C${c1x},${c1y} ${c2x},${c2y} ${x2},${y2}`;
    }
    return d;
  };
  const aPts = actualIdx.map((i) => [x(i), y(points[i].actual as number)] as [number, number]);
  const smoothActual = smooth(aPts);
  const baseY = y(Math.max(ticks[0], 0));
  const fPtsXY = fPts.map((i) => [x(i), y(fVal(i))] as [number, number]);
  const smoothForecast = smooth(fPtsXY);
  const areaSrc = aPts.length > 1 ? aPts : fPtsXY;
  const areaLine = aPts.length > 1 ? smoothActual : smoothForecast;
  const areaPath =
    areaSrc.length > 1 ? `${areaLine}L${areaSrc[areaSrc.length - 1][0]},${baseY}L${areaSrc[0][0]},${baseY}Z` : "";

  // Etiquetas del eje x sin encimarse.
  const maxLabels = Math.max(2, Math.floor(iw / 64));
  const labelStep = Math.max(1, Math.ceil(points.length / maxLabels));
  const showLabel = (i: number) => i % labelStep === 0 || i === points.length - 1;
  const lastF = fPts.length ? fPts[fPts.length - 1] : -1;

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
          <linearGradient id={`area-${uid}`} x1="0" y1="0" x2="0" y2="1">
            <stop offset="0%" stopColor="var(--bond-savings)" stopOpacity={0.32} />
            <stop offset="100%" stopColor="var(--bond-savings)" stopOpacity={0} />
          </linearGradient>
          <linearGradient id={`band-${uid}`} x1="0" y1="0" x2="1" y2="0">
            <stop offset="0%" stopColor="var(--bond-savings)" stopOpacity={0.04} />
            <stop offset="100%" stopColor="var(--bond-savings)" stopOpacity={0.2} />
          </linearGradient>
        </defs>
        <g className={styles.axis}>
          {ticks.map((t) => (
            <g key={t}>
              <line className={styles.grid} x1={M.left} x2={width - M.right} y1={y(t)} y2={y(t)} />
              <text x={M.left - 10} y={y(t)} textAnchor="end" dominantBaseline="middle">
                {fmtAxis(t)}
              </text>
            </g>
          ))}
          {points.map((p, i) =>
            showLabel(i) ? (
              <text key={i} x={x(i)} y={height - 8} textAnchor="middle" data-current={i === lastActual || undefined}>
                {p.label}
              </text>
            ) : null
          )}
        </g>
        {hover !== null && (
          <line className={styles.guide} x1={x(hover)} x2={x(hover)} y1={M.top} y2={M.top + ih} />
        )}
        {bandPath && (
          <path
            d={bandPath}
            fill={`url(#band-${uid})`}
            className={reduced ? undefined : styles.fade}
            style={{ animationDelay: "600ms" }}
            data-testid="band"
          />
        )}
        {areaPath && (
          <path d={areaPath} fill={`url(#area-${uid})`} className={reduced ? undefined : styles.areaIn} />
        )}
        {smoothActual && (
          <path
            d={smoothActual}
            fill="none"
            stroke="var(--bond-savings)"
            strokeWidth={2.5}
            strokeLinecap="round"
            strokeLinejoin="round"
            pathLength={1}
            className={reduced ? undefined : styles.drawLine}
          />
        )}
        {smoothForecast && (
          <path
            d={smoothForecast}
            fill="none"
            stroke="var(--bond-savings)"
            strokeWidth={aPts.length > 1 ? 2 : 2.5}
            strokeDasharray={aPts.length > 1 ? "1 6" : "6 5"}
            strokeLinecap="round"
            className={reduced ? undefined : styles.fade}
            style={{ animationDelay: "700ms" }}
            data-testid="forecast"
          />
        )}
        {lastActual >= 0 && (
          <g className={reduced ? undefined : styles.pop} style={{ animationDelay: "800ms" }}>
            <circle cx={x(lastActual)} cy={y(points[lastActual].actual as number)} r={9} className={styles.halo} />
            <circle
              cx={x(lastActual)}
              cy={y(points[lastActual].actual as number)}
              r={4.5}
              fill="var(--bond-savings)"
              stroke="var(--bond-bg-2)"
              strokeWidth={2}
            />
          </g>
        )}
        {lastF >= 0 && lastF !== lastActual && (
          <circle
            cx={x(lastF)}
            cy={y(fVal(lastF))}
            r={4}
            fill="var(--bond-bg-2)"
            stroke="var(--bond-savings)"
            strokeWidth={2}
            className={reduced ? undefined : styles.pop}
            style={{ animationDelay: "1000ms" }}
          />
        )}
        {hover !== null && valueOf(points[hover]) !== null && (
          <circle
            cx={x(hover)}
            cy={y(valueOf(points[hover]) as number)}
            r={5}
            fill="var(--bond-savings)"
            stroke="var(--bond-bg-2)"
            strokeWidth={2}
          />
        )}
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
