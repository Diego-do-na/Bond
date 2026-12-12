/**
 * ReplayBar — Timeline scrubber and transport controls (Play/Pause, step,
 * 1×/4× speed) that drive `TeamMap` during an analysis replay.
 */
import type { ActivityEntry, AgentId } from "../../../api/v2";
import { Badge, Button } from "../../../components/ui";
import { EVENT_TYPE_LABELS, formatEventTime } from "../team/explainHelpers";
import styles from "./ReplayBar.module.css";

export type ReplaySpeed = 1 | 4;

export interface ReplayBarProps {
  events: readonly ActivityEntry[];
  agentNames: ReadonlyMap<AgentId, string>;
  runLabel: string;
  index: number;
  playing: boolean;
  speed: ReplaySpeed;
  onIndexChange: (index: number) => void;
  onPlayingChange: (playing: boolean) => void;
  onSpeedChange: (speed: ReplaySpeed) => void;
  onReset: () => void;
}

function eventBadgeTone(
  type: ActivityEntry["type"]
): "savings" | "attention" | "danger" | "info" | "neutral" {
  if (type === "error") return "danger";
  if (type === "budget") return "attention";
  if (type === "decision" || type === "finished") return "savings";
  if (type === "tool_call" || type === "tool_result") return "info";
  return "neutral";
}

export function ReplayBar({
  events,
  agentNames,
  runLabel,
  index,
  playing,
  speed,
  onIndexChange,
  onPlayingChange,
  onSpeedChange,
  onReset,
}: ReplayBarProps) {
  const total = events.length;
  const clampedIndex = total > 0 ? Math.min(Math.max(0, index), total - 1) : 0;
  const current = total > 0 ? events[clampedIndex] : null;

  const handlePlayToggle = () => {
    if (total === 0) return;
    if (!playing && clampedIndex >= total - 1) {
      onIndexChange(0);
    }
    onPlayingChange(!playing);
  };

  return (
    <section
      className={styles.bar}
      role="region"
      aria-label="Controles de repetición"
      data-testid="replay-bar"
    >
      <div className={styles.controlsRow}>
        <div className={styles.transport}>
          <Button
            variant="primary"
            size="sm"
            disabled={total === 0}
            onClick={handlePlayToggle}
          >
            {playing ? "Pausar" : "Reproducir"}
          </Button>
          <Button
            variant="ghost"
            size="sm"
            disabled={total === 0 || clampedIndex <= 0}
            onClick={() => {
              onPlayingChange(false);
              onIndexChange(Math.max(0, clampedIndex - 1));
            }}
          >
            Anterior
          </Button>
          <Button
            variant="ghost"
            size="sm"
            disabled={total === 0 || clampedIndex >= total - 1}
            onClick={() => {
              onPlayingChange(false);
              onIndexChange(Math.min(total - 1, clampedIndex + 1));
            }}
          >
            Siguiente
          </Button>
          <Button
            variant="ghost"
            size="sm"
            disabled={total === 0}
            onClick={onReset}
          >
            Reiniciar
          </Button>

          <div className={styles.speedGroup} role="group" aria-label="Velocidad de repetición">
            <button
              type="button"
              className={`${styles.speedBtn} ${speed === 1 ? styles.speedBtnActive : ""}`}
              aria-pressed={speed === 1}
              onClick={() => onSpeedChange(1)}
            >
              1×
            </button>
            <button
              type="button"
              className={`${styles.speedBtn} ${speed === 4 ? styles.speedBtnActive : ""}`}
              aria-pressed={speed === 4}
              onClick={() => onSpeedChange(4)}
            >
              4×
            </button>
          </div>
        </div>

        <div className={styles.progressMeta}>
          <span>{runLabel}</span>
          <span>·</span>
          <span>
            Paso {total === 0 ? 0 : clampedIndex + 1} de {total}
          </span>
        </div>
      </div>

      <div className={styles.scrubberWrap}>
        <input
          type="range"
          min={0}
          max={Math.max(0, total - 1)}
          value={clampedIndex}
          disabled={total <= 1}
          aria-label="Línea de tiempo de la repetición"
          className={styles.scrubber}
          onChange={(e) => {
            onPlayingChange(false);
            onIndexChange(Number(e.target.value));
          }}
        />
        {total > 0 && (
          <div className={styles.ticks} aria-hidden="true">
            {events.map((ev, i) => (
              <span
                key={`${ev.ts}-${ev.agent}-${i}`}
                className={`${styles.tick} ${
                  i === clampedIndex
                    ? styles.tickCurrent
                    : i < clampedIndex
                      ? styles.tickVisited
                      : ""
                }`}
              />
            ))}
          </div>
        )}
      </div>

      {current && (
        <div className={styles.currentEvent} aria-live="polite">
          <time className={styles.currentTime} dateTime={current.ts}>
            {formatEventTime(current.ts)}
          </time>
          <Badge tone={eventBadgeTone(current.type)}>
            {EVENT_TYPE_LABELS[current.type] ?? current.type}
          </Badge>
          <span className={styles.currentAgent}>
            {agentNames.get(current.agent) ?? current.agent}
          </span>
          <span className={styles.currentMessage}>{current.message}</span>
        </div>
      )}
    </section>
  );
}

export default ReplayBar;
