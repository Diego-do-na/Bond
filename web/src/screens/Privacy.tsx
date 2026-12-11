/**
 * Privacy redaction screen: counts, progress, local AI status and sample preview.
 */
import { useEffect, useState } from "react";
import type { StoreApi, UseBoundStore } from "zustand";
import { health } from "../api";
import { RedactionSample } from "../components/RedactionSample";
import { Badge, Button, Card, Progress, StepIndicator } from "../components/ui";
import {
  useRunStore,
  type RunStore,
} from "../store/run";
import styles from "./Privacy.module.css";

export interface PrivacyProps {
  store?: UseBoundStore<StoreApi<RunStore>>;
}

type CountCategory = {
  key: string;
  aliases: string[];
  label: string;
};

const COUNT_CATEGORIES: CountCategory[] = [
  { key: "cards", aliases: ["cards", "tarjetas"], label: "tarjetas" },
  { key: "clabes", aliases: ["clabes", "cuentas_clabe", "cuentasCLABE"], label: "cuentas CLABE" },
  { key: "emails", aliases: ["emails", "correos"], label: "correos" },
  { key: "phones", aliases: ["phones", "telefonos", "teléfonos"], label: "teléfonos" },
  { key: "names", aliases: ["names", "nombres"], label: "nombres" },
  { key: "rfcs", aliases: ["rfcs", "rfc"], label: "RFC" },
];

export default function Privacy({ store = useRunStore }: PrivacyProps) {
  const step = store((state) => state.step);
  const status = store((state) => state.status);
  const privacyCounts = store((state) => state.privacyCounts);
  const privacySample = store((state) => state.privacySample);
  const loading = store((state) => state.loading);
  const events = store((state) => state.events);
  const loadPrivacySample = store((state) => state.loadPrivacySample);
  const [sampleOpen, setSampleOpen] = useState(false);
  const [ollamaAvailable, setOllamaAvailable] = useState<boolean | null>(null);

  useEffect(() => {
    let active = true;
    void health()
      .then((result) => {
        if (active) setOllamaAvailable(result.ollama);
      })
      .catch(() => {
        if (active) setOllamaAvailable(false);
      });
    return () => {
      active = false;
    };
  }, []);

  const privacyFinished = events.some(
    (event) => event.agent === "privacy" && event.type === "finished"
  );
  const privacyStarted = events.some(
    (event) => event.agent === "privacy" && event.type === "started"
  );
  const progress = privacyFinished ? 100 : privacyStarted ? 65 : status === "redacting" ? 35 : 0;

  const getCount = (category: CountCategory) => {
    for (const alias of category.aliases) {
      const value = privacyCounts[alias];
      if (typeof value === "number") return value;
    }
    return 0;
  };

  const openSample = async () => {
    setSampleOpen(true);
    if (privacySample.length === 0) {
      await loadPrivacySample();
    }
  };

  return (
    <main className={styles.screen}>
      <StepIndicator
        currentStep={step}
        onStepClick={() => undefined}
      />

      <header className={styles.header}>
        <div>
          <p className={styles.eyebrow}>Privacidad local</p>
          <h1>Tachado</h1>
        </div>
        <Badge
          tone={privacyFinished ? "savings" : "attention"}
          dot
        >
          {privacyFinished ? "Completado" : "En proceso"}
        </Badge>
      </header>

      <Card
        title="Protegiendo tus datos"
        subtitle="Se eliminan datos personales antes del análisis"
      >
        <Progress
          value={progress}
          label={privacyFinished ? "Tachado local completado" : "Buscando datos personales"}
          showValue
          tone="savings"
        />
      </Card>

      <section className={styles.countGrid} aria-label="Conteos de privacidad">
        {COUNT_CATEGORIES.map((category) => (
          <Card key={category.key} padding="sm" className={styles.countCard}>
            <span className={styles.countValue}>{getCount(category)}</span>
            <span className={styles.countLabel}>{category.label}</span>
          </Card>
        ))}
      </section>

      <div className={styles.actions}>
        <Badge
          tone={ollamaAvailable ? "savings" : "neutral"}
          dot
          aria-label={
            ollamaAvailable
              ? "IA local activa"
              : "IA local no disponible, solo reglas"
          }
        >
          {ollamaAvailable
            ? "IA local: activa"
            : ollamaAvailable === false
              ? "IA local: no disponible (solo reglas)"
              : "IA local: comprobando…"}
        </Badge>

        <Button
          type="button"
          variant="secondary"
          onClick={openSample}
          loading={loading && sampleOpen}
          loadingLabel="Cargando muestra…"
        >
          Ver muestra
        </Button>
      </div>

      {sampleOpen && <RedactionSample samples={privacySample} />}
    </main>
  );
}
