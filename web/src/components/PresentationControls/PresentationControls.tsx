/**
 * PresentationControls — top-bar trigger + floating playback dock for Bond v2 demo mode.
 *
 * - Renders ONLY when `GET /v2/demo/status` says the demo is enabled (probed via `api.demoStatus()`).
 * - Clicking "Presentar" resets the demo via `POST /v2/demo/reset` and plays the 10-step script
 *   with controllable pauses.
 * - Keyboard shortcuts while active: Space (pause/resume), ArrowRight (next), ArrowLeft (prev),
 *   Escape (exit).
 */
import { useEffect, useRef, type CSSProperties } from "react";
import type { StoreApi, UseBoundStore } from "zustand";
import { api as defaultApi } from "../../api/v2";
import type { BondV2Client } from "../../api/v2/types";
import {
  usePresentationStore,
  type PresentationState,
  type PresentationStepContext,
} from "../../store/presentation";
import { AgentPresence } from "../AgentPresence";
import { Button } from "../ui";
import styles from "./PresentationControls.module.css";

export interface PresentationControlsProps {
  /** v2 API client (used to probe `/v2/demo/reset` and run steps). */
  api?: BondV2Client;
  /** Optional isolated store (for tests). */
  store?: UseBoundStore<StoreApi<PresentationState>>;
  /** Optional override for availability (skips mount probe when explicitly set). */
  available?: boolean;
  /** Disable automatic timer advancement (useful in tests). Default: true. */
  autoAdvance?: boolean;
  /** Optional step context overrides (tests). */
  stepContextOverrides?: Partial<PresentationStepContext>;
}

function isEditableTarget(target: EventTarget | null): boolean {
  if (!(target instanceof HTMLElement)) return false;
  const tag = target.tagName;
  return (
    tag === "INPUT" ||
    tag === "TEXTAREA" ||
    tag === "SELECT" ||
    target.isContentEditable
  );
}

function formatStepNumber(index: number, total: number): string {
  const pad = (n: number) => String(n).padStart(2, "0");
  return `${pad(index + 1)} / ${pad(total)}`;
}

export function PresentationControls({
  api = defaultApi,
  store = usePresentationStore,
  available: availableProp,
  autoAdvance = true,
  stepContextOverrides,
}: PresentationControlsProps) {
  const status = store((s) => s.status);
  const availableStore = store((s) => s.available);
  const stepIndex = store((s) => s.stepIndex);
  const steps = store((s) => s.steps);
  const error = store((s) => s.error);
  const stepRunCount = store((s) => s.stepRunCount);

  const checkAvailability = store((s) => s.checkAvailability);
  const start = store((s) => s.start);
  const togglePause = store((s) => s.togglePause);
  const next = store((s) => s.next);
  const prev = store((s) => s.prev);
  const goTo = store((s) => s.goTo);
  const exit = store((s) => s.exit);

  const available = availableProp !== undefined ? availableProp : availableStore;

  const checkedApiRef = useRef<BondV2Client | null>(null);

  // Probe `/v2/demo/reset` once per `api` instance unless availability is explicitly controlled.
  useEffect(() => {
    if (availableProp !== undefined) return;
    if (checkedApiRef.current === api) return;
    checkedApiRef.current = api;
    void checkAvailability(api);
  }, [api, availableProp, checkAvailability]);

  const currentStep = steps[stepIndex] ?? steps[0];
  const isActive =
    status === "resetting" ||
    status === "playing" ||
    status === "paused" ||
    status === "finished" ||
    status === "error";

  // Auto-advance timer while playing.
  useEffect(() => {
    if (!autoAdvance || status !== "playing" || !currentStep) return;
    const timer = window.setTimeout(() => {
      void next(api, stepContextOverrides);
    }, currentStep.durationMs);
    return () => window.clearTimeout(timer);
  }, [api, autoAdvance, currentStep, next, status, stepIndex, stepRunCount, stepContextOverrides]);

  // Global keyboard shortcuts while presentation mode is active.
  useEffect(() => {
    if (!isActive) return;
    const onKeyDown = (event: KeyboardEvent) => {
      if (event.key === "Escape") {
        event.preventDefault();
        exit();
        return;
      }
      if (isEditableTarget(event.target)) return;
      if (event.key === " " || event.code === "Space") {
        if (status === "playing" || status === "paused") {
          event.preventDefault();
          togglePause();
        }
      } else if (event.key === "ArrowRight") {
        if (status === "playing" || status === "paused") {
          event.preventDefault();
          void next(api, stepContextOverrides);
        }
      } else if (event.key === "ArrowLeft") {
        if (status === "playing" || status === "paused" || status === "finished") {
          event.preventDefault();
          void prev(api, stepContextOverrides);
        }
      }
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [api, exit, isActive, next, prev, status, stepContextOverrides, togglePause]);

  // Hide completely when `/v2/demo/reset` is unavailable or not yet confirmed.
  if (available !== true) {
    return null;
  }

  const handleStart = () => {
    void start(api, stepContextOverrides);
  };

  const handleRetry = () => {
    if (stepRunCount === 0) {
      void start(api, stepContextOverrides);
    } else {
      void goTo(stepIndex, api, stepContextOverrides);
    }
  };

  const isLastStep = stepIndex >= steps.length - 1;

  return (
    <>
      {!isActive ? (
        <button
          type="button"
          className={styles.trigger}
          onClick={handleStart}
          aria-label="Iniciar modo presentación"
          title="Reinicia la demo y reproduce el recorrido guiado"
        >
          <svg className={styles.triggerIcon} viewBox="0 0 16 16" aria-hidden="true">
            <path d="M4 2.5v11l9-5.5-9-5.5z" />
          </svg>
          <span>Presentar</span>
        </button>
      ) : (
        <button
          type="button"
          className={`${styles.trigger} ${styles.triggerActive}`}
          onClick={status === "playing" || status === "paused" ? togglePause : exit}
          disabled={status === "resetting"}
          aria-label={
            status === "playing"
              ? "Pausar presentación"
              : status === "paused"
                ? "Reanudar presentación"
                : "Cerrar presentación"
          }
        >
          <span
            className={styles.dot}
            data-state={
              status === "error" ? "error" : status === "paused" ? "paused" : "playing"
            }
            aria-hidden="true"
          />
          <span>
            {status === "resetting"
              ? "Reiniciando…"
              : status === "paused"
                ? "Pausada"
                : status === "finished"
                  ? "Completada"
                  : status === "error"
                    ? "Error"
                    : "Presentando"}
          </span>
          {status !== "resetting" && status !== "error" && (
            <span className={styles.mono}>
              {stepIndex + 1}/{steps.length}
            </span>
          )}
        </button>
      )}

      {isActive && (
        <section
          className={styles.dock}
          data-presentation-dock="true"
          data-state={status}
          aria-label="Controles de presentación"
        >
          {status === "resetting" ? (
            <AgentPresence
              state="working"
              size={24}
              label="Coordinador"
              detail="Reiniciando datos de ejemplo para la presentación…"
            />
          ) : status === "error" ? (
            <div className={styles.errorRow} role="alert">
              <span className={styles.errorMessage}>
                {error ?? "No pudimos continuar con el modo presentación."}
              </span>
              <div className={styles.controls}>
                <Button size="sm" variant="secondary" onClick={handleRetry}>
                  Reintentar
                </Button>
                <Button size="sm" variant="ghost" onClick={exit}>
                  Salir
                </Button>
              </div>
            </div>
          ) : status === "finished" ? (
            <div className={styles.successRow} aria-live="polite">
              <span className={styles.successMessage}>
                <span className={styles.dot} data-state="finished" aria-hidden="true" />
                Guion completado · {steps.length} de {steps.length} pasos
              </span>
              <div className={styles.controls}>
                <Button size="sm" variant="primary" onClick={handleStart}>
                  Repetir demo
                </Button>
                <Button size="sm" variant="ghost" onClick={exit}>
                  Salir
                </Button>
              </div>
            </div>
          ) : (
            <>
              <div className={styles.dockTop} aria-live="polite">
                <div className={styles.stepMeta}>
                  <span
                    className={styles.dot}
                    data-state={status === "paused" ? "paused" : "playing"}
                    aria-hidden="true"
                  />
                  <span className={styles.stepCounter}>
                    {formatStepNumber(stepIndex, steps.length)}
                  </span>
                  <span className={styles.stepTitle}>{currentStep.title}</span>
                </div>
                <span className={styles.stateTag}>
                  {status === "paused" ? "En pausa" : "En curso"}
                </span>
              </div>

              <p className={styles.stepCaption}>{currentStep.caption}</p>

              <div
                className={styles.segments}
                role="group"
                aria-label="Pasos del guion"
                style={{ "--step-count": steps.length } as CSSProperties}
              >
                {steps.map((step, idx) => {
                  const isCurrent = idx === stepIndex;
                  const isDone = idx < stepIndex;
                  return (
                    <button
                      key={step.id}
                      type="button"
                      className={styles.segment}
                      data-current={isCurrent || undefined}
                      data-done={isDone || undefined}
                      aria-label={`Paso ${idx + 1}: ${step.title}`}
                      aria-current={isCurrent ? "step" : undefined}
                      title={`${idx + 1}. ${step.title}`}
                      onClick={() => void goTo(idx, api, stepContextOverrides)}
                    >
                      {isCurrent && (
                        <span
                          key={`${step.id}-${stepRunCount}`}
                          className={styles.segmentFill}
                          data-paused={status === "paused" || undefined}
                          style={{ "--step-duration": `${step.durationMs}ms` } as CSSProperties}
                        />
                      )}
                    </button>
                  );
                })}
              </div>

              <div className={styles.dockBottom}>
                <div className={styles.controls}>
                  <Button
                    size="sm"
                    variant="ghost"
                    disabled={stepIndex === 0}
                    onClick={() => void prev(api, stepContextOverrides)}
                    aria-label="Paso anterior"
                  >
                    ← Anterior
                  </Button>
                  <Button
                    size="sm"
                    variant="secondary"
                    onClick={togglePause}
                    aria-label={status === "paused" ? "Reanudar presentación" : "Pausar presentación"}
                  >
                    {status === "paused" ? "Reanudar" : "Pausar"}
                  </Button>
                  <Button
                    size="sm"
                    variant="primary"
                    onClick={() => void next(api, stepContextOverrides)}
                    aria-label={isLastStep ? "Finalizar presentación" : "Siguiente paso"}
                  >
                    {isLastStep ? "Finalizar" : "Siguiente →"}
                  </Button>
                  <Button
                    size="sm"
                    variant="ghost"
                    onClick={exit}
                    aria-label="Salir de presentación"
                  >
                    Salir
                  </Button>
                </div>

                <span className={styles.shortcuts} aria-hidden="true">
                  <kbd>Espacio</kbd> pausa · <kbd>→</kbd> siguiente · <kbd>Esc</kbd> sale
                </span>
              </div>
            </>
          )}
        </section>
      )}
    </>
  );
}

export default PresentationControls;
