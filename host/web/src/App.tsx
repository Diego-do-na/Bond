import { useEffect, useState } from "react";
import { getSpec, getView, listRows, type MiniAppSpec, type Row, type ViewConfig } from "./api";
import { useHashRoute } from "./router";

type LoadedApp = {
  spec: MiniAppSpec;
  view: ViewConfig;
  rows: Row[];
};

function cellValue(value: unknown): string {
  if (value === null || value === undefined) return "—";
  if (typeof value === "object") return JSON.stringify(value);
  return String(value);
}

export default function App() {
  const { route, error: routeError } = useHashRoute();
  const [loaded, setLoaded] = useState<LoadedApp | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);

  useEffect(() => {
    let active = true;
    setLoaded(null);
    setError(null);
    if (!route) return () => { active = false; };

    setLoading(true);
    void getSpec(route.appId)
      .then(async (spec) => {
        const view = getView(spec, route.viewName);
        const rows = view.kind === "list" ? await listRows(route.appId, view.table) : [];
        if (active) setLoaded({ spec, view, rows });
      })
      .catch((reason: unknown) => {
        if (active) {
          setError(reason instanceof Error ? reason.message : "Ocurrió un error inesperado.");
        }
      })
      .finally(() => {
        if (active) setLoading(false);
      });

    return () => { active = false; };
  }, [route?.appId, route?.viewName]);

  if (routeError) return <Message title="Enlace no disponible" message={routeError} />;
  if (loading) {
    return (
      <main className="page-state" aria-live="polite">
        <p className="eyebrow">Bond · Mini-app</p>
        <h1>Cargando tu mini-app…</h1>
        <p>Estamos preparando tus datos.</p>
      </main>
    );
  }
  if (error) return <Message title="No se pudo abrir la mini-app" message={error} />;
  if (!loaded) return <Message title="Enlace no disponible" message="Abre una mini-app desde su enlace." />;

  const columns = loaded.view.columns ??
    loaded.spec.tables.find((table) => table.name === loaded.view.table)?.fields.map((field) => field.name) ??
    [];

  return (
    <main className="app-shell">
      <header className="app-header">
        <p className="eyebrow">{loaded.spec.name}</p>
        <h1>{loaded.view.title}</h1>
        <p>{loaded.spec.description}</p>
      </header>
      {loaded.view.kind === "list" ? (
        loaded.rows.length > 0 ? (
          <div className="table-scroll">
            <table>
              <thead>
                <tr>{columns.map((column) => <th key={column} scope="col">{column}</th>)}</tr>
              </thead>
              <tbody>
                {loaded.rows.map((row) => (
                  <tr key={row.id}>
                    {columns.map((column) => <td key={column}>{cellValue(row[column])}</td>)}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        ) : (
          <section className="empty-state">
            <h2>Sin registros todavía</h2>
            <p>Cuando agregues información, aparecerá aquí.</p>
          </section>
        )
      ) : (
        <section className="empty-state">
          <h2>{loaded.view.kind === "form" ? "Formulario listo" : "Detalle listo"}</h2>
          <p>Esta vista estará disponible próximamente.</p>
        </section>
      )}
    </main>
  );
}

function Message({ title, message }: { title: string; message: string }) {
  return (
    <main className="page-state" role="alert">
      <p className="eyebrow">Bond · Mini-app</p>
      <h1>{title}</h1>
      <p>{message}</p>
    </main>
  );
}
