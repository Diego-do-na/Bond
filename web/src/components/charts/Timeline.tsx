/**
 * Timeline: vertical list of charges (newest last as given), each with date, label and
 * amount; entries flagged `leak` use the danger color. Maps from `LeakV2.timeline`
 * (`TimelinePoint`) or any dated charge list. Semantic ordered list, so it is already
 * accessible; a gentle fade-in is skipped under prefers-reduced-motion.
 */
import styles from "./charts.module.css";
import { fmtMoney, useReducedMotion } from "./shared";

export interface TimelineItem {
  date: string; // YYYY-MM-DD
  label: string;
  amount: number;
  leak?: boolean;
}

export interface TimelineProps {
  items: TimelineItem[];
  title: string;
  emptyText?: string;
}

const fmtDate = (iso: string) => {
  const m = /^(\d{4})-(\d{2})-(\d{2})/.exec(iso);
  if (!m) return iso;
  const mon = ["ene", "feb", "mar", "abr", "may", "jun", "jul", "ago", "sep", "oct", "nov", "dic"][Number(m[2]) - 1];
  return `${Number(m[3])} ${mon} ${m[1]}`;
};

export function Timeline({ items, title, emptyText = "Aún no hay cargos registrados." }: TimelineProps) {
  const reduced = useReducedMotion();
  if (items.length === 0) return <div className={styles.empty}>{emptyText}</div>;
  return (
    <ol className={`${styles.timeline} ${reduced ? "" : styles.fade}`} aria-label={title}>
      {items.map((it, i) => (
        <li key={`${it.date}-${i}`} className={`${styles.tlItem} ${it.leak ? styles.tlLeak : ""}`}>
          <time className={styles.tlDate} dateTime={it.date}>
            {fmtDate(it.date)}
          </time>
          <span className={styles.tlLabel}>{it.label}</span>
          <span className={styles.tlAmount}>{fmtMoney(it.amount, true)}</span>
        </li>
      ))}
    </ol>
  );
}
