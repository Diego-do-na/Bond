import type { StoreApi, UseBoundStore } from "zustand";
import { Button, Card, Money } from "../components/ui";
import {
  selectExecutedActions,
  useRunStore,
  type RunStore,
} from "../store/run";
import styles from "./Summary.module.css";
import { useMemo } from "react";

export interface SummaryProps {
  useStore?: UseBoundStore<StoreApi<RunStore>>;
}

function readUsage(events: RunStore["events"]): {
  tokens: number | null;
  cost: number | null;
} {
  let tokens = 0;
  let cost = 0;
  let foundTokens = false;
  let foundCost = false;

  for (const event of events) {
    const data = event.data ?? {};
    const usage =
      typeof data.usage === "object" && data.usage !== null
        ? (data.usage as Record<string, unknown>)
        : data;
    const inputTokens =
      typeof usage.input_tokens === "number" ? usage.input_tokens : 0;
    const outputTokens =
      typeof usage.output_tokens === "number" ? usage.output_tokens : 0;
    const cachedTokens =
      typeof usage.cached_tokens === "number" ? usage.cached_tokens : 0;
    if (
      inputTokens > 0 ||
      outputTokens > 0 ||
      cachedTokens > 0 ||
      typeof usage.total_tokens === "number"
    ) {
      tokens +=
        typeof usage.total_tokens === "number"
          ? usage.total_tokens
          : inputTokens + outputTokens + cachedTokens;
      foundTokens = true;
    }

    const estimatedCost =
      typeof data.estimated_usd === "number"
        ? data.estimated_usd
        : usage.estimated_usd;
    if (
      typeof estimatedCost === "number" &&
      Number.isFinite(estimatedCost)
    ) {
      cost += estimatedCost;
      foundCost = true;
    }
  }

  return {
    tokens: foundTokens ? tokens : null,
    cost: foundCost ? cost : null,
  };
}

export function Summary({ useStore = useRunStore }: SummaryProps) {
  const report = useStore((state) => state.report);
  const actions = useStore((state) => state.actions);
  const spec = useStore((state) => state.spec);
  const url = useStore((state) => state.url);
  const events = useStore((state) => state.events);
  const reset = useStore((state) => state.reset);
  const executedActions = selectExecutedActions({ actions });
  const usage = useMemo(() => readUsage(events), [events]);

  return (
    <main className={styles.screen}>
      <header className={styles.header}>
        <p className={styles.eyebrow}>Tu análisis está completo</p>
        <h2>Resumen</h2>
        <p className={styles.description}>
          Esto es lo que Bond encontró y resolvió en tus estados de cuenta.
        </p>
      </header>

      <section className={styles.metrics} aria-label="Resultados del análisis">
        <Card tone="savings" padding="lg" className={styles.metric}>
          <span className={styles.metricLabel}>Ahorro anual estimado</span>
          {report ? (
            <Money
              amount={report.total_annual}
              size="xxl"
              tone="savings"
              suffix="/año"
            />
          ) : (
            <strong className={styles.metricValue}>Sin datos</strong>
          )}
        </Card>

        <Card padding="lg" className={styles.metric}>
          <span className={styles.metricLabel}>Acciones ejecutadas</span>
          <strong className={styles.metricValue}>
            {executedActions.length}
          </strong>
          <span className={styles.metricDetail}>
            confirmadas o enviadas
          </span>
        </Card>

        <Card padding="lg" className={styles.metric}>
          <span className={styles.metricLabel}>Apps creadas</span>
          <strong className={styles.metricValue}>
            {spec && url ? 1 : 0}
          </strong>
          <span className={styles.metricDetail}>
            {spec && url
              ? spec.name
              : "mini-apps publicadas en este análisis"}
          </span>
        </Card>

        <Card padding="lg" className={styles.metric}>
          <span className={styles.metricLabel}>Uso del análisis</span>
          <strong className={styles.metricValue}>
            {usage.tokens === null
              ? "Sin datos"
              : usage.tokens.toLocaleString("es-MX")}
          </strong>
          <span className={styles.metricDetail}>tokens</span>
          <span className={styles.metricDetail}>
            Costo:{" "}
            {usage.cost === null
              ? "sin datos"
              : `$${usage.cost.toFixed(4)} USD`}
          </span>
        </Card>
      </section>

      <Card padding="md" className={styles.privacyNote}>
        Tus estados de cuenta se procesaron localmente y sus datos personales se
        tacharon antes de cualquier envío.
      </Card>

      <div className={styles.actions}>
        <Button type="button" size="lg" onClick={reset}>
          Analizar otros estados
        </Button>
      </div>
    </main>
  );
}

export default Summary;
