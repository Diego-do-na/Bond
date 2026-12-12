/**
 * DineroScreen — Financial overview and bank-statement sources (`#/dinero`,
 * `#/dinero/resumen`, `#/dinero/fuentes`).
 *
 * Implements all 5 required screen states:
 * - Loading (AgentPresence + Skeleton)
 * - Error with retry (ErrorState)
 * - Useful empty state (EmptyState with period switch & upload CTA)
 * - Data (KPIs, Categories Donut + inline correction, 6-period Trend & Forecast
 *   with band, Top normalized merchants, UpcomingCalendar + projected balance
 *   with lowest-margin day, Anomalies & Habits cards with Explain, and TraceLink
 *   on every figure)
 * - Success (Toast "Bond aprendió" on category correction, upload confirmation)
 */
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { useGSAP } from "@gsap/react";
import gsap from "gsap";
import { createRun } from "../../api/client";
import {
  api as defaultApi,
  BondApiError,
  isMock,
  type AnomalyList,
  type BondV2Client,
  type Category,
  type HabitList,
  type MerchantAmount,
  type MoneyForecast,
  type MoneySummary,
  type MoneyTrend,
  type MoneyUpcoming,
  type Source,
  type SourceList,
  type Transaction,
} from "../../api/v2";
import { AgentPresence } from "../../components/AgentPresence";
import { BarChart, LineChart, monthLabel, type LinePoint } from "../../components/charts";
import { Explain, TraceLink } from "../../components/Explain";
import {
  Badge,
  Button,
  Card,
  EmptyState,
  ErrorState,
  KPI,
  Money,
  Skeleton,
  Table,
  Tabs,
  Toast,
  ToastStack,
  type TableColumn,
  type ToastTone,
} from "../../components/ui";
import { navigate, useRoute, type DineroTab } from "../../router";
import { shortPeriodLabel, usePeriod, usePeriodStore } from "../../store/period";
import { CategoriesSection } from "./CategoriesSection";
import {
  allTxRefs,
  computePeriodDeltas,
  expenseTxRefs,
  filterTransactionsForPeriod,
  formatMonthLabel,
  formatPercent,
  incomeTxRefs,
  loadDemoTransactions,
  merchantTxRefs,
} from "./dineroHelpers";
import { FuentesTab } from "./FuentesTab";
import { InsightsSection } from "./InsightsSection";
import { UpcomingSection } from "./UpcomingSection";
import styles from "./DineroScreen.module.css";

export interface DineroScreenProps {
  /** Optional v2 API client override (defaults to `web/src/api/v2`). */
  v2?: BondV2Client;
  /** Optional pre-loaded transactions for TraceLink & inline category correction. */
  transactions?: readonly Transaction[];
  /** Optional upload handler for Fuentes tab (useful in tests). */
  onUploadFiles?: (files: File[]) => Promise<void>;
}

interface ActiveToast {
  id: number;
  title: string;
  description?: string;
  tone: ToastTone;
}

type ForecastMetric = MoneyForecast["metric"];

const FORECAST_METRICS: ReadonlyArray<{ id: ForecastMetric; label: string }> = [
  { id: "expenses", label: "Gastos" },
  { id: "income", label: "Ingresos" },
  { id: "balance", label: "Balance" },
];

export function DineroScreen({
  v2 = defaultApi,
  transactions: injectedTransactions,
  onUploadFiles,
}: DineroScreenProps) {
  const route = useRoute();
  const period = usePeriod();
  const setPeriod = usePeriodStore((s) => s.setPeriod);

  const activeTab: DineroTab = route.tab === "fuentes" ? "fuentes" : "resumen";

  const [allTransactions, setAllTransactions] = useState<Transaction[]>(() =>
    injectedTransactions ? [...injectedTransactions] : loadDemoTransactions()
  );

  useEffect(() => {
    if (injectedTransactions) {
      setAllTransactions([...injectedTransactions]);
    }
  }, [injectedTransactions]);

  // Resumen data state
  const [summary, setSummary] = useState<MoneySummary | null>(null);
  const [trend, setTrend] = useState<MoneyTrend | null>(null);
  const [forecast, setForecast] = useState<MoneyForecast | null>(null);
  const [upcoming, setUpcoming] = useState<MoneyUpcoming | null>(null);
  const [anomalies, setAnomalies] = useState<AnomalyList | null>(null);
  const [habits, setHabits] = useState<HabitList | null>(null);
  const [forecastMetric, setForecastMetric] = useState<ForecastMetric>("expenses");

  const [loadingResumen, setLoadingResumen] = useState<boolean>(true);
  const [resumenError, setResumenError] = useState<string | null>(null);
  const [noDataPeriod, setNoDataPeriod] = useState<boolean>(false);
  const [reloadToken, setReloadToken] = useState<number>(0);

  // Fuentes data state
  const [sources, setSources] = useState<SourceList | null>(null);
  const [loadingSources, setLoadingSources] = useState<boolean>(false);
  const [sourcesError, setSourcesError] = useState<string | null>(null);
  const [sourcesReloadToken, setSourcesReloadToken] = useState<number>(0);

  // Toasts
  const [toasts, setToasts] = useState<ActiveToast[]>([]);
  const pushToast = useCallback(
    (title: string, description: string | undefined, tone: ToastTone) => {
      const id = Date.now() + Math.floor(Math.random() * 1000);
      setToasts((prev) => [...prev, { id, title, description, tone }]);
    },
    []
  );
  const dismissToast = useCallback((id: number) => {
    setToasts((prev) => prev.filter((t) => t.id !== id));
  }, []);

  // Load Resumen data whenever period or reloadToken changes
  useEffect(() => {
    let alive = true;
    const yearRef = period.ref.slice(0, 4);

    setLoadingResumen(true);
    setResumenError(null);
    setNoDataPeriod(false);

    Promise.all([
      v2.moneySummary(period),
      v2.moneyTrend({ kind: "year", ref: yearRef }).catch(() => null),
      v2.moneyUpcoming(30).catch(() => null),
      v2.moneyAnomalies(period).catch(() => ({ items: [] })),
      v2.moneyHabits().catch(() => ({ items: [] })),
    ])
      .then(([sumRes, trendRes, upRes, anomRes, habRes]) => {
        if (!alive) return;
        setSummary(sumRes);
        setTrend(trendRes);
        setUpcoming(upRes);
        setAnomalies(anomRes);
        setHabits(habRes);
      })
      .catch((err) => {
        if (!alive) return;
        if (err instanceof BondApiError && err.code === "no_data") {
          setSummary(null);
          setNoDataPeriod(true);
        } else {
          setResumenError(
            err instanceof Error && err.message
              ? err.message
              : "No pudimos consultar tus movimientos de este periodo."
          );
        }
      })
      .finally(() => {
        if (alive) setLoadingResumen(false);
      });

    return () => {
      alive = false;
    };
  }, [v2, period.kind, period.ref, reloadToken]); // eslint-disable-line react-hooks/exhaustive-deps

  // Load Forecast whenever metric or reloadToken changes
  useEffect(() => {
    let alive = true;
    v2.moneyForecast(forecastMetric)
      .then((res) => {
        if (alive) setForecast(res);
      })
      .catch(() => {
        if (alive) setForecast(null);
      });
    return () => {
      alive = false;
    };
  }, [v2, forecastMetric, reloadToken]);

  // Load Sources (always load once for tab count, and refresh when switching to Fuentes)
  useEffect(() => {
    let alive = true;
    setLoadingSources(true);
    setSourcesError(null);

    v2.moneySources()
      .then((res) => {
        if (alive) setSources(res);
      })
      .catch((err) => {
        if (!alive) return;
        setSourcesError(
          err instanceof Error && err.message
            ? err.message
            : "No pudimos consultar tus estados de cuenta."
        );
      })
      .finally(() => {
        if (alive) setLoadingSources(false);
      });

    return () => {
      alive = false;
    };
  }, [v2, sourcesReloadToken]);

  const periodTransactions = useMemo(
    () => filterTransactionsForPeriod(allTransactions, period),
    [allTransactions, period]
  );

  const incomeRefs = useMemo(() => incomeTxRefs(periodTransactions), [periodTransactions]);
  const expenseRefs = useMemo(() => expenseTxRefs(periodTransactions), [periodTransactions]);
  const balanceRefs = useMemo(() => allTxRefs(periodTransactions), [periodTransactions]);

  const deltas = useMemo(() => computePeriodDeltas(summary, trend), [summary, trend]);

  const handleCorrectCategory = useCallback(
    async (tx: Transaction, newCategory: Category, applyToMerchant: boolean) => {
      const result = await v2.setCategory(tx.id, newCategory);

      setAllTransactions((prev) =>
        prev.map((item) => {
          if (item.id === tx.id) return { ...item, category: newCategory };
          if (
            applyToMerchant &&
            (item.merchant ?? item.description) === (tx.merchant ?? tx.description)
          ) {
            return { ...item, category: newCategory };
          }
          return item;
        })
      );

      const merchantLabel = tx.merchant ?? tx.description;
      const updatedTotal = applyToMerchant ? 1 + result.similar_updated : 1;
      pushToast(
        "Bond aprendió",
        `${merchantLabel} ahora es ${newCategory} (${updatedTotal} ${
          updatedTotal === 1 ? "movimiento actualizado" : "movimientos actualizados"
        }).`,
        "savings"
      );

      // Re-fetch summary to keep backend totals in sync
      try {
        const refreshed = await v2.moneySummary(period);
        setSummary(refreshed);
      } catch {
        // Keep current summary if refresh fails transiently
      }
    },
    [v2, period, pushToast]
  );

  const handleFilesAccepted = useCallback(
    async (files: File[]) => {
      if (onUploadFiles) {
        await onUploadFiles(files);
      } else if (isMock) {
        const nowIso = new Date().toISOString();
        const today = nowIso.slice(0, 10);
        const added: Source[] = files.map((file, idx) => ({
          run_id: `run-upload-${Date.now()}-${idx}`,
          filename: file.name,
          bank: "Estado de cuenta local",
          period_start: today,
          period_end: today,
          transactions: 0,
          loaded_at: nowIso,
          origin: "upload",
          status: "done",
        }));
        setSources((prev) =>
          prev
            ? { ...prev, items: [...added, ...prev.items] }
            : { items: added, watch_dir: "./bandeja", watching: true }
        );
      } else {
        await createRun(files);
        setSourcesReloadToken((n) => n + 1);
      }

      pushToast(
        "Archivos cargados",
        `${files.length} ${files.length === 1 ? "archivo listo" : "archivos listos"} en tu compu.`,
        "savings"
      );
    },
    [onUploadFiles, pushToast]
  );

  const forecastLinePoints: LinePoint[] = useMemo(() => {
    if (forecast && forecast.points.length > 0 && forecast.metric === forecastMetric) {
      return forecast.points.map((pt) => ({
        label: monthLabel(pt.period),
        actual: pt.actual !== null ? Number(pt.actual) : null,
        forecast: pt.forecast !== null ? Number(pt.forecast) : null,
        low: pt.low !== null ? Number(pt.low) : null,
        high: pt.high !== null ? Number(pt.high) : null,
      }));
    }
    if (trend && trend.points.length > 0) {
      return trend.points.map((pt) => ({
        label: monthLabel(pt.period),
        actual: Number(pt[forecastMetric]),
      }));
    }
    return [];
  }, [forecast, trend, forecastMetric]);

  const nextForecastPoint = useMemo(() => {
    if (!forecast) return null;
    return forecast.points.find((p) => p.forecast !== null) ?? null;
  }, [forecast]);

  const merchantColumns: TableColumn<MerchantAmount>[] = useMemo(
    () => [
      {
        key: "merchant",
        label: "Comercio",
        sortable: true,
        render: (row) => (
          <div className={styles.merchantCell}>
            <span className={styles.merchantName}>{row.merchant}</span>
            {row.variants.length > 0 && (
              <span className={styles.merchantVariants}>
                {row.variants.join(" · ")}
              </span>
            )}
          </div>
        ),
      },
      {
        key: "tx_count",
        label: "Movimientos",
        align: "right",
        mono: true,
        sortable: true,
      },
      {
        key: "amount",
        label: "Total",
        align: "right",
        mono: true,
        sortable: true,
        sortValue: (row) => Number(row.amount),
        render: (row) => {
          const refs = merchantTxRefs(periodTransactions, row.merchant, row.variants);
          return (
            <TraceLink
              txRefs={refs}
              transactions={allTransactions}
              align="end"
              title={`Cargos en ${row.merchant}`}
            >
              <Money amount={row.amount} size="sm" />
            </TraceLink>
          );
        },
      },
    ],
    [periodTransactions, allTransactions]
  );

  const handleTabChange = (tabId: string) => {
    const next: DineroTab = tabId === "fuentes" ? "fuentes" : "resumen";
    navigate({ section: "dinero", tab: next === "resumen" ? null : next });
  };

  const tabItems = [
    { id: "resumen", label: "Resumen" },
    { id: "fuentes", label: "Fuentes", count: sources?.items.length },
  ];

  const isResumenEmpty =
    noDataPeriod ||
    (summary !== null &&
      Number(summary.income) === 0 &&
      Number(summary.expenses) === 0 &&
      summary.by_category.length === 0);

  const screenRef = useRef<HTMLElement>(null);

  useGSAP(
    () => {
      const root = screenRef.current;
      if (!root || typeof window === "undefined" || typeof window.matchMedia !== "function") return;
      const mm = gsap.matchMedia();
      mm.add("(prefers-reduced-motion: no-preference)", () => {
        const heroEls = root.querySelectorAll("[data-dinero-hero]");
        if (heroEls.length > 0) {
          gsap.from(heroEls, {
            opacity: 0,
            y: 12,
            duration: 0.4,
            stagger: 0.045,
            ease: "power3.out",
            clearProps: "transform,opacity",
          });
        }
      });
      return () => mm.revert();
    },
    { scope: screenRef }
  );

  useGSAP(
    () => {
      const root = screenRef.current;
      if (
        !root ||
        activeTab !== "resumen" ||
        loadingResumen ||
        !summary ||
        typeof window === "undefined" ||
        typeof window.matchMedia !== "function"
      ) {
        return;
      }
      const mm = gsap.matchMedia();
      mm.add("(prefers-reduced-motion: no-preference)", () => {
        const kpis = root.querySelectorAll("[data-dinero-kpi]");
        if (kpis.length > 0) {
          gsap.from(kpis, {
            opacity: 0,
            y: 12,
            duration: 0.38,
            stagger: 0.045,
            ease: "power3.out",
            clearProps: "transform,opacity",
          });
        }
      });
      return () => mm.revert();
    },
    { scope: screenRef, dependencies: [activeTab, loadingResumen, summary?.period.kind, summary?.period.ref] }
  );

  return (
    <section
      ref={screenRef}
      className={styles.screen}
      aria-labelledby="dinero-title"
      data-screen="dinero"
    >
      <header className={styles.header}>
        <div className={styles.headerTitles}>
          <div className={styles.headerEyebrow} data-dinero-hero>
            <span className={styles.sectionIndex} aria-hidden="true">
              02
            </span>
            <span className={styles.eyebrowText}>
              DINERO · PANORAMA FINANCIERO
            </span>
          </div>
          <h2 id="dinero-title" className={styles.title} data-dinero-hero>
            Dinero
          </h2>
          <p className={styles.subtitle} data-dinero-hero>
            Ingresos, gastos, categorías aprendibles, pronóstico y fuentes ·{" "}
            <strong>{shortPeriodLabel(period)}</strong>
          </p>
        </div>
        <div className={styles.headerMeta} data-dinero-hero>
          <Badge tone="neutral" size="sm">
            {shortPeriodLabel(period)}
          </Badge>
        </div>
      </header>

      <Tabs
        items={tabItems}
        value={activeTab}
        onChange={handleTabChange}
        ariaLabel="Vistas de Dinero"
      />

      {activeTab === "fuentes" ? (
        <FuentesTab
          sources={sources}
          loading={loadingSources}
          error={sourcesError}
          onRetry={() => setSourcesReloadToken((n) => n + 1)}
          onFilesAccepted={handleFilesAccepted}
        />
      ) : loadingResumen ? (
        <div className={styles.loadingWrap}>
          <div className={styles.loadingBanner}>
            <AgentPresence
              state="working"
              size={24}
              label="Analizando tus movimientos…"
              detail={`Calculando ingresos, categorías y pronóstico para ${shortPeriodLabel(period)}`}
            />
          </div>
          <div className={styles.skeletonGrid}>
            <Skeleton variant="kpi" />
            <Skeleton variant="kpi" />
            <Skeleton variant="kpi" />
            <Skeleton variant="kpi" />
          </div>
          <div className={styles.skeletonTwoCol}>
            <Skeleton variant="block" height={240} />
            <Skeleton variant="block" height={240} />
          </div>
        </div>
      ) : resumenError ? (
        <ErrorState
          title="No pudimos cargar tu resumen de dinero"
          message={resumenError}
          onRetry={() => setReloadToken((n) => n + 1)}
        />
      ) : isResumenEmpty || !summary ? (
        <EmptyState
          title={`Sin movimientos en ${shortPeriodLabel(period)}`}
          description="Sube un estado de cuenta en Fuentes o cámbiate a un periodo que ya tenga movimientos cargados."
          action={
            <Button
              variant="primary"
              onClick={() => navigate({ section: "dinero", tab: "fuentes" })}
            >
              Ir a Fuentes
            </Button>
          }
          secondaryAction={
            <Button
              variant="secondary"
              onClick={() => setPeriod({ kind: "month", ref: "2026-11" })}
            >
              Ver noviembre 2026
            </Button>
          }
        />
      ) : (
        <div className={styles.sectionsStack}>
          {/* KPIs + Summary Explain */}
          <div className={styles.kpiSection}>
            <div className={styles.kpiGrid}>
              <div className={styles.kpiCardWrap} data-dinero-kpi>
                <KPI
                  className={styles.kpiInner}
                  label="Ingresos"
                  value={summary.income}
                  format="money"
                  tone="savings"
                  delta={
                    deltas.incomeDeltaPct !== null
                      ? formatPercent(deltas.incomeDeltaPct, true)
                      : undefined
                  }
                  deltaTone={
                    deltas.incomeDeltaPct !== null && deltas.incomeDeltaPct >= 0
                      ? "savings"
                      : "attention"
                  }
                  deltaLabel={deltas.comparisonLabel ?? shortPeriodLabel(summary.period)}
                />
                <div className={styles.kpiTraceRow}>
                  <span className={styles.kpiTraceLabel}>Respaldo</span>
                  <TraceLink
                    txRefs={incomeRefs}
                    transactions={allTransactions}
                    title={`Ingresos · ${shortPeriodLabel(summary.period)}`}
                  >
                    <Money amount={summary.income} size="sm" tone="savings" />
                  </TraceLink>
                </div>
              </div>

              <div className={styles.kpiCardWrap} data-dinero-kpi>
                <KPI
                  className={styles.kpiInner}
                  label="Gastos"
                  value={summary.expenses}
                  format="money"
                  tone="default"
                  delta={
                    deltas.expensesDeltaPct !== null
                      ? formatPercent(deltas.expensesDeltaPct, true)
                      : undefined
                  }
                  deltaTone={
                    deltas.expensesDeltaPct !== null && deltas.expensesDeltaPct > 0
                      ? "attention"
                      : "savings"
                  }
                  deltaLabel={deltas.comparisonLabel ?? shortPeriodLabel(summary.period)}
                />
                <div className={styles.kpiTraceRow}>
                  <span className={styles.kpiTraceLabel}>Respaldo</span>
                  <TraceLink
                    txRefs={expenseRefs}
                    transactions={allTransactions}
                    title={`Gastos · ${shortPeriodLabel(summary.period)}`}
                  >
                    <Money amount={summary.expenses} size="sm" />
                  </TraceLink>
                </div>
              </div>

              <div className={styles.kpiCardWrap} data-dinero-kpi>
                <KPI
                  className={styles.kpiInner}
                  label="Balance"
                  value={summary.balance}
                  format="money"
                  tone={Number(summary.balance) >= 0 ? "savings" : "danger"}
                  delta={
                    deltas.balanceDeltaPct !== null
                      ? formatPercent(deltas.balanceDeltaPct, true)
                      : undefined
                  }
                  deltaTone={
                    deltas.balanceDeltaPct !== null && deltas.balanceDeltaPct >= 0
                      ? "savings"
                      : "danger"
                  }
                  deltaLabel={deltas.comparisonLabel ?? shortPeriodLabel(summary.period)}
                />
                <div className={styles.kpiTraceRow}>
                  <span className={styles.kpiTraceLabel}>Respaldo</span>
                  <TraceLink
                    txRefs={balanceRefs}
                    transactions={allTransactions}
                    title={`Movimientos · ${shortPeriodLabel(summary.period)}`}
                  >
                    <Money
                      amount={summary.balance}
                      size="sm"
                      tone={Number(summary.balance) >= 0 ? "savings" : "danger"}
                    />
                  </TraceLink>
                </div>
              </div>

              <div className={styles.kpiCardWrap} data-dinero-kpi>
                <KPI
                  className={styles.kpiInner}
                  label="Tasa de ahorro"
                  value={formatPercent(summary.savings_rate)}
                  tone={summary.savings_rate >= 0.2 ? "savings" : "attention"}
                  delta={
                    deltas.balanceDeltaPct !== null
                      ? `${formatPercent(deltas.balanceDeltaPct, true)} balance`
                      : `${summary.by_category.length} categorías`
                  }
                  deltaTone={summary.savings_rate >= 0.2 ? "savings" : "neutral"}
                  deltaLabel={deltas.comparisonLabel ?? "sobre ingresos"}
                />
                <div className={styles.kpiTraceRow}>
                  <span className={styles.kpiTraceLabel}>Base</span>
                  <TraceLink
                    txRefs={balanceRefs}
                    transactions={allTransactions}
                    align="end"
                    title="Movimientos usados en la tasa de ahorro"
                  >
                    <span className={styles.monoText}>
                      {formatPercent(summary.savings_rate)}
                    </span>
                  </TraceLink>
                </div>
              </div>
            </div>

            <Explain explain={summary.explain} compact />
          </div>

          {/* Categories Donut + Inline Correction */}
          <CategoriesSection
            categories={summary.by_category}
            periodTransactions={periodTransactions}
            allTransactions={allTransactions}
            onCorrectCategory={handleCorrectCategory}
          />

          {/* Trend 6 periods + Forecast with interval band & Top normalized merchants */}
          <div className={styles.twoCol}>
            <Card
              className={styles.panelCard}
              surface="glass"
              title="Tendencia y pronóstico"
              subtitle="6 periodos recientes con proyección Holt e intervalo del 80 %."
              headerAction={
                <div
                  className={styles.metricTabs}
                  role="group"
                  aria-label="Métrica de pronóstico"
                >
                  {FORECAST_METRICS.map((m) => (
                    <button
                      key={m.id}
                      type="button"
                      className={styles.metricBtn}
                      aria-pressed={forecastMetric === m.id}
                      onClick={() => setForecastMetric(m.id)}
                    >
                      {m.label}
                    </button>
                  ))}
                </div>
              }
            >
              <div className={styles.chartStack}>
                {nextForecastPoint && nextForecastPoint.forecast !== null && (
                  <div className={styles.forecastHeadline}>
                    <span>
                      Próximo mes ({formatMonthLabel(nextForecastPoint.period)}):
                    </span>
                    <TraceLink
                      txRefs={expenseRefs}
                      transactions={allTransactions}
                      align="end"
                      title="Movimientos base del pronóstico"
                    >
                      <Money
                        amount={nextForecastPoint.forecast}
                        size="sm"
                        tone="savings"
                      />
                    </TraceLink>
                  </div>
                )}

                <LineChart
                  points={forecastLinePoints}
                  height={230}
                  title="Tendencia de 6 periodos y pronóstico con banda"
                />

                {trend && trend.points.length > 0 && (
                  <BarChart
                    categories={trend.points.map((p) => monthLabel(p.period))}
                    series={[
                      {
                        name: "Ingresos",
                        values: trend.points.map((p) => Number(p.income)),
                        color: "var(--bond-savings)",
                      },
                      {
                        name: "Gastos",
                        values: trend.points.map((p) => Number(p.expenses)),
                        color: "var(--bond-attention)",
                      },
                    ]}
                    mode="grouped"
                    height={190}
                    title="Ingresos vs gastos por mes"
                  />
                )}

                {forecast && <Explain explain={forecast.explain} compact />}
                {trend && (
                  <Explain
                    explain={trend.explain}
                    label="¿Cómo calculé la tendencia?"
                    compact
                  />
                )}
              </div>
            </Card>

            <Card
              className={styles.panelCard}
              surface="glass"
              title="Top comercios normalizados"
              subtitle="Variantes del estado de cuenta agrupadas bajo un mismo comercio."
            >
              <Table
                columns={merchantColumns}
                rows={summary.top_merchants}
                rowKey={(row) => row.merchant}
                defaultSort={{ key: "amount", direction: "desc" }}
                caption="Principales comercios normalizados"
                emptyMessage="Sin comercios registrados en este periodo."
              />
            </Card>
          </div>

          {/* UpcomingCalendar & Projected Balance with lowest-margin day */}
          {upcoming && <UpcomingSection upcoming={upcoming} />}

          {/* Anomalies & Habits cards with Explain */}
          <InsightsSection
            anomalies={anomalies?.items ?? []}
            habits={habits?.items ?? []}
            allTransactions={allTransactions}
          />
        </div>
      )}

      {toasts.length > 0 && (
        <ToastStack>
          {toasts.map((toast) => (
            <Toast
              key={toast.id}
              title={toast.title}
              description={toast.description}
              tone={toast.tone}
              duration={5000}
              onClose={() => dismissToast(toast.id)}
            />
          ))}
        </ToastStack>
      )}
    </section>
  );
}

export default DineroScreen;
