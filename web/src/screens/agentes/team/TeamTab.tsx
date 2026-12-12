/**
 * TeamTab — Bond agent team overview: live SVG topology (`TeamMap`) +
 * per-agent cards with presence, role, status, tools, permissions, metrics,
 * last 3 decisions (with 3-level Explain), pause Toggle, and editable budget Meter.
 */
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { useGSAP } from "@gsap/react";
import gsap from "gsap";
import {
  api,
  type ActivityEntry,
  type AgentId,
  type AgentInfo,
  type BondV2Client,
} from "../../../api/v2";
import { AgentPresence } from "../../../components/AgentPresence";
import {
  Badge,
  Button,
  Drawer,
  EmptyState,
  formatMoney,
  ErrorState,
  Skeleton,
  Toast,
} from "../../../components/ui";
import { navigate } from "../../../router";
import { AgentCard } from "./AgentCard";
import { AgentProfile } from "./AgentProfile";
import { TeamMap, type TeamMapEventSignal } from "./TeamMap";
import styles from "./TeamTab.module.css";

export interface TeamTabProps {
  /** Optional API client override for deterministic tests. */
  client?: BondV2Client;
}

interface FeedbackState {
  tone: "savings" | "danger";
  title: string;
  description?: string;
}

const NUM_FMT = new Intl.NumberFormat("es-MX");

export function TeamTab({ client = api }: TeamTabProps) {
  const rootRef = useRef<HTMLDivElement>(null);
  const [agents, setAgents] = useState<AgentInfo[]>([]);
  const [recentEvents, setRecentEvents] = useState<ActivityEntry[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [selectedAgentId, setSelectedAgentId] = useState<AgentId | null>(null);
  const [openAgentId, setOpenAgentId] = useState<AgentId | null>(null);
  const [feedback, setFeedback] = useState<FeedbackState | null>(null);

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const [agentsRes, activityRes] = await Promise.all([
        client.listAgents(),
        client.agentActivity(undefined, 20).catch(() => ({ items: [] as ActivityEntry[] })),
      ]);
      setAgents(agentsRes.items);
      setRecentEvents(activityRes.items);
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "No pudimos consultar el equipo de agentes."
      );
    } finally {
      setLoading(false);
    }
  }, [client]);

  useEffect(() => {
    void load();
  }, [load]);

  const activeEvent: TeamMapEventSignal | null = useMemo(() => {
    const latest = recentEvents[0];
    if (!latest) return null;
    return {
      agentId: latest.agent,
      type: latest.type,
      message: latest.message,
      key: `${latest.ts}-${latest.agent}`,
    };
  }, [recentEvents]);

  const activeAgentIds = useMemo(() => {
    const set = new Set<AgentId>();
    for (const a of agents) {
      if (a.status === "working") set.add(a.id);
    }
    if (activeEvent) set.add(activeEvent.agentId);
    return set;
  }, [agents, activeEvent]);

  const handleTogglePause = useCallback(
    async (agent: AgentInfo, paused: boolean) => {
      setFeedback(null);
      try {
        const updated = await client.patchAgent(agent.id, { paused });
        setAgents((prev) => prev.map((item) => (item.id === updated.id ? updated : item)));
        setFeedback({
          tone: "savings",
          title: paused ? `${updated.name} pausado` : `${updated.name} reactivado`,
          description: paused
            ? "No participará en nuevos análisis hasta que lo reactives."
            : "Listo para colaborar en el próximo análisis.",
        });
      } catch (err) {
        setFeedback({
          tone: "danger",
          title: `No se pudo actualizar a ${agent.name}`,
          description: err instanceof Error ? err.message : "Intenta de nuevo.",
        });
      }
    },
    [client]
  );

  const handleSaveBudget = useCallback(
    async (agent: AgentInfo, budgetTokens: number) => {
      setFeedback(null);
      const updated = await client.patchAgent(agent.id, { budget_tokens: budgetTokens });
      setAgents((prev) => prev.map((item) => (item.id === updated.id ? updated : item)));
      setFeedback({
        tone: "savings",
        title: `Presupuesto de ${updated.name} actualizado`,
        description: `Nuevo límite mensual: ${NUM_FMT.format(updated.budget_tokens)} tokens.`,
      });
    },
    [client]
  );

  const isReady = !loading && !error && agents.length > 0;

  useGSAP(
    () => {
      const root = rootRef.current;
      if (!root || !isReady || typeof window === "undefined" || typeof window.matchMedia !== "function") {
        return;
      }
      const mm = gsap.matchMedia();
      mm.add("(prefers-reduced-motion: no-preference)", () => {
        const cards = root.querySelectorAll("[data-agent-card]");
        if (cards.length > 0) {
          gsap.from(cards, {
            opacity: 0,
            y: 10,
            duration: 0.38,
            stagger: 0.045,
            ease: "power3.out",
            clearProps: "transform,opacity",
          });
        }
      });
      return () => mm.revert();
    },
    { scope: rootRef, dependencies: [isReady] }
  );

  if (loading) {
    return (
      <div className={styles.loadingWrap} data-tab="equipo" data-state="loading">
        <div className={styles.loadingHeader}>
          <AgentPresence
            state="working"
            label="Coordinador"
            detail="Consultando el estado del equipo y sus presupuestos…"
          />
        </div>
        <div className={styles.skeletonFrame}>
          <Skeleton variant="block" height={280} />
        </div>
        <div className={styles.skeletonGrid}>
          <div className={styles.skeletonFrame}>
            <Skeleton variant="block" height={240} />
          </div>
          <div className={styles.skeletonFrame}>
            <Skeleton variant="block" height={240} />
          </div>
        </div>
      </div>
    );
  }

  if (error) {
    return (
      <div data-tab="equipo" data-state="error">
        <ErrorState
          title="No pudimos cargar el equipo de agentes"
          message={error}
          onRetry={load}
        />
      </div>
    );
  }

  if (agents.length === 0) {
    return (
      <div data-tab="equipo" data-state="empty">
        <EmptyState
          title="Aún no hay agentes activos"
          description="Sube un estado de cuenta o crea un agente propio para empezar a vigilar tus gastos en local."
          action={
            <Button
              variant="primary"
              onClick={() => navigate({ section: "agentes", tab: "crear" })}
            >
              Crear agente propio
            </Button>
          }
        />
      </div>
    );
  }

  const activeCount = agents.filter((a) => a.status !== "paused").length;
  const pausedCount = agents.filter((a) => a.status === "paused").length;
  const customCount = agents.filter((a) => !a.builtin).length;
  const totalUsed = agents.reduce((sum, a) => sum + a.used_tokens, 0);
  const totalBudget = agents.reduce((sum, a) => sum + a.budget_tokens, 0);
  const workingCount = agents.filter((a) => a.status === "working").length;
  const tokenPct = totalBudget > 0 ? Math.min(100, Math.round((totalUsed / totalBudget) * 100)) : 0;
  const totalDecisions = agents.reduce((sum, a) => sum + a.metrics.decisions, 0);
  const totalLeaks = agents.reduce((sum, a) => sum + a.metrics.leaks_found, 0);
  const totalDetected = agents.reduce((sum, a) => sum + (Number(a.metrics.money_detected) || 0), 0);
  const busiest = agents.reduce<AgentInfo | null>(
    (best, a) => (a.metrics.decisions > (best?.metrics.decisions ?? 0) ? a : best),
    null
  );
  const openAgent = agents.find((a) => a.id === openAgentId) ?? null;

  const visibleAgents = selectedAgentId
    ? agents.filter((a) => a.id === selectedAgentId)
    : agents;

  return (
    <div ref={rootRef} className={styles.root} data-tab="equipo" data-state="ready">
      {feedback && (
        <div className={styles.feedbackRow} aria-live="polite">
          <Toast
            tone={feedback.tone}
            title={feedback.title}
            description={feedback.description}
            onClose={() => setFeedback(null)}
          />
        </div>
      )}

      <div className={styles.dashStats}>
        <article className={styles.dashCard} data-tone="savings">
          <span className={styles.dashLabel}>Estado ahora</span>
          <span className={styles.dashValue}>{workingCount > 0 ? `${workingCount} trabajando` : "En espera"}</span>
          <span className={styles.dashSub}>
            {activeCount} activos · {pausedCount} pausados · {customCount} propios
          </span>
        </article>
        <article className={styles.dashCard} data-tone="neutral">
          <span className={styles.dashLabel}>Tokens del mes</span>
          <span className={styles.dashValue}>{NUM_FMT.format(totalUsed)}</span>
          <div className={styles.dashBar} aria-label={`${tokenPct}% del presupuesto`}>
            <i style={{ width: `${tokenPct}%` }} />
          </div>
          <span className={styles.dashSub}>
            {tokenPct}% de {NUM_FMT.format(totalBudget)}
          </span>
        </article>
        <article className={styles.dashCard} data-tone="neutral">
          <span className={styles.dashLabel}>Decisiones</span>
          <span className={styles.dashValue}>{NUM_FMT.format(totalDecisions)}</span>
          <span className={styles.dashSub}>{busiest ? `Más activo: ${busiest.name}` : "Sin actividad aún"}</span>
        </article>
        <article className={styles.dashCard} data-tone="attention">
          <span className={styles.dashLabel}>Dinero detectado</span>
          <span className={styles.dashValue}>{formatMoney(totalDetected.toFixed(2), { currency: "MXN" })}</span>
          <span className={styles.dashSub}>{NUM_FMT.format(totalLeaks)} fugas encontradas</span>
        </article>
        <div className={styles.dashActions}>
          <Button variant="ghost" size="sm" onClick={() => navigate({ section: "agentes", tab: "actividad" })}>
            Ver bitácora y repetición
          </Button>
          <Button variant="primary" size="sm" onClick={() => navigate({ section: "agentes", tab: "crear" })}>
            Crear agente propio
          </Button>
        </div>
      </div>

      <section className={styles.mapSection} aria-labelledby="team-map-heading">
        <div className={styles.sectionHeader}>
          <div className={styles.sectionHeadingGroup}>
            <div className={styles.sectionTitleRow}>
              <span className={styles.sectionIndex} aria-hidden="true">
                01
              </span>
              <h3 id="team-map-heading" className={styles.sectionTitle}>
                Mapa del equipo
              </h3>
            </div>
            <p className={styles.sectionSub}>
              Coordinador al centro, agentes de Bond alrededor y tus agentes propios en el anillo exterior.
            </p>
          </div>
          <span className={styles.sectionRule} aria-hidden="true" />
          {selectedAgentId && (
            <Button variant="ghost" size="sm" onClick={() => setSelectedAgentId(null)}>
              Mostrar todos ({agents.length})
            </Button>
          )}
        </div>

        <TeamMap
          agents={agents}
          activeEvent={activeEvent}
          activeAgentIds={activeAgentIds}
          selectedAgentId={selectedAgentId}
          onSelectAgent={(id) => setOpenAgentId(id)}
        />
      </section>

      <section className={styles.cardsSection} aria-labelledby="team-cards-heading">
        <div className={styles.sectionHeader}>
          <div className={styles.sectionHeadingGroup}>
            <div className={styles.sectionTitleRow}>
              <span className={styles.sectionIndex} aria-hidden="true">
                02
              </span>
              <h3 id="team-cards-heading" className={styles.sectionTitle}>
                Agentes ({visibleAgents.length})
              </h3>
            </div>
            <p className={styles.sectionSub}>
              Cada agente explica sus últimas decisiones y respeta su presupuesto mensual de tokens.
            </p>
          </div>
          <span className={styles.sectionRule} aria-hidden="true" />
          {selectedAgentId && <Badge tone="savings">Enfocado</Badge>}
        </div>

        <div className={styles.tiles}>
          {visibleAgents.map((agent) => {
            const pct = agent.budget_tokens > 0 ? Math.min(100, Math.round((agent.used_tokens / agent.budget_tokens) * 100)) : 0;
            return (
              <button
                key={agent.id}
                type="button"
                className={styles.tile}
                data-status={agent.status}
                data-highlighted={activeEvent?.agentId === agent.id || undefined}
                onClick={() => setOpenAgentId(agent.id)}
                aria-label={`Abrir ${agent.name}`}
              >
                <span className={styles.tileHead}>
                  <span className={styles.tileStatus} data-status={agent.status}>
                    {agent.status === "working" ? "Trabajando" : agent.status === "paused" ? "Pausado" : "En espera"}
                  </span>
                  <span className={styles.tileKind}>{agent.builtin ? "Bond" : "Propio"}</span>
                </span>
                <span className={styles.tileName}>{agent.name}</span>
                <span className={styles.tileRole}>{agent.role}</span>
                <span className={styles.tileStats}>
                  <span>
                    <b>{NUM_FMT.format(agent.metrics.decisions)}</b> decisiones
                  </span>
                  <span>
                    <b>{NUM_FMT.format(agent.metrics.leaks_found)}</b> fugas
                  </span>
                </span>
                <span className={styles.tileBar} aria-hidden="true">
                  <i style={{ width: `${pct}%` }} />
                </span>
                <span className={styles.tileFoot}>
                  {NUM_FMT.format(agent.used_tokens)} / {NUM_FMT.format(agent.budget_tokens)} tokens
                </span>
              </button>
            );
          })}
        </div>

        <Drawer
          open={openAgent !== null}
          onClose={() => setOpenAgentId(null)}
          title={openAgent?.name ?? "Agente"}
          subtitle={openAgent?.role}
          size="full"
          closeLabel="Cerrar agente"
        >
          {openAgent && <AgentProfile agent={openAgent} />}
          {openAgent && (
            <AgentCard
              agent={openAgent}
              selected={false}
              highlighted={activeEvent?.agentId === openAgent.id}
              onTogglePause={handleTogglePause}
              onSaveBudget={handleSaveBudget}
              onSelect={() => undefined}
            />
          )}
        </Drawer>
      </section>
    </div>
  );
}

export default TeamTab;
