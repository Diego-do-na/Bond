/**
 * Table — Dense, straight-edged data table (radius 0) with sortable columns,
 * keyboard-accessible row selection, sticky headers, and mono/tabular alignment.
 *
 * Props:
 * - `columns`: `TableColumn<T>[]` (`key`, `label`, `align?`, `mono?`, `sortable?`,
 *   `sortValue?`, `render?`, `width?`).
 * - `rows`: array of row data items.
 * - `rowKey`: `(row: T, index: number) => string`.
 * - `selectedKey`: currently selected row key.
 * - `onRowSelect`: `(row: T) => void` (enables hover, click & Enter/Space selection).
 * - `stickyHeader`: pins `<thead>` on vertical scroll (default `true`).
 * - `maxHeight`: optional scroll height when `stickyHeader` is enabled.
 * - `defaultSort`: `{ key: string; direction: "asc" | "desc" }`.
 * - `caption`: accessible table caption (visually hidden).
 * - `emptyMessage`: message rendered when `rows` is empty.
 *
 * Example:
 * ```tsx
 * <Table
 *   columns={[
 *     { key: "merchant", label: "Comercio", sortable: true },
 *     { key: "annual", label: "Anual", align: "right", mono: true, sortable: true },
 *   ]}
 *   rows={leaks}
 *   rowKey={(r) => r.id}
 *   selectedKey={selectedId}
 *   onRowSelect={(r) => setSelectedId(r.id)}
 * />
 * ```
 */
import { useMemo, useState, type KeyboardEvent, type ReactNode } from "react";
import styles from "./Table.module.css";

export type SortDirection = "asc" | "desc";

export interface TableSort {
  key: string;
  direction: SortDirection;
}

export interface TableColumn<T> {
  key: string;
  label: string;
  align?: "left" | "right" | "center";
  mono?: boolean;
  sortable?: boolean;
  width?: string;
  /** Custom value used for sorting when `sortable` is true. */
  sortValue?: (row: T) => string | number;
  /** Custom cell renderer; defaults to `String(row[key] ?? "")`. */
  render?: (row: T) => ReactNode;
}

export interface TableProps<T> {
  columns: readonly TableColumn<T>[];
  rows: readonly T[];
  rowKey: (row: T, index: number) => string;
  selectedKey?: string | null;
  onRowSelect?: (row: T) => void;
  stickyHeader?: boolean;
  maxHeight?: string;
  defaultSort?: TableSort;
  caption?: string;
  emptyMessage?: string;
  className?: string;
}

function compareValues(a: string | number, b: string | number): number {
  if (typeof a === "number" && typeof b === "number") {
    return a - b;
  }
  const numA = typeof a === "number" ? a : Number(a);
  const numB = typeof b === "number" ? b : Number(b);
  if (
    a !== "" &&
    b !== "" &&
    Number.isFinite(numA) &&
    Number.isFinite(numB)
  ) {
    return numA - numB;
  }
  return String(a).localeCompare(String(b), "es-MX", { sensitivity: "base" });
}

export function Table<T>({
  columns,
  rows,
  rowKey,
  selectedKey,
  onRowSelect,
  stickyHeader = true,
  maxHeight,
  defaultSort,
  caption,
  emptyMessage = "Sin registros para mostrar.",
  className,
}: TableProps<T>) {
  const [sort, setSort] = useState<TableSort | null>(defaultSort ?? null);

  const toggleSort = (key: string) => {
    setSort((prev) => {
      if (!prev || prev.key !== key) {
        return { key, direction: "asc" };
      }
      if (prev.direction === "asc") {
        return { key, direction: "desc" };
      }
      return null;
    });
  };

  const sortedRows = useMemo(() => {
    if (!sort) return rows;
    const col = columns.find((c) => c.key === sort.key);
    if (!col) return rows;
    const copy = [...rows];
    copy.sort((a, b) => {
      const rawA = col.sortValue
        ? col.sortValue(a)
        : ((a as Record<string, unknown>)[col.key] as string | number | undefined) ?? "";
      const rawB = col.sortValue
        ? col.sortValue(b)
        : ((b as Record<string, unknown>)[col.key] as string | number | undefined) ?? "";
      const cmp = compareValues(rawA, rawB);
      return sort.direction === "asc" ? cmp : -cmp;
    });
    return copy;
  }, [rows, columns, sort]);

  const handleRowKeyDown = (event: KeyboardEvent<HTMLTableRowElement>, row: T) => {
    if (!onRowSelect) return;
    if (event.key === "Enter" || event.key === " ") {
      event.preventDefault();
      onRowSelect(row);
    }
  };

  return (
    <div
      className={[
        styles.wrap,
        stickyHeader && maxHeight ? styles.stickyWrap : "",
        className ?? "",
      ]
        .filter(Boolean)
        .join(" ")}
      style={maxHeight ? { maxHeight } : undefined}
    >
      <table className={styles.table}>
        {caption && <caption className="sr-only">{caption}</caption>}
        <thead className={`${styles.thead} ${stickyHeader ? styles.stickyHeader : ""}`}>
          <tr>
            {columns.map((col) => {
              const align = col.align ?? "left";
              const isSorted = sort?.key === col.key;
              const ariaSort = col.sortable
                ? isSorted
                  ? sort.direction === "asc"
                    ? "ascending"
                    : "descending"
                  : "none"
                : undefined;

              return (
                <th
                  key={col.key}
                  scope="col"
                  aria-sort={ariaSort}
                  className={`${styles.th} ${styles[align]}`}
                  style={col.width ? { width: col.width } : undefined}
                >
                  {col.sortable ? (
                    <button
                      type="button"
                      className={styles.sortButton}
                      onClick={() => toggleSort(col.key)}
                    >
                      <span>{col.label}</span>
                      <span
                        className={`${styles.sortIcon} ${isSorted ? styles.sortActive : ""}`}
                        aria-hidden="true"
                      >
                        {isSorted ? (sort.direction === "asc" ? "▲" : "▼") : "⇅"}
                      </span>
                    </button>
                  ) : (
                    col.label
                  )}
                </th>
              );
            })}
          </tr>
        </thead>
        <tbody>
          {sortedRows.length === 0 ? (
            <tr>
              <td colSpan={columns.length} className={styles.empty}>
                {emptyMessage}
              </td>
            </tr>
          ) : (
            sortedRows.map((row, index) => {
              const key = rowKey(row, index);
              const isSelected = selectedKey !== undefined && selectedKey === key;
              const isSelectable = Boolean(onRowSelect);

              return (
                <tr
                  key={key}
                  className={[
                    styles.tr,
                    isSelectable ? styles.selectable : "",
                    isSelected ? styles.selected : "",
                  ]
                    .filter(Boolean)
                    .join(" ")}
                  tabIndex={isSelectable ? 0 : undefined}
                  aria-selected={isSelectable ? isSelected : undefined}
                  onClick={isSelectable ? () => onRowSelect?.(row) : undefined}
                  onKeyDown={isSelectable ? (e) => handleRowKeyDown(e, row) : undefined}
                >
                  {columns.map((col) => {
                    const align = col.align ?? "left";
                    const value = col.render
                      ? col.render(row)
                      : String((row as Record<string, unknown>)[col.key] ?? "");
                    return (
                      <td
                        key={col.key}
                        className={[
                          styles.td,
                          styles[align],
                          col.mono ? styles.mono : "",
                        ]
                          .filter(Boolean)
                          .join(" ")}
                      >
                        {value}
                      </td>
                    );
                  })}
                </tr>
              );
            })
          )}
        </tbody>
      </table>
    </div>
  );
}
