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
  EmptyState,
  ErrorState,
  Skeleton,
  Toast,
} from "../../../components/ui";
import { navigate } from "../../../router";
import { AgentCard } from "./AgentCard";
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

  const handleSelectAgent = useCallback((agentId: AgentId) => {
    setSelectedAgentId((prev) => (prev === agentId ? null : agentId));
  }, []);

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

      <div className={styles.summaryBar}>
        <div className={styles.summaryStats}>
          <div className={styles.statItem}>
            <span className={styles.statLabel}>Equipo</span>
            <span className={styles.statValue}>
              {activeCount} activos · {pausedCount} pausados
            </span>
          </div>
          <span className={styles.statDivider} aria-hidden="true" />
          <div className={styles.statItem}>
            <span className={styles.statLabel}>Propios</span>
            <span className={styles.statValue}>{customCount}</span>
          </div>
          <span className={styles.statDivider} aria-hidden="true" />
          <div className={styles.statItem}>
            <span className={styles.statLabel}>Tokens del mes</span>
            <span className={styles.statValue}>
              {NUM_FMT.format(totalUsed)} / {NUM_FMT.format(totalBudget)}
            </span>
          </div>
        </div>
        <div className={styles.summaryActions}>
          <Button
            variant="ghost"
            size="sm"
            onClick={() => navigate({ section: "agentes", tab: "actividad" })}
          >
            Ver bitácora y repetición
          </Button>
          <Button
            variant="primary"
            size="sm"
            onClick={() => navigate({ section: "agentes", tab: "crear" })}
          >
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
          onSelectAgent={handleSelectAgent}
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

        <div className={styles.grid}>
          {visibleAgents.map((agent) => (
            <AgentCard
              key={agent.id}
              agent={agent}
              selected={selectedAgentId === agent.id}
              highlighted={activeEvent?.agentId === agent.id}
              onTogglePause={handleTogglePause}
              onSaveBudget={handleSaveBudget}
              onSelect={handleSelectAgent}
            />
          ))}
        </div>
      </section>
    </div>
  );
}

export default TeamTab;
