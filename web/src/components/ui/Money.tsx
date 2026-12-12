/**
 * Money — Tabular Geist Mono currency display formatted in es-MX (default MXN).
 * Accepts both `number` and Decimal `string` amounts.
 *
 * Props:
 * - `amount`: `number | string` (e.g. `1099` or `"1099.00"`).
 * - `currency`: ISO 4217 code (default `"MXN"`).
 * - `showSign`: prefixes positive non-zero values with `"+"`.
 * - `suffix`: optional unit suffix such as `"/mes"` or `"/año"`.
 * - `size`: `"sm" | "base" | "lg" | "xl" | "xxl"` (default `"base"`).
 * - `tone`: `"default" | "savings" | "attention" | "danger" | "muted"`.
 *
 * Example:
 * ```tsx
 * <Money amount="29044.00" size="xl" tone="savings" suffix="/año" />
 * ```
 */
import type { HTMLAttributes } from "react";
import styles from "./Money.module.css";

export type MoneySize = "sm" | "base" | "lg" | "xl" | "xxl";
export type MoneyTone = "default" | "savings" | "attention" | "danger" | "muted";

export interface FormatMoneyOptions {
  currency?: string;
  showSign?: boolean;
}

/**
 * Formats a numeric or Decimal-string amount in es-MX currency (default MXN).
 * When `showSign` is true, positive non-zero values are prefixed with "+".
 */
export function formatMoney(
  amount: number | string,
  { currency = "MXN", showSign = false }: FormatMoneyOptions = {}
): string {
  const numeric = typeof amount === "string" ? Number(amount) : amount;
  const safeValue = Number.isFinite(numeric) ? numeric : 0;

  const formatter = new Intl.NumberFormat("es-MX", {
    style: "currency",
    currency,
    minimumFractionDigits: 2,
    maximumFractionDigits: 2,
  });

  const formattedAbs = formatter.format(Math.abs(safeValue));

  if (safeValue < 0) {
    return `-${formattedAbs}`;
  }
  if (showSign && safeValue > 0) {
    return `+${formattedAbs}`;
  }
  return formattedAbs;
}

export interface MoneyProps extends HTMLAttributes<HTMLSpanElement> {
  /** Monetary amount as number or Decimal string (e.g. "219.00"). */
  amount: number | string;
  /** ISO 4217 currency code. Defaults to "MXN". */
  currency?: string;
  /** Prefix positive amounts with "+" (negative amounts always show "-"). */
  showSign?: boolean;
  /** Optional unit suffix such as "/mes" or "/año". */
  suffix?: string;
  size?: MoneySize;
  tone?: MoneyTone;
}

export function Money({
  amount,
  currency = "MXN",
  showSign = false,
  suffix,
  size = "base",
  tone = "default",
  className,
  ...rest
}: MoneyProps) {
  const formatted = formatMoney(amount, { currency, showSign });
  const classes = [styles.money, styles[size], styles[tone], className ?? ""]
    .filter(Boolean)
    .join(" ");

  return (
    <span className={classes} {...rest}>
      {formatted}
      {suffix && <span className={styles.suffix}>{suffix}</span>}
    </span>
  );
}
