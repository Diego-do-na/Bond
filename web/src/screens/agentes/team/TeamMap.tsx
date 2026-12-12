/**
 * TeamMap — Protagonist live SVG node network of the Bond agent team.
 *
 * Layout:
 * - Center: Coordinador (`coordinator`)
 * - Inner ring: Auditor, Negociador, Constructor, Consultor
 * - Outer ring: Custom user-created agents (`!builtin`)
 *
 * Choreography (GSAP + MotionPathPlugin):
 * - Draws curved connecting paths and reveals nodes on mount.
 * - Sends luminous pulses (#50e3c2 cyan, #5e6ad2 lavender, #f5a623 amber) along edges.
 * - Radiates a radar halo around active/working agents.
 * - Respects `prefers-reduced-motion` via `gsap.matchMedia()` and provides an
 *   accessible Pausar/Reanudar button for the continuous loop (> 5 s).
 * - Preserves `<TeamMapBackground>` (`data-slot="team-map-background"`) for `AgentField`.
 */
import { useId, useMemo, useRef, useState, type KeyboardEvent, type ReactNode } from "react";
import { useGSAP } from "@gsap/react";
import gsap from "gsap";
import { MotionPathPlugin } from "gsap/MotionPathPlugin";
import type { ActivityEntry, AgentId, AgentInfo } from "../../../api/v2";
import { AgentField } from "../../../components/vgpu";
import { STATUS_LABELS } from "./explainHelpers";
import { TeamMapBackground } from "./TeamMapBackground";
import styles from "./TeamMap.module.css";

gsap.registerPlugin(MotionPathPlugin);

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

type PulseTone = "cyan" | "lavender" | "amber" | "danger";

interface EdgeGeometry {
  agentId: AgentId;
  d: string;
  ring: "inner" | "outer";
  baseTone: PulseTone;
  duration: number;
  delay: number;
}

const VIEW_W = 760;
const VIEW_H = 360;
const CX = VIEW_W / 2;
const CY = VIEW_H / 2;

const INNER_POSITIONS: Record<string, readonly [number, number]> = {
  auditor: [CX - 154, CY - 84],
  negotiator: [CX + 154, CY - 84],
  builder: [CX + 154, CY + 84],
  consultor: [CX - 154, CY + 84],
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

function pulseToneForAgent(agentId: AgentId, ring: "inner" | "outer"): PulseTone {
  if (agentId === "auditor") return "amber";
  if (agentId === "consultor") return "cyan";
  if (ring === "outer") return "cyan";
  return "lavender";
}

function pulseToneForEvent(tone: "savings" | "attention" | "danger" | "info"): PulseTone {
  if (tone === "danger") return "danger";
  if (tone === "attention") return "amber";
  if (tone === "info") return "cyan";
  return "lavender";
}

function buildCurvedEdge(x1: number, y1: number, x2: number, y2: number, bend: number): string {
  const mx = (x1 + x2) / 2;
  const my = (y1 + y2) / 2;
  const dx = x2 - x1;
  const dy = y2 - y1;
  const len = Math.hypot(dx, dy) || 1;
  const cx = Math.round(mx + (-dy / len) * bend);
  const cy = Math.round(my + (dx / len) * bend);
  return `M ${x1} ${y1} Q ${cx} ${cy} ${x2} ${y2}`;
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
  const rawId = useId();
  const uid = rawId.replace(/[^a-zA-Z0-9_-]/g, "");
  const containerRef = useRef<HTMLElement>(null);
  const loopTimelineRef = useRef<gsap.core.Timeline | null>(null);
  const [paused, setPaused] = useState(false);

  const nodes = useMemo(() => layoutNodes(agents), [agents]);
  const centerNode = nodes.find((n) => n.ring === "center");
  const hasOuter = nodes.some((n) => n.ring === "outer");
  const tone = eventTone(activeEvent?.type);

  const activeTarget = activeEvent?.agentId ?? null;
  const activeSource = activeEvent?.fromAgentId ?? "coordinator";
  const hasLiveActivity = Boolean(activeEvent) || nodes.some((n) => n.agent.status === "working");
  const activeAgentsCount = nodes.filter((n) => n.agent.status !== "paused").length;

  const edges: EdgeGeometry[] = useMemo(() => {
    if (!centerNode) return [];
    return nodes
      .filter((n): n is PositionedNode & { ring: "inner" | "outer" } => n.ring !== "center")
      .map((node, index) => {
        const bend = (index % 2 === 0 ? 1 : -1) * (node.ring === "outer" ? 22 : 16);
        return {
          agentId: node.agent.id,
          d: buildCurvedEdge(centerNode.x, centerNode.y, node.x, node.y, bend),
          ring: node.ring,
          baseTone: pulseToneForAgent(node.agent.id, node.ring),
          duration: node.ring === "outer" ? 2.5 : 1.9 + (index % 3) * 0.25,
          delay: index * 0.32,
        };
      });
  }, [centerNode, nodes]);

  const edgeSignature = useMemo(() => edges.map((e) => e.agentId).join(","), [edges]);
  const radarSignature = useMemo(
    () =>
      nodes
        .filter((n) => activeTarget === n.agent.id || n.agent.status === "working")
        .map((n) => n.agent.id)
        .join(","),
    [nodes, activeTarget]
  );

  // Intro draw-in + continuous MotionPath pulses + radar halo choreography
  useGSAP(
    () => {
      const root = containerRef.current;
      if (!root || typeof window === "undefined" || typeof window.matchMedia !== "function") return;

      const mm = gsap.matchMedia();
      mm.add("(prefers-reduced-motion: no-preference)", () => {
        const paths = root.querySelectorAll<SVGPathElement>("[data-edge-path]");

        paths.forEach((path) => {
          const length = typeof path.getTotalLength === "function" ? path.getTotalLength() : 190;
          gsap.set(path, { strokeDasharray: length, strokeDashoffset: length });
        });

        const intro = gsap.timeline({ defaults: { ease: "power3.out" } });
        intro
          .to(paths, {
            strokeDashoffset: 0,
            duration: 0.72,
            stagger: 0.055,
            clearProps: "strokeDasharray,strokeDashoffset",
          })
          .from(
            root.querySelectorAll("[data-agent-node]"),
            {
              opacity: 0,
              scale: 0.88,
              transformOrigin: "center center",
              duration: 0.42,
              stagger: 0.05,
              clearProps: "transform,opacity",
            },
            "-=0.48"
          );

        const loop = gsap.timeline({ repeat: -1 });
        edges.forEach((edge) => {
          const pulse = root.querySelector<SVGCircleElement>(`[data-pulse="${edge.agentId}"]`);
          const path = root.querySelector<SVGPathElement>(`[data-edge-path="${edge.agentId}"]`);
          if (!pulse || !path || typeof path.getTotalLength !== "function") return;

          loop.fromTo(
            pulse,
            { opacity: 0, scale: 0.65 },
            {
              opacity: 1,
              scale: 1,
              duration: edge.duration,
              ease: "none",
              motionPath: {
                path,
                align: path,
                alignOrigin: [0.5, 0.5],
              },
              repeat: -1,
              repeatDelay: 0.5,
            },
            edge.delay
          );
        });

        const radars = root.querySelectorAll<SVGCircleElement>("[data-radar]");
        if (radars.length > 0) {
          loop.fromTo(
            radars,
            { scale: 1, opacity: 0.75, transformOrigin: "center center" },
            {
              scale: 1.9,
              opacity: 0,
              duration: 1.65,
              ease: "power2.out",
              stagger: 0.2,
              repeat: -1,
              repeatDelay: 0.35,
            },
            0
          );
        }

        loop.timeScale(hasLiveActivity ? 1.8 : 1.0);
        if (paused) loop.pause();
        loopTimelineRef.current = loop;
      });

      return () => {
        loopTimelineRef.current = null;
        mm.revert();
      };
    },
    { scope: containerRef, dependencies: [edgeSignature, radarSignature] }
  );

  // Sync live speed & user pause state without re-running intro
  useGSAP(
    () => {
      const loop = loopTimelineRef.current;
      if (!loop) return;
      loop.timeScale(hasLiveActivity ? 1.8 : 1.0);
      if (paused) loop.pause();
      else loop.play();
    },
    { scope: containerRef, dependencies: [hasLiveActivity, paused] }
  );

  const handleKeyDown = (event: KeyboardEvent<SVGGElement>, agentId: AgentId) => {
    if (event.key === "Enter" || event.key === " ") {
      event.preventDefault();
      onSelectAgent?.(agentId);
    }
  };

  const activeAgentName = activeTarget
    ? (agents.find((a) => a.id === activeTarget)?.name ?? activeTarget)
    : null;

  const glowFilterId = `bond-team-glow-${uid}`;
  const edgeGradId = `bond-team-edge-grad-${uid}`;
  const amberGradId = `bond-team-amber-grad-${uid}`;
  const centerAuraId = `bond-team-center-aura-${uid}`;

  return (
    <figure
      ref={containerRef}
      className={styles.wrap}
      data-testid="team-map"
      data-live={hasLiveActivity || undefined}
      data-paused={paused || undefined}
    >
      <div className={`${styles.stage} ${compact ? styles.stageCompact : ""}`}>
        {background ?? (
          <TeamMapBackground>
            <AgentField
              variant="backdrop"
              active={hasLiveActivity}
              paused={paused}
              eventKey={activeEvent?.key ?? activeEvent?.agentId ?? null}
              tone={tone}
              fallback={<div className={styles.bgDefault} />}
            />
          </TeamMapBackground>
        )}

        <div className={styles.telemetryBar}>
          <div className={styles.telemetryStatus}>
            <span
              className={styles.telemetryDot}
              data-tone={activeEvent ? pulseToneForEvent(tone) : hasLiveActivity ? "amber" : "cyan"}
              aria-hidden="true"
            />
            <span className={styles.telemetryMeta}>
              {activeEvent
                ? `SEÑAL EN VIVO · ${activeAgentName?.toUpperCase()}`
                : `RED DE AGENTES · ${activeAgentsCount} ${activeAgentsCount === 1 ? "ACTIVO" : "ACTIVOS"}`}
            </span>
          </div>

          <button
            type="button"
            className={styles.motionToggle}
            onClick={() => setPaused((p) => !p)}
            aria-pressed={paused}
            aria-label={paused ? "Reanudar animación del mapa" : "Pausar animación del mapa"}
          >
            {paused ? "Reanudar pulso" : "Pausar pulso"}
          </button>
        </div>

        <svg
          className={`${styles.svg} ${compact ? styles.svgCompact : ""}`}
          viewBox={`0 0 ${VIEW_W} ${VIEW_H}`}
          role="img"
          aria-label={title}
        >
          <defs>
            <filter id={glowFilterId} x="-60%" y="-60%" width="220%" height="220%">
              <feGaussianBlur stdDeviation="2.6" result="blur" />
              <feMerge>
                <feMergeNode in="blur" />
                <feMergeNode in="SourceGraphic" />
              </feMerge>
            </filter>
            <linearGradient
              id={edgeGradId}
              gradientUnits="userSpaceOnUse"
              x1="84"
              y1={CY}
              x2="676"
              y2={CY}
            >
              <stop offset="0%" stopColor="#50e3c2" stopOpacity="0.65" />
              <stop offset="50%" stopColor="#5e6ad2" stopOpacity="0.85" />
              <stop offset="100%" stopColor="#50e3c2" stopOpacity="0.65" />
            </linearGradient>
            <linearGradient
              id={amberGradId}
              gradientUnits="userSpaceOnUse"
              x1="84"
              y1={CY}
              x2="676"
              y2={CY}
            >
              <stop offset="0%" stopColor="#f5a623" stopOpacity="0.85" />
              <stop offset="50%" stopColor="#ffc466" stopOpacity="0.9" />
              <stop offset="100%" stopColor="#5e6ad2" stopOpacity="0.6" />
            </linearGradient>
            <radialGradient
              id={centerAuraId}
              gradientUnits="userSpaceOnUse"
              cx={CX}
              cy={CY}
              r="96"
            >
              <stop offset="0%" stopColor="#5e6ad2" stopOpacity="0.22" />
              <stop offset="55%" stopColor="#50e3c2" stopOpacity="0.07" />
              <stop offset="100%" stopColor="#5e6ad2" stopOpacity="0" />
            </radialGradient>
          </defs>

          {/* Soft atmospheric aura behind coordinator */}
          <circle cx={CX} cy={CY} r={96} fill={`url(#${centerAuraId})`} aria-hidden="true" />

          {/* Orbit guides */}
          <ellipse cx={CX} cy={CY} rx={170} ry={98} className={styles.orbitRing} />
          {hasOuter && (
            <>
              <ellipse
                cx={CX}
                cy={CY}
                rx={296}
                ry={128}
                className={`${styles.orbitRing} ${styles.orbitOuter}`}
              />
              <text x={CX} y={28} textAnchor="middle" className={styles.ringLabel}>
                Agentes propios
              </text>
            </>
          )}

          {/* Curved edges connecting coordinator to every other agent */}
          <g>
            {edges.map((edge) => {
              const isDirectActive =
                activeTarget === edge.agentId ||
                (activeTarget === "coordinator" && activeSource === edge.agentId);
              const isCoordinatorPulse = activeTarget === "coordinator" && edge.ring === "inner";
              const isEdgeActive = isDirectActive || isCoordinatorPulse;
              const isVisited = activeAgentIds?.has(edge.agentId) ?? false;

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
                edge.ring === "outer" ? styles.edgeCustom : "",
                isVisited ? styles.edgeVisited : "",
                isEdgeActive ? styles.edgeActive : "",
                isEdgeActive ? edgeToneClass : "",
              ]
                .filter(Boolean)
                .join(" ");

              const strokeUrl =
                isEdgeActive && tone === "attention"
                  ? `url(#${amberGradId})`
                  : isEdgeActive && tone === "savings"
                    ? `url(#${edgeGradId})`
                    : isVisited && !isEdgeActive
                      ? `url(#${edgeGradId})`
                      : undefined;

              return (
                <path
                  key={`edge-${edge.agentId}`}
                  d={edge.d}
                  fill="none"
                  className={edgeClass}
                  style={strokeUrl ? { stroke: strokeUrl } : undefined}
                  data-edge={edge.agentId}
                  data-edge-path={edge.agentId}
                  data-active={isEdgeActive ? "true" : "false"}
                />
              );
            })}
          </g>

          {/* Traveling luminous pulses along edges */}
          <g aria-hidden="true" filter={`url(#${glowFilterId})`}>
            {edges.map((edge) => {
              const isDirectActive =
                activeTarget === edge.agentId ||
                (activeTarget === "coordinator" && activeSource === edge.agentId);
              const pulseTone = isDirectActive ? pulseToneForEvent(tone) : edge.baseTone;
              return (
                <circle
                  key={`pulse-${edge.agentId}`}
                  data-pulse={edge.agentId}
                  data-tone={pulseTone}
                  r={isDirectActive ? 4 : 3.2}
                  cx={CX}
                  cy={CY}
                  className={styles.pulseOrb}
                  opacity="0"
                />
              );
            })}
          </g>

          {/* Agent nodes */}
          <g>
            {nodes.map((node) => {
              const { agent, x, y, radius, ring } = node;
              const isSelected = selectedAgentId === agent.id;
              const isActive = activeTarget === agent.id;
              const isWorking = agent.status === "working";
              const isPaused = agent.status === "paused";
              const showRadar = isActive || isWorking;

              const activeToneClass =
                tone === "danger"
                  ? styles.nodeActiveDanger
                  : tone === "attention"
                    ? styles.nodeActiveAttention
                    : tone === "info"
                      ? styles.nodeActiveInfo
                      : "";

              const radarToneClass =
                tone === "danger"
                  ? styles.radarDanger
                  : tone === "attention"
                    ? styles.radarAttention
                    : tone === "info"
                      ? styles.radarInfo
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
                  data-pulsing={showRadar ? "true" : "false"}
                  onClick={() => onSelectAgent?.(agent.id)}
                  onKeyDown={(e) => handleKeyDown(e, agent.id)}
                >
                  {showRadar && (
                    <circle
                      key={`radar-${agent.id}-${activeEvent?.key ?? "live"}`}
                      data-radar={agent.id}
                      cx={x}
                      cy={y}
                      r={radius}
                      className={`${styles.radarRing} ${isActive ? radarToneClass : ""}`}
                    />
                  )}
                  <circle cx={x} cy={y} r={radius} className={styles.nodeOrb} />
                  <circle
                    cx={x}
                    cy={y}
                    r={radius - 4}
                    className={styles.nodeInnerRing}
                    aria-hidden="true"
                  />
                  <text x={x} y={y} className={styles.nodeMonogram}>
                    {getMonogram(agent)}
                  </text>
                  <circle
                    cx={x + radius * 0.72}
                    cy={y - radius * 0.72}
                    r={4.5}
                    className={dotClass}
                  />
                  <text x={x} y={y + radius + 17} className={styles.nodeLabel}>
                    {agent.name}
                  </text>
                  <text x={x} y={y + radius + 30} className={styles.nodeSub}>
                    {ring === "outer" ? "Propio" : statusText}
                  </text>
                </g>
              );
            })}
          </g>
        </svg>

        <figcaption className={styles.captionBar}>
          <div className={styles.ticker} aria-live="polite">
            <span
              className={`${styles.tickerDot} ${!activeEvent ? styles.tickerDotIdle : ""}`}
              data-tone={activeEvent ? pulseToneForEvent(tone) : undefined}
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
              <span className={styles.legendDot} data-tone="lavender" />
              Trabajando
            </span>
            <span className={styles.legendItem}>
              <span className={styles.legendDot} data-tone="cyan" />
              En espera
            </span>
            <span className={styles.legendItem}>
              <span className={styles.legendDot} data-tone="amber" />
              Alerta
            </span>
            <span className={styles.legendItem}>
              <span className={styles.legendDot} data-tone="muted" />
              Pausado
            </span>
          </div>
        </figcaption>
      </div>
    </figure>
  );
}

export { TeamMapBackground };
export default TeamMap;
