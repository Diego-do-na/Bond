/**
 * ListView: generic `list` view of a mini-app spec.
 *
 * Props
 * - `appId`: mini-app id used for every API call and link.
 * - `spec`: live `MiniAppSpec`; `view`: the `list` view to render (`view.table` is the table).
 * - `fetchRows?(q)`: loads the rows for a search text ("" = all). Defaults to
 *   `searchRows(appId, view.table, q)`, i.e. `GET /apps/{id}/{table}?q=`; tests pass a mock.
 * - `navigate?(hash)`: called with the target hash on row click / "Nuevo". Defaults to setting
 *   `window.location.hash`.
 * - `debounceMs?`: search debounce, 300 ms by default.
 *
 * Behaviour
 * - Columns: `view.columns` (or every field). Values per type: money with Intl es-MX ("$1,624.00"),
 *   date dd/mm/yyyy, bool ✓/—, ref shows the referred row's label (`rowLabel`), computed money
 *   fields as money.
 * - Responsive: a table on wide screens; below 640 px each row becomes a card with label/value
 *   pairs (same DOM, CSS only).
 * - Search box with debounce; it reloads from the host with `q`.
 * - "Nuevo" goes to the first `form` view over the same table; clicking a row (or pressing Enter
 *   on its link) goes to the first `detail` view, as `#/apps/{id}/{detail}/{rowId}`. When the
 *   table has no detail view, the row opens the form in edit mode instead.
 *
 * Limitations
 * - Shows the first page the host returns (100 rows by default); no pagination yet.
 */
import { useEffect, useMemo, useRef, useState } from "react";
import type { MiniAppSpec, Row, ViewConfig } from "../api";
import { loadRows, rowLabel } from "../components/RefPicker";
import { findView, viewHref } from "../components/Nav";
import { formatValue, viewFields, type RefLabels } from "../format";
import styles from "./ListView.module.css";

type ListViewProps = {
  appId: string;
  spec: MiniAppSpec;
  view: ViewConfig;
  fetchRows?: (q: string) => Promise<Row[]>;
  navigate?: (hash: string) => void;
  debounceMs?: number;
};

function apiUrl(path: string): URL {
  const configured = import.meta.env.VITE_API_BASE_URL;
  const base = configured ? new URL(configured, window.location.href) : new URL("/", window.location.href);
  return new URL(path.replace(/^\/+/, ""), base);
}

/**
 * `GET /apps/{id}/{table}?q=` (the host filters text fields with `q`). Accepts the host's
 * `{rows,total}` envelope or a bare array. Errors carry the host's `error.message`.
 */
export async function searchRows(appId: string, table: string, q: string): Promise<Row[]> {
  if (!q.trim()) return loadRows(appId, table);
  const url = apiUrl(`/apps/${encodeURIComponent(appId)}/${encodeURIComponent(table)}`);
  url.searchParams.set("q", q.trim());
  let response: Response;
  try {
    response = await fetch(url, { headers: { Accept: "application/json" } });
  } catch {
    throw new Error("No se pudo conectar con la mini-app. Revisa tu conexión e inténtalo de nuevo.");
  }
  let body: unknown = null;
  try {
    body = await response.json();
  } catch {
    // Non-JSON body; handled below.
  }
  if (!response.ok) {
    const message = (body as { error?: { message?: string } } | null)?.error?.message;
    throw new Error(message || `La solicitud falló (${response.status}).`);
  }
  if (Array.isArray(body)) return body as Row[];
  const rows = (body as { rows?: unknown } | null)?.rows;
  return Array.isArray(rows) ? (rows as Row[]) : [];
}

export default function ListView({ appId, spec, view, fetchRows, navigate, debounceMs = 300 }: ListViewProps) {
  const table = spec.tables.find((candidate) => candidate.name === view.table);
  const fields = useMemo(() => (table ? viewFields(table, view.columns) : []), [table, view.columns]);
  const formView = findView(spec, view.table, "form");
  const detailView = findView(spec, view.table, "detail");

  const [query, setQuery] = useState("");
  const [debounced, setDebounced] = useState("");
  const [rows, setRows] = useState<Row[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [refLabels, setRefLabels] = useState<RefLabels>({});

  const fetcher = useRef(fetchRows);
  fetcher.current = fetchRows;

  useEffect(() => {
    const timer = window.setTimeout(() => setDebounced(query.trim()), debounceMs);
    return () => window.clearTimeout(timer);
  }, [query, debounceMs]);

  useEffect(() => {
    let active = true;
    setError(null);
    const load = fetcher.current ?? ((q: string) => searchRows(appId, view.table, q));
    load(debounced)
      .then((data) => {
        if (active) setRows(data);
      })
      .catch((reason: unknown) => {
        if (active) setError(reason instanceof Error && reason.message ? reason.message : "No se pudieron cargar los registros.");
      });
    return () => {
      active = false;
    };
  }, [appId, view.table, debounced, spec.version]);

  // Labels for ref columns: load each referred table once.
  const refTables = useMemo(
    () => [...new Set(fields.flatMap((field) => (field.type === "ref" && field.ref_table ? [field.ref_table] : [])))],
    [fields],
  );
  useEffect(() => {
    let active = true;
    for (const refTable of refTables) {
      loadRows(appId, refTable)
        .then((refRows) => {
          if (!active) return;
          const labels = Object.fromEntries(refRows.map((row) => [String(row.id), rowLabel(spec, refTable, row)]));
          setRefLabels((current) => ({ ...current, [refTable]: labels }));
        })
        .catch(() => {
          // Without labels the column falls back to "#id".
        });
    }
    return () => {
      active = false;
    };
  }, [appId, spec, refTables]);

  if (!table) {
    return (
      <section className={styles.panel} role="alert">
        <p>Esta vista apunta a una tabla que no existe en la mini-app.</p>
      </section>
    );
  }

  const go = (hash: string) => (navigate ? navigate(hash) : (window.location.hash = hash));
  const rowTarget = (row: Row) =>
    detailView ? viewHref(appId, detailView.name, row.id) : formView ? viewHref(appId, formView.name, row.id) : null;
  const searchId = `${view.name}-search`;

  return (
    <section className={styles.list} aria-label={view.title}>
      <div className={styles.toolbar}>
        <label className={styles.searchLabel} htmlFor={searchId}>
          Buscar en {table.label.toLowerCase()}
        </label>
        <input
          id={searchId}
          className={styles.search}
          type="search"
          placeholder="Buscar…"
          value={query}
          onChange={(event) => setQuery(event.target.value)}
        />
        {formView ? (
          <a
            className={styles.newButton}
            href={viewHref(appId, formView.name)}
            onClick={(event) => {
              if (!navigate) return;
              event.preventDefault();
              go(viewHref(appId, formView.name));
            }}
          >
            Nuevo
          </a>
        ) : null}
      </div>

      {error ? (
        <p className={styles.error} role="alert">
          {error}
        </p>
      ) : rows === null ? (
        <p className={styles.panel} aria-busy="true">
          Cargando registros…
        </p>
      ) : rows.length === 0 ? (
        <section className={styles.panel}>
          <h2>{debounced ? "Sin resultados" : "Sin registros todavía"}</h2>
          <p>{debounced ? `No encontramos nada con “${debounced}”.` : "Cuando agregues información, aparecerá aquí."}</p>
        </section>
      ) : (
        <table className={styles.table}>
          <caption className={styles.caption}>
            {rows.length === 1 ? "1 registro" : `${rows.length} registros`}
          </caption>
          <thead>
            <tr>
              {fields.map((field) => (
                <th key={field.name} scope="col" className={numeric(field.type) ? styles.numeric : undefined}>
                  {field.label}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {rows.map((row) => {
              const target = rowTarget(row);
              return (
                <tr
                  key={String(row.id)}
                  className={target ? styles.clickable : undefined}
                  onClick={target ? () => go(target) : undefined}
                >
                  {fields.map((field, index) => {
                    const text = formatValue(spec, table, field, row[field.name], refLabels);
                    return (
                      <td
                        key={field.name}
                        data-label={field.label}
                        className={numeric(field.type) ? styles.numeric : undefined}
                      >
                        {index === 0 && target ? (
                          <a
                            className={styles.rowLink}
                            href={target}
                            onClick={(event) => {
                              event.stopPropagation();
                              if (!navigate) return;
                              event.preventDefault();
                              go(target);
                            }}
                          >
                            {text}
                          </a>
                        ) : (
                          text
                        )}
                      </td>
                    );
                  })}
                </tr>
              );
            })}
          </tbody>
        </table>
      )}
    </section>
  );
}

function numeric(type: string): boolean {
  return type === "money" || type === "number" || type === "computed";
}
