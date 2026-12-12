/**
 * MoneyHero — the period told as one sentence plus the "de cada $100" strip.
 *
 * Replaces the four KPI tiles: income, expenses and what was kept read as a
 * sentence, and a single proportional strip shows where every $100 went
 * (category segments) and how much stayed (savings segment).
 */
import type { CategoryAmount, MoneySummary, Transaction } from "../../api/v2";
import { Explain, TraceLink } from "../../components/Explain";
import { formatMoney } from "../../components/ui";
import { shortPeriodLabel } from "../../store/period";
import { categoryColorAt, formatPercent } from "./dineroHelpers";
import styles from "./MoneyHero.module.css";

export interface MoneyHeroProps {
  summary: MoneySummary;
  /** Signed deltas vs the previous period (null when unknown). */
  incomeDeltaPct: number | null;
  expensesDeltaPct: number | null;
  comparisonLabel: string | null;
  balanceRefs: string[];
  allTransactions: readonly Transaction[];
}

const TOP_SEGMENTS = 5;

function whole(amount: number): string {
  return formatMoney(Math.round(amount)).replace(/\.00$/, "");
}

export function MoneyHero({
  summary,
  incomeDeltaPct,
  expensesDeltaPct,
  comparisonLabel,
  balanceRefs,
  allTransactions,
}: MoneyHeroProps) {
  const income = Number(summary.income);
  const expenses = Number(summary.expenses);
  const balance = Number(summary.balance);
  const overspent = expenses > income;
  // Base of the strip: what came in (or what went out, if it was more).
  const base = Math.max(income, expenses, 1);

  const sorted: CategoryAmount[] = [...summary.by_category].sort(
    (a, b) => Number(b.amount) - Number(a.amount)
  );
  const top = sorted.slice(0, TOP_SEGMENTS);
  const restAmount = sorted.slice(TOP_SEGMENTS).reduce((acc, c) => acc + Number(c.amount), 0);
  const segments = [
    ...top.map((c, i) => ({
      key: c.category,
      label: c.category,
      amount: Number(c.amount),
      color: categoryColorAt(summary.by_category.indexOf(c) >= 0 ? summary.by_category.indexOf(c) : i),
    })),
    ...(restAmount > 0
      ? [{ key: "__rest", label: "Lo demás", amount: restAmount, color: "var(--bond-border-strong)" }]
      : []),
  ];
  const kept = overspent ? 0 : Math.max(balance, 0);
  const per100 = (amount: number) => Math.round((amount / base) * 100);
  const keptPer100 = per100(kept);

  const stripLabel = overspent
    ? `Gastaste más de lo que entró: de cada $100 que salieron, ${segments
        .map((s) => `$${per100(s.amount)} en ${s.label}`)
        .join(", ")}.`
    : `De cada $100 que entraron: ${segments
        .map((s) => `$${per100(s.amount)} en ${s.label}`)
        .join(", ")} y guardaste $${keptPer100}.`;

  const deltaText = (pct: number | null, noun: string) =>
    pct === null ? null : `${noun} ${formatPercent(pct, true)}`;
  const deltas = [deltaText(incomeDeltaPct, "Ingresos"), deltaText(expensesDeltaPct, "gastos")].filter(
    Boolean
  ) as string[];

  return (
    <section className={styles.hero} aria-labelledby="money-hero-sentence" data-dinero-kpi>
      <p className={styles.kicker}>{shortPeriodLabel(summary.period)}</p>

      <h3 id="money-hero-sentence" className={styles.sentence}>
        Entraron <span className={styles.figIn}>{formatMoney(income)}</span>, salieron{" "}
        <span className={styles.figOut}>{formatMoney(expenses)}</span>{" "}
        {overspent ? (
          <>
            y te faltaron <span className={styles.figWarn}>{formatMoney(expenses - income)}</span>.
          </>
        ) : (
          <>
            y te quedaste con <span className={styles.figKept}>{formatMoney(balance)}</span>.
          </>
        )}
      </h3>

      <div className={styles.metaRow}>
        <span className={styles.rate}>
          {overspent
            ? "Este periodo gastaste más de lo que entró."
            : `Guardaste el ${formatPercent(summary.savings_rate)} de lo que entró.`}
        </span>
        {deltas.length > 0 && (
          <span className={styles.delta}>
            {deltas.join(" · ")}
            {comparisonLabel ? ` contra ${comparisonLabel}` : ""}
          </span>
        )}
        <span className={styles.trace}>
          <TraceLink
            txRefs={balanceRefs}
            transactions={allTransactions}
            title={`Movimientos · ${shortPeriodLabel(summary.period)}`}
          >
            <span>Ver movimientos</span>
          </TraceLink>
        </span>
      </div>

      <div className={styles.hundred}>
        <div className={styles.hundredHead}>
          <span>{overspent ? "De cada $100 que salieron" : "De cada $100 que entraron"}</span>
          {!overspent && (
            <span className={styles.keptLabel}>
              guardaste <strong>${keptPer100}</strong>
            </span>
          )}
        </div>
        <div className={styles.strip} role="img" aria-label={stripLabel}>
          {segments.map((s) => (
            <span
              key={s.key}
              className={styles.segment}
              style={{ flexGrow: s.amount, background: s.color }}
              title={`${s.label}: $${per100(s.amount)} de cada $100 (${whole(s.amount)})`}
            />
          ))}
          {kept > 0 && (
            <span
              className={styles.keptSegment}
              style={{ flexGrow: kept }}
              title={`Guardaste $${keptPer100} de cada $100 (${whole(kept)})`}
            />
          )}
        </div>
        <ol className={styles.legend} aria-hidden="true">
          {segments.map((s) => (
            <li key={s.key}>
              <span className={styles.dot} style={{ background: s.color }} />
              <span className={styles.legendAmount}>${per100(s.amount)}</span>
              <span className={styles.legendLabel}>{s.label}</span>
            </li>
          ))}
          {kept > 0 && (
            <li>
              <span className={`${styles.dot} ${styles.dotKept}`} />
              <span className={styles.legendAmount}>${keptPer100}</span>
              <span className={styles.legendLabel}>Guardado</span>
            </li>
          )}
        </ol>
      </div>

      <Explain explain={summary.explain} compact />
    </section>
  );
}

export default MoneyHero;
