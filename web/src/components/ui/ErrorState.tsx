/**
 * ErrorState — Accessible error banner/block (`role="alert"`, radius 0)
 * with a clear message, optional mono error code, and a retry action.
 *
 * Props:
 * - `title`: short heading (default `"No pudimos cargar esta sección"`).
 * - `message`: human-readable Spanish error message.
 * - `code`: optional API error code shown in Geist Mono (e.g. `"network_error"`).
 * - `onRetry`: callback for the retry button; omitted if not retryable.
 * - `retryLabel`: label for the retry button (default `"Reintentar"`).
 * - `retrying`: puts the retry button into its loading state.
 * - `compact`: single-row layout for tight spaces.
 *
 * Example:
 * ```tsx
 * <ErrorState
 *   message="El servidor local no respondió a tiempo."
 *   code="network_error"
 *   onRetry={reload}
 * />
 * ```
 */
import type { HTMLAttributes } from "react";
import { Button } from "./Button";
import styles from "./ErrorState.module.css";

export interface ErrorStateProps extends HTMLAttributes<HTMLDivElement> {
  title?: string;
  message: string;
  code?: string;
  onRetry?: () => void;
  retryLabel?: string;
  retrying?: boolean;
  compact?: boolean;
}

export function ErrorState({
  title = "No pudimos cargar esta sección",
  message,
  code,
  onRetry,
  retryLabel = "Reintentar",
  retrying = false,
  compact = false,
  className,
  ...rest
}: ErrorStateProps) {
  return (
    <div
      role="alert"
      className={`${styles.error} ${compact ? styles.compact : ""} ${className ?? ""}`}
      {...rest}
    >
      <div className={styles.content}>
        <div className={styles.titleRow}>
          <span className={styles.title}>{title}</span>
          {code && <span className={styles.code}>{code}</span>}
        </div>
        <p className={styles.message}>{message}</p>
      </div>
      {onRetry && (
        <div className={styles.actions}>
          <Button
            variant="secondary"
            size="sm"
            onClick={onRetry}
            loading={retrying}
            loadingLabel="Reintentando…"
          >
            {retryLabel}
          </Button>
        </div>
      )}
    </div>
  );
}
