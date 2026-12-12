/**
 * Explain — 3-level disclosure ("¿Cómo lo calculé?") for Bond numbers and decisions.
 *
 * Levels:
 * 1. Short line (`explain.short`): always visible in plain Mexican Spanish.
 * 2. Detail (`explain.detail` + `explain.method`): revealed when expanded.
 * 3. Technical trace (`explain.trace`): revealed on "Ver traza", listing each step
 *    (tool, input, output summary, ms) and opening the full trace JSON in `CodePanel`.
 *
 * Props:
 * - `explain`: `Explain | null | undefined` from `web/src/api/v2`.
 * - `label`: header eyebrow text (default `"¿Cómo lo calculé?"`).
 * - `defaultOpen`: start with level 2 expanded (default `false`).
 * - `defaultTraceOpen`: start with level 3 expanded (implies `defaultOpen`, default `false`).
 * - `traceTitle`: title for the `CodePanel` window (default `"Traza técnica"`).
 * - `compact`: tighter surface style for inline use inside cards/blocks.
 * - `className`: optional extra class on root element.
 *
 * Example:
 * ```tsx
 * <Explain explain={answer.explain} />
 * ```
 */

import { useId, useMemo, useState } from "react";
import type { Explain as ExplainData, TraceStep } from "../../api/v2";
import { CodePanel } from "../CodePanel";
import { Button } from "../ui";
import styles from "./Explain.module.css";

export interface ExplainProps {
  /** Three-level explanation payload from v2 API. */
  explain: ExplainData | null | undefined;
  /** Header eyebrow text (default: "¿Cómo lo calculé?"). */
  label?: string;
  /** Start with level 2 (detail + method) open. */
  defaultOpen?: boolean;
  /** Start with level 3 (trace steps + CodePanel JSON) open. */
  defaultTraceOpen?: boolean;
  /** Window title for CodePanel when viewing trace JSON. */
  traceTitle?: string;
  /** Slightly flatter surface for embedding inside cards. */
  compact?: boolean;
  className?: string;
}

function formatInput(input: Record<string, unknown>): string {
  const keys = Object.keys(input);
  if (keys.length === 0) return "{}";
  return JSON.stringify(input);
}

function totalTraceMs(trace: readonly TraceStep[]): number {
  return trace.reduce((sum, item) => sum + (Number.isFinite(item.ms) ? item.ms : 0), 0);
}

export function Explain({
  explain,
  label = "¿Cómo lo calculé?",
  defaultOpen = false,
  defaultTraceOpen = false,
  traceTitle = "Traza técnica",
  compact = false,
  className,
}: ExplainProps) {
  const baseId = useId();
  const [open, setOpen] = useState(defaultOpen || defaultTraceOpen);
  const [traceOpen, setTraceOpen] = useState(defaultTraceOpen);

  const trace = explain?.trace ?? [];
  const totalMs = useMemo(() => totalTraceMs(trace), [trace]);
  const traceJson = useMemo(
    () =>
      JSON.stringify(
        {
          method: explain?.method ?? "",
          total_ms: totalMs,
          steps: trace,
        },
        null,
        2
      ),
    [explain?.method, totalMs, trace]
  );

  const rootClass = [styles.explain, compact ? styles.explainCompact : "", className ?? ""]
    .filter(Boolean)
    .join(" ");

  if (!explain) {
    return (
      <section className={rootClass} aria-label={label}>
        <p className={styles.explainEmpty}>Sin explicación disponible para este cálculo.</p>
      </section>
    );
  }

  const detailId = `${baseId}-detail`;
  const traceId = `${baseId}-trace`;
  const stepCountLabel = `${trace.length} ${trace.length === 1 ? "paso" : "pasos"}`;

  return (
    <section className={rootClass} aria-label={label}>
      <button
        type="button"
        className={styles.explainToggle}
        aria-expanded={open}
        aria-controls={detailId}
        onClick={() => setOpen((prev) => !prev)}
      >
        <span className={styles.explainHeaderMain}>
          <span className={styles.explainEyebrow}>{label}</span>
          <span className={styles.explainShort}>{explain.short}</span>
        </span>
        <span className={styles.explainChevron} aria-hidden="true">
          <span>{open ? "Ocultar" : "Detalle"}</span>
          <span className={`${styles.chevronIcon} ${open ? styles.chevronOpen : ""}`}>▸</span>
        </span>
      </button>

      {open && (
        <div id={detailId} className={styles.explainDetailPanel}>
          <p className={styles.explainDetailText}>{explain.detail}</p>

          {explain.method && (
            <div className={styles.explainMethodBlock}>
              <span className={styles.explainFieldLabel}>Método</span>
              <p className={styles.explainMethodText}>{explain.method}</p>
            </div>
          )}

          <div className={styles.explainTraceBar}>
            {trace.length > 0 ? (
              <>
                <Button
                  variant="secondary"
                  size="sm"
                  aria-expanded={traceOpen}
                  aria-controls={traceId}
                  onClick={() => setTraceOpen((prev) => !prev)}
                >
                  {traceOpen ? "Ocultar traza" : "Ver traza"}
                </Button>
                <span className={styles.explainTraceMeta}>
                  {stepCountLabel} · {totalMs} ms
                </span>
              </>
            ) : (
              <span className={styles.explainTraceMeta}>
                Sin pasos técnicos registrados en esta traza.
              </span>
            )}
          </div>

          {traceOpen && trace.length > 0 && (
            <div id={traceId} className={styles.explainTracePanel}>
              <ol className={styles.traceStepList} aria-label="Pasos de la traza">
                {trace.map((step) => (
                  <li key={`${step.step}-${step.tool}`} className={styles.traceStepRow}>
                    <span className={styles.traceStepNum}>#{step.step}</span>
                    <div className={styles.traceStepBody}>
                      <div className={styles.traceStepTop}>
                        <code className={styles.traceTool}>{step.tool}</code>
                        <span className={styles.traceOutput}>{step.output_summary}</span>
                      </div>
                      <code className={styles.traceInput}>entrada: {formatInput(step.input)}</code>
                    </div>
                    <span className={styles.traceMs}>{step.ms} ms</span>
                  </li>
                ))}
              </ol>

              <CodePanel
                title={traceTitle}
                files={[{ name: "traza.json", language: "json", content: traceJson }]}
                maxHeight={260}
              />
            </div>
          )}
        </div>
      )}
    </section>
  );
}
