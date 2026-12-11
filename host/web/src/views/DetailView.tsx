/**
 * DetailView: printable read-only view of one row (`detail` view of a mini-app spec).
 *
 * Props
 * - `appId`: mini-app id used for every API call and link.
 * - `spec`: live `MiniAppSpec`; `view`: the `detail` view to render (`view.table` is the table).
 * - `rowId`: id of the row to show.
 * - `navigate?(hash)`: called by "Editar" / "Volver" instead of setting `window.location.hash`.
 *
 * Behaviour
 * - Header with the view title and the row label; a field/value section (`view.columns`, else
 *   every field) with values formatted like the list (money es-MX, dd/mm/yyyy, ✓/—, ref labels).
 * - One table per child table (tables with a `ref` field pointing to `view.table`), filtered by
 *   the link field, without the link column. Totals come from the parent's computed fields
 *   (as the host computes them); the client does not add anything up.
 * - "Imprimir" calls `window.print()`. `print.css` hides everything except `.print-root`
 *   (nav, edit box and buttons are `.no-print`), so the printout shows only this detail.
 * - "Editar" opens the first `form` view over the table with this row; "Volver" opens the list.
 *
 * Limitations
 * - Reads the row and its children through the list endpoint (first 100 rows), like FormView.
 */
import { useEffect, useMemo, useState } from "react";
import type { FieldConfig, MiniAppSpec, Row, TableConfig, ViewConfig } from "../api";
import { loadRows, rowLabel } from "../components/RefPicker";
import { findView, viewHref } from "../components/Nav";
import { childTables, formatValue, isMoneyField, viewFields, type RefLabels } from "../format";
import "../print.css";
import styles from "./DetailView.module.css";

type DetailViewProps = {
  appId: string;
  spec: MiniAppSpec;
  view: ViewConfig;
  rowId: string | number;
  navigate?: (hash: string) => void;
};

type Loaded = { row: Row; children: Record<string, Row[]>; refLabels: RefLabels };

export default function DetailView({ appId, spec, view, rowId, navigate }: DetailViewProps) {
  const table = spec.tables.find((candidate) => candidate.name === view.table);
  const fields = useMemo(() => (table ? viewFields(table, view.columns) : []), [table, view.columns]);
  const children = useMemo(() => childTables(spec, view.table), [spec, view.table]);
  const [loaded, setLoaded] = useState<Loaded | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!table) return;
    let active = true;
    setLoaded(null);
    setError(null);
    const refTables = new Set<string>();
    for (const field of table.fields) if (field.type === "ref" && field.ref_table) refTables.add(field.ref_table);
    for (const child of children) {
      for (const field of child.table.fields) {
        if (field.type === "ref" && field.ref_table && field.name !== child.linkField) refTables.add(field.ref_table);
      }
    }
    const refList = [...refTables];

    (async () => {
      const [parentRows, childRows, refRows] = await Promise.all([
        loadRows(appId, table.name),
        Promise.all(children.map((child) => loadRows(appId, child.table.name))),
        Promise.all(refList.map((name) => loadRows(appId, name).catch(() => [] as Row[]))),
      ]);
      const row = parentRows.find((candidate) => String(candidate.id) === String(rowId));
      if (!row) throw new Error("No encontramos este registro. Puede que se haya eliminado.");
      const refLabels: RefLabels = Object.fromEntries(
        refList.map((name, index) => [
          name,
          Object.fromEntries(refRows[index].map((ref) => [String(ref.id), rowLabel(spec, name, ref)])),
        ]),
      );
      return {
        row,
        refLabels,
        children: Object.fromEntries(
          children.map((child, index) => [
            child.table.name,
            childRows[index].filter((candidate) => String(candidate[child.linkField]) === String(rowId)),
          ]),
        ),
      };
    })()
      .then((result) => {
        if (active) setLoaded(result);
      })
      .catch((reason: unknown) => {
        if (active) setError(reason instanceof Error && reason.message ? reason.message : "No se pudo cargar el registro.");
      });
    return () => {
      active = false;
    };
  }, [appId, spec, table, children, rowId]);

  if (!table) {
    return (
      <section className={styles.panel} role="alert">
        <p>Esta vista apunta a una tabla que no existe en la mini-app.</p>
      </section>
    );
  }

  const formView = findView(spec, view.table, "form");
  const listView = findView(spec, view.table, "list");
  const link = (hash: string, label: string, className: string) => (
    <a
      className={className}
      href={hash}
      onClick={(event) => {
        if (!navigate) return;
        event.preventDefault();
        navigate(hash);
      }}
    >
      {label}
    </a>
  );

  if (error) {
    return (
      <section className={styles.panel}>
        <p className={styles.error} role="alert">
          {error}
        </p>
        {listView ? link(viewHref(appId, listView.name), "Volver a la lista", styles.secondary) : null}
      </section>
    );
  }
  if (!loaded) {
    return (
      <section className={styles.panel} aria-busy="true">
        <p>Cargando el registro…</p>
      </section>
    );
  }

  const { row, refLabels } = loaded;

  return (
    <article className={`${styles.detail} print-root`} aria-label={view.title}>
      <header className={styles.header}>
        <p className={styles.eyebrow}>{spec.name}</p>
        <h2 className={styles.title}>
          {table.label}: {rowLabel(spec, table.name, row)}
        </h2>
        <p className={styles.meta}>Folio #{String(row.id)}</p>
      </header>

      <dl className={styles.fields}>
        {fields.map((field) => (
          <div key={field.name} className={field.type === "computed" ? `${styles.pair} ${styles.computed}` : styles.pair}>
            <dt>{field.label}</dt>
            <dd>{formatValue(spec, table, field, row[field.name], refLabels)}</dd>
          </div>
        ))}
      </dl>

      {children.map((child) => {
        const rows = loaded.children[child.table.name] ?? [];
        const columns = child.table.fields.filter((field) => field.name !== child.linkField);
        return (
          <section key={child.table.name} className={styles.child} aria-label={child.table.label}>
            <h3>{child.table.label}</h3>
            {rows.length === 0 ? (
              <p className={styles.muted}>Sin {child.table.label.toLowerCase()}.</p>
            ) : (
              <div className={styles.tableScroll}>
                <table className={styles.table}>
                  <thead>
                    <tr>
                      {columns.map((field) => (
                        <th
                          key={field.name}
                          scope="col"
                          className={isNumeric(spec, child.table, field) ? styles.numeric : undefined}
                        >
                          {field.label}
                        </th>
                      ))}
                    </tr>
                  </thead>
                  <tbody>
                    {rows.map((childRow) => (
                      <tr key={String(childRow.id)}>
                        {columns.map((field) => (
                          <td key={field.name} className={isNumeric(spec, child.table, field) ? styles.numeric : undefined}>
                            {formatValue(spec, child.table, field, childRow[field.name], refLabels)}
                          </td>
                        ))}
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </section>
        );
      })}

      <div className={`${styles.actions} no-print`}>
        {listView ? link(viewHref(appId, listView.name), "Volver", styles.secondary) : null}
        {formView ? link(viewHref(appId, formView.name, row.id), "Editar", styles.secondary) : null}
        <button type="button" className={styles.primary} onClick={() => window.print()}>
          Imprimir
        </button>
      </div>
    </article>
  );
}

function isNumeric(spec: MiniAppSpec, table: TableConfig, field: FieldConfig): boolean {
  return field.type === "number" || field.type === "computed" || isMoneyField(spec, table, field);
}
