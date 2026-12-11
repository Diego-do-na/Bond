/**
 * Live agent panel event mapping (docs/agentes.md, "Eventos"):
 * started → agent activity begins; tool_call → named tool row; tool_result →
 * collapsible result row; coordinator decision → highlighted row and timeline;
 * error → alert row; coordinator finished → enable "Ver reporte".
 */
import { useMemo } from "react";
import type { StoreApi, UseBoundStore } from "zustand";
import type { AgentEvent, AgentName } from "../api/types";
import { AgentColumn } from "../components/AgentColumn";
import { DecisionTimeline } from "../components/DecisionTimeline";
import { AgentPresence } from "../components/AgentPresence";
import { Button, Card } from "../components/ui";
import {
  selectCoordinatorDecisions,
  useRunStore,
  type RunStore,
} from "../store/run";
import styles from "./AgentsLive.module.css";

const AGENTS: Exclude<AgentName, "privacy">[] = [
  "coordinator",
  "auditor",
  "negotiator",
  "builder",
];

function getAgentEvents(
  events: AgentEvent[],
  agent: Exclude<AgentName, "privacy">
): AgentEvent[] {
  return events.filter((event) => event.agent === agent);
}

function isAgentActive(events: AgentEvent[]): boolean {
  let active = false;
  for (const event of events) {
    if (event.type === "started" || event.type === "tool_call") active = true;
    if (
      event.type === "finished" ||
      event.type === "error" ||
      event.type === "decision"
    ) {
      active = false;
    }
  }
  return active;
}

function readUsage(events: AgentEvent[]): {
  tokens: number | null;
  cost: number | null;
} {
  let tokens = 0;
  let cost = 0;
  let foundTokens = false;
  let foundCost = false;

  for (const event of events) {
    const data = event.data ?? {};
    const usage =
      typeof data.usage === "object" && data.usage !== null
        ? (data.usage as Record<string, unknown>)
        : data;
    const inputTokens =
      typeof usage.input_tokens === "number" ? usage.input_tokens : 0;
    const outputTokens =
      typeof usage.output_tokens === "number" ? usage.output_tokens : 0;
    const cachedTokens =
      typeof usage.cached_tokens === "number" ? usage.cached_tokens : 0;
    if (
      inputTokens > 0 ||
      outputTokens > 0 ||
      cachedTokens > 0 ||
      typeof usage.total_tokens === "number"
    ) {
      tokens +=
        typeof usage.total_tokens === "number"
          ? usage.total_tokens
          : inputTokens + outputTokens + cachedTokens;
      foundTokens = true;
    }
    if (
      typeof data.estimated_usd === "number" &&
      Number.isFinite(data.estimated_usd)
    ) {
      cost += data.estimated_usd;
      foundCost = true;
    } else if (
      typeof usage.estimated_usd === "number" &&
      Number.isFinite(usage.estimated_usd)
    ) {
      cost += usage.estimated_usd;
      foundCost = true;
    }
  }

  return {
    tokens: foundTokens ? tokens : null,
    cost: foundCost ? cost : null,
  };
}

export interface AgentsLiveProps {
  /** Optional isolated Zustand store hook; defaults to the app run store. */
  store?: UseBoundStore<StoreApi<RunStore>>;
  /** Optional callback called with "Ver reporte". */
  onViewReport?: () => void;
}

export function AgentsLive({
  store = useRunStore,
  onViewReport,
}: AgentsLiveProps) {
  const events = store((state) => state.events);
  const status = store((state) => state.status);
  const goToStep = store((state) => state.goToStep);
  const decisions = useMemo(
    () => selectCoordinatorDecisions({ events }),
    [events]
  );
  const coordinatorFinished = events.some(
    (event) => event.agent === "coordinator" && event.type === "finished"
  );
  const usage = useMemo(() => readUsage(events), [events]);

  const viewReport = () => {
    goToStep("report");
    onViewReport?.();
  };

  return (
    <main className={styles.screen}>
      <header className={styles.header}>
        <div>
          <p className={styles.eyebrow}>Análisis en vivo</p>
          <h1>Agentes trabajando</h1>
          <p className={styles.subtitle}>
            El equipo revisa tus movimientos y prepara las mejores acciones.
          </p>
        </div>
        <AgentPresence
          state={coordinatorFinished || status === "completed" ? "done" : "working"}
          size={32}
          label={
            coordinatorFinished || status === "completed"
              ? "Análisis completo"
              : "En proceso"
          }
          detail={
            coordinatorFinished || status === "completed"
              ? "Nada se envía sin tu confirmación"
              : "El coordinador está decidiendo"
          }
        />
      </header>

      <Card padding="md" className={styles.usageCard}>
        <span className={styles.usageHeading}>Uso estimado del run</span>
        <div className={styles.usageValues}>
          <span>
            <strong>Tokens</strong>{" "}
            {usage.tokens === null ? "Sin datos" : usage.tokens.toLocaleString("es-MX")}
          </span>
          <span>
            <strong>Costo</strong>{" "}
            {usage.cost === null
              ? "Sin datos"
              : `$${usage.cost.toFixed(4)} USD`}
          </span>
        </div>
      </Card>

      <DecisionTimeline decisions={decisions} />

      <section className={styles.agentGrid} aria-label="Actividad por agente">
        {AGENTS.map((agent) => {
          const agentEvents = getAgentEvents(events, agent);
          return (
            <AgentColumn
              key={agent}
              agent={agent}
              events={agentEvents}
              active={isAgentActive(agentEvents)}
            />
          );
        })}
      </section>

      <div className={styles.actions}>
        <Button
          type="button"
          size="lg"
          fullWidth
          disabled={!coordinatorFinished}
          onClick={viewReport}
        >
          Ver reporte
        </Button>
      </div>
    </main>
  );
}
