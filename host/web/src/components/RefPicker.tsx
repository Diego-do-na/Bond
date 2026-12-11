/**
 * RefPicker: a <select> for a `ref` field that loads its options from the referred table.
 *
 * Props
 * - `appId`, `spec`: the mini-app and its live spec (used to find the referred table's label field).
 * - `refTable`: name of the referred table (`Field.ref_table`).
 * - `value`: the selected row id as a string ("" = nothing chosen).
 * - `onChange(value, row)`: called with the new id string and the chosen row (or null).
 * - `id`, `required`, `invalid`, `describedBy`, `label`: forwarded for accessibility.
 *
 * Limitations
 * - Loads at most one page of rows (the host's default limit, 100).
 * - The option label is the first `text` field of the referred table (else `#id`).
 * - Concurrent loads of the same table are shared; results are not cached after they settle.
 */
import { useEffect, useState } from "react";
import { listRows, type MiniAppSpec, type Row } from "../api";

const inFlight = new Map<string, Promise<Row[]>>();

/** `listRows` with tolerance for both `Row[]` and the host's `{rows, total}` envelope. */
export async function loadRows(appId: string, table: string): Promise<Row[]> {
  const key = `${appId}\u0000${table}`;
  const pending = inFlight.get(key);
  if (pending) return pending;
  const promise = listRows(appId, table)
    .then((data: unknown) => {
      if (Array.isArray(data)) return data as Row[];
      const rows = (data as { rows?: unknown } | null)?.rows;
      return Array.isArray(rows) ? (rows as Row[]) : [];
    })
    .finally(() => inFlight.delete(key));
  inFlight.set(key, promise);
  return promise;
}

/** Human label for a row of `table`: its first text field, else `#id`. */
export function rowLabel(spec: MiniAppSpec, table: string, row: Row): string {
  const fields = spec.tables.find((candidate) => candidate.name === table)?.fields ?? [];
  const textField = fields.find((field) => field.type === "text");
  const value = textField ? row[textField.name] : undefined;
  return value !== null && value !== undefined && String(value).trim() !== ""
    ? String(value)
    : `#${row.id}`;
}

type RefPickerProps = {
  appId: string;
  spec: MiniAppSpec;
  refTable: string;
  value: string;
  onChange: (value: string, row: Row | null) => void;
  id?: string;
  label?: string;
  required?: boolean;
  invalid?: boolean;
  describedBy?: string;
  className?: string;
};

export default function RefPicker({
  appId,
  spec,
  refTable,
  value,
  onChange,
  id,
  label,
  required,
  invalid,
  describedBy,
  className,
}: RefPickerProps) {
  const [rows, setRows] = useState<Row[] | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let active = true;
    setRows(null);
    setError(null);
    loadRows(appId, refTable)
      .then((loaded) => {
        if (active) setRows(loaded);
      })
      .catch((reason: unknown) => {
        if (active) {
          setError(reason instanceof Error ? reason.message : "No se pudieron cargar las opciones.");
          setRows([]);
        }
      });
    return () => {
      active = false;
    };
  }, [appId, refTable]);

  const tableLabel = spec.tables.find((table) => table.name === refTable)?.label ?? refTable;

  return (
    <>
      <select
        id={id}
        className={className}
        aria-label={label}
        value={value}
        required={required}
        aria-invalid={invalid || undefined}
        aria-describedby={describedBy}
        aria-busy={rows === null || undefined}
        onChange={(event) => {
          const next = event.target.value;
          onChange(next, rows?.find((row) => String(row.id) === next) ?? null);
        }}
      >
        <option value="">
          {rows === null ? "Cargando opciones…" : `Elige de ${tableLabel.toLowerCase()}`}
        </option>
        {rows?.map((row) => (
          <option key={row.id} value={String(row.id)}>
            {rowLabel(spec, refTable, row)}
          </option>
        ))}
      </select>
      {error ? <span role="alert">{error}</span> : null}
    </>
  );
}
