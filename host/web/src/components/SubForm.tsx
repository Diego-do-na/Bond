/**
 * SubForm: editable rows of a child table inside a parent form (e.g. "partidas" of a "cotización").
 *
 * Props
 * - `table`: the child `TableConfig`; `linkField`: its `ref` field pointing to the parent
 *   (hidden here, the parent form fills it in on save).
 * - `rows`: the draft rows (`key` is local, `id` is set once the row exists on the server).
 * - `onChange(rows)`: called with the full new list on every edit, add or remove.
 * - `renderField(field, row, index)`: renders the input for one editable field.
 * - `computedValues(row)`: display strings for the row's `computed` fields (read-only).
 * - `errors`: messages per row key and field name, already in Spanish.
 *
 * Limitations
 * - No reordering; rows keep insertion order.
 * - Removing a row only drops it from the draft; the parent form deletes it on save.
 */
import type { ReactNode } from "react";
import type { FieldConfig, TableConfig } from "../api";
import styles from "../views/FormView.module.css";

export type DraftRow = {
  key: string;
  id?: string | number;
  values: Record<string, string | boolean>;
};

type SubFormProps = {
  table: TableConfig;
  linkField: string;
  rows: DraftRow[];
  onChange: (rows: DraftRow[]) => void;
  newRow: () => DraftRow;
  renderField: (field: FieldConfig, row: DraftRow, index: number) => ReactNode;
  computedValues: (row: DraftRow) => Record<string, string>;
  errors: Record<string, Record<string, string>>;
};

export default function SubForm({
  table,
  linkField,
  rows,
  onChange,
  newRow,
  renderField,
  computedValues,
  errors,
}: SubFormProps) {
  const editable = table.fields.filter((field) => field.type !== "computed" && field.name !== linkField);
  const computed = table.fields.filter((field) => field.type === "computed");
  const singular = table.label.toLowerCase().replace(/s$/, "");

  return (
    <fieldset className={styles.subform} aria-label={table.label}>
      <legend className={styles.legend}>{table.label}</legend>
      {rows.length === 0 ? <p className={styles.hint}>Todavía no agregas {table.label.toLowerCase()}.</p> : null}
      <ol className={styles.childList}>
        {rows.map((row, index) => {
          const values = computedValues(row);
          return (
            <li key={row.key} className={styles.childRow} aria-label={`${table.label} ${index + 1}`}>
              <div className={styles.childFields}>
                {editable.map((field) => (
                  <div key={field.name} className={styles.field}>
                    {renderField(field, row, index)}
                    {errors[row.key]?.[field.name] ? (
                      <span className={styles.error} id={`${table.name}-${row.key}-${field.name}-error`}>
                        {errors[row.key][field.name]}
                      </span>
                    ) : null}
                  </div>
                ))}
                {computed.map((field) => (
                  <div key={field.name} className={styles.field}>
                    <span className={styles.label}>{field.label}</span>
                    <output className={styles.computed} aria-label={`${field.label} ${index + 1}`}>
                      {values[field.name] ?? "—"}
                    </output>
                  </div>
                ))}
              </div>
              <button
                type="button"
                className={styles.secondary}
                onClick={() => onChange(rows.filter((candidate) => candidate.key !== row.key))}
              >
                Quitar {singular} {index + 1}
              </button>
            </li>
          );
        })}
      </ol>
      <button type="button" className={styles.secondary} onClick={() => onChange([...rows, newRow()])}>
        Agregar {singular}
      </button>
    </fieldset>
  );
}
