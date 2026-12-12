/**
 * EmptyState — Straight-edged useful empty state (radius 0) with title,
 * explanation, optional icon/presence media, and primary/secondary actions.
 *
 * Props:
 * - `title`: main message (e.g. `"Todavía no hay estados de cuenta"`).
 * - `description`: helpful explanation of what to do next.
 * - `media`: optional icon or `<AgentPresence />`.
 * - `action`: primary action node (e.g. `<Button>`).
 * - `secondaryAction`: optional secondary action node.
 * - `compact`: reduced padding for inline panels.
 *
 * Example:
 * ```tsx
 * <EmptyState
 *   title="Aún no hay movimientos en este periodo"
 *   description="Suelta un estado de cuenta PDF o prueba con datos de ejemplo."
 *   action={<Button variant="primary">Probar con datos de ejemplo</Button>}
 * />
 * ```
 */
import type { HTMLAttributes, ReactNode } from "react";
import styles from "./EmptyState.module.css";

export interface EmptyStateProps extends HTMLAttributes<HTMLDivElement> {
  title: string;
  description?: string;
  media?: ReactNode;
  action?: ReactNode;
  secondaryAction?: ReactNode;
  compact?: boolean;
}

export function EmptyState({
  title,
  description,
  media,
  action,
  secondaryAction,
  compact = false,
  className,
  ...rest
}: EmptyStateProps) {
  return (
    <div
      className={`${styles.empty} ${compact ? styles.compact : ""} ${className ?? ""}`}
      {...rest}
    >
      {media && <div className={styles.media}>{media}</div>}
      <h3 className={styles.title}>{title}</h3>
      {description && <p className={styles.description}>{description}</p>}
      {(action || secondaryAction) && (
        <div className={styles.actions}>
          {action}
          {secondaryAction}
        </div>
      )}
    </div>
  );
}
