/**
 * Input & Textarea — Straight-edged form fields (radius 0) with accessible
 * labels, hints, error messages (`aria-invalid` + `aria-describedby`), optional
 * prefix/suffix adornments, and monospace mode.
 *
 * Props (`InputProps` / `TextareaProps`):
 * - `label`: visible `<label>` bound to the field `id`.
 * - `hint`: helper text displayed below the input.
 * - `error`: validation error message; marks field `aria-invalid="true"`.
 * - `mono`: uses Geist Mono (for amounts, codes, or YAML/queries).
 * - `prefix` / `suffix` (`Input` only): inline adornments (e.g. `"$"`, `"MXN"`).
 *
 * Example:
 * ```tsx
 * <Input label="Límite mensual" prefix="$" suffix="MXN" mono placeholder="4000.00" />
 * <Textarea label="Regla del agente" placeholder="Avísame si gasto más de…" />
 * ```
 */
import {
  forwardRef,
  useId,
  type InputHTMLAttributes,
  type ReactNode,
  type TextareaHTMLAttributes,
} from "react";
import styles from "./Input.module.css";

export interface InputProps
  extends Omit<InputHTMLAttributes<HTMLInputElement>, "prefix"> {
  label?: string;
  hint?: string;
  error?: string;
  prefix?: ReactNode;
  suffix?: ReactNode;
  mono?: boolean;
}

export const Input = forwardRef<HTMLInputElement, InputProps>(function Input(
  {
    id: providedId,
    label,
    hint,
    error,
    prefix,
    suffix,
    mono = false,
    className,
    "aria-describedby": describedByProp,
    ...rest
  },
  ref
) {
  const autoId = useId();
  const id = providedId ?? autoId;
  const hintId = `${id}-hint`;
  const errorId = `${id}-error`;

  const describedBy = [
    describedByProp,
    error ? errorId : undefined,
    hint ? hintId : undefined,
  ]
    .filter(Boolean)
    .join(" ");

  return (
    <div className={`${styles.field} ${className ?? ""}`}>
      {label && (
        <label htmlFor={id} className={styles.label}>
          {label}
        </label>
      )}
      <div className={`${styles.controlWrap} ${error ? styles.invalid : ""}`}>
        {prefix && <span className={styles.adornment}>{prefix}</span>}
        <input
          ref={ref}
          id={id}
          className={`${styles.input} ${mono ? styles.mono : ""}`}
          aria-invalid={error ? true : undefined}
          aria-describedby={describedBy || undefined}
          {...rest}
        />
        {suffix && (
          <span className={`${styles.adornment} ${styles.suffix}`}>{suffix}</span>
        )}
      </div>
      {error && (
        <p id={errorId} className={styles.error} role="alert">
          {error}
        </p>
      )}
      {hint && !error && (
        <p id={hintId} className={styles.hint}>
          {hint}
        </p>
      )}
    </div>
  );
});

export interface TextareaProps
  extends TextareaHTMLAttributes<HTMLTextAreaElement> {
  label?: string;
  hint?: string;
  error?: string;
  mono?: boolean;
}

export const Textarea = forwardRef<HTMLTextAreaElement, TextareaProps>(
  function Textarea(
    {
      id: providedId,
      label,
      hint,
      error,
      mono = false,
      className,
      "aria-describedby": describedByProp,
      ...rest
    },
    ref
  ) {
    const autoId = useId();
    const id = providedId ?? autoId;
    const hintId = `${id}-hint`;
    const errorId = `${id}-error`;

    const describedBy = [
      describedByProp,
      error ? errorId : undefined,
      hint ? hintId : undefined,
    ]
      .filter(Boolean)
      .join(" ");

    return (
      <div className={`${styles.field} ${className ?? ""}`}>
        {label && (
          <label htmlFor={id} className={styles.label}>
            {label}
          </label>
        )}
        <div className={`${styles.controlWrap} ${error ? styles.invalid : ""}`}>
          <textarea
            ref={ref}
            id={id}
            className={`${styles.textarea} ${mono ? styles.mono : ""}`}
            aria-invalid={error ? true : undefined}
            aria-describedby={describedBy || undefined}
            {...rest}
          />
        </div>
        {error && (
          <p id={errorId} className={styles.error} role="alert">
            {error}
          </p>
        )}
        {hint && !error && (
          <p id={hintId} className={styles.hint}>
            {hint}
          </p>
        )}
      </div>
    );
  }
);
