/** Collapsible secondary column with the conversation history (most recent first). */
import type { ConversationSummary } from "../../api/v2";
import { Button, ErrorState, Skeleton } from "../../components/ui";
import { buildHash } from "../../router";
import { shortDate } from "./homeUtils";
import styles from "./HomeScreen.module.css";

export interface HistoryColumnProps {
  items: readonly ConversationSummary[] | null;
  error: string | null;
  activeId: string | null;
  open: boolean;
  onToggle: () => void;
  onRetry: () => void;
  onNew: () => void;
}

export function HistoryColumn({ items, error, activeId, open, onToggle, onRetry, onNew }: HistoryColumnProps) {
  return (
    <aside className={styles.history} data-open={open || undefined} aria-label="Historial de conversaciones">
      <div className={styles.historyHead}>
        <button
          type="button"
          className={styles.toolBtn}
          onClick={onToggle}
          aria-expanded={open}
          aria-controls="home-history-list"
          aria-label={open ? "Ocultar historial" : "Mostrar historial"}
          title={open ? "Ocultar historial" : "Mostrar historial"}
        >
          {open ? "›" : "‹"}
        </button>
        {open && <h3 className={styles.sectionTitle}>Historial</h3>}
      </div>

      {open && (
        <div id="home-history-list" className={styles.historyBody}>
          <Button size="sm" variant="secondary" fullWidth onClick={onNew}>
            Nueva conversación
          </Button>
          {error && <ErrorState compact message={error} onRetry={onRetry} />}
          {!error && items === null && <Skeleton lines={4} />}
          {!error && items !== null && items.length === 0 && (
            <p className={styles.emptyLine}>Tus conversaciones con el Consultor aparecerán aquí.</p>
          )}
          {items && items.length > 0 && (
            <ol className={styles.historyList}>
              {items.map((c) => (
                <li key={c.id}>
                  <a
                    className={styles.historyItem}
                    href={buildHash({ section: "inicio", conversationId: c.id })}
                    aria-current={c.id === activeId ? "true" : undefined}
                  >
                    <span className={styles.historyTitle}>{c.title}</span>
                    <span className={styles.historyMeta}>
                      {shortDate(c.updated_at)} · {c.turns_count} {c.turns_count === 1 ? "pregunta" : "preguntas"}
                    </span>
                  </a>
                </li>
              ))}
            </ol>
          )}
        </div>
      )}
    </aside>
  );
}
