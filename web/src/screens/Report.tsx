/**
 * Report screen (Step 4: "Reporte") for Bond.
 *
 * Shows the detected money leaks and estimated savings for the analyzed period:
 * - Header with analyzed date range (`period_start` – `period_end`) and transaction count.
 * - Highlighted savings card with large `Money` displays for annual and monthly totals.
 * - Ranked list of `LeakCard` items (kind `Badge`, merchant, monthly/annual `Money`,
 *   confidence `Progress` bar, es-MX summary, `superseded_by` double-counting note,
 *   and expandable "Ver evidencia" transaction list).
 * - Friendly empty state when no leaks are detected.
 * - Primary "Ver acciones" button advancing the run store to step `"actions"`.
 *
 * Props (`ReportProps`):
 * - `useStore?: UseBoundStore<StoreApi<RunStore>>` — optional Zustand store hook
 *   override (defaults to singleton `useRunStore`).
 * - `report?: ReportData | null` — optional report override (defaults to store's `report`).
 * - `transactions?: readonly EvidenceTransaction[] | Record<string, EvidenceTransaction>` —
 *   optional transaction lookup for rendering full evidence rows (date, redacted
 *   description, amount) by transaction ID.
 * - `onViewActions?: () => void` — optional callback invoked alongside `goToStep("actions")`
 *   when the user clicks "Ver acciones".
 *
 * Zustand store state & actions used (`web/src/store/run.ts`):
 * - State read: `report`, `runId`, `loading`, `errors`.
 * - Actions invoked: `goToStep("actions")`, `loadReport()`.
 */

import { useEffect, useMemo, useRef } from "react";
import type { StoreApi, UseBoundStore } from "zustand";
import type { Leak, Report as ReportData } from "../api/types";
import {
  formatIsoDateEsMx,
  LeakCard,
  type EvidenceTransaction,
} from "../components/LeakCard";
import { Button, Card, Money, Progress } from "../components/ui";
import { useRunStore, type RunStore } from "../store/run";
import styles from "./Report.module.css";

export interface ReportProps {
  /** Optional Zustand store hook override (defaults to `useRunStore`). */
  useStore?: UseBoundStore<StoreApi<RunStore>>;
  /** Optional report override; defaults to `useStore(s => s.report)`. */
  report?: ReportData | null;
  /** Optional transactions list or map for resolving `leak.evidence` IDs. */
  transactions?:
    | readonly EvidenceTransaction[]
    | Record<string, EvidenceTransaction>;
  /** Optional callback fired when clicking "Ver acciones". */
  onViewActions?: () => void;
}

function normalizeTransactionsMap(
  transactions?:
    | readonly EvidenceTransaction[]
    | Record<string, EvidenceTransaction>,
  report?: ReportData | null
): Record<string, EvidenceTransaction> {
  const map: Record<string, EvidenceTransaction> = {};

  // Support optional runtime `transactions` array attached to a Report payload.
  const embedded = (
    report as (ReportData & { transactions?: unknown }) | null | undefined
  )?.transactions;
  if (Array.isArray(embedded)) {
    for (const item of embedded) {
      if (typeof item === "object" && item !== null) {
        const rec = item as Partial<EvidenceTransaction>;
        if (typeof rec.id === "string") {
          map[rec.id] = {
            id: rec.id,
            date: typeof rec.date === "string" ? rec.date : "",
            description:
              typeof rec.description === "string" ? rec.description : "",
            amount:
              typeof rec.amount === "string" || typeof rec.amount === "number"
                ? rec.amount
                : "0.00",
            currency: typeof rec.currency === "string" ? rec.currency : "MXN",
          };
        }
      }
    }
  }

  if (!transactions) return map;

  if (Array.isArray(transactions)) {
    for (const tx of transactions) {
      map[tx.id] = tx;
    }
  } else {
    for (const [id, tx] of Object.entries(transactions)) {
      map[id] = tx;
    }
  }
  return map;
}

function formatPeriodSubtitle(report: ReportData): string {
  const start = formatIsoDateEsMx(report.period_start);
  const end = formatIsoDateEsMx(report.period_end);
  const txPart =
    report.transactions_count > 0
      ? ` · ${report.transactions_count} movimientos revisados`
      : "";
  return `Periodo analizado: ${start} – ${end}${txPart}`;
}

export function Report({
  useStore = useRunStore,
  report: reportProp,
  transactions,
  onViewActions,
}: ReportProps) {
  const storeReport = useStore((s) => s.report);
  const runId = useStore((s) => s.runId);
  const loading = useStore((s) => s.loading);
  const storeErrors = useStore((s) => s.errors);
  const goToStep = useStore((s) => s.goToStep);
  const loadReport = useStore((s) => s.loadReport);

  const activeReport = reportProp !== undefined ? reportProp : storeReport;

  const autoLoadedRunId = useRef<string | null>(null);
  useEffect(() => {
    if (
      reportProp === undefined &&
      !storeReport &&
      runId &&
      !loading &&
      autoLoadedRunId.current !== runId
    ) {
      autoLoadedRunId.current = runId;
      void loadReport();
    }
  }, [reportProp, storeReport, runId, loading, loadReport]);

  const reportErrors = storeErrors.filter(
    (err) => !err.step || err.step === "report"
  );

  const transactionsById = useMemo(
    () => normalizeTransactionsMap(transactions, activeReport),
    [transactions, activeReport]
  );

  const leaksById = useMemo(() => {
    const map = new Map<string, Leak>();
    if (activeReport) {
      for (const leak of activeReport.leaks) {
        map.set(leak.id, leak);
      }
    }
    return map;
  }, [activeReport]);

  const handleViewActions = () => {
    goToStep("actions");
    onViewActions?.();
  };

  if (loading && !activeReport) {
    return (
      <section className={styles.screen} aria-labelledby="report-screen-title">
        <header className={styles.header}>
          <h1 id="report-screen-title" className={styles.title}>
            Reporte de fugas
          </h1>
        </header>
        <Card padding="lg">
          <div className={styles.loadingBox} role="status">
            <Progress label="Cargando reporte de fugas..." />
          </div>
        </Card>
      </section>
    );
  }

  if (!activeReport) {
    return (
      <section className={styles.screen} aria-labelledby="report-screen-title">
        <header className={styles.header}>
          <h1 id="report-screen-title" className={styles.title}>
            Reporte de fugas
          </h1>
        </header>

        {reportErrors.length > 0 ? (
          <div className={styles.errorBox} role="alert">
            {reportErrors.map((err, idx) => (
              <p key={`${idx}-${err.code}`}>{err.message}</p>
            ))}
            {runId && (
              <div>
                <Button
                  type="button"
                  variant="secondary"
                  size="sm"
                  onClick={() => void loadReport()}
                >
                  Reintentar
                </Button>
              </div>
            )}
          </div>
        ) : (
          <Card padding="lg">
            <div className={styles.emptyState}>
              <h2 className={styles.emptyTitle}>Aún no hay un reporte listo</h2>
              <p className={styles.emptyBody}>
                Sube tus estados de cuenta para analizar suscripciones, aumentos
                de precio y cargos duplicados.
              </p>
            </div>
          </Card>
        )}
      </section>
    );
  }

  const leaks = activeReport.leaks;
  const hasLeaks = leaks.length > 0;
  const activeCount = leaks.filter(
    (leak) => typeof leak.details?.superseded_by !== "string"
  ).length;

  return (
    <section className={styles.screen} aria-labelledby="report-screen-title">
      <header className={styles.header}>
        <h1 id="report-screen-title" className={styles.title}>
          Reporte de fugas
        </h1>
        <p className={styles.subtitle}>{formatPeriodSubtitle(activeReport)}</p>
      </header>

      <Card tone="savings" padding="lg" aria-label="Resumen de ahorro estimado">
        <div className={styles.heroGrid}>
          <div className={styles.heroMetric}>
            <span className={styles.heroLabel}>Ahorro anual estimado</span>
            <Money
              amount={activeReport.total_annual}
              size="xxl"
              tone="savings"
              suffix="/año"
              data-testid="report-total-annual"
            />
          </div>

          <div className={styles.heroMetric}>
            <span className={styles.heroLabel}>Ahorro mensual</span>
            <Money
              amount={activeReport.total_monthly}
              size="xl"
              tone="savings"
              suffix="/mes"
              data-testid="report-total-monthly"
            />
          </div>
        </div>

        <div className={styles.heroMeta}>
          <span>
            {leaks.length === 0
              ? "0 fugas detectadas"
              : leaks.length === 1
                ? "1 fuga detectada"
                : `${leaks.length} fugas detectadas`}
          </span>
          {activeCount < leaks.length && (
            <span>
              ({activeCount} contabilizadas en el total sin duplicar ahorros)
            </span>
          )}
        </div>
      </Card>

      {hasLeaks ? (
        <div className={styles.listSection}>
          <div className={styles.listHeadingRow}>
            <h2 className={styles.listHeading}>Fugas detectadas</h2>
            <span className={styles.listHint}>
              Ordenadas por mayor ahorro anual
            </span>
          </div>

          <ul className={styles.leakList} aria-label="Lista de fugas detectadas">
            {leaks.map((leak) => {
              const supersededId =
                typeof leak.details?.superseded_by === "string"
                  ? leak.details.superseded_by
                  : null;
              const supersededBy = supersededId
                ? (leaksById.get(supersededId) ?? null)
                : null;

              return (
                <li key={leak.id}>
                  <LeakCard
                    leak={leak}
                    transactionsById={transactionsById}
                    supersededBy={supersededBy}
                  />
                </li>
              );
            })}
          </ul>
        </div>
      ) : (
        <Card padding="lg" role="status">
          <div className={styles.emptyState}>
            <h2 className={styles.emptyTitle}>
              ¡Buenas noticias! No detectamos fugas
            </h2>
            <p className={styles.emptyBody}>
              Revisamos tus movimientos del periodo y no encontramos
              suscripciones fantasma, aumentos sin aviso ni cargos duplicados.
            </p>
          </div>
        </Card>
      )}

      <div className={styles.actions}>
        <Button
          type="button"
          variant="primary"
          size="lg"
          fullWidth
          onClick={handleViewActions}
        >
          Ver acciones
        </Button>
      </div>
    </section>
  );
}
