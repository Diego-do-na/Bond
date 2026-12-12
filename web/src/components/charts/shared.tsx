/**
 * Shared helpers for the SVG charts: $ formatting, nice axis ticks, linear scales,
 * a ResizeObserver width hook, a reduced-motion hook, the series palette (tokens only)
 * and the hidden accessible data table.
 */
import { useEffect, useRef, useState, type ReactNode } from "react";
import styles from "./charts.module.css";

/** Series colors follow the Bond financial palette and adapt with the active theme. */
export const SERIES_COLORS = [
  "var(--bond-savings)",
  "var(--bond-signal-cyan, #50e3c2)",
  "var(--bond-info)",
  "var(--bond-attention)",
  "var(--bond-danger)",
  "var(--bond-text-muted)",
] as const;

export function colorAt(i: number): string {
  return SERIES_COLORS[i % SERIES_COLORS.length];
}

const mxn0 = new Intl.NumberFormat("es-MX", {
  style: "currency",
  currency: "MXN",
  maximumFractionDigits: 0,
});
const mxn2 = new Intl.NumberFormat("es-MX", { style: "currency", currency: "MXN" });

/** `$1,234` (axis) or `$1,234.50` (tooltips, tables). */
export function fmtMoney(n: number, decimals = false): string {
  return (decimals ? mxn2 : mxn0).format(n);
}

/** Compact axis label: `$14 mil`, `$1.2 M`. */
export function fmtAxis(n: number): string {
  const a = Math.abs(n);
  if (a >= 1_000_000) return `$${trim(n / 1_000_000)} M`;
  if (a >= 10_000) return `$${trim(n / 1000)} mil`;
  return fmtMoney(n);
}
function trim(n: number): string {
  return String(Math.round(n * 10) / 10);
}

export function num(v: string | number | null | undefined): number {
  if (v === null || v === undefined || v === "") return 0;
  return typeof v === "number" ? v : Number(v);
}

/** "Nice" ticks covering [min, max]. */
export function niceTicks(min: number, max: number, count = 5): number[] {
  if (min === max) {
    max = min + 1;
  }
  const raw = (max - min) / Math.max(1, count - 1);
  const mag = Math.pow(10, Math.floor(Math.log10(raw)));
  const norm = raw / mag;
  const step = (norm <= 1 ? 1 : norm <= 2 ? 2 : norm <= 5 ? 5 : 10) * mag;
  const lo = Math.floor(min / step) * step;
  const hi = Math.ceil(max / step) * step;
  const out: number[] = [];
  for (let v = lo; v <= hi + step / 2; v += step) out.push(Math.round(v * 1e6) / 1e6);
  return out;
}

export function linear(d0: number, d1: number, r0: number, r1: number) {
  const span = d1 - d0 || 1;
  return (v: number) => r0 + ((v - d0) / span) * (r1 - r0);
}

/** Tracks the width of a container with ResizeObserver (falls back to `initial`). */
export function useWidth<T extends HTMLElement>(initial = 640) {
  const ref = useRef<T | null>(null);
  const [width, setWidth] = useState(initial);
  useEffect(() => {
    const el = ref.current;
    if (!el) return;
    const measure = (w: number) => {
      if (w > 0) setWidth(Math.round(w));
    };
    measure(el.getBoundingClientRect().width);
    if (typeof ResizeObserver === "undefined") return;
    const ro = new ResizeObserver((entries) => {
      for (const e of entries) measure(e.contentRect.width);
    });
    ro.observe(el);
    return () => ro.disconnect();
  }, []);
  return [ref, width] as const;
}

/** True when the user prefers reduced motion (entry animations are skipped). */
export function useReducedMotion(): boolean {
  const [reduced, setReduced] = useState(() =>
    typeof window !== "undefined" && typeof window.matchMedia === "function"
      ? window.matchMedia("(prefers-reduced-motion: reduce)").matches
      : false
  );
  useEffect(() => {
    if (typeof window === "undefined" || typeof window.matchMedia !== "function") return;
    const mq = window.matchMedia("(prefers-reduced-motion: reduce)");
    const on = () => setReduced(mq.matches);
    mq.addEventListener?.("change", on);
    return () => mq.removeEventListener?.("change", on);
  }, []);
  return reduced;
}

/** Screen-reader-only table with the same data the chart draws. */
export function SrTable({
  caption,
  head,
  rows,
}: {
  caption: string;
  head: string[];
  rows: ReactNode[][];
}) {
  return (
    <table className={styles.srOnly}>
      <caption>{caption}</caption>
      <thead>
        <tr>
          {head.map((h, i) => (
            <th key={i} scope="col">
              {h}
            </th>
          ))}
        </tr>
      </thead>
      <tbody>
        {rows.map((r, i) => (
          <tr key={i}>
            {r.map((c, j) => (j === 0 ? <th key={j} scope="row">{c}</th> : <td key={j}>{c}</td>))}
          </tr>
        ))}
      </tbody>
    </table>
  );
}

/** Floating tooltip positioned inside a `position: relative` wrapper. */
export function Tooltip({
  x,
  y,
  children,
}: {
  x: number;
  y: number;
  children: ReactNode;
}) {
  return (
    <div className={styles.tooltip} style={{ left: x, top: y }} role="presentation">
      {children}
    </div>
  );
}

/** Short Spanish month label from `YYYY-MM` / `YYYY-MM-DD`. */
const MONTHS = ["ene", "feb", "mar", "abr", "may", "jun", "jul", "ago", "sep", "oct", "nov", "dic"];
export function monthLabel(period: string): string {
  const m = /^(\d{4})-(\d{2})/.exec(period);
  if (!m) return period;
  return `${MONTHS[Number(m[2]) - 1] ?? m[2]} ${m[1].slice(2)}`;
}
export { MONTHS };
