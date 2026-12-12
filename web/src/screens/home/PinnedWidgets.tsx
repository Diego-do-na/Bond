/**
 * Grid of pinned widgets. Each one recomputes its data with GET /v2/widgets/{id}/data,
 * and can be reloaded, removed or moved (order is kept on this device).
 */
import { useCallback, useEffect, useState } from "react";
import type { BondV2Client, Widget, WidgetData } from "../../api/v2";
import { AgentPresence } from "../../components/AgentPresence";
import { Explain } from "../../components/Explain";
import { Button, ErrorState } from "../../components/ui";
import { navigate } from "../../router";
import { AnswerBlocks } from "./AnswerBlocks";
import { errorMessage, shortDate } from "./homeUtils";
import styles from "./HomeScreen.module.css";

type Load = { state: "loading" } | { state: "error"; message: string } | { state: "ready"; data: WidgetData };

interface WidgetCardProps {
  api: BondV2Client;
  widget: Widget;
  index: number;
  total: number;
  onRemove: (widget: Widget) => Promise<void>;
  onMove: (widget: Widget, delta: -1 | 1) => void;
}

function WidgetCard({ api, widget, index, total, onRemove, onMove }: WidgetCardProps) {
  const [load, setLoad] = useState<Load>({ state: "loading" });
  const [removing, setRemoving] = useState(false);
  const [removeError, setRemoveError] = useState<string | null>(null);

  const fetchData = useCallback(() => {
    setLoad({ state: "loading" });
    api
      .widgetData(widget.id)
      .then((data) => setLoad({ state: "ready", data }))
      .catch((err) => setLoad({ state: "error", message: errorMessage(err, "No pude recalcular este widget.") }));
  }, [api, widget.id]);

  useEffect(fetchData, [fetchData]);

  const remove = async () => {
    setRemoving(true);
    setRemoveError(null);
    try {
      await onRemove(widget);
    } catch (err) {
      setRemoveError(errorMessage(err, "No pude quitarlo."));
      setRemoving(false);
    }
  };

  return (
    <li className={styles.widget} aria-label={`Widget: ${widget.title}`}>
      <header className={styles.widgetHead}>
        <h4 className={styles.widgetTitle}>{widget.title}</h4>
        <div className={styles.widgetTools}>
          <button
            type="button"
            className={styles.toolBtn}
            onClick={() => onMove(widget, -1)}
            disabled={index === 0}
            aria-label={`Mover antes: ${widget.title}`}
            title="Mover antes"
          >
            ←
          </button>
          <button
            type="button"
            className={styles.toolBtn}
            onClick={() => onMove(widget, 1)}
            disabled={index === total - 1}
            aria-label={`Mover después: ${widget.title}`}
            title="Mover después"
          >
            →
          </button>
          <button
            type="button"
            className={styles.toolBtn}
            onClick={fetchData}
            disabled={load.state === "loading"}
            aria-label={`Recargar: ${widget.title}`}
            title="Recargar"
          >
            ↻
          </button>
          <button
            type="button"
            className={styles.toolBtn}
            onClick={remove}
            disabled={removing}
            aria-label={`Quitar: ${widget.title}`}
            title="Quitar"
          >
            ×
          </button>
        </div>
      </header>

      {load.state === "loading" && (
        <div className={styles.inlineState}>
          <AgentPresence state="working" label="Consultor" detail="Recalculando con tus datos actuales…" size={20} />
        </div>
      )}
      {load.state === "error" && <ErrorState compact message={load.message} onRetry={fetchData} />}
      {load.state === "ready" && (
        <>
          <AnswerBlocks blocks={load.data.blocks} compact onOpenLeak={(id) => navigate({ section: "fugas", id })} />
          <footer className={styles.widgetFoot}>
            <Explain explain={load.data.explain} compact />
            <span className={styles.muted}>Calculado {shortDate(load.data.computed_at)}</span>
          </footer>
        </>
      )}
      {removeError && <p className={styles.errorText}>{removeError}</p>}
    </li>
  );
}

export interface PinnedWidgetsProps {
  api: BondV2Client;
  widgets: readonly Widget[] | null;
  error: string | null;
  onRetry: () => void;
  onRemove: (widget: Widget) => Promise<void>;
  onMove: (widget: Widget, delta: -1 | 1) => void;
  onSuggest: (question: string) => void;
}

export function PinnedWidgets({ api, widgets, error, onRetry, onRemove, onMove, onSuggest }: PinnedWidgetsProps) {
  return (
    <section className={styles.widgets} aria-labelledby="home-widgets-title">
      <header className={styles.sectionHead}>
        <span className={styles.sectionIndex} aria-hidden="true">
          03
        </span>
        <h3 id="home-widgets-title" className={styles.sectionTitle}>
          Fijados en Inicio
        </h3>
        <span className={styles.sectionRule} aria-hidden="true" />
      </header>

      {error && <ErrorState compact message={error} onRetry={onRetry} />}

      {!error && widgets === null && (
        <div className={styles.inlineState}>
          <AgentPresence state="working" label="Consultor" detail="Cargando tus widgets…" size={22} />
        </div>
      )}

      {!error && widgets !== null && widgets.length === 0 && (
        <div className={styles.emptyBox}>
          <p>
            Aún no fijas nada. Pregunta algo y usa <strong>Fijar en Inicio</strong>: la respuesta se recalcula sola con
            tus datos.
          </p>
          <Button size="sm" variant="secondary" onClick={() => onSuggest("¿Cuánto gasté en comida este trimestre?")}>
            Probar: comida este trimestre
          </Button>
        </div>
      )}

      {widgets && widgets.length > 0 && (
        <ul className={styles.widgetGrid}>
          {widgets.map((w, i) => (
            <WidgetCard
              key={w.id}
              api={api}
              widget={w}
              index={i}
              total={widgets.length}
              onRemove={onRemove}
              onMove={onMove}
            />
          ))}
        </ul>
      )}
    </section>
  );
}
