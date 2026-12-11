import type { CoordinatorDecision } from "../store/run";
import styles from "../screens/AgentsLive.module.css";

const ACTION_LABELS: Record<string, string> = {
  cancel_email: "enviar baja",
  claim_email: "enviar reclamo",
  replace_with_miniapp: "reemplazar por mini-app",
  ignore: "no realizar acción",
};

export interface DecisionTimelineProps {
  decisions: CoordinatorDecision[];
}

export function DecisionTimeline({ decisions }: DecisionTimelineProps) {
  return (
    <section className={styles.timeline} aria-labelledby="decision-timeline-title">
      <h2 id="decision-timeline-title">Decisiones del coordinador</h2>
      {decisions.length === 0 ? (
        <p className={styles.timelineEmpty}>
          Las decisiones aparecerán conforme avance el análisis.
        </p>
      ) : (
        <ol className={styles.timelineList}>
          {decisions.map((decision, index) => {
            const subject = decision.merchant ?? "Fuga detectada";
            const action = decision.actionKind
              ? ACTION_LABELS[decision.actionKind]
              : null;
            const rationale = decision.rationale || decision.event.message;

            return (
              <li
                className={styles.timelineItem}
                key={`${decision.ts}-${decision.leakId ?? index}`}
              >
                <span className={styles.timelineMarker} aria-hidden="true" />
                <p>
                  <strong>{subject}: </strong>
                  {action ? `${action}, ` : ""}
                  porque {rationale}
                </p>
              </li>
            );
          })}
        </ol>
      )}
    </section>
  );
}
