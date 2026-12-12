/**
 * TraceLink — Turns a figure into a clickable link with a `[N mov.]` badge and
 * a popover listing the backing transactions ("¿De dónde sale?").
 *
 * Resolution order for `txRefs`:
 * 1. `transactions` prop (array or ID map), if provided.
 * 2. `resolveTransactions` prop (sync or async), invoked when opened.
 * 3. Built-in v2 fixture lookup (`fixture("transactions")`), so mock mode and
 *    demo IDs work out of the box. Any unresolved ID still renders cleanly.
 *
 * Props:
 * - `txRefs`: array of transaction IDs backing the figure.
 * - `children`: optional figure or element (e.g. `<Money amount="495.88" />`).
 * - `transactions`: optional pre-loaded transactions (`Transaction[]` or map).
 * - `resolveTransactions`: optional sync/async resolver for transaction IDs.
 * - `align`: popover alignment `"start" | "end"` (default `"start"`).
 * - `title`: header inside popover (default `"¿De dónde sale?"`).
 * - `maxVisible`: max rows before showing "Ver todos" (default `6`).
 * - `className`: optional class on wrapper.
 *
 * Example:
 * ```tsx
 * <TraceLink txRefs={block.tx_refs}>
 *   <Money amount="495.88" />
 * </TraceLink>
 * ```
 */

import { useCallback, useEffect, useMemo, useState, type ReactNode } from "react";
import { fixture, type Transaction } from "../../api/v2";
import { AgentPresence } from "../AgentPresence";
import { Button, Money, Popover, type PopoverAlign } from "../ui";
import styles from "./Explain.module.css";

export interface TraceLinkProps {
  /** Transaction IDs backing the displayed figure. */
  txRefs: readonly string[];
  /** Optional figure or element wrapped by the link. */
  children?: ReactNode;
  /** Optional pre-loaded transactions for immediate lookup. */
  transactions?: readonly Transaction[] | Readonly<Record<string, Transaction>>;
  /** Optional sync or async resolver invoked when the popover opens. */
  resolveTransactions?: (
    ids: readonly string[]
  ) => readonly Transaction[] | Promise<readonly Transaction[]>;
  /** Popover horizontal alignment (default: "start"). */
  align?: PopoverAlign;
  /** Popover header label (default: "¿De dónde sale?"). */
  title?: string;
  /** Max transactions rendered before showing a "Ver todos" toggle (default: 6). */
  maxVisible?: number;
  className?: string;
}

type ResolvedEntry =
  | { kind: "tx"; tx: Transaction }
  | { kind: "missing"; id: string };

let cachedFixtureMap: Map<string, Transaction> | null = null;

function getFixtureMap(): Map<string, Transaction> {
  if (!cachedFixtureMap) {
    try {
      const data = fixture<{ items: Transaction[] }>("transactions");
      cachedFixtureMap = new Map(data.items.map((tx) => [tx.id, tx]));
    } catch {
      cachedFixtureMap = new Map();
    }
  }
  return cachedFixtureMap;
}

function toTransactionMap(
  input: readonly Transaction[] | Readonly<Record<string, Transaction>>
): Map<string, Transaction> {
  if (Array.isArray(input)) {
    return new Map(input.map((tx) => [tx.id, tx]));
  }
  return new Map(Object.entries(input));
}

function formatShortDate(isoDate: string): string {
  const parts = isoDate.split("-");
  if (parts.length !== 3) return isoDate;
  const [year, month, day] = parts;
  const months = [
    "ene",
    "feb",
    "mar",
    "abr",
    "may",
    "jun",
    "jul",
    "ago",
    "sep",
    "oct",
    "nov",
    "dic",
  ];
  const mIdx = Number(month) - 1;
  const monthLabel = months[mIdx];
  if (!monthLabel) return isoDate;
  return `${Number(day)} ${monthLabel} ${year}`;
}

export function TraceLink({
  txRefs,
  children,
  transactions,
  resolveTransactions,
  align = "start",
  title = "¿De dónde sale?",
  maxVisible = 6,
  className,
}: TraceLinkProps) {
  const uniqueRefs = useMemo(() => Array.from(new Set(txRefs.filter(Boolean))), [txRefs]);
  const [open, setOpen] = useState(false);
  const [showAll, setShowAll] = useState(false);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [asyncMap, setAsyncMap] = useState<Map<string, Transaction> | null>(null);

  const loadFromResolver = useCallback(async () => {
    if (!resolveTransactions || uniqueRefs.length === 0) return;
    setLoading(true);
    setError(null);
    try {
      const result = await resolveTransactions(uniqueRefs);
      setAsyncMap(toTransactionMap(result));
    } catch (err) {
      setError(
        err instanceof Error && err.message
          ? err.message
          : "No se pudieron cargar los movimientos."
      );
    } finally {
      setLoading(false);
    }
  }, [resolveTransactions, uniqueRefs]);

  useEffect(() => {
    if (!open) return;
    if (transactions || !resolveTransactions) return;
    void loadFromResolver();
  }, [open, transactions, resolveTransactions, loadFromResolver]);

  const lookupMap = useMemo(() => {
    if (transactions) return toTransactionMap(transactions);
    if (resolveTransactions) return asyncMap ?? new Map<string, Transaction>();
    return getFixtureMap();
  }, [transactions, resolveTransactions, asyncMap]);

  const entries: ResolvedEntry[] = useMemo(
    () =>
      uniqueRefs.map((id) => {
        const tx = lookupMap.get(id);
        return tx ? { kind: "tx", tx } : { kind: "missing", id };
      }),
    [uniqueRefs, lookupMap]
  );

  const resolvedTxs = useMemo(
    () => entries.filter((e): e is { kind: "tx"; tx: Transaction } => e.kind === "tx"),
    [entries]
  );

  const totalAmount = useMemo(() => {
    if (resolvedTxs.length === 0) return null;
    const sum = resolvedTxs.reduce((acc, item) => acc + Number(item.tx.amount), 0);
    return Number.isFinite(sum) ? sum.toFixed(2) : null;
  }, [resolvedTxs]);

  if (uniqueRefs.length === 0) {
    return children ? <span className={className}>{children}</span> : null;
  }

  const visibleEntries = showAll ? entries : entries.slice(0, maxVisible);
  const hiddenCount = entries.length - visibleEntries.length;
  const count = uniqueRefs.length;
  const countLabel = `${count} ${count === 1 ? "movimiento" : "movimientos"}`;

  const trigger = (
    <button
      type="button"
      className={styles.traceLinkTrigger}
      aria-label={`Ver ${countLabel} de respaldo`}
    >
      {children && <span className={styles.traceLinkValue}>{children}</span>}
      <span className={styles.traceLinkBadge}>[{count} mov.]</span>
    </button>
  );

  return (
    <Popover
      trigger={trigger}
      align={align}
      ariaLabel={`${title}: ${countLabel}`}
      open={open}
      onOpenChange={(next) => {
        setOpen(next);
        if (!next) setShowAll(false);
      }}
      className={`${styles.traceLinkWrap} ${className ?? ""}`}
    >
      <div className={styles.tracePopoverBody}>
        <div className={styles.tracePopoverHeader}>
          <span className={styles.tracePopoverTitle}>{title}</span>
          <span className={styles.tracePopoverCount}>{countLabel}</span>
        </div>

        {loading ? (
          <AgentPresence state="working" size={20} detail="Cargando movimientos…" />
        ) : error ? (
          <div className={styles.traceErrorBox} role="alert">
            <span>{error}</span>
            <div>
              <Button variant="secondary" size="sm" onClick={() => void loadFromResolver()}>
                Reintentar
              </Button>
            </div>
          </div>
        ) : (
          <>
            <ul className={styles.traceTxList} aria-label="Movimientos de respaldo">
              {visibleEntries.map((entry) =>
                entry.kind === "tx" ? (
                  <li key={entry.tx.id} className={styles.traceTxRow}>
                    <div className={styles.traceTxInfo}>
                      <span className={styles.traceTxMerchant}>
                        {entry.tx.merchant ?? entry.tx.description}
                      </span>
                      <span className={styles.traceTxMeta}>
                        {formatShortDate(entry.tx.date)}
                        {entry.tx.category ? ` · ${entry.tx.category}` : ""}
                      </span>
                    </div>
                    <span className={styles.traceTxAmount}>
                      <Money
                        amount={entry.tx.amount}
                        currency={entry.tx.currency || "MXN"}
                        size="sm"
                        tone={Number(entry.tx.amount) < 0 ? "savings" : "default"}
                      />
                    </span>
                  </li>
                ) : (
                  <li key={entry.id} className={styles.traceTxRow}>
                    <div className={styles.traceTxInfo}>
                      <code className={styles.traceTxMerchant}>{entry.id}</code>
                      <span className={styles.traceTxMeta}>Referencia de movimiento</span>
                    </div>
                  </li>
                )
              )}
            </ul>

            <div className={styles.tracePopoverFooter}>
              {hiddenCount > 0 ? (
                <Button variant="ghost" size="sm" onClick={() => setShowAll(true)}>
                  Ver todos ({count})
                </Button>
              ) : showAll && entries.length > maxVisible ? (
                <Button variant="ghost" size="sm" onClick={() => setShowAll(false)}>
                  Ver menos
                </Button>
              ) : (
                <span>Total respaldado</span>
              )}

              {totalAmount !== null && (
                <Money amount={totalAmount} size="sm" tone="savings" />
              )}
            </div>
          </>
        )}
      </div>
    </Popover>
  );
}
