/**
 * Pure helpers for DineroScreen: date/percent formatting in es-MX, period math,
 * transaction filtering for TraceLink, period-over-period delta calculation,
 * lowest-margin day detection, and source display metadata.
 */
import {
  fixture,
  type BalancePoint,
  type Category,
  type MoneySummary,
  type MoneyTrend,
  type Period,
  type Source,
  type Transaction,
} from "../../api/v2";
import type { BadgeTone } from "../../components/ui";

const SHORT_MONTHS = [
  "ene",
  "feb",
  "mar",
  "abr",
  "may",
  "jun",
  "jul",
  "ago",
  "sep",
  "oct",
  "nov",
  "dic",
];

const CAP_MONTHS = [
  "Ene",
  "Feb",
  "Mar",
  "Abr",
  "May",
  "Jun",
  "Jul",
  "Ago",
  "Sep",
  "Oct",
  "Nov",
  "Dic",
];

/** Mirrors SERIES_COLORS from components/charts/shared.tsx so Donut and list swatches match. */
export const CATEGORY_COLORS = [
  "var(--bond-savings)",
  "var(--bond-info)",
  "var(--bond-attention)",
  "var(--bond-danger)",
  "var(--bond-savings-text)",
  "var(--bond-text-secondary)",
] as const;

export function categoryColorAt(index: number): string {
  return CATEGORY_COLORS[index % CATEGORY_COLORS.length];
}

export const SOURCE_ORIGIN_LABELS: Record<Source["origin"], string> = {
  upload: "Subido",
  watch_dir: "Carpeta vigilada",
  demo: "Ejemplo",
};

export const SOURCE_STATUS_LABELS: Record<Source["status"], string> = {
  done: "Listo",
  running: "Analizando",
  queued: "En cola",
  failed: "Error",
};

export const SOURCE_STATUS_TONES: Record<Source["status"], BadgeTone> = {
  done: "savings",
  running: "info",
  queued: "attention",
  failed: "danger",
};

/** Formats `"2026-12-14"` as `"14 dic 2026"`. */
export function formatShortDate(isoDate: string): string {
  const parts = isoDate.split("-");
  if (parts.length !== 3) return isoDate;
  const [year, month, day] = parts;
  const label = SHORT_MONTHS[Number(month) - 1];
  if (!label) return isoDate;
  return `${Number(day)} ${label} ${year}`;
}

/** Formats `"2026-12-09T09:00:00-06:00"` as `"9 dic 2026, 09:00"`. */
export function formatDateTime(iso: string): string {
  const datePart = iso.slice(0, 10);
  const timePart = iso.length >= 16 ? iso.slice(11, 16) : "";
  const formattedDate = formatShortDate(datePart);
  return timePart ? `${formattedDate}, ${timePart}` : formattedDate;
}

/** Formats `"2026-11"` as `"Nov 2026"`. */
export function formatMonthLabel(ym: string): string {
  const [year, month] = ym.split("-");
  const idx = Number(month) - 1;
  if (!year || Number.isNaN(idx) || idx < 0 || idx > 11) return ym;
  return `${CAP_MONTHS[idx]} ${year}`;
}

/** Formats a ratio (e.g. `0.5863` -> `"58.6%"`, `-0.2772` -> `"-27.7%"`). */
export function formatPercent(ratio: number, signed = false): string {
  if (!Number.isFinite(ratio)) return "—";
  const pct = ratio * 100;
  const sign = signed && pct > 0 ? "+" : "";
  return `${sign}${pct.toFixed(1)}%`;
}

/** Expands a Period into the list of `YYYY-MM` months it covers. */
export function monthsOfPeriod(period: Period): string[] {
  if (period.kind === "month") return [period.ref];
  if (period.kind === "year") {
    return Array.from({ length: 12 }, (_, i) => `${period.ref}-${String(i + 1).padStart(2, "0")}`);
  }
  const [year, q] = period.ref.split("-Q");
  const start = (Number(q) - 1) * 3 + 1;
  return [0, 1, 2].map((offset) => `${year}-${String(start + offset).padStart(2, "0")}`);
}

/** Loads the bundled demo transactions safely (returns `[]` if unavailable). */
export function loadDemoTransactions(): Transaction[] {
  try {
    return fixture<{ items: Transaction[] }>("transactions").items;
  } catch {
    return [];
  }
}

export function filterTransactionsForPeriod(
  transactions: readonly Transaction[],
  period: Period
): Transaction[] {
  const months = new Set(monthsOfPeriod(period));
  return transactions.filter((tx) => months.has(tx.date.slice(0, 7)));
}

export function incomeTxRefs(transactions: readonly Transaction[]): string[] {
  return transactions.filter((tx) => Number(tx.amount) < 0).map((tx) => tx.id);
}

export function expenseTxRefs(transactions: readonly Transaction[]): string[] {
  return transactions.filter((tx) => Number(tx.amount) > 0).map((tx) => tx.id);
}

export function allTxRefs(transactions: readonly Transaction[]): string[] {
  return transactions.map((tx) => tx.id);
}

export function categoryTxRefs(
  transactions: readonly Transaction[],
  category: Category
): string[] {
  return transactions
    .filter((tx) => tx.category === category && Number(tx.amount) > 0)
    .map((tx) => tx.id);
}

export function merchantTxRefs(
  transactions: readonly Transaction[],
  merchant: string,
  variants: readonly string[] = []
): string[] {
  const normalizedTarget = merchant.trim().toLowerCase();
  const variantSet = new Set(variants.map((v) => v.trim().toLowerCase()));
  return transactions
    .filter((tx) => {
      if (Number(tx.amount) <= 0) return false;
      const m = (tx.merchant ?? "").trim().toLowerCase();
      const d = tx.description.trim().toLowerCase();
      return m === normalizedTarget || variantSet.has(d) || variantSet.has(m);
    })
    .map((tx) => tx.id);
}

export function habitTxRefs(
  transactions: readonly Transaction[],
  category: Category,
  changedAt: string
): string[] {
  const after = transactions.filter(
    (tx) =>
      tx.category === category &&
      Number(tx.amount) > 0 &&
      tx.date.slice(0, 7) >= changedAt
  );
  if (after.length > 0) return after.map((tx) => tx.id);
  return transactions
    .filter((tx) => tx.category === category && Number(tx.amount) > 0)
    .map((tx) => tx.id);
}

export interface PeriodDeltas {
  incomeDeltaPct: number | null;
  expensesDeltaPct: number | null;
  balanceDeltaPct: number | null;
  comparisonLabel: string | null;
}

function pctChange(current: number, previous: number): number | null {
  if (!Number.isFinite(current) || !Number.isFinite(previous) || Math.abs(previous) < 0.005) {
    return null;
  }
  return (current - previous) / Math.abs(previous);
}

/**
 * Computes period-over-period % variation from `MoneyTrend.points` when the
 * previous month or quarter is present in the series.
 */
export function computePeriodDeltas(
  summary: MoneySummary | null,
  trend: MoneyTrend | null
): PeriodDeltas {
  if (!summary || !trend || trend.points.length === 0) {
    return {
      incomeDeltaPct: null,
      expensesDeltaPct: null,
      balanceDeltaPct: null,
      comparisonLabel: null,
    };
  }

  const byMonth = new Map(trend.points.map((p) => [p.period, p]));

  if (summary.period.kind === "month") {
    const [y, m] = summary.period.ref.split("-").map(Number);
    const prevIdx = y * 12 + (m - 1) - 1;
    const prevRef = `${Math.floor(prevIdx / 12)}-${String((prevIdx % 12) + 1).padStart(2, "0")}`;
    const prev = byMonth.get(prevRef);
    if (!prev) {
      return {
        incomeDeltaPct: null,
        expensesDeltaPct: null,
        balanceDeltaPct: null,
        comparisonLabel: null,
      };
    }
    return {
      incomeDeltaPct: pctChange(Number(summary.income), Number(prev.income)),
      expensesDeltaPct: pctChange(Number(summary.expenses), Number(prev.expenses)),
      balanceDeltaPct: pctChange(Number(summary.balance), Number(prev.balance)),
      comparisonLabel: `contra ${formatMonthLabel(prevRef)}`,
    };
  }

  if (summary.period.kind === "quarter") {
    const [y, q] = summary.period.ref.split("-Q").map(Number);
    const prevIdx = y * 4 + (q - 1) - 1;
    const prevY = Math.floor(prevIdx / 4);
    const prevQ = (prevIdx % 4) + 1;
    const prevPeriod: Period = { kind: "quarter", ref: `${prevY}-Q${prevQ}` };
    const prevPoints = monthsOfPeriod(prevPeriod)
      .map((m) => byMonth.get(m))
      .filter((p): p is NonNullable<typeof p> => Boolean(p));

    if (prevPoints.length === 0) {
      return {
        incomeDeltaPct: null,
        expensesDeltaPct: null,
        balanceDeltaPct: null,
        comparisonLabel: null,
      };
    }

    const prevIncome = prevPoints.reduce((acc, p) => acc + Number(p.income), 0);
    const prevExpenses = prevPoints.reduce((acc, p) => acc + Number(p.expenses), 0);
    const prevBalance = prevPoints.reduce((acc, p) => acc + Number(p.balance), 0);

    return {
      incomeDeltaPct: pctChange(Number(summary.income), prevIncome),
      expensesDeltaPct: pctChange(Number(summary.expenses), prevExpenses),
      balanceDeltaPct: pctChange(Number(summary.balance), prevBalance),
      comparisonLabel: `contra T${prevQ} ${prevY}`,
    };
  }

  return {
    incomeDeltaPct: null,
    expensesDeltaPct: null,
    balanceDeltaPct: null,
    comparisonLabel: null,
  };
}

/** Finds the projected balance point with the lowest cushion (minimum balance). */
export function findLowestMarginPoint(
  points: readonly BalancePoint[]
): BalancePoint | null {
  if (points.length === 0) return null;
  let lowest = points[0];
  for (let i = 1; i < points.length; i += 1) {
    if (Number(points[i].balance) < Number(lowest.balance)) {
      lowest = points[i];
    }
  }
  return lowest;
}
