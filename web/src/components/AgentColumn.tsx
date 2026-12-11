import type { AgentEvent, AgentName } from "../api/types";
import styles from "../screens/AgentsLive.module.css";

const AGENT_LABELS: Record<Exclude<AgentName, "privacy">, string> = {
  coordinator: "Coordinador",
  auditor: "Auditor",
  negotiator: "Negociador",
  builder: "Constructor",
};

const EVENT_META: Record<
  AgentEvent["type"],
  { icon: string; label: string }
> = {
  started: { icon: "▶", label: "Inició" },
  tool_call: { icon: "⚙", label: "Herramienta" },
  tool_result: { icon: "✓", label: "Resultado" },
  decision: { icon: "◆", label: "Decisión" },
  finished: { icon: "■", label: "Terminó" },
  error: { icon: "!", label: "Error" },
};

export interface AgentColumnProps {
  agent: Exclude<AgentName, "privacy">;
  events: AgentEvent[];
  active: boolean;
}

function eventText(event: AgentEvent): string {
  const tool =
    typeof event.data?.tool === "string" ? event.data.tool : undefined;
  if ((event.type === "tool_call" || event.type === "tool_result") && tool) {
    return `${tool}: ${event.message}`;
  }
  return event.message;
}

function EventRow({ event }: { event: AgentEvent }) {
  const meta = EVENT_META[event.type];

  return (
    <li
      className={`${styles.eventRow} ${event.type === "decision" ? styles.decisionRow : ""} ${event.type === "error" ? styles.errorRow : ""}`}
      data-event-type={event.type}
    >
      <span className={styles.eventIcon} aria-hidden="true">
        {meta.icon}
      </span>
      <div className={styles.eventContent}>
        <span className={styles.eventType}>{meta.label}</span>
        <p>{eventText(event)}</p>
        <time dateTime={event.ts}>
          {new Date(event.ts).toLocaleTimeString("es-MX", {
            hour: "2-digit",
            minute: "2-digit",
          })}
        </time>
      </div>
    </li>
  );
}

export function AgentColumn({ agent, events, active }: AgentColumnProps) {
  const toolResults = events.filter((event) => event.type === "tool_result");
  const visibleEvents = events.filter((event) => event.type !== "tool_result");

  return (
    <details className={styles.agentColumn} open>
      <summary className={styles.agentHeading}>
        <span>
          <span className={styles.agentName}>{AGENT_LABELS[agent]}</span>
          <span className={styles.eventCount}>
            {events.length} {events.length === 1 ? "evento" : "eventos"}
          </span>
        </span>
        {active && (
          <span className={styles.working} role="status">
            <span className={styles.workingDot} aria-hidden="true" />
            Trabajando
          </span>
        )}
      </summary>
      <ul className={styles.eventList} aria-label={`Eventos: ${AGENT_LABELS[agent]}`}>
        {visibleEvents.map((event, index) => (
          <EventRow key={`${event.ts}-${event.type}-${index}`} event={event} />
        ))}
        {toolResults.length > 0 && (
          <li className={styles.toolResultGroup}>
            <details>
              <summary>
                {toolResults.length}{" "}
                {toolResults.length === 1
                  ? "resultado de herramienta"
                  : "resultados de herramientas"}
              </summary>
              <ul className={styles.eventList}>
                {toolResults.map((event, index) => (
                  <EventRow
                    key={`${event.ts}-${event.type}-${index}`}
                    event={event}
                  />
                ))}
              </ul>
            </details>
          </li>
        )}
        {events.length === 0 && (
          <li className={styles.emptyColumn}>En espera de actividad…</li>
        )}
      </ul>
    </details>
  );
}
