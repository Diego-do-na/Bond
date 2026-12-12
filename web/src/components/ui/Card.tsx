/**
 * Card / Panel — Straight-edged container (radius 0) with glass or solid
 * surface, optional header/footer slots, and semantic tone borders.
 *
 * `Card` defaults to `surface="glass"`; `Panel` defaults to `surface="solid"`.
 *
 * Props:
 * - `surface`: `"glass" | "solid"` (Card default `"glass"`, Panel default `"solid"`).
 * - `tone`: `"default" | "savings" | "attention" | "danger"` (default `"default"`).
 * - `padding`: `"none" | "sm" | "md" | "lg"` (default `"md"`).
 * - `title`, `subtitle`, `headerAction`, `footer`: optional structural slots.
 * - `as`: `"div" | "section" | "article"` (default `"div"`).
 *
 * Example:
 * ```tsx
 * <Card surface="glass" title="Ahorro detectado" headerAction={<Badge tone="savings">Listo</Badge>}>
 *   <Money amount="13188.00" size="xl" tone="savings" suffix="/año" />
 * </Card>
 * <Panel title="Detalle técnico">…</Panel>
 * ```
 */
import type { HTMLAttributes, ReactNode } from "react";
import styles from "./Card.module.css";

export type CardSurface = "glass" | "solid";
export type CardTone = "default" | "savings" | "attention" | "danger";
export type CardPadding = "none" | "sm" | "md" | "lg";

export interface CardProps extends Omit<HTMLAttributes<HTMLElement>, "title"> {
  surface?: CardSurface;
  title?: ReactNode;
  subtitle?: ReactNode;
  headerAction?: ReactNode;
  footer?: ReactNode;
  tone?: CardTone;
  padding?: CardPadding;
  as?: "div" | "section" | "article";
  children: ReactNode;
}

const PADDING_CLASS: Record<CardPadding, string> = {
  none: styles.padNone,
  sm: styles.padSm,
  md: styles.padMd,
  lg: styles.padLg,
};

export function Card({
  surface = "glass",
  title,
  subtitle,
  headerAction,
  footer,
  tone = "default",
  padding = "md",
  as: Tag = "div",
  className,
  children,
  ...rest
}: CardProps) {
  const classes = [
    styles.card,
    styles[surface],
    styles[tone],
    PADDING_CLASS[padding],
    className ?? "",
  ]
    .filter(Boolean)
    .join(" ");

  const hasHeader = Boolean(title || subtitle || headerAction);

  return (
    <Tag className={classes} data-surface={surface} {...rest}>
      {hasHeader && (
        <div className={styles.header}>
          <div className={styles.headerText}>
            {title && <h3 className={styles.title}>{title}</h3>}
            {subtitle && <p className={styles.subtitle}>{subtitle}</p>}
          </div>
          {headerAction && (
            <div className={styles.headerAction}>{headerAction}</div>
          )}
        </div>
      )}
      <div className={styles.body}>{children}</div>
      {footer && <div className={styles.footer}>{footer}</div>}
    </Tag>
  );
}

/** Solid-surface shorthand for `Card` (`surface="solid"` by default). */
export function Panel({ surface = "solid", ...props }: CardProps) {
  return <Card surface={surface} {...props} />;
}
