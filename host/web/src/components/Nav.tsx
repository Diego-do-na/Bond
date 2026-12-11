/**
 * Nav: top bar of a mini-app: the app name and one link per entry of `nav(spec)`.
 *
 * Props
 * - `appId`: mini-app id used in the links.
 * - `spec`: live `MiniAppSpec`; entries mirror `bond.replace.views.nav`: every `list` view whose
 *   table exists, in spec order.
 * - `current?`: name of the view on screen; its link gets `aria-current="page"`. A form or detail
 *   view marks the list view of the same table as current.
 *
 * Route helpers (hash routes, so the static host needs no rewrites)
 * - `viewHref(appId, viewName, rowId?)` -> `#/apps/{id}/{view}` or `#/apps/{id}/{view}/{rowId}`.
 * - `parseAppHash(hash)` -> `{ appId, viewName, rowId? }` or null; accepts both shapes.
 * - `findView(spec, table, kind)`: the first view of `kind` over `table` (to link list -> form,
 *   list -> detail, detail -> form).
 */
import type { MiniAppSpec, ViewConfig } from "../api";
import "../print.css";

export type NavEntry = { view: string; title: string; table: string };

export type AppHashRoute = { appId: string; viewName: string; rowId?: string };

export function navEntries(spec: MiniAppSpec): NavEntry[] {
  const tables = new Set(spec.tables.map((table) => table.name));
  return spec.views
    .filter((view) => view.kind === "list" && tables.has(view.table))
    .map((view) => ({ view: view.name, title: view.title, table: view.table }));
}

export function viewHref(appId: string, viewName: string, rowId?: string | number): string {
  const base = `#/apps/${encodeURIComponent(appId)}/${encodeURIComponent(viewName)}`;
  return rowId === undefined || rowId === null ? base : `${base}/${encodeURIComponent(String(rowId))}`;
}

export function parseAppHash(hash: string): AppHashRoute | null {
  const match = hash.match(/^#\/apps\/([^/]+)\/([^/]+)(?:\/([^/]+))?\/?$/);
  if (!match) return null;
  try {
    const route: AppHashRoute = { appId: decodeURIComponent(match[1]), viewName: decodeURIComponent(match[2]) };
    if (match[3] !== undefined) route.rowId = decodeURIComponent(match[3]);
    return route;
  } catch {
    return null;
  }
}

export function findView(spec: MiniAppSpec, table: string, kind: ViewConfig["kind"]): ViewConfig | undefined {
  return spec.views.find((view) => view.table === table && view.kind === kind);
}

type NavProps = { appId: string; spec: MiniAppSpec; current?: string };

export default function Nav({ appId, spec, current }: NavProps) {
  const entries = navEntries(spec);
  const currentTable = spec.views.find((view) => view.name === current)?.table;
  const active =
    entries.find((entry) => entry.view === current)?.view ??
    entries.find((entry) => entry.table === currentTable)?.view;

  return (
    <header className="app-nav no-print">
      <a className="app-nav__name" href={entries[0] ? viewHref(appId, entries[0].view) : undefined}>
        {spec.name}
      </a>
      {entries.length ? (
        <nav aria-label="Secciones">
          <ul className="app-nav__list">
            {entries.map((entry) => (
              <li key={entry.view}>
                <a
                  className="app-nav__link"
                  href={viewHref(appId, entry.view)}
                  aria-current={entry.view === active ? "page" : undefined}
                >
                  {entry.title}
                </a>
              </li>
            ))}
          </ul>
        </nav>
      ) : null}
    </header>
  );
}
