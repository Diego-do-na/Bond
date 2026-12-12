/**
 * Button — Straight-edged action button (radius 0) with primary, secondary,
 * ghost and danger variants, three sizes, and an accessible loading state.
 *
 * Props:
 * - `variant`: `"primary" | "secondary" | "ghost" | "danger"` (default `"primary"`).
 * - `size`: `"sm" | "md" | "lg"` (default `"md"`).
 * - `loading`: disables the button, sets `aria-busy="true"` and shows a spinner.
 * - `loadingLabel`: optional text shown while `loading` is true.
 * - `icon`: optional leading icon node.
 * - `fullWidth`: stretches to 100% width.
 * - All standard `ButtonHTMLAttributes<HTMLButtonElement>`.
 *
 * Example:
 * ```tsx
 * <Button variant="primary" size="md" loading={saving} loadingLabel="Enviando…">
 *   Enviar baja
 * </Button>
 * ```
 */
import type { ButtonHTMLAttributes, ReactNode } from "react";
import styles from "./Button.module.css";

export type ButtonVariant = "primary" | "secondary" | "ghost" | "danger";
export type ButtonSize = "sm" | "md" | "lg";

export interface ButtonProps extends ButtonHTMLAttributes<HTMLButtonElement> {
  variant?: ButtonVariant;
  size?: ButtonSize;
  loading?: boolean;
  loadingLabel?: string;
  icon?: ReactNode;
  fullWidth?: boolean;
  children: ReactNode;
}

export function Button({
  variant = "primary",
  size = "md",
  loading = false,
  loadingLabel,
  icon,
  fullWidth = false,
  disabled,
  type = "button",
  className,
  children,
  ...rest
}: ButtonProps) {
  const isDisabled = Boolean(disabled || loading);
  const classes = [
    styles.button,
    styles[variant],
    styles[size],
    fullWidth ? styles.fullWidth : "",
    className ?? "",
  ]
    .filter(Boolean)
    .join(" ");

  return (
    <button
      type={type}
      className={classes}
      disabled={isDisabled}
      aria-busy={loading || undefined}
      {...rest}
    >
      {loading ? (
        <span className={styles.spinner} aria-hidden="true" />
      ) : (
        icon && (
          <span className={styles.icon} aria-hidden="true">
            {icon}
          </span>
        )
      )}
      <span>{loading && loadingLabel ? loadingLabel : children}</span>
    </button>
  );
}
