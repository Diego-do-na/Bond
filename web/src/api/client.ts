/**
 * Typed HTTP + SSE client for the local `bond-core` API (SPEC section 5.9).
 *
 * Transport & routing:
 * - Defaults to `baseUrl = "/api"` (or `import.meta.env.VITE_API_BASE_URL` when set).
 *   In development, Vite's proxy (`web/vite.config.ts`) strips the `/api` prefix and
 *   forwards requests to `http://localhost:8000`.
 * - Every HTTP error response in the `{ error: { code, message } }` format is mapped
 *   to `BondApiError` so callers can handle errors uniformly without leaking raw details.
 *
 * Endpoints:
 * - `GET  /health`                   -> `health()`
 * - `POST /runs`                     -> `createRun(files | "demo" | { demo: true })`
 * - `GET  /runs/{id}`                -> `getRun(runId)`
 * - `GET  /runs/{id}/privacy/sample` -> `getPrivacySample(runId)`
 * - `GET  /runs/{id}/report`         -> `getReport(runId)`
 * - `GET  /runs/{id}/actions`        -> `getActions(runId)`
 * - `POST /actions/{id}/confirm`     -> `confirmAction(actionId, payload?)`
 * - `POST /apps/propose`             -> `proposeApp(leakId)`
 * - `POST /apps/{spec_id}/publish`   -> `publishApp(specId)`
 * - `POST /apps/{spec_id}/edit`      -> `editApp(specId, instruction)`
 * - `GET  /runs/{id}/events` (SSE)   -> `subscribeEvents(runId, onEvent, options?)`
 *
 * SSE lifecycle (`subscribeEvents`):
 * - Opens an `EventSource` to `/runs/{id}/events` and parses incoming `AgentEvent` JSON.
 * - On transient errors, closes the broken stream and reconnects with exponential backoff
 *   (`initialRetryDelayMs` up to `maxRetryDelayMs`, max `maxRetries` attempts).
 * - Automatically stops reconnecting once the caller invokes the returned unsubscribe
 *   function or once a terminal `coordinator` `finished` event is received.
 */

import {
  BondApiError,
  type Action,
  type AgentEvent,
  type ApiErrorBody,
  type BondClient,
  type CreateRunInput,
  type CreateRunResponse,
  type EditAppResponse,
  type HealthResponse,
  type MiniAppSpec,
  type PrivacySampleResponse,
  type PublishAppResponse,
  type Report,
  type RunInfo,
  type SubscribeOptions,
} from "./types";

const SSE_EVENT_NAMES = [
  "started",
  "tool_call",
  "tool_result",
  "decision",
  "finished",
  "error",
] as const;

export interface ApiClientOptions {
  /** Base URL prefix for HTTP and SSE requests (default: `VITE_API_BASE_URL` or `"/api"`). */
  baseUrl?: string;
  /** Custom `fetch` implementation (useful for tests). */
  fetchFn?: typeof fetch;
  /** Custom `EventSource` constructor (useful for tests). */
  eventSourceCtor?: typeof EventSource;
}

function getDefaultBaseUrl(): string {
  const envBase =
    typeof import.meta !== "undefined" &&
    import.meta.env &&
    typeof import.meta.env.VITE_API_BASE_URL === "string"
      ? import.meta.env.VITE_API_BASE_URL
      : "";
  const raw = envBase.trim() || "/api";
  return raw.replace(/\/+$/, "");
}

function isApiErrorBody(value: unknown): value is ApiErrorBody {
  if (typeof value !== "object" || value === null) return false;
  const err = (value as Record<string, unknown>).error;
  return (
    typeof err === "object" &&
    err !== null &&
    typeof (err as Record<string, unknown>).code === "string" &&
    typeof (err as Record<string, unknown>).message === "string"
  );
}

async function parseErrorResponse(response: Response): Promise<BondApiError> {
  const status = response.status;
  try {
    const body: unknown = await response.json();
    if (isApiErrorBody(body)) {
      return new BondApiError(body.error.message, status, body.error.code);
    }
    if (
      typeof body === "object" &&
      body !== null &&
      typeof (body as Record<string, unknown>).detail === "string"
    ) {
      return new BondApiError(
        String((body as Record<string, unknown>).detail),
        status,
        "http_error"
      );
    }
  } catch {
    // Non-JSON error body; fall back to status text.
  }
  const fallback =
    response.statusText || `Error de comunicación con el servidor (${status})`;
  return new BondApiError(fallback, status, "http_error");
}

function isDemoInput(input: CreateRunInput): input is "demo" | { demo: true } {
  return (
    input === "demo" ||
    (typeof input === "object" &&
      input !== null &&
      !Array.isArray(input) &&
      input.demo === true)
  );
}

export function createApiClient(options: ApiClientOptions = {}): BondClient {
  const baseUrl = (options.baseUrl ?? getDefaultBaseUrl()).replace(/\/+$/, "");
  const fetchFn: typeof fetch =
    options.fetchFn ?? ((input, init) => globalThis.fetch(input, init));

  async function requestJson<T>(
    path: string,
    init: RequestInit = {}
  ): Promise<T> {
    const url = `${baseUrl}${path}`;
    let response: Response;
    try {
      response = await fetchFn(url, init);
    } catch (err) {
      const message =
        err instanceof Error
          ? err.message
          : "No se pudo conectar con el servidor local de Bond";
      throw new BondApiError(message, 0, "network_error");
    }

    if (!response.ok) {
      throw await parseErrorResponse(response);
    }
    return (await response.json()) as T;
  }

  return {
    health(): Promise<HealthResponse> {
      return requestJson<HealthResponse>("/health");
    },

    createRun(input: CreateRunInput): Promise<CreateRunResponse> {
      if (isDemoInput(input)) {
        return requestJson<CreateRunResponse>("/runs", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ demo: true }),
        });
      }

      if (!Array.isArray(input) || input.length === 0) {
        return Promise.reject(
          new BondApiError(
            "Debes seleccionar al menos un archivo CSV o PDF.",
            400,
            "no_files"
          )
        );
      }

      const form = new FormData();
      for (const file of input) {
        form.append("files", file, file.name);
      }
      return requestJson<CreateRunResponse>("/runs", {
        method: "POST",
        body: form,
      });
    },

    getRun(runId: string): Promise<RunInfo> {
      return requestJson<RunInfo>(`/runs/${encodeURIComponent(runId)}`);
    },

    getPrivacySample(runId: string): Promise<PrivacySampleResponse> {
      return requestJson<PrivacySampleResponse>(
        `/runs/${encodeURIComponent(runId)}/privacy/sample`
      );
    },

    getReport(runId: string): Promise<Report> {
      return requestJson<Report>(`/runs/${encodeURIComponent(runId)}/report`);
    },

    getActions(runId: string): Promise<Action[]> {
      return requestJson<Action[]>(
        `/runs/${encodeURIComponent(runId)}/actions`
      );
    },

    confirmAction(
      actionId: string,
      payload?: Record<string, unknown>
    ): Promise<Action> {
      return requestJson<Action>(
        `/actions/${encodeURIComponent(actionId)}/confirm`,
        {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify(payload ?? {}),
        }
      );
    },

    proposeApp(leakId: string): Promise<MiniAppSpec> {
      return requestJson<MiniAppSpec>("/apps/propose", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ leak_id: leakId }),
      });
    },

    publishApp(specId: string): Promise<PublishAppResponse> {
      return requestJson<PublishAppResponse>(
        `/apps/${encodeURIComponent(specId)}/publish`,
        {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({}),
        }
      );
    },

    editApp(specId: string, instruction: string): Promise<EditAppResponse> {
      return requestJson<EditAppResponse>(
        `/apps/${encodeURIComponent(specId)}/edit`,
        {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ instruction }),
        }
      );
    },

    subscribeEvents(
      runId: string,
      onEvent: (event: AgentEvent) => void,
      subscribeOptions: SubscribeOptions = {}
    ): () => void {
      const {
        maxRetries = 5,
        initialRetryDelayMs = 500,
        maxRetryDelayMs = 8000,
        onError,
        onReconnect,
        onClose,
      } = subscribeOptions;

      const EventSourceImpl = options.eventSourceCtor ?? globalThis.EventSource;
      if (typeof EventSourceImpl !== "function") {
        onError?.(
          new Error("EventSource no está disponible en este entorno.")
        );
        onClose?.();
        return () => {};
      }

      const url = `${baseUrl}/runs/${encodeURIComponent(runId)}/events`;
      let source: EventSource | null = null;
      let reconnectTimer: ReturnType<typeof setTimeout> | null = null;
      let closed = false;
      let retries = 0;

      const cleanupSource = () => {
        if (source) {
          source.onopen = null;
          source.onmessage = null;
          source.onerror = null;
          source.close();
          source = null;
        }
      };

      const stop = () => {
        if (closed) return;
        closed = true;
        if (reconnectTimer !== null) {
          clearTimeout(reconnectTimer);
          reconnectTimer = null;
        }
        cleanupSource();
        onClose?.();
      };

      const connect = () => {
        if (closed) return;
        cleanupSource();

        const es = new EventSourceImpl(url);
        source = es;

        es.onopen = () => {
          retries = 0;
        };

        const handleMessage = (messageEvent: MessageEvent) => {
          if (closed) return;
          if (!messageEvent.data) return;

          let parsed: AgentEvent;
          try {
            parsed = JSON.parse(String(messageEvent.data)) as AgentEvent;
          } catch (err) {
            onError?.(
              err instanceof Error
                ? err
                : new Error("Evento SSE inválido recibido del servidor.")
            );
            return;
          }

          retries = 0;
          onEvent(parsed);

          if (parsed.agent === "coordinator" && parsed.type === "finished") {
            stop();
          }
        };

        // El servidor emite eventos SSE con nombre (`event: started`, ...).
        // `onmessage` solo recibe los eventos sin nombre, así que hay que
        // escuchar cada tipo de forma explícita.
        es.onmessage = handleMessage;
        if (typeof es.addEventListener === "function") {
          for (const name of SSE_EVENT_NAMES) {
            es.addEventListener(name, handleMessage as EventListener);
          }
          es.addEventListener("done", () => stop());
        }

        es.onerror = () => {
          if (closed) return;
          cleanupSource();

          if (retries >= maxRetries) {
            onError?.(
              new Error(
                "Se perdió la conexión en vivo con los agentes tras varios intentos."
              )
            );
            stop();
            return;
          }

          retries += 1;
          const delay = Math.min(
            maxRetryDelayMs,
            initialRetryDelayMs * 2 ** (retries - 1)
          );
          onReconnect?.(retries);
          reconnectTimer = setTimeout(() => {
            reconnectTimer = null;
            connect();
          }, delay);
        };
      };

      connect();
      return stop;
    },
  };
}

/** Default API client pointing at `/api` (proxied to `http://localhost:8000` in dev). */
export const apiClient: BondClient = createApiClient();

export const health = apiClient.health.bind(apiClient);
export const createRun = apiClient.createRun.bind(apiClient);
export const getRun = apiClient.getRun.bind(apiClient);
export const getPrivacySample = apiClient.getPrivacySample.bind(apiClient);
export const getReport = apiClient.getReport.bind(apiClient);
export const getActions = apiClient.getActions.bind(apiClient);
export const confirmAction = apiClient.confirmAction.bind(apiClient);
export const proposeApp = apiClient.proposeApp.bind(apiClient);
export const publishApp = apiClient.publishApp.bind(apiClient);
export const editApp = apiClient.editApp.bind(apiClient);
export const subscribeEvents = apiClient.subscribeEvents.bind(apiClient);
