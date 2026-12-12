/**
 * MonthMirror — income grows up from the axis, expenses grow down.
 * The gap between both is what was kept each month, so the rhythm of the
 * months reads at a glance without a legend-heavy grouped bar chart.
 */
import type { TrendPoint } from "../../api/v2";
import { monthLabel, useWidth } from "../../components/charts/shared";
import { formatMoney } from "../../components/ui";
import styles from "./MonthMirror.module.css";

export interface MonthMirrorProps {
  points: readonly TrendPoint[];
  height?: number;
}

function short(n: number): string {
  if (Math.abs(n) >= 1000) return `$${(n / 1000).toFixed(n >= 10000 ? 0 : 1)} mil`;
  return formatMoney(Math.round(n)).replace(/\.00$/, "");
}

export function MonthMirror({ points, height = 240 }: MonthMirrorProps) {
  const [ref, width] = useWidth<HTMLDivElement>(560);
  const data = points.map((p) => ({
    label: monthLabel(p.period),
    income: Number(p.income),
    expenses: Number(p.expenses),
  }));
  const max = Math.max(1, ...data.map((d) => Math.max(d.income, d.expenses)));
  const maxIn = Math.max(1, ...data.map((d) => d.income));
  const maxOut = Math.max(1, ...data.map((d) => d.expenses));
  const labelBand = 26;
  const usable = height - labelBand - 36;
  // El eje se coloca según el tamaño real de cada lado: sin mitad vacía abajo.
  const half = usable / 2;
  const axisY = 18 + usable * (maxIn / (maxIn + maxOut));
  const slot = width / Math.max(data.length, 1);
  const barW = Math.min(44, slot * 0.46);
  const scale = (v: number) => (v / Math.max(maxIn, maxOut)) * (usable * (maxIn / (maxIn + maxOut)) - 4);
  void half;
  void max;

  const avgIn = data.reduce((s2, d) => s2 + d.income, 0) / Math.max(1, data.length);
  const avgOut = data.reduce((s2, d) => s2 + d.expenses, 0) / Math.max(1, data.length);
  const worst = data.reduce((a, d) => (d.expenses > a.expenses ? d : a), data[0] ?? { label: "—", income: 0, expenses: 0 });
  const best = data.reduce(
    (acc, d, i) => (d.income - d.expenses > acc.v ? { i, v: d.income - d.expenses } : acc),
    { i: -1, v: -Infinity }
  );

  const summary = data
    .map((d) => `${d.label}: entraron ${short(d.income)}, salieron ${short(d.expenses)}`)
    .join("; ");

  return (
    <div className={styles.wrap}>
      <div ref={ref} className={styles.chart}>
        <svg
          width={width}
          height={height}
          role="img"
          aria-label={`Ingresos contra gastos por mes. ${summary}.`}
        >
          <line x1={0} x2={width} y1={axisY} y2={axisY} className={styles.axis} />
          {data.map((d, i) => {
            const cx = slot * i + slot / 2;
            const up = scale(d.income);
            const down = scale(d.expenses);
            const kept = d.income - d.expenses;
            const isBest = i === best.i && kept > 0;
            return (
              <g key={d.label} className={styles.month}>
                <title>{`${d.label} · entraron ${short(d.income)} · salieron ${short(
                  d.expenses
                )} · ${kept >= 0 ? `te quedaron ${short(kept)}` : `faltaron ${short(-kept)}`}`}</title>
                <rect
                  x={cx - barW / 2}
                  y={axisY - up}
                  width={barW}
                  height={Math.max(up, 1)}
                  rx={4}
                  className={styles.up}
                  style={{ animationDelay: `${i * 90}ms` }}
                />
                <rect
                  x={cx - barW / 2}
                  y={axisY + 1}
                  width={barW}
                  height={Math.max(down, 1)}
                  rx={4}
                  className={styles.down}
                  style={{ animationDelay: `${i * 90 + 200}ms` }}
                />
                <text x={cx} y={axisY - up - 6} textAnchor="middle" className={styles.valueUp}>
                  {short(d.income)}
                </text>
                <text x={cx} y={axisY + down + 16} textAnchor="middle" className={styles.valueDown}>
                  {short(d.expenses)}
                </text>
                <text
                  x={cx}
                  y={height - 6}
                  textAnchor="middle"
                  className={isBest ? styles.labelBest : styles.label}
                >
                  {d.label}
                </text>
              </g>
            );
          })}
        </svg>
      </div>
      <p className={styles.caption}>
        <span className={styles.keyUp} /> lo que entró <span className={styles.keyDown} /> lo que salió
        {best.i >= 0 && best.v > 0 && (
          <span className={styles.bestNote}>
            Tu mejor mes fue <strong>{data[best.i].label}</strong>: te quedaron {short(best.v)}.
          </span>
        )}
      </p>
      {data.length > 0 && (
        <dl className={styles.stats}>
          <div>
            <dt>Entra al mes</dt>
            <dd data-tone="up">{short(avgIn)}</dd>
          </div>
          <div>
            <dt>Sale al mes</dt>
            <dd data-tone="down">{short(avgOut)}</dd>
          </div>
          <div>
            <dt>Guardas</dt>
            <dd>{avgIn > 0 ? Math.round(((avgIn - avgOut) / avgIn) * 100) : 0}%</dd>
          </div>
          <div>
            <dt>Mes más caro</dt>
            <dd>{worst.label}</dd>
          </div>
        </dl>
      )}
    </div>
  );
}

export default MonthMirror;
