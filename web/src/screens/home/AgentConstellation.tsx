/**
 * AgentConstellation — tactical SVG node network showing Bond's 5-agent
 * investigative pipeline with GSAP signal pulses along the connecting paths.
 * Respects prefers-reduced-motion via gsap.matchMedia() and offers a pause toggle.
 */
import { useRef, useState } from "react";
import { useGSAP } from "@gsap/react";
import gsap from "gsap";
import { MotionPathPlugin } from "gsap/MotionPathPlugin";
import styles from "./HomeScreen.module.css";

gsap.registerPlugin(MotionPathPlugin);

interface NodeSpec {
  readonly id: string;
  readonly code: string;
  readonly label: string;
  readonly x: number;
  readonly y: number;
  readonly tone: "savings" | "attention" | "info";
}

interface EdgeSpec {
  readonly id: string;
  readonly d: string;
  readonly tone: "savings" | "attention";
  readonly duration: number;
  readonly delay: number;
}

const NODES: readonly NodeSpec[] = [
  { id: "privacy", code: "01", label: "Privacidad", x: 76, y: 52, tone: "info" },
  { id: "coordinator", code: "02", label: "Coordinador", x: 228, y: 52, tone: "savings" },
  { id: "auditor", code: "03", label: "Auditor", x: 380, y: 30, tone: "attention" },
  { id: "negotiator", code: "04", label: "Negociador", x: 532, y: 74, tone: "savings" },
  { id: "consultor", code: "05", label: "Consultor", x: 684, y: 52, tone: "savings" },
];

const EDGES: readonly EdgeSpec[] = [
  { id: "e-priv-coord", d: "M 92 52 L 212 52", tone: "savings", duration: 1.9, delay: 0 },
  { id: "e-coord-aud", d: "M 244 48 C 288 48, 320 30, 364 30", tone: "attention", duration: 2.1, delay: 0.35 },
  { id: "e-coord-neg", d: "M 244 56 C 320 56, 440 74, 516 74", tone: "savings", duration: 2.5, delay: 0.7 },
  { id: "e-aud-neg", d: "M 396 34 C 446 34, 468 70, 516 72", tone: "attention", duration: 1.8, delay: 1.05 },
  { id: "e-aud-cons", d: "M 396 30 C 492 30, 588 46, 668 50", tone: "savings", duration: 2.4, delay: 0.5 },
  { id: "e-neg-cons", d: "M 548 74 C 600 74, 626 56, 668 54", tone: "savings", duration: 1.9, delay: 1.3 },
];

export interface AgentConstellationProps {
  /** Accelerates signal pulses and highlights active investigation state. */
  active?: boolean;
  /** Optional node id currently highlighted (defaults to consultor/auditor). */
  activeNodeId?: string;
}

export function AgentConstellation({ active = false, activeNodeId }: AgentConstellationProps) {
  const containerRef = useRef<HTMLDivElement>(null);
  const loopTimelineRef = useRef<gsap.core.Timeline | null>(null);
  const [paused, setPaused] = useState(false);

  const focusedId = activeNodeId ?? (active ? "auditor" : "consultor");

  useGSAP(
    () => {
      const root = containerRef.current;
      if (!root || typeof window === "undefined" || typeof window.matchMedia !== "function") return;

      const mm = gsap.matchMedia();
      mm.add("(prefers-reduced-motion: no-preference)", () => {
        // 1. Tactical entrance: draw connecting edges and reveal nodes
        const intro = gsap.timeline({ defaults: { ease: "power3.out" } });
        const paths = root.querySelectorAll<SVGPathElement>("[data-edge-path]");

        paths.forEach((path) => {
          const length = typeof path.getTotalLength === "function" ? path.getTotalLength() : 160;
          gsap.set(path, { strokeDasharray: length, strokeDashoffset: length });
        });

        intro
          .to(paths, { strokeDashoffset: 0, duration: 0.7, stagger: 0.06 })
          .from(
            root.querySelectorAll("[data-node-group]"),
            { opacity: 0, scale: 0.85, transformOrigin: "center center", duration: 0.42, stagger: 0.06 },
            "-=0.45"
          );

        // 2. Continuous signal pulses traveling along edges + radar halo
        const loop = gsap.timeline({ repeat: -1 });
        EDGES.forEach((edge) => {
          const pulse = root.querySelector(`[data-pulse="${edge.id}"]`);
          const path = root.querySelector<SVGPathElement>(`[data-edge-path="${edge.id}"]`);
          if (!pulse || !path || typeof path.getTotalLength !== "function") return;
          loop.fromTo(
            pulse,
            { opacity: 0, scale: 0.7 },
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
              repeatDelay: 0.45,
            },
            edge.delay
          );
        });

        const radar = root.querySelector("[data-active-radar]");
        if (radar) {
          loop.fromTo(
            radar,
            { scale: 1, opacity: 0.7, transformOrigin: "center center" },
            { scale: 2.1, opacity: 0, duration: 1.6, ease: "power2.out", repeat: -1, repeatDelay: 0.3 },
            0
          );
        }

        loop.timeScale(active ? 2.0 : 1.0);
        if (paused) loop.pause();
        loopTimelineRef.current = loop;
      });

      return () => {
        loopTimelineRef.current = null;
        mm.revert();
      };
    },
    { scope: containerRef, dependencies: [focusedId] }
  );

  useGSAP(
    () => {
      const loop = loopTimelineRef.current;
      if (!loop) return;
      loop.timeScale(active ? 2.0 : 1.0);
      if (paused) loop.pause();
      else loop.play();
    },
    { scope: containerRef, dependencies: [active, paused] }
  );

  return (
    <div
      ref={containerRef}
      className={styles.constellation}
      data-active={active || undefined}
      data-paused={paused || undefined}
    >
      <div className={styles.constellationBar}>
        <div className={styles.constellationStatus}>
          <span className={styles.statusDot} data-live={active || undefined} aria-hidden="true" />
          <span className={styles.constellationMeta}>
            {active ? "INVESTIGACIÓN EN CURSO · 5 AGENTES CONECTADOS" : "RED DE AGENTES · LISTA PARA ANALIZAR"}
          </span>
        </div>
        <button
          type="button"
          className={styles.motionToggle}
          onClick={() => setPaused((p) => !p)}
          aria-pressed={paused}
          aria-label={paused ? "Reanudar animación de nodos" : "Pausar animación de nodos"}
        >
          {paused ? "Reanudar pulso" : "Pausar pulso"}
        </button>
      </div>

      <svg
        className={styles.constellationSvg}
        viewBox="0 0 760 112"
        role="img"
        aria-label="Red de 5 agentes de Bond: Privacidad, Coordinador, Auditor, Negociador y Consultor"
      >
        <defs>
          <filter id="bond-pulse-glow" x="-60%" y="-60%" width="220%" height="220%">
            <feGaussianBlur stdDeviation="2.5" result="blur" />
            <feMerge>
              <feMergeNode in="blur" />
              <feMergeNode in="SourceGraphic" />
            </feMerge>
          </filter>
          <linearGradient id="bond-edge-grad" gradientUnits="userSpaceOnUse" x1="76" y1="52" x2="684" y2="52">
            <stop offset="0%" stopColor="#50e3c2" stopOpacity="0.55" />
            <stop offset="50%" stopColor="#5e6ad2" stopOpacity="0.65" />
            <stop offset="100%" stopColor="#50e3c2" stopOpacity="0.55" />
          </linearGradient>
        </defs>

        {/* Connecting edges */}
        <g>
          {EDGES.map((edge) => (
            <path
              key={edge.id}
              data-edge-path={edge.id}
              d={edge.d}
              fill="none"
              className={styles.constellationEdge}
              data-tone={edge.tone}
            />
          ))}
        </g>

        {/* Traveling signal pulses with subtle glow */}
        <g aria-hidden="true" filter="url(#bond-pulse-glow)">
          {EDGES.map((edge) => (
            <circle
              key={`pulse-${edge.id}`}
              data-pulse={edge.id}
              r="3.2"
              cx="0"
              cy="0"
              className={styles.constellationPulse}
              data-tone={edge.tone}
              opacity="0"
            />
          ))}
        </g>

        {/* Agent orb nodes */}
        <g>
          {NODES.map((node) => {
            const isFocused = node.id === focusedId;
            return (
              <g key={node.id} data-node-group={node.id} className={styles.constellationNode}>
                {isFocused && (
                  <circle
                    data-active-radar
                    cx={node.x}
                    cy={node.y}
                    r="11"
                    className={styles.constellationRadar}
                    data-tone={node.tone}
                  />
                )}
                <circle
                  cx={node.x}
                  cy={node.y}
                  r="11"
                  className={styles.constellationOrbOuter}
                  data-tone={node.tone}
                  data-focused={isFocused || undefined}
                />
                <circle
                  cx={node.x}
                  cy={node.y}
                  r="4"
                  className={styles.constellationOrbCore}
                  data-tone={node.tone}
                />
                <text x={node.x} y={node.y + 24} textAnchor="middle" className={styles.constellationLabel}>
                  {node.code} · {node.label}
                </text>
              </g>
            );
          })}
        </g>
      </svg>
    </div>
  );
}
