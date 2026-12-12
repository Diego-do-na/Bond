/**
 * AgentSteps — Live step list with `AgentPresence` for SSE streams (e.g. `POST /v2/ask`).
 *
 * Supports all 5 states:
 * - Empty (idle): no steps yet and `live` is false.
 * - Loading / live streaming: `AgentPresence` in `working` state with pulsing dot on the latest step.
 * - Done / success: `AgentPresence` in `done` state with completed step count.
 * - Error with retry: `AgentPresence` in `error` state plus optional "Reintentar" button.
 *
 * Props:
 * - `steps`: array of `AgentStepItem` (directly accepts `AskStep[]` from `web/src/api/v2`).
 * - `live`: whether the SSE stream is currently active (default `false`).
 * - `agentLabel`: display name next to `AgentPresence` (inferred from last step or `"Consultor"`).
 * - `error`: optional error message string.
 * - `onRetry`: optional retry callback shown when `error` is set.
 * - `emptyLabel`: text shown when not live and `steps` is empty.
 * - `collapsible`: allow collapsing the completed step list once `live` is false.
 * - `className`: optional class on root container.
 *
 * Example:
 * ```tsx
 * <AgentSteps steps={steps} live={streaming} />
 * ```
 */

import { useRef, useState } from "react";
import { useGSAP } from "@gsap/react";
import gsap from "gsap";
import { AgentPresence, type PresenceState } from "../AgentPresence";
import { Button } from "../ui";
import styles from "./Explain.module.css";

export interface AgentStepItem {
  /** Agent identifier or label (e.g. "consultor", "auditor"). */
  agent?: string;
  /** Tool name invoked during this step (e.g. "workspace.query"). */
  tool: string;
  /** Human-readable es-MX summary of the step. */
  summary: string;
  /** Optional step duration in ms. */
  ms?: number;
  /** Optional explicit status override. */
  status?: "working" | "done" | "error";
}

export interface AgentStepsProps {
  /** Steps received so far (compatible with `AskStep[]`). */
  steps: readonly AgentStepItem[];
  /** True while the SSE stream is still producing steps. */
  live?: boolean;
  /** Override the agent display name next to AgentPresence. */
  agentLabel?: string;
  /** Optional error message if the stream failed. */
  error?: string | null;
  /** Optional retry action rendered alongside the error state. */
  onRetry?: () => void;
  /** Text shown when there are no steps and `live` is false. */
  emptyLabel?: string;
  /** When true, completed steps can be collapsed/expanded. */
  collapsible?: boolean;
  className?: string;
}

const AGENT_NAMES: Record<string, string> = {
  coordinator: "Coordinador",
  auditor: "Auditor",
  negotiator: "Negociador",
  builder: "Constructor",
  consultor: "Consultor",
};

function resolveAgentName(agent?: string): string {
  if (!agent) return "Consultor";
  return AGENT_NAMES[agent.toLowerCase()] ?? agent;
}

export function AgentSteps({
  steps,
  live = false,
  agentLabel,
  error = null,
  onRetry,
  emptyLabel = "Sin pasos en ejecución.",
  collapsible = false,
  className,
}: AgentStepsProps) {
  const rootRef = useRef<HTMLElement>(null);
  const [collapsed, setCollapsed] = useState(false);

  const lastStep = steps.length > 0 ? steps[steps.length - 1] : undefined;
  const resolvedLabel = agentLabel ?? resolveAgentName(lastStep?.agent);

  let presenceState: PresenceState = "idle";
  let presenceDetail = emptyLabel;

  if (error) {
    presenceState = "error";
    presenceDetail = error;
  } else if (live) {
    presenceState = "working";
    presenceDetail = lastStep ? lastStep.summary : "Analizando tu pregunta…";
  } else if (steps.length > 0) {
    presenceState = "done";
    presenceDetail = `${steps.length} ${steps.length === 1 ? "paso completado" : "pasos completados"}`;
  }

  const showList = steps.length > 0 && (!collapsible || live || !collapsed);

  useGSAP(
    () => {
      const root = rootRef.current;
      if (!root || !showList || typeof window === "undefined" || typeof window.matchMedia !== "function") {
        return;
      }
      const mm = gsap.matchMedia();
      mm.add("(prefers-reduced-motion: no-preference)", () => {
        const items = root.querySelectorAll("[data-step-item]");
        if (items.length === 0) return;
        const latest = items[items.length - 1];
        gsap.fromTo(
          latest,
          { opacity: 0, y: 4 },
          { opacity: 1, y: 0, duration: 0.22, ease: "power2.out" }
        );
      });
      return () => mm.revert();
    },
    { scope: rootRef, dependencies: [steps.length, showList] }
  );
  const rootClass = [
    styles.stepsCard,
    live ? styles.stepsCardLive : "",
    error ? styles.stepsCardError : "",
    className ?? "",
  ]
    .filter(Boolean)
    .join(" ");

  return (
    <section
      ref={rootRef}
      className={rootClass}
      aria-label={`Pasos de ${resolvedLabel}`}
      aria-busy={live || undefined}
    >
      <div className={styles.stepsHeader}>
        <AgentPresence
          state={presenceState}
          label={resolvedLabel}
          detail={presenceDetail}
          size={24}
        />

        {error && onRetry ? (
          <Button variant="secondary" size="sm" onClick={onRetry}>
            Reintentar
          </Button>
        ) : !live && collapsible && steps.length > 0 ? (
          <Button
            variant="ghost"
            size="sm"
            aria-expanded={!collapsed}
            onClick={() => setCollapsed((prev) => !prev)}
          >
            {collapsed ? "Ver pasos" : "Ocultar pasos"}
          </Button>
        ) : null}
      </div>

      {showList && (
        <ol className={styles.stepsList} aria-label="Lista de pasos del agente">
          {steps.map((step, idx) => {
            const isLast = idx === steps.length - 1;
            const stepStatus =
              step.status ?? (error && isLast ? "error" : live && isLast ? "working" : "done");
            const dotClass = [
              styles.stepDot,
              stepStatus === "working" ? styles.stepDotWorking : "",
              stepStatus === "error" ? styles.stepDotError : "",
            ]
              .filter(Boolean)
              .join(" ");

            return (
              <li
                key={`${idx}-${step.tool}`}
                data-step-item
                className={styles.stepItem}
                data-step-status={stepStatus}
              >
                <span className={dotClass} aria-hidden="true" />
                <span className={styles.stepSummary}>{step.summary}</span>
                <span className={styles.stepToolMeta}>
                  <code className={styles.stepToolName}>{step.tool}</code>
                  {step.ms !== undefined ? <span>{step.ms} ms</span> : null}
                </span>
              </li>
            );
          })}
        </ol>
      )}
    </section>
  );
}
