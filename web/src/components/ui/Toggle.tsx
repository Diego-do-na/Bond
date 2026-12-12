/**
 * Toggle — Straight-edged accessible switch (`role="switch"`, radius 0)
 * for boolean settings such as airplane mode or pausing an agent.
 *
 * Props:
 * - `label`: visible switch label.
 * - `description`: optional helper line beneath the label.
 * - `checked`: controlled boolean value.
 * - `defaultChecked`: initial value when uncontrolled.
 * - `onChange`: `(checked: boolean) => void`.
 * - `disabled`: disables interaction.
 *
 * Example:
 * ```tsx
 * <Toggle
 *   label="Modo avión"
 *   description="Fuerza respuestas locales sin salir a internet."
 *   checked={airplane}
 *   onChange={setAirplane}
 * />
 * ```
 */
import { useId, useState } from "react";
import styles from "./Toggle.module.css";

export interface ToggleProps {
  label: string;
  description?: string;
  checked?: boolean;
  defaultChecked?: boolean;
  onChange?: (checked: boolean) => void;
  disabled?: boolean;
  className?: string;
}

export function Toggle({
  label,
  description,
  checked: controlledChecked,
  defaultChecked = false,
  onChange,
  disabled = false,
  className,
}: ToggleProps) {
  const [internalChecked, setInternalChecked] = useState(defaultChecked);
  const checked =
    controlledChecked !== undefined ? controlledChecked : internalChecked;
  const labelId = useId();
  const descId = useId();

  const toggle = () => {
    if (disabled) return;
    const next = !checked;
    if (controlledChecked === undefined) {
      setInternalChecked(next);
    }
    onChange?.(next);
  };

  return (
    <div
      className={`${styles.row} ${disabled ? styles.disabled : ""} ${className ?? ""}`}
      onClick={toggle}
    >
      <button
        type="button"
        role="switch"
        aria-checked={checked}
        aria-labelledby={labelId}
        aria-describedby={description ? descId : undefined}
        disabled={disabled}
        className={styles.track}
        onClick={(event) => {
          event.stopPropagation();
          toggle();
        }}
      >
        <span className={styles.thumb} aria-hidden="true" />
      </button>
      <span className={styles.text}>
        <span id={labelId} className={styles.label}>
          {label}
        </span>
        {description && (
          <span id={descId} className={styles.description}>
            {description}
          </span>
        )}
      </span>
    </div>
  );
}
