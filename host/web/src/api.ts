export type FieldConfig = {
  name: string;
  label: string;
  type: string;
  required?: boolean;
  options?: string[] | null;
  ref_table?: string | null;
  formula?: string | null;
};

export type TableConfig = {
  name: string;
  label: string;
  fields: FieldConfig[];
};

export type ViewConfig = {
  name: string;
  kind: "list" | "form" | "detail";
  table: string;
  columns: string[] | null;
  title: string;
};

export type MiniAppSpec = {
  id: string;
  name: string;
  description: string;
  version: number;
  tables: TableConfig[];
  views: ViewConfig[];
  seed?: Record<string, Array<Record<string, unknown>>>;
};

export type Row = Record<string, unknown> & { id: string | number };

type ErrorResponse = {
  error?: {
    code?: string;
    message?: string;
  };
};

function apiUrl(path: string): URL {
  const configuredBase = import.meta.env.VITE_API_BASE_URL;
  const base = configuredBase
    ? new URL(configuredBase, window.location.href)
    : new URL("/", window.location.href);
  return new URL(path.replace(/^\/+/, ""), base);
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  let response: Response;
  try {
    response = await fetch(apiUrl(path), {
      ...init,
      headers: {
        Accept: "application/json",
        ...(init?.body ? { "Content-Type": "application/json" } : {}),
        ...init?.headers,
      },
    });
  } catch {
    throw new Error("No se pudo conectar con la mini-app. Revisa tu conexión e inténtalo de nuevo.");
  }

  if (!response.ok) {
    let message = `La solicitud falló (${response.status}).`;
    try {
      const body = (await response.json()) as ErrorResponse;
      if (body.error?.message) message = body.error.message;
    } catch {
      // The server may return a non-JSON error response.
    }
    throw new Error(message);
  }

  if (response.status === 204) return undefined as T;
  try {
    return (await response.json()) as T;
  } catch {
    throw new Error("El servidor respondió con datos que no se pudieron leer.");
  }
}

export function getSpec(appId: string): Promise<MiniAppSpec> {
  return request<MiniAppSpec>(`/apps/${encodeURIComponent(appId)}/spec`);
}

export function getView(spec: MiniAppSpec, viewName: string): ViewConfig {
  const view = spec.views.find((candidate) => candidate.name === viewName);
  if (!view) throw new Error("No encontramos esa vista en esta mini-app.");
  return view;
}

export function listRows(appId: string, table: string): Promise<Row[]> {
  return request<Row[]>(
    `/apps/${encodeURIComponent(appId)}/${encodeURIComponent(table)}`,
  );
}

export function createRow(
  appId: string,
  table: string,
  values: Record<string, unknown>,
): Promise<Row> {
  return request<Row>(
    `/apps/${encodeURIComponent(appId)}/${encodeURIComponent(table)}`,
    { method: "POST", body: JSON.stringify(values) },
  );
}

export function updateRow(
  appId: string,
  table: string,
  rowId: string | number,
  values: Record<string, unknown>,
): Promise<Row> {
  return request<Row>(
    `/apps/${encodeURIComponent(appId)}/${encodeURIComponent(table)}/${encodeURIComponent(String(rowId))}`,
    { method: "PUT", body: JSON.stringify(values) },
  );
}

export function deleteRow(
  appId: string,
  table: string,
  rowId: string | number,
): Promise<void> {
  return request<void>(
    `/apps/${encodeURIComponent(appId)}/${encodeURIComponent(table)}/${encodeURIComponent(String(rowId))}`,
    { method: "DELETE" },
  );
}

export type EditResult = {
  spec: MiniAppSpec;
  url?: string;
};

export function edit(appId: string, instruction: string): Promise<EditResult> {
  return request<EditResult>(`/apps/${encodeURIComponent(appId)}/edit`, {
    method: "POST",
    body: JSON.stringify({ instruction }),
  });
}
