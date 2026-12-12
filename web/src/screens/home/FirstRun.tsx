/**
 * First time on Inicio (no statements loaded): drop files or try the sample data.
 * While the run goes, the agents narrate the v1 SSE events kept in `store/run.ts`.
 */
import type { StoreApi, UseBoundStore } from "zustand";
import type { AgentName } from "../../api";
import { AgentPresence } from "../../components/AgentPresence";
import { Dropzone } from "../../components/Dropzone";
import { Button, ErrorState } from "../../components/ui";
import type { RunStore } from "../../store/run";
import styles from "./HomeScreen.module.css";

const AGENT_LABEL: Record<string, string> = {
  coordinator: "Coordinador",
  auditor: "Auditor",
  negotiator: "Negociador",
  builder: "Constructor",
  consultor: "Consultor",
  privacy: "Privacidad",
};

function agentLabel(agent: AgentName | string): string {
  return AGENT_LABEL[agent] ?? agent;
}

export interface FirstRunProps {
  store: UseBoundStore<StoreApi<RunStore>>;
  /** Called when the analysis finished and the user wants to see Inicio with data. */
  onDone: () => void;
}

export function FirstRun({ store, onDone }: FirstRunProps) {
  const status = store((s) => s.status);
  const events = store((s) => s.events);
  const errors = store((s) => s.errors);
  const startRun = store((s) => s.startRun);
  const reset = store((s) => s.reset);

  const running = status === "uploading" || status === "redacting" || status === "running";
  const last = events[events.length - 1];
  const recent = events.slice(-6);

  if (status === "error") {
    return (
      <section className={styles.firstRun} aria-label="Primer análisis">
        <ErrorState
          title="No pude terminar el análisis"
          message={errors[errors.length - 1]?.message ?? "Algo falló al analizar tus estados de cuenta."}
          onRetry={() => reset()}
          retryLabel="Intentar de nuevo"
        />
      </section>
    );
  }

  if (status === "completed") {
    return (
      <section className={styles.firstRun} aria-label="Primer análisis">
        <div className={styles.runDone}>
          <AgentPresence state="done" label="Coordinador" detail="Análisis completo." />
          <p>Listo. Tus agentes revisaron tus movimientos; ya puedes preguntarle a Bond.</p>
          <Button onClick={onDone}>Ver mi Inicio</Button>
        </div>
      </section>
    );
  }

  if (running) {
    return (
      <section className={styles.firstRun} aria-label="Primer análisis" aria-busy="true">
        <AgentPresence
          state="working"
          label={last ? agentLabel(last.agent) : "Coordinador"}
          detail={last?.message ?? (status === "uploading" ? "Subiendo tus archivos…" : "Tachando tus datos personales…")}
        />
        <ol className={styles.narration} aria-label="Lo que van haciendo los agentes" aria-live="polite">
          {recent.map((event, i) => (
            <li key={`${event.ts}-${i}`} className={styles.narrationItem}>
              <span className={styles.narrationAgent}>{agentLabel(event.agent)}</span>
              <span>{event.message}</span>
            </li>
          ))}
        </ol>
      </section>
    );
  }

  return (
    <section className={styles.firstRun} aria-labelledby="home-first-title">
      <h3 id="home-first-title" className={styles.sectionTitle}>
        Empieza con tus estados de cuenta
      </h3>
      <p className={styles.muted}>
        Bond los lee en tu compu, tacha tus datos personales y busca fugas. Nada sale sin tachar.
      </p>
      <Dropzone
        onFilesSelected={(files) => void startRun(files)}
        label="Suelta tus estados de cuenta (CSV o PDF)"
        helperText="o haz clic para elegirlos · hasta 10 MB por archivo"
      />
      <div className={styles.firstActions}>
        <Button variant="secondary" onClick={() => void startRun("demo")}>
          Probar con datos de ejemplo
        </Button>
      </div>
    </section>
  );
}
