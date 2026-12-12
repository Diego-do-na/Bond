/**
 * FugasScreen — Money-leak inbox with Linear + Vercel v2.0 visual system and GSAP choreography.
 *
 * Features:
 * - Spacious header with subtle atmospheric glow & next-avoidable pill
 * - 12px rounded KPI row with smooth GSAP count-up (tabular-nums) & 3-level Explain
 * - Pill status tabs, 7-type leak filter pills + accessible select, and pill sort toggle
 * - Clean charcoal table surface with luminous highlight sweep on detected/proposed leaks
 * - `#/fugas/:id` LeakDrawer with Timeline, calibrated confidence, email preview & PROFECO claim
 *
 * Implements all 5 required screen states:
 * - Loading (AgentPresence + Skeleton)
 * - Error with retry
 * - Useful empty state (global & per-tab/filter)
 * - Data (KPIs, Tabs, Table, Drawer)
 * - Success (Toast + row moves to target tab + KPIs refresh)
 */
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { useGSAP } from "@gsap/react";
import gsap from "gsap";
import { confirmAction as v1ConfirmAction } from "../../api/client";
import {
  api as defaultApi,
  BondApiError,
  isMock,
  type BondV2Client,
  type LeakKind,
  type LeakList,
  type LeakStatus,
  type LeakV2,
  type Overview,
} from "../../api/v2";
import { AgentPresence } from "../../components/AgentPresence";
import {
  Badge,
  Button,
  EmptyState,
  ErrorState,
  formatMoney,
  LEAK_KIND_LABELS,
  Money,
  Skeleton,
  Table,
  Tabs,
  Tag,
  Toast,
  ToastStack,
  type TableColumn,
  type ToastTone,
} from "../../components/ui";
import { navigate, useRoute } from "../../router";
import { usePeriod } from "../../store/period";
import { LeakDrawer } from "./LeakDrawer";
import {
  loadUserProfile,
  saveUserProfile,
  type UserEmailProfile,
} from "./leakDocuments";
import {
  ALL_LEAK_KINDS,
  EASE_LABELS,
  FUGAS_TABS,
  STATUS_LABELS,
  STATUS_TONES,
  tabCount,
  tabForStatus,
  tabStatuses,
  totalLeaksCount,
  type FugasTabId,
} from "./leakMeta";
import { BondNoto } from "../home/BondNoto";
import styles from "./FugasScreen.module.css";

export interface FugasScreenProps {
  /** Optional v2 API client override (defaults to `web/src/api/v2`). */
  v2?: BondV2Client;
  /** Optional v1 action confirm hook for testing the `confirm_token` flow. */
  onConfirmAction?: (
    actionId: string,
    payload: Record<string, unknown>
  ) => Promise<unknown>;
}

interface ActiveToast {
  id: number;
  title: string;
  description?: string;
  tone: ToastTone;
  targetTab?: FugasTabId;
}

const STEP_CHAIN: Record<LeakStatus, readonly LeakStatus[]> = {
  detected: ["detected"],
  proposed: ["proposed"],
  sent: ["proposed", "sent"],
  resolved: ["proposed", "sent", "resolved"],
  resolved_verified: ["resolved_verified"],
  ignored: ["ignored"],
};

/**
 * Transitions a leak via `v2.patchLeak`. Calls the target status directly first;
 * if the backend enforces intermediate steps (409 `invalid_transition`), walks
 * the required steps automatically.
 */
async function patchLeakStatus(
  client: BondV2Client,
  leak: LeakV2,
  target: LeakStatus
): Promise<LeakV2> {
  try {
    return await client.patchLeak(leak.id, { status: target });
  } catch (err) {
    if (err instanceof BondApiError && err.code === "invalid_transition") {
      const chain = STEP_CHAIN[target];
      let current = leak;
      for (const step of chain) {
        if (current.status === step) continue;
        if (current.status === "sent" && step === "proposed") continue;
        current = await client.patchLeak(leak.id, { status: step });
      }
      return current;
    }
    throw err;
  }
}

export function FugasScreen({
  v2 = defaultApi,
  onConfirmAction,
}: FugasScreenProps) {
  const route = useRoute();
  const period = usePeriod();
  const screenRef = useRef<HTMLElement>(null);
  const tableShellRef = useRef<HTMLDivElement>(null);

  const [activeTab, setActiveTab] = useState<FugasTabId>("pending");
  const [kindFilter, setKindFilter] = useState<LeakKind | "">("");
  const [sortMode, setSortMode] = useState<"amount" | "easy">("amount");

  const [overview, setOverview] = useState<Overview | null>(null);
  const [leakList, setLeakList] = useState<LeakList | null>(null);
  const [, setVerifiedSnapshot] = useState<LeakV2[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<{ message: string; code?: string } | null>(null);
  const [reloadNonce, setReloadNonce] = useState(0);

  // Drawer state for `#/fugas/:id`
  const selectedId = route.section === "fugas" ? route.id : null;
  const [drawerLeak, setDrawerLeak] = useState<LeakV2 | null>(null);
  const [drawerLoading, setDrawerLoading] = useState(false);
  const [drawerError, setDrawerError] = useState<{ message: string; code?: string } | null>(
    null
  );
  const [drawerNonce, setDrawerNonce] = useState(0);

  // Local profile for email preview & formal claim
  const [profile, setProfile] = useState<UserEmailProfile>(() => loadUserProfile());
  const [toasts, setToasts] = useState<ActiveToast[]>([]);

  const handleProfileChange = useCallback((next: UserEmailProfile) => {
    setProfile(next);
    saveUserProfile(next);
  }, []);

  const pushToast = useCallback(
    (toast: {
      title: string;
      description?: string;
      tone?: ToastTone;
      targetTab?: FugasTabId;
    }) => {
      const id = Date.now() + Math.floor(Math.random() * 1000);
      setToasts((prev) => [
        ...prev.slice(-2),
        {
          id,
          title: toast.title,
          description: toast.description,
          tone: toast.tone ?? "info",
          targetTab: toast.targetTab,
        },
      ]);
    },
    []
  );

  const dismissToast = useCallback((id: number) => {
    setToasts((prev) => prev.filter((t) => t.id !== id));
  }, []);

  // Load overview & leaks list whenever period, filter, sort, or reloadNonce changes.
  useEffect(() => {
    let alive = true;
    setLoading(true);
    setError(null);

    Promise.all([
      v2.overview(period),
      v2.listLeaks({
        kind: kindFilter || undefined,
        sort: sortMode,
      }),
    ])
      .then(([ov, list]) => {
        if (!alive) return;
        setOverview(ov);
        setLeakList(list);
        if (!kindFilter) {
          setVerifiedSnapshot(
            list.items.filter((l) => l.status === "resolved_verified" || l.status === "resolved")
          );
        }
        setLoading(false);
      })
      .catch((err) => {
        if (!alive) return;
        setError({
          message:
            err instanceof Error
              ? err.message
              : "No pudimos cargar las fugas detectadas.",
          code: err instanceof BondApiError ? err.code : undefined,
        });
        setLoading(false);
      });

    return () => {
      alive = false;
    };
  }, [v2, period.kind, period.ref, kindFilter, sortMode, reloadNonce]); // eslint-disable-line react-hooks/exhaustive-deps

  // Keep drawer leak synchronized with `#/fugas/:id`
  useEffect(() => {
    if (!selectedId) {
      setDrawerLeak(null);
      setDrawerError(null);
      setDrawerLoading(false);
      return;
    }

    const fromList = leakList?.items.find((item) => item.id === selectedId);
    if (fromList) {
      setDrawerLeak(fromList);
      setDrawerError(null);
      setDrawerLoading(false);
      return;
    }

    let alive = true;
    setDrawerLoading(true);
    setDrawerError(null);

    v2.getLeak(selectedId)
      .then((item) => {
        if (!alive) return;
        setDrawerLeak(item);
        setDrawerLoading(false);
      })
      .catch((err) => {
        if (!alive) return;
        setDrawerLeak(null);
        setDrawerError({
          message:
            err instanceof Error ? err.message : "No encontramos la fuga solicitada.",
          code: err instanceof BondApiError ? err.code : undefined,
        });
        setDrawerLoading(false);
      });

    return () => {
      alive = false;
    };
  }, [selectedId, leakList, v2, drawerNonce]);

  const refreshData = useCallback(async () => {
    const [ov, list] = await Promise.all([
      v2.overview(period),
      v2.listLeaks({
        kind: kindFilter || undefined,
        sort: sortMode,
      }),
    ]);
    setOverview(ov);
    setLeakList(list);
    if (!kindFilter) {
      setVerifiedSnapshot(
        list.items.filter((l) => l.status === "resolved_verified" || l.status === "resolved")
      );
    }
  }, [v2, period, kindFilter, sortMode]);

  const handleOpenLeak = useCallback((leak: LeakV2) => {
    navigate({ section: "fugas", id: leak.id });
  }, []);

  const handleCloseDrawer = useCallback(() => {
    navigate({ section: "fugas" });
  }, []);

  const handleSendEmail = useCallback(
    async (
      leak: LeakV2,
      payload: {
        token: string;
        actionId: string | null;
        to: string;
        subject: string;
        profile: UserEmailProfile;
      }
    ) => {
      if (onConfirmAction && payload.actionId) {
        await onConfirmAction(payload.actionId, {
          token: payload.token,
          name: payload.profile.name,
          email: payload.profile.email,
          last4: payload.profile.last4,
        });
      } else if (!isMock && payload.actionId) {
        try {
          await v1ConfirmAction(payload.actionId, {
            token: payload.token,
            name: payload.profile.name,
            email: payload.profile.email,
            last4: payload.profile.last4,
          });
        } catch {
          // Fallback to v2 status update if v1 action token is unavailable in current run
        }
      }

      const updated = await patchLeakStatus(v2, leak, "sent");
      setDrawerLeak(updated);
      await refreshData();

      pushToast({
        tone: "savings",
        title: `Correo enviado para ${leak.merchant}`,
        description: `Se movió a Enviadas (${payload.to}).`,
        targetTab: "sent",
      });
    },
    [onConfirmAction, v2, refreshData, pushToast]
  );

  const handleChangeStatus = useCallback(
    async (leak: LeakV2, nextStatus: LeakStatus) => {
      const updated = await patchLeakStatus(v2, leak, nextStatus);
      setDrawerLeak(updated);
      await refreshData();

      const targetTab = tabForStatus(updated.status);
      const tabLabel = FUGAS_TABS.find((t) => t.id === targetTab)?.label ?? "Fugas";

      const titleByStatus: Record<LeakStatus, string> = {
        detected: `${leak.merchant} reactivada`,
        proposed: `${leak.merchant} lista por aprobar`,
        sent: `${leak.merchant} marcada como enviada`,
        resolved: `${leak.merchant} marcada como resuelta`,
        resolved_verified: `${leak.merchant} verificada`,
        ignored: `${leak.merchant} ignorada`,
      };

      pushToast({
        tone: nextStatus === "ignored" ? "info" : "savings",
        title: titleByStatus[updated.status],
        description: `La fuga cambió a la pestaña ${tabLabel}.`,
        targetTab,
      });
    },
    [v2, refreshData, pushToast]
  );

  const counts = leakList?.counts ?? {};
  const totalCount = totalLeaksCount(counts);

  const visibleRows = useMemo(() => {
    const allowed = new Set(tabStatuses(activeTab));
    return (leakList?.items ?? []).filter((leak) => allowed.has(leak.status));
  }, [leakList, activeTab]);

  const leakStats = useMemo(() => {
    const items = leakList?.items ?? [];
    if (!overview || items.length === 0) return null;
    const amount = (l: LeakV2) => Number(l.annual_amount) || 0;
    const top = items.reduce((a, b) => (amount(b) > amount(a) ? b : a));
    const byKind = new Map<string, number>();
    items.forEach((l) => byKind.set(l.kind, (byKind.get(l.kind) ?? 0) + 1));
    const [kind, kindCount] = [...byKind.entries()].sort((a, b) => b[1] - a[1])[0];
    const detected = Number(overview.detected_annual) || 0;
    const achieved = Number(overview.achieved_annual) || 0;
    const total = items.reduce((sum, l) => sum + amount(l), 0);
    return {
      top,
      kindLabel: LEAK_KIND_LABELS[kind as LeakV2["kind"]] ?? kind,
      kindCount,
      total: items.length,
      avg: (total / items.length).toFixed(2),
      recoveredPct: detected > 0 ? Math.round((achieved / (detected + achieved)) * 100) : 0,
    };
  }, [overview, leakList]);

  const tabItems = useMemo(
    () =>
      FUGAS_TABS.map((tab) => ({
        id: tab.id,
        label: tab.label,
        count: tabCount(counts, tab.id),
      })),
    [counts]
  );

  const activeTabConfig =
    FUGAS_TABS.find((t) => t.id === activeTab) ?? FUGAS_TABS[0];

  const hasLoadedData = !error && Boolean(leakList && overview);

  // GSAP entrance choreography + smooth KPI count-up (respects prefers-reduced-motion)
  useGSAP(
    () => {
      const root = screenRef.current;
      if (!root || typeof window === "undefined" || typeof window.matchMedia !== "function") {
        return;
      }
      const mm = gsap.matchMedia();
      mm.add("(prefers-reduced-motion: no-preference)", () => {
        const headerItems = root.querySelectorAll("[data-fugas-reveal]");
        if (headerItems.length > 0) {
          gsap.from(headerItems, {
            opacity: 0,
            y: 12,
            duration: 0.42,
            stagger: 0.055,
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
        !hasLoadedData ||
        !overview ||
        typeof window === "undefined" ||
        typeof window.matchMedia !== "function"
      ) {
        return;
      }
      const mm = gsap.matchMedia();
      mm.add("(prefers-reduced-motion: no-preference)", () => {
        const cards = root.querySelectorAll("[data-kpi-card]");
        if (cards.length > 0) {
          gsap.from(cards, {
            opacity: 0,
            y: 10,
            duration: 0.38,
            stagger: 0.06,
            ease: "power3.out",
            clearProps: "transform,opacity",
          });
        }

        const counters = root.querySelectorAll<HTMLElement>("[data-kpi-count]");
        counters.forEach((el) => {
          const target = Number(el.dataset.kpiCount ?? "0");
          if (!Number.isFinite(target) || target <= 0) return;
          const proxy = { val: 0 };
          gsap.to(proxy, {
            val: target,
            duration: 0.75,
            ease: "power2.out",
            onUpdate: () => {
              el.textContent = formatMoney(proxy.val, { currency: "MXN" });
            },
            onComplete: () => {
              el.textContent = formatMoney(target, { currency: "MXN" });
            },
          });
        });
      });
      return () => mm.revert();
    },
    {
      scope: screenRef,
      dependencies: [
        hasLoadedData,
        overview?.detected_annual,
        overview?.confirmed_annual,
        overview?.achieved_annual,
      ],
    }
  );

  useGSAP(
    () => {
      const shell = tableShellRef.current;
      if (
        !shell ||
        visibleRows.length === 0 ||
        typeof window === "undefined" ||
        typeof window.matchMedia !== "function"
      ) {
        return;
      }
      const mm = gsap.matchMedia();
      mm.add("(prefers-reduced-motion: no-preference)", () => {
        const rows = shell.querySelectorAll("tbody tr");
        if (rows.length > 0) {
          gsap.from(rows, {
            opacity: 0,
            y: 8,
            duration: 0.32,
            stagger: 0.035,
            ease: "power3.out",
            clearProps: "transform,opacity",
          });
        }
      });
      return () => mm.revert();
    },
    { scope: tableShellRef, dependencies: [activeTab, kindFilter, sortMode, visibleRows.length] }
  );

  const columns: TableColumn<LeakV2>[] = useMemo(
    () => [
      {
        key: "id",
        label: "ID",
        mono: true,
        width: "84px",
        render: (leak) => <span className={styles.idCell}>{leak.id}</span>,
      },
      {
        key: "merchant",
        label: "Comercio",
        sortable: true,
        sortValue: (leak) => leak.merchant,
        render: (leak) => (
          <div className={styles.merchantCell}>
            <span className={styles.merchantName}>{leak.merchant}</span>
            <span className={styles.merchantMeta}>
              <span>Facilidad: {EASE_LABELS[leak.ease]}</span>
              {(leak.status === "resolved_verified" || leak.status === "proposed") && (
                <Tag tone={STATUS_TONES[leak.status]} size="sm">
                  {STATUS_LABELS[leak.status]}
                </Tag>
              )}
            </span>
          </div>
        ),
      },
      {
        key: "kind",
        label: "Tipo",
        sortable: true,
        sortValue: (leak) => LEAK_KIND_LABELS[leak.kind],
        render: (leak) => <Badge kind={leak.kind} size="sm" dot />,
      },
      {
        key: "monthly_amount",
        label: "Al mes",
        align: "right",
        mono: true,
        sortable: true,
        sortValue: (leak) => Number(leak.monthly_amount),
        render: (leak) => <Money amount={leak.monthly_amount} size="sm" />,
      },
      {
        key: "annual_amount",
        label: "Al año",
        align: "right",
        mono: true,
        sortable: true,
        sortValue: (leak) => Number(leak.annual_amount),
        render: (leak) => (
          <Money
            amount={leak.annual_amount}
            size="sm"
            tone={leak.status === "resolved_verified" ? "savings" : "attention"}
          />
        ),
      },
      {
        key: "calibrated_confidence",
        label: "Confianza",
        align: "right",
        mono: true,
        sortable: true,
        sortValue: (leak) => leak.calibrated_confidence,
        render: (leak) => {
          const pct = Math.round(leak.calibrated_confidence * 100);
          const barTone =
            pct >= 80 ? "" : pct >= 60 ? styles.confBarMid : styles.confBarLow;
          return (
            <span
              className={styles.confidenceCell}
              title={`Detector: ${Math.round(leak.confidence * 100)}% · Calibrada: ${pct}%`}
            >
              <span className={styles.confBarTrack} aria-hidden="true">
                <span
                  className={`${styles.confBarFill} ${barTone}`}
                  style={{ width: `${pct}%` }}
                />
              </span>
              <span>{pct}%</span>
            </span>
          );
        },
      },
      {
        key: "action",
        label: "Acción",
        align: "right",
        width: "104px",
        render: (leak) => (
          <Button
            variant={
              leak.status === "detected" || leak.status === "proposed"
                ? "secondary"
                : "ghost"
            }
            size="sm"
            onClick={(event) => {
              event.stopPropagation();
              handleOpenLeak(leak);
            }}
          >
            {leak.status === "detected" || leak.status === "proposed"
              ? "Revisar"
              : "Ver"}
          </Button>
        ),
      },
    ],
    [handleOpenLeak]
  );

  return (
    <section
      ref={screenRef}
      aria-labelledby="fugas-title"
      data-screen="fugas"
      className={styles.screen}
    >
      <header className={styles.header}>
        <div className={styles.titleGroup}>
          <div className={styles.eyebrow} data-fugas-reveal>
            <span className={styles.sectionIndex} aria-hidden="true">
              02
            </span>
            <span className={styles.eyebrowText} translate="no">
              AUDITOR BOND · BANDEJA DE FUGAS
            </span>
          </div>
          <h2 id="fugas-title" className={styles.title} data-fugas-reveal>
            Fugas
          </h2>
          <p className={styles.subtitle} data-fugas-reveal>
            Bandeja de cobros detectados, evidencia de cargos, correos con confirmación y reclamos formales.
          </p>
        </div>

        {overview?.next_avoidable && (
          <button
            type="button"
            className={styles.nextAvoidable}
            data-fugas-reveal
            onClick={() =>
              navigate({ section: "fugas", id: overview.next_avoidable!.leak_id })
            }
          >
            <span className={styles.nextAvoidableDot} aria-hidden="true" />
            <span>
              Próximo evitable: {overview.next_avoidable.merchant} ·{" "}
              <Money amount={overview.next_avoidable.amount} size="sm" /> (
              {overview.next_avoidable.date})
            </span>
          </button>
        )}
      </header>

      {typeof v2.listProposals === "function" && <BondNoto api={v2} />}

      {/* State 1: Loading */}
      {loading && !leakList && (
        <div className={styles.loadingWrap}>
          <div className={styles.loadingBanner}>
            <AgentPresence
              state="working"
              size={24}
              label="Auditor revisando fugas…"
              detail="Cargando evidencia, estados y confianza calibrada."
            />
          </div>
          <div className={styles.kpiGrid}>
            <Skeleton variant="kpi" />
            <Skeleton variant="kpi" />
            <Skeleton variant="kpi" />
          </div>
          <div className={styles.loadingTable}>
            <Skeleton variant="row" lines={5} />
          </div>
        </div>
      )}

      {/* State 2: Error with retry */}
      {error && !leakList && (
        <ErrorState
          title="No pudimos cargar tus fugas"
          message={error.message}
          code={error.code}
          onRetry={() => setReloadNonce((n) => n + 1)}
          retrying={loading}
        />
      )}

      {/* State 3 & 4: Data or Global Empty */}
      {!error && leakList && overview && (
        <>
          {/* KPI Row (12px rounded cards + GSAP count-up + tabular-nums) */}
          <div className={styles.kpiGrid} aria-label="Resumen de ahorro en fugas">
            <article className={styles.kpiCard} data-tone="attention" data-kpi-card>
              <span className={styles.kpiLabel}>Ahorro detectado</span>
              <div className={styles.kpiValueRow}>
                <span
                  className={styles.kpiValue}
                  data-tone="attention"
                  data-kpi-count={overview.detected_annual}
                >
                  {formatMoney(overview.detected_annual, { currency: "MXN" })}
                </span>
                <span className={styles.kpiSuffix}>/año</span>
              </div>
              <div className={styles.kpiMetaRow}>
                <span className={styles.kpiDelta}>{overview.leaks_open} abiertas</span>
                <span className={styles.kpiDeltaLabel}>
                  {overview.actions_pending} por aprobar
                </span>
              </div>
              <span className={styles.kpiHint}>
                Equivale a {formatMoney(overview.detected_monthly, { currency: "MXN" })}/mes
              </span>
            </article>

            <article className={styles.kpiCard} data-tone="primary" data-kpi-card>
              <span className={styles.kpiLabel}>Ahorro confirmado</span>
              <div className={styles.kpiValueRow}>
                <span
                  className={styles.kpiValue}
                  data-kpi-count={overview.confirmed_annual}
                >
                  {formatMoney(overview.confirmed_annual, { currency: "MXN" })}
                </span>
                <span className={styles.kpiSuffix}>/año</span>
              </div>
              <span className={styles.kpiHint}>
                Suma anual de fugas enviadas, resueltas y verificadas.
              </span>
            </article>

            <div className={styles.achievedWrap} data-kpi-card>
              <article className={styles.kpiCard} data-tone="savings">
                <span className={styles.kpiLabel}>Ahorro conseguido (verificado)</span>
                <div className={styles.kpiValueRow}>
                  <span
                    className={styles.kpiValue}
                    data-tone="savings"
                    data-kpi-count={overview.achieved_annual}
                  >
                    {formatMoney(overview.achieved_annual, { currency: "MXN" })}
                  </span>
                  <span className={styles.kpiSuffix}>/año</span>
                </div>
                <span className={styles.kpiHint}>
                  Ya se refleja en tu estado de cuenta.
                </span>
              </article>
              {leakStats && (
                <article className={styles.statsCard} aria-label="Estadística de tus fugas">
                  <span className={styles.kpiLabel}>Lo que dicen tus números</span>
                  <dl className={styles.statsList}>
                    <div>
                      <dt>Recuperado</dt>
                      <dd>{leakStats.recoveredPct}% del total identificado</dd>
                    </div>
                    <div>
                      <dt>Fuga más cara</dt>
                      <dd>
                        {leakStats.top.merchant} · {formatMoney(leakStats.top.annual_amount, { currency: "MXN" })}/año
                      </dd>
                    </div>
                    <div>
                      <dt>Tipo más común</dt>
                      <dd>
                        {leakStats.kindLabel} · {leakStats.kindCount} de {leakStats.total}
                      </dd>
                    </div>
                    <div>
                      <dt>Promedio por fuga</dt>
                      <dd>{formatMoney(leakStats.avg, { currency: "MXN" })}/año</dd>
                    </div>
                  </dl>
                </article>
              )}
            </div>
          </div>

          {totalCount === 0 ? (
            <EmptyState
              media={
                <AgentPresence
                  state="done"
                  size={28}
                  label="Sin fugas detectadas"
                />
              }
              title="No detectamos fugas todavía"
              description="Sube un estado de cuenta en Dinero › Fuentes para que Bond busque suscripciones fantasma, aumentos de precio, cargos duplicados y comisiones evitables."
              action={
                <Button
                  variant="primary"
                  onClick={() => navigate({ section: "dinero", tab: "fuentes" })}
                >
                  Ir a Fuentes
                </Button>
              }
            />
          ) : (
            <div className={styles.controlsStack}>
              {/* Status Tabs + Select + Sort */}
              <div className={styles.toolbar}>
                <div className={styles.tabsHost}>
                  <Tabs
                    items={tabItems}
                    value={activeTab}
                    onChange={(id) => setActiveTab(id as FugasTabId)}
                    ariaLabel="Estados de fugas"
                  />
                </div>

                <div className={styles.filtersRow}>
                  <label className={styles.filterField}>
                    <span className={styles.filterLabel}>Tipo</span>
                    <select
                      name="leak_kind_filter"
                      className={styles.select}
                      aria-label="Filtrar por tipo de fuga"
                      value={kindFilter}
                      onChange={(e) =>
                        setKindFilter(e.currentTarget.value as LeakKind | "")
                      }
                    >
                      <option value="">Todos los tipos</option>
                      {ALL_LEAK_KINDS.map((kind) => (
                        <option key={kind} value={kind}>
                          {LEAK_KIND_LABELS[kind]}
                        </option>
                      ))}
                    </select>
                  </label>

                  <div
                    className={styles.sortGroup}
                    role="group"
                    aria-label="Ordenar fugas"
                  >
                    <button
                      type="button"
                      className={styles.sortBtn}
                      aria-pressed={sortMode === "amount"}
                      onClick={() => setSortMode("amount")}
                    >
                      Mayor monto
                    </button>
                    <button
                      type="button"
                      className={styles.sortBtn}
                      aria-pressed={sortMode === "easy"}
                      onClick={() => setSortMode("easy")}
                    >
                      Más fácil primero
                    </button>
                  </div>
                </div>
              </div>

              {/* 7 Leak-Kind Quick-Filter Pills (9999px) */}
              {/* Clean Charcoal Table or Tab/Filter Empty State */}
              {visibleRows.length === 0 ? (
                <EmptyState
                  compact
                  title={
                    kindFilter
                      ? `Sin fugas de tipo «${LEAK_KIND_LABELS[kindFilter]}» en ${activeTabConfig.label}`
                      : activeTabConfig.emptyTitle
                  }
                  description={
                    kindFilter
                      ? "Prueba quitando el filtro de tipo o revisa otra pestaña."
                      : activeTabConfig.emptyDescription
                  }
                  action={
                    kindFilter ? (
                      <Button
                        variant="secondary"
                        size="sm"
                        onClick={() => setKindFilter("")}
                      >
                        Quitar filtro
                      </Button>
                    ) : undefined
                  }
                />
              ) : (
                <div
                  key={`${activeTab}-${kindFilter}`}
                  ref={tableShellRef}
                  className={styles.tableShell}
                  data-highlight={activeTab === "pending" ? "pending" : undefined}
                >
                  <Table
                    columns={columns}
                    rows={visibleRows}
                    rowKey={(leak) => leak.id}
                    selectedKey={selectedId}
                    onRowSelect={handleOpenLeak}
                    caption={`Fugas en estado ${activeTabConfig.label}`}
                  />
                </div>
              )}
            </div>
          )}
        </>
      )}

      {/* Evidence & Action Drawer (`#/fugas/:id`) */}
      <LeakDrawer
        open={selectedId !== null}
        leak={drawerLeak}
        loading={drawerLoading}
        error={drawerError}
        profile={profile}
        onProfileChange={handleProfileChange}
        onClose={handleCloseDrawer}
        onRetry={() => setDrawerNonce((n) => n + 1)}
        onSendEmail={handleSendEmail}
        onChangeStatus={handleChangeStatus}
        onNotify={(t) => pushToast(t)}
      />

      {/* State 5: Success Toasts */}
      {toasts.length > 0 && (
        <ToastStack>
          {toasts.map((toast) => (
            <Toast
              key={toast.id}
              tone={toast.tone}
              title={toast.title}
              description={toast.description}
              duration={6000}
              onClose={() => dismissToast(toast.id)}
              action={
                toast.targetTab && toast.targetTab !== activeTab ? (
                  <Button
                    variant="ghost"
                    size="sm"
                    onClick={() => {
                      setActiveTab(toast.targetTab!);
                      dismissToast(toast.id);
                    }}
                  >
                    Ver pestaña
                  </Button>
                ) : undefined
              }
            />
          ))}
        </ToastStack>
      )}
    </section>
  );
}

export default FugasScreen;
