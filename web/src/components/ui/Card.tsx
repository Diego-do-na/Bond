import type { HTMLAttributes, ReactNode } from "react";
import styles from "./Card.module.css";

export type CardTone = "default" | "savings" | "attention" | "danger";
export type CardPadding = "none" | "sm" | "md" | "lg";

export interface CardProps extends Omit<HTMLAttributes<HTMLElement>, "title"> {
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
    styles[tone],
    PADDING_CLASS[padding],
    className ?? "",
  ]
    .filter(Boolean)
    .join(" ");

  const hasHeader = Boolean(title || subtitle || headerAction);

  return (
    <Tag className={classes} {...rest}>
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
