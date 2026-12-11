import type { HTMLAttributes, ReactNode } from "react";
import { LEAK_KIND_META, type LeakKind } from "../../theme";
import styles from "./Badge.module.css";

export type BadgeTone = "neutral" | "savings" | "attention" | "danger" | "info";

export interface BadgeProps extends HTMLAttributes<HTMLSpanElement> {
  /** Leak kind from Bond's data contract; sets color and default es-MX label. */
  kind?: LeakKind;
  /** Semantic tone for non-leak badges. Ignored when `kind` is provided. */
  tone?: BadgeTone;
  /** Optional status dot before the label. */
  dot?: boolean;
  children?: ReactNode;
}

export function Badge({
  kind,
  tone = "neutral",
  dot = false,
  className,
  children,
  ...rest
}: BadgeProps) {
  const variantClass = kind ? styles[kind] : styles[tone];
  const content = children ?? (kind ? LEAK_KIND_META[kind].label : null);

  const classes = [styles.badge, variantClass, className ?? ""]
    .filter(Boolean)
    .join(" ");

  return (
    <span className={classes} data-leak-kind={kind} {...rest}>
      {dot && <span className={styles.dot} aria-hidden="true" />}
      {content}
    </span>
  );
}
