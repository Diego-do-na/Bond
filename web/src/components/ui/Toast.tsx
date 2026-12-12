/**
 * Toast & ToastStack — Straight-edged transient notifications (radius 0)
 * with semantic tones, optional action, close button, and auto-dismiss.
 *
 * Uses `role="alert"` for `"danger"` and `"attention"`, and `aria-live="polite"`
 * for `"info"` and `"savings"` (avoids `role="status"` so it does not collide
 * with `AgentPresence`).
 *
 * Props (`ToastProps`):
 * - `title`: main notification text.
 * - `description`: optional detail line.
 * - `tone`: `"info" | "savings" | "attention" | "danger"` (default `"info"`).
 * - `action`: optional inline action node.
 * - `onClose`: called when dismissed or after `duration` ms.
 * - `duration`: auto-dismiss delay in ms (optional; omit to stay open).
 * - `closeLabel`: accessible close button label (default `"Cerrar aviso"`).
 *
 * Example:
 * ```tsx
 * <Toast
 *   tone="savings"
 *   title="Fuga marcada como resuelta"
 *   description="Se sumaron $2,748.00/año al ahorro confirmado."
 *   onClose={dismiss}
 * />
 * ```
 */
import { useEffect, type ReactNode } from "react";
import styles from "./Toast.module.css";

export type ToastTone = "info" | "savings" | "attention" | "danger";

export interface ToastProps {
  title: string;
  description?: string;
  tone?: ToastTone;
  action?: ReactNode;
  onClose?: () => void;
  /** Auto-dismiss delay in milliseconds. Omit for persistent toast. */
  duration?: number;
  closeLabel?: string;
  className?: string;
}

export function Toast({
  title,
  description,
  tone = "info",
  action,
  onClose,
  duration,
  closeLabel = "Cerrar aviso",
  className,
}: ToastProps) {
  useEffect(() => {
    if (!duration || duration <= 0 || !onClose) return;
    const timer = window.setTimeout(onClose, duration);
    return () => window.clearTimeout(timer);
  }, [duration, onClose]);

  const urgent = tone === "danger" || tone === "attention";

  return (
    <div
      role={urgent ? "alert" : undefined}
      aria-live={urgent ? "assertive" : "polite"}
      className={`${styles.toast} ${styles[tone]} ${className ?? ""}`}
    >
      <div className={styles.body}>
        <span className={styles.title}>{title}</span>
        {description && <span className={styles.description}>{description}</span>}
      </div>
      {(action || onClose) && (
        <div className={styles.controls}>
          {action}
          {onClose && (
            <button
              type="button"
              className={styles.closeBtn}
              onClick={onClose}
              aria-label={closeLabel}
            >
              ×
            </button>
          )}
        </div>
      )}
    </div>
  );
}

/** Fixed bottom-right stack container for active `Toast` items. */
export function ToastStack({
  children,
  className,
}: {
  children: ReactNode;
  className?: string;
}) {
  return <div className={`${styles.stack} ${className ?? ""}`}>{children}</div>;
}
