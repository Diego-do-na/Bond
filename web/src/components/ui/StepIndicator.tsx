/**
 * StepIndicator — Straight-edged multi-step progress indicator (radius 0).
 * Accepts either a 1-based step number or a `StepId`.
 *
 * Props:
 * - `currentStep`: `number | StepId` (active step).
 * - `steps`: optional list of `{ id, label }` (defaults to `BOND_STEPS`).
 * - `onStepClick`: optional callback when a completed step is clicked.
 *
 * Example:
 * ```tsx
 * <StepIndicator currentStep="report" onStepClick={(n) => setStep(n)} />
 * ```
 */
import { BOND_STEPS, type BondStep, type StepId } from "../../theme";
import styles from "./StepIndicator.module.css";

export interface StepIndicatorProps {
  /** Active step as 1-based index (1..7) or StepId ("upload".."summary"). */
  currentStep: number | StepId;
  /** Override step list; defaults to Bond's 7 steps. */
  steps?: readonly BondStep[];
  /** Optional click handler for completed steps (receives 1-based index & id). */
  onStepClick?: (stepNumber: number, stepId: StepId) => void;
  className?: string;
}

function resolveStepIndex(
  currentStep: number | StepId,
  steps: readonly BondStep[]
): number {
  if (typeof currentStep === "number") {
    const clamped = Math.min(steps.length, Math.max(1, Math.round(currentStep)));
    return clamped - 1;
  }
  const idx = steps.findIndex((s) => s.id === currentStep);
  return idx >= 0 ? idx : 0;
}

export function StepIndicator({
  currentStep,
  steps = BOND_STEPS,
  onStepClick,
  className,
}: StepIndicatorProps) {
  const activeIndex = resolveStepIndex(currentStep, steps);
  const activeStep = steps[activeIndex] ?? steps[0];
  const navClasses = [styles.nav, className ?? ""].filter(Boolean).join(" ");

  return (
    <nav className={navClasses} aria-label="Progreso de pasos">
      {/* Mobile-first compact view */}
      <div className={styles.mobileHeader}>
        <div className={styles.mobileMeta}>
          <span className={styles.mobileCounter}>
            Paso {activeIndex + 1} de {steps.length}
          </span>
          <span className={styles.mobileLabel}>{activeStep.label}</span>
        </div>
        <div
          className={styles.mobileSegments}
          style={{ gridTemplateColumns: `repeat(${steps.length}, 1fr)` }}
          aria-hidden="true"
        >
          {steps.map((step, index) => {
            const segmentClass = [
              styles.segment,
              index < activeIndex ? styles.segmentCompleted : "",
              index === activeIndex ? styles.segmentCurrent : "",
            ]
              .filter(Boolean)
              .join(" ");
            return <span key={step.id} className={segmentClass} />;
          })}
        </div>
      </div>

      {/* Desktop horizontal stepper */}
      <ol
        className={styles.list}
        style={{ gridTemplateColumns: `repeat(${steps.length}, minmax(0, 1fr))` }}
      >
        {steps.map((step, index) => {
          const isCompleted = index < activeIndex;
          const isCurrent = index === activeIndex;
          const statusClass = isCurrent
            ? styles.current
            : isCompleted
              ? styles.completed
              : "";

          const content = (
            <>
              <span className={styles.circle} aria-hidden="true">
                {isCompleted ? "✓" : index + 1}
              </span>
              <span className={styles.label}>{step.label}</span>
            </>
          );

          return (
            <li
              key={step.id}
              className={`${styles.item} ${statusClass}`}
              aria-current={isCurrent ? "step" : undefined}
            >
              {onStepClick && isCompleted ? (
                <button
                  type="button"
                  className={styles.stepButton}
                  onClick={() => onStepClick(index + 1, step.id)}
                >
                  {content}
                </button>
              ) : (
                <div className={styles.stepStatic}>{content}</div>
              )}
            </li>
          );
        })}
      </ol>
    </nav>
  );
}
