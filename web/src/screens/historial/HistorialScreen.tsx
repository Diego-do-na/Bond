/** Historial: todas las conversaciones con el Consultor; abrir una la retoma en Inicio. */
import { useCallback, useEffect, useState } from "react";
import { api as defaultApi, type BondV2Client, type ConversationSummary } from "../../api/v2";
import { Button, ErrorState, Skeleton } from "../../components/ui";
import { buildHash, navigate } from "../../router";
import { errorMessage, shortDate } from "../home/homeUtils";
import styles from "./HistorialScreen.module.css";

export function HistorialScreen({ api = defaultApi }: { api?: BondV2Client }) {
  const [items, setItems] = useState<ConversationSummary[] | null>(null);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(() => {
    setError(null);
    api
      .listConversations()
      .then((res) => setItems(res.items))
      .catch((err) => setError(errorMessage(err, "No pude cargar el historial.")));
  }, [api]);

  useEffect(load, [load]);

  return (
    <section className={styles.screen} aria-labelledby="historial-title" data-screen="historial">
      <header className={styles.head}>
        <h2 id="historial-title">Historial</h2>
        <Button variant="secondary" onClick={() => navigate({ section: "inicio" })}>
          Nueva conversación
        </Button>
      </header>
      {error && <ErrorState message={error} onRetry={load} />}
      {!error && items === null && <Skeleton lines={5} />}
      {!error && items !== null && items.length === 0 && (
        <p className={styles.empty}>Tus conversaciones con el Consultor aparecerán aquí.</p>
      )}
      {items && items.length > 0 && (
        <ol className={styles.list}>
          {items.map((c) => (
            <li key={c.id}>
              <a className={styles.item} href={buildHash({ section: "inicio", conversationId: c.id })}>
                <span className={styles.title}>{c.title}</span>
                <span className={styles.meta}>
                  {c.turns_count} {c.turns_count === 1 ? "pregunta" : "preguntas"}
                </span>
                <span className={styles.date}>{shortDate(c.updated_at)}</span>
              </a>
            </li>
          ))}
        </ol>
      )}
    </section>
  );
}

export default HistorialScreen;
