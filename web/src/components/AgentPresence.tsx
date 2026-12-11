/**
 * Agent presence: the Bond mark's four rising dots, animated by state.
 * - idle: dots dim and still.
 * - working: a wave climbs the dots.
 * - waiting: the largest dot turns amber and blinks slowly (needs the user's approval).
 * - done: all dots solid.
 * - error: dots turn red.
 * Always pair it with text; the dots alone mean nothing to a screen reader.
 */
import styles from "./AgentPresence.module.css";

export type PresenceState = "idle" | "working" | "waiting" | "done" | "error";

const DOTS: ReadonlyArray<readonly [number, number, number]> = [
  [9, 37, 2.8],
  [18, 31, 3.8],
  [28.5, 23.5, 5],
  [40, 13, 6.4],
];

export interface AgentPresenceProps {
  state: PresenceState;
  /** Agent or status name, e.g. "Auditor". */
  label?: string;
  /** One-line detail, e.g. "Buscando cargos recurrentes…". */
  detail?: string;
  size?: number;
  className?: string;
}

export function AgentPresence({
  state,
  label,
  detail,
  size = 28,
  className,
}: AgentPresenceProps) {
  return (
    <span
      className={`${styles.presence} ${className ?? ""}`}
      data-state={state}
      role="status"
    >
      <svg
        className={styles.mark}
        width={size}
        height={size}
        viewBox="0 0 48 48"
        aria-hidden="true"
      >
        {DOTS.map(([cx, cy, r], i) => (
          <circle
            key={i}
            className={i === DOTS.length - 1 ? styles.lead : styles.dot}
            style={{ animationDelay: `${i * 0.14}s` }}
            cx={cx}
            cy={cy}
            r={r}
          />
        ))}
      </svg>
      {(label || detail) && (
        <span className={styles.text}>
          {label && <b>{label}</b>}
          {detail && <small>{detail}</small>}
        </span>
      )}
    </span>
  );
}
