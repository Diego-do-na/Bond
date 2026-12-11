import { Button, Card } from "./ui";
import type { StoreError } from "../store/run";

export interface ErrorScreenProps {
  errors: readonly StoreError[];
  onRetry: () => void;
}

export function ErrorScreen({ errors, onRetry }: ErrorScreenProps) {
  const latestError = errors[errors.length - 1];

  return (
    <main
      style={{
        margin: "0 auto",
        maxWidth: 720,
        padding: "24px 20px",
        width: "100%",
      }}
    >
      <Card padding="lg" tone="attention">
        <div role="alert">
          <h2 style={{ marginTop: 0 }}>No pudimos completar el análisis</h2>
          <p>
            {latestError?.message ??
              "Ocurrió un error inesperado durante el análisis."}
          </p>
          <p>Vuelve a intentarlo para analizar tus estados de cuenta.</p>
          <Button type="button" onClick={onRetry}>
            Reintentar
          </Button>
        </div>
      </Card>
    </main>
  );
}
