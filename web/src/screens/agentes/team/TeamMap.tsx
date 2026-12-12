/**
 * TeamMap — SVG topology of the Bond agent team.
 *
 * Layout:
 * - Center: Coordinador (`coordinator`)
 * - Inner ring: Auditor, Negociador, Constructor, Consultor
 * - Outer ring: Custom user-created agents (`!builtin`)
 *
 * Event wiring:
 * - Pass `activeEvent` (`{ agentId, fromAgentId?, type?, message?, key? }`) to
 *   animate the connecting edge and pulse the target node.
 * - Pass `background` or replace `<TeamMapBackground />` to plug in a vgpu
 *   backdrop without touching the graph.
 */
import type { KeyboardEvent, ReactNode } from "react";
import type { ActivityEntry, AgentId, AgentInfo } from "../../../api/v2";
import { AgentField } from "../../../components/vgpu";
import { STATUS_LABELS } from "./explainHelpers";
import { TeamMapBackground } from "./TeamMapBackground";
import styles from "./TeamMap.module.css";

export interface TeamMapEventSignal {
  agentId: AgentId;
  /** Origin agent for the animated edge (defaults to "coordinator"). */
  fromAgentId?: AgentId;
  /** Event type controls pulse/edge tone. */
  type?: ActivityEntry["type"];
  /** One-line description shown in the map's event ticker. */
  message?: string;
  /** Optional unique key to restart pulse animations when the same agent fires twice. */
  key?: string | number;
}

export interface TeamMapProps {
  agents: readonly AgentInfo[];
  activeEvent?: TeamMapEventSignal | null;
  /** Agents visited so far (e.g. during Activity replay). */
  activeAgentIds?: ReadonlySet<AgentId>;
  selectedAgentId?: AgentId | null;
  onSelectAgent?: (agentId: AgentId) => void;
  /** Reserved backdrop slot for future vgpu work; defaults to `<TeamMapBackground />`. */
  background?: ReactNode;
  compact?: boolean;
  title?: string;
}

interface PositionedNode {
  agent: AgentInfo;
  x: number;
  y: number;
  ring: "center" | "inner" | "outer";
  radius: number;
}

const VIEW_W = 760;
const VIEW_H = 360;
const CX = VIEW_W / 2;
const CY = VIEW_H / 2;

const INNER_POSITIONS: Record<string, readonly [number, number]> = {
  auditor: [CX - 150, CY - 82],
  negotiator: [CX + 150, CY - 82],
  builder: [CX + 150, CY + 82],
  consultor: [CX - 150, CY + 82],
};

const MONOGRAMS: Record<string, string> = {
  coordinator: "CO",
  auditor: "AU",
  negotiator: "NE",
  builder: "CN",
  consultor: "CS",
};

function getMonogram(agent: AgentInfo): string {
  if (MONOGRAMS[agent.id]) return MONOGRAMS[agent.id];
  const words = agent.name.trim().split(/\s+/);
  if (words.length >= 2) return `${words[0][0]}${words[1][0]}`.toUpperCase();
  return agent.name.slice(0, 2).toUpperCase();
}

function layoutNodes(agents: readonly AgentInfo[]): PositionedNode[] {
  const nodes: PositionedNode[] = [];
  const outerAgents: AgentInfo[] = [];

  for (const agent of agents) {
    if (agent.id === "coordinator") {
      nodes.push({ agent, x: CX, y: CY, ring: "center", radius: 30 });
    } else if (INNER_POSITIONS[agent.id]) {
      const [x, y] = INNER_POSITIONS[agent.id];
      nodes.push({ agent, x, y, ring: "inner", radius: 24 });
    } else {
      outerAgents.push(agent);
    }
  }

  const count = outerAgents.length;
  const rx = 296;
  const ry = 128;
  outerAgents.forEach((agent, idx) => {
    // First custom agent sits on the right (0 rad), second on the left (pi), then evenly spaced
    const angle =
      count === 1
        ? 0
        : count === 2
          ? idx === 0
            ? 0
            : Math.PI
          : (idx / count) * Math.PI * 2;
    const x = Math.round(CX + Math.cos(angle) * rx);
    const y = Math.round(CY + Math.sin(angle) * ry);
    nodes.push({ agent, x, y, ring: "outer", radius: 22 });
  });

  return nodes;
}

function eventTone(type?: ActivityEntry["type"]): "savings" | "attention" | "danger" | "info" {
  if (type === "error") return "danger";
  if (type === "budget") return "attention";
  if (type === "tool_call" || type === "tool_result") return "info";
  return "savings";
}

export function TeamMap({
  agents,
  activeEvent = null,
  activeAgentIds,
  selectedAgentId = null,
  onSelectAgent,
  background,
  compact = false,
  title = "Mapa del equipo de agentes",
}: TeamMapProps) {
  const nodes = layoutNodes(agents);
  const centerNode = nodes.find((n) => n.ring === "center");
  const hasOuter = nodes.some((n) => n.ring === "outer");
  const tone = eventTone(activeEvent?.type);

  const activeTarget = activeEvent?.agentId ?? null;
  const activeSource = activeEvent?.fromAgentId ?? "coordinator";

  const handleKeyDown = (event: KeyboardEvent<SVGGElement>, agentId: AgentId) => {
    if (event.key === "Enter" || event.key === " ") {
      event.preventDefault();
      onSelectAgent?.(agentId);
    }
  };

  const activeAgentName = activeTarget
    ? (agents.find((a) => a.id === activeTarget)?.name ?? activeTarget)
    : null;

  return (
    <figure className={styles.wrap} data-testid="team-map">
      <div className={`${styles.stage} ${compact ? styles.stageCompact : ""}`}>
        {background ?? (
          <TeamMapBackground>
            <AgentField
              variant="backdrop"
              active={Boolean(activeEvent) || nodes.some((n) => n.agent.status === "working")}
              eventKey={activeEvent?.key ?? activeEvent?.agentId ?? null}
              tone={tone}
              fallback={<div className={styles.bgDefault} />}
            />
          </TeamMapBackground>
        )}

        <svg
          className={`${styles.svg} ${compact ? styles.svgCompact : ""}`}
          viewBox={`0 0 ${VIEW_W} ${VIEW_H}`}
          role="img"
          aria-label={title}
        >
          {/* Orbit guides */}
          <ellipse cx={CX} cy={CY} rx={165} ry={96} className={styles.orbitRing} />
          {hasOuter && (
            <>
              <ellipse
                cx={CX}
                cy={CY}
                rx={296}
                ry={128}
                className={`${styles.orbitRing} ${styles.orbitOuter}`}
              />
              <text x={CX} y={32} textAnchor="middle" className={styles.ringLabel}>
                Agentes propios
              </text>
            </>
          )}

          {/* Edges connecting coordinator to every other agent */}
          {centerNode &&
            nodes
              .filter((n) => n.ring !== "center")
              .map((node) => {
                const isDirectActive =
                  activeTarget === node.agent.id ||
                  (activeTarget === "coordinator" && activeSource === node.agent.id);
                const isCoordinatorPulse = activeTarget === "coordinator" && node.ring === "inner";
                const isVisited = activeAgentIds?.has(node.agent.id) ?? false;

                const edgeToneClass =
                  tone === "danger"
                    ? styles.edgeActiveDanger
                    : tone === "attention"
                      ? styles.edgeActiveAttention
                      : tone === "info"
                        ? styles.edgeActiveInfo
                        : "";

                const edgeClass = [
                  styles.edgeBase,
                  node.ring === "outer" ? styles.edgeCustom : "",
                  isVisited ? styles.edgeVisited : "",
                  isDirectActive || isCoordinatorPulse ? styles.edgeActive : "",
                  isDirectActive || isCoordinatorPulse ? edgeToneClass : "",
                ]
                  .filter(Boolean)
                  .join(" ");

                return (
                  <line
                    key={`edge-${node.agent.id}`}
                    x1={centerNode.x}
                    y1={centerNode.y}
                    x2={node.x}
                    y2={node.y}
                    className={edgeClass}
                    data-edge={node.agent.id}
                    data-active={isDirectActive || isCoordinatorPulse ? "true" : "false"}
                  />
                );
              })}

          {/* Agent nodes */}
          {nodes.map((node) => {
            const { agent, x, y, radius, ring } = node;
            const isSelected = selectedAgentId === agent.id;
            const isActive = activeTarget === agent.id;
            const isWorking = agent.status === "working";
            const isPaused = agent.status === "paused";

            const activeToneClass =
              tone === "danger"
                ? styles.nodeActiveDanger
                : tone === "attention"
                  ? styles.nodeActiveAttention
                  : tone === "info"
                    ? styles.nodeActiveInfo
                    : "";

            const pulseToneClass =
              tone === "danger"
                ? styles.pulseRingDanger
                : tone === "attention"
                  ? styles.pulseRingAttention
                  : tone === "info"
                    ? styles.pulseRingInfo
                    : "";

            const groupClass = [
              styles.nodeGroup,
              ring === "center" ? styles.nodeCenter : "",
              isWorking ? styles.nodeWorking : "",
              isPaused ? styles.nodePaused : "",
              isSelected ? styles.nodeSelected : "",
              isActive ? styles.nodeActive : "",
              isActive ? activeToneClass : "",
            ]
              .filter(Boolean)
              .join(" ");

            const dotClass = [
              styles.statusDot,
              isWorking ? styles.dotWorking : isPaused ? styles.dotPaused : styles.dotIdle,
            ].join(" ");

            const statusText = STATUS_LABELS[agent.status];

            return (
              <g
                key={agent.id}
                className={groupClass}
                role="button"
                tabIndex={0}
                aria-label={`${agent.name} · ${statusText}`}
                aria-pressed={isSelected}
                data-agent-node={agent.id}
                data-ring={ring}
                data-pulsing={isActive || isWorking ? "true" : "false"}
                onClick={() => onSelectAgent?.(agent.id)}
                onKeyDown={(e) => handleKeyDown(e, agent.id)}
              >
                {(isActive || isWorking) && (
                  <circle
                    key={`pulse-${agent.id}-${activeEvent?.key ?? "live"}`}
                    cx={x}
                    cy={y}
                    r={radius}
                    className={`${styles.pulseRing} ${isActive ? pulseToneClass : ""}`}
                  />
                )}
                <circle cx={x} cy={y} r={radius} className={styles.nodeOrb} />
                <text x={x} y={y} className={styles.nodeMonogram}>
                  {getMonogram(agent)}
                </text>
                <circle
                  cx={x + radius * 0.7}
                  cy={y - radius * 0.7}
                  r={5}
                  className={dotClass}
                />
                <text x={x} y={y + radius + 16} className={styles.nodeLabel}>
                  {agent.name}
                </text>
                <text x={x} y={y + radius + 29} className={styles.nodeSub}>
                  {ring === "outer" ? "Propio" : statusText}
                </text>
              </g>
            );
          })}
        </svg>
      </div>

      <figcaption className={styles.captionBar}>
        <div className={styles.ticker} aria-live="polite">
          <span
            className={`${styles.tickerDot} ${!activeEvent ? styles.tickerDotIdle : ""}`}
            aria-hidden="true"
          />
          <span className={styles.tickerText}>
            {activeEvent
              ? `${activeAgentName}: ${activeEvent.message ?? "Evento activo"}`
              : "Haz clic en un nodo para enfocar al agente."}
          </span>
        </div>
        <div className={styles.legend} aria-hidden="true">
          <span className={styles.legendItem}>
            <span className={styles.legendDot} style={{ background: "var(--bond-savings)" }} />
            Trabajando
          </span>
          <span className={styles.legendItem}>
            <span className={styles.legendDot} style={{ background: "var(--bond-info)" }} />
            En espera
          </span>
          <span className={styles.legendItem}>
            <span className={styles.legendDot} style={{ background: "var(--bond-text-muted)" }} />
            Pausado
          </span>
        </div>
      </figcaption>
    </figure>
  );
}

export { TeamMapBackground };
export default TeamMap;
