/**
 * UpcomingCalendar: month grid (Monday first) with upcoming charges per day.
 * Charges that belong to a leak are colored with the danger token. Days with charges
 * are buttons (onSelectDay); the selected day gets an inset outline. Maps from
 * `MoneyUpcoming.items` (`leak_id` != null means leak). No animation needed, so
 * nothing to disable under prefers-reduced-motion. Hidden table lists every charge.
 */
import styles from "./charts.module.css";
import { MONTHS, SrTable, fmtMoney } from "./shared";

export interface CalendarCharge {
  date: string; // YYYY-MM-DD
  merchant: string;
  amount: number;
  leak?: boolean;
}

export interface UpcomingCalendarProps {
  charges: CalendarCharge[];
  /** Month to show as `YYYY-MM`. Defaults to the month of the first charge. */
  month?: string;
  selectedDate?: string | null;
  onSelectDay?: (date: string, charges: CalendarCharge[]) => void;
  emptyText?: string;
}

const DOW = ["lun", "mar", "mié", "jue", "vie", "sáb", "dom"];
const FULL_MONTHS = [
  "enero", "febrero", "marzo", "abril", "mayo", "junio",
  "julio", "agosto", "septiembre", "octubre", "noviembre", "diciembre",
];

export function UpcomingCalendar({
  charges,
  month,
  selectedDate,
  onSelectDay,
  emptyText = "No hay cargos próximos este mes.",
}: UpcomingCalendarProps) {
  const ym = month ?? charges[0]?.date.slice(0, 7) ?? new Date().toISOString().slice(0, 7);
  const [year, mon] = ym.split("-").map(Number);
  const daysIn = new Date(Date.UTC(year, mon, 0)).getUTCDate();
  const lead = (new Date(Date.UTC(year, mon - 1, 1)).getUTCDay() + 6) % 7;
  const inMonth = charges.filter((c) => c.date.startsWith(ym));
  const byDay = new Map<number, CalendarCharge[]>();
  for (const c of inMonth) {
    const d = Number(c.date.slice(8, 10));
    byDay.set(d, [...(byDay.get(d) ?? []), c]);
  }
  const total = inMonth.reduce((s, c) => s + c.amount, 0);
  const cells = Array.from({ length: Math.ceil((lead + daysIn) / 7) * 7 }, (_, i) => i - lead + 1);
  const pad = (n: number) => String(n).padStart(2, "0");

  return (
    <div>
      <div className={styles.calHead}>
        <strong>
          {FULL_MONTHS[mon - 1] ?? MONTHS[mon - 1]} {year}
        </strong>
        <span className={styles.label}>
          {inMonth.length} {inMonth.length === 1 ? "cargo" : "cargos"} · {fmtMoney(total, true)}
        </span>
      </div>
      <div className={styles.calGrid}>
        {DOW.map((d) => (
          <div key={d} className={styles.calDow} aria-hidden="true">
            {d}
          </div>
        ))}
        {cells.map((n, i) => {
          if (n < 1 || n > daysIn) return <div key={i} className={`${styles.cell} ${styles.cellOut}`} aria-hidden="true" />;
          const date = `${ym}-${pad(n)}`;
          const list = byDay.get(n) ?? [];
          const sum = list.reduce((s, c) => s + c.amount, 0);
          const inner = (
            <>
              <span className={styles.day}>{n}</span>
              {list.slice(0, 2).map((c, k) => (
                <span key={k} className={`${styles.chip} ${c.leak ? styles.chipLeak : ""}`}>
                  {c.merchant}
                </span>
              ))}
              {list.length > 2 && <span className={styles.label}>+{list.length - 2} más</span>}
              {list.length > 0 && <span className={styles.dayTotal}>{fmtMoney(sum)}</span>}
            </>
          );
          const cls = `${styles.cell} ${selectedDate === date ? styles.cellSel : ""}`;
          return list.length > 0 ? (
            <button
              key={i}
              type="button"
              className={cls}
              style={{ animationDelay: `${i * 18}ms` }}
              aria-pressed={selectedDate === date}
              aria-label={`${n} de ${FULL_MONTHS[mon - 1]}: ${list.length} ${list.length === 1 ? "cargo" : "cargos"}, ${fmtMoney(sum, true)}${list.some((c) => c.leak) ? ", incluye fuga" : ""}`}
              onClick={() => onSelectDay?.(date, list)}
            >
              {inner}
            </button>
          ) : (
            <div key={i} className={cls} style={{ animationDelay: `${i * 18}ms` }}>
              {inner}
            </div>
          );
        })}
      </div>
      {inMonth.length === 0 && <p className={styles.label}>{emptyText}</p>}
      <SrTable
        caption={`Cargos próximos de ${FULL_MONTHS[mon - 1]} ${year}`}
        head={["Fecha", "Comercio", "Monto", "Fuga"]}
        rows={inMonth.map((c) => [c.date, c.merchant, fmtMoney(c.amount, true), c.leak ? "Sí" : "No"])}
      />
    </div>
  );
}
