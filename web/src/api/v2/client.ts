/**
 * HTTP + SSE client for the v2 API (`docs/contratos-v2.md`).
 *
 * Same transport and error handling as v1 (`../client.ts`): base URL `VITE_API_BASE_URL`
 * or `/api`, and every `{ error: { code, message } }` response becomes a `BondApiError`.
 * Network failures become `BondApiError(…, 0, "network_error")`.
 *
 * `POST /v2/ask` answers with `text/event-stream`. `EventSource` cannot POST, so the
 * stream is read with `fetch` and parsed here: `step` → `onStep`, `answer` → `onAnswer`,
 * `error` → rejects with `BondApiError`, `done` → `onDone`.
 */

import {
  BondApiError,
  type ActivityList,
  type AgentDraft,
  type AgentInfo,
  type AgentList,
  type AgentPatch,
  type AirplaneState,
  type AnomalyList,
  type Answer,
  type AppCard,
  type AppFamily,
  type AppList,
  type AppTemplateList,
  type AppVersionList,
  type AskHandlers,
  type AskRequest,
  type AskStep,
  type BacktestResult,
  type BondV2Client,
  type Category,
  type CategoryList,
  type CategoryPatchResult,
  type Compare,
  type Conversation,
  type ConversationList,
  type CustomAgentSpec,
  type DataDeleted,
  type DemoResetResult,
  type DemoStatus,
  type HabitList,
  type LeakFilters,
  type LeakList,
  type LeakPatch,
  type LeakV2,
  type McpStatus,
  type MoneyForecast,
  type MoneySummary,
  type MoneyTrend,
  type MoneyUpcoming,
  type OutboundList,
  type Overview,
  type PeriodQuery,
  type PrivacySummary,
  type ProposalList,
  type ProposalResult,
  type SourceList,
  type SpecDiffText,
  type Widget,
  type WidgetCreate,
  type WidgetData,
  type WidgetList,
} from "./types";

export interface V2ClientOptions {
  /** Base URL prefix (default: `VITE_API_BASE_URL` or `"/api"`). */
  baseUrl?: string;
  /** Custom `fetch` (tests). */
  fetchFn?: typeof fetch;
}

function defaultBaseUrl(): string {
  const env =
    typeof import.meta !== "undefined" && import.meta.env
      ? import.meta.env.VITE_API_BASE_URL
      : undefined;
  const raw = (typeof env === "string" ? env.trim() : "") || "/api";
  return raw.replace(/\/+$/, "");
}

function isErrorBody(value: unknown): value is { error: { code: string; message: string } } {
  if (typeof value !== "object" || value === null) return false;
  const err = (value as Record<string, unknown>).error;
  return (
    typeof err === "object" &&
    err !== null &&
    typeof (err as Record<string, unknown>).code === "string" &&
    typeof (err as Record<string, unknown>).message === "string"
  );
}

async function toApiError(response: Response): Promise<BondApiError> {
  try {
    const body: unknown = await response.json();
    if (isErrorBody(body)) {
      return new BondApiError(body.error.message, response.status, body.error.code);
    }
  } catch {
    // not JSON
  }
  return new BondApiError(
    response.statusText || `Error de comunicación con el servidor (${response.status})`,
    response.status,
    "http_error"
  );
}

function query(params: Record<string, string | number | undefined | null>): string {
  const search = new URLSearchParams();
  for (const [key, value] of Object.entries(params)) {
    if (value !== undefined && value !== null && value !== "") search.set(key, String(value));
  }
  const text = search.toString();
  return text ? `?${text}` : "";
}

function periodQuery(period?: PeriodQuery): string {
  return query({ period: period?.kind, ref: period?.ref });
}

const enc = encodeURIComponent;

/** Parses an SSE byte stream into `{event, data}` frames. */
export async function* readSse(
  body: ReadableStream<Uint8Array>
): AsyncGenerator<{ event: string; data: string }> {
  const reader = body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";
  const parseFrame = (frame: string) => {
    let event = "message";
    const data: string[] = [];
    for (const line of frame.split("\n")) {
      if (line.startsWith(":")) continue;
      const idx = line.indexOf(":");
      const field = idx === -1 ? line : line.slice(0, idx);
      const value = idx === -1 ? "" : line.slice(idx + 1).replace(/^ /, "");
      if (field === "event") event = value;
      else if (field === "data") data.push(value);
    }
    return { event, data: data.join("\n") };
  };
  for (;;) {
    const { value, done } = await reader.read();
    if (done) break;
    buffer += decoder.decode(value, { stream: true }).replace(/\r\n?/g, "\n");
    let cut = buffer.indexOf("\n\n");
    while (cut !== -1) {
      const frame = buffer.slice(0, cut);
      buffer = buffer.slice(cut + 2);
      if (frame.trim()) yield parseFrame(frame);
      cut = buffer.indexOf("\n\n");
    }
  }
  if (buffer.trim()) yield parseFrame(buffer);
}

export function createV2Client(options: V2ClientOptions = {}): BondV2Client {
  const baseUrl = (options.baseUrl ?? defaultBaseUrl()).replace(/\/+$/, "");
  const fetchFn: typeof fetch = options.fetchFn ?? ((input, init) => globalThis.fetch(input, init));

  async function send(path: string, init: RequestInit = {}): Promise<Response> {
    let response: Response;
    try {
      response = await fetchFn(`${baseUrl}${path}`, init);
    } catch (err) {
      if (err instanceof DOMException && err.name === "AbortError") throw err;
      throw new BondApiError(
        err instanceof Error ? err.message : "No se pudo conectar con el servidor local de Bond",
        0,
        "network_error"
      );
    }
    if (!response.ok) throw await toApiError(response);
    return response;
  }

  async function get<T>(path: string): Promise<T> {
    return (await (await send(path)).json()) as T;
  }

  async function withBody<T>(method: string, path: string, body?: unknown): Promise<T> {
    const response = await send(path, {
      method,
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body ?? {}),
    });
    if (response.status === 204) return undefined as T;
    return (await response.json()) as T;
  }

  async function del(path: string): Promise<void> {
    await send(path, { method: "DELETE" });
  }

  return {
    overview: (period) => get<Overview>(`/v2/overview${periodQuery(period)}`),

    listLeaks: (filters: LeakFilters = {}) =>
      get<LeakList>(`/v2/leaks${query({ status: filters.status, kind: filters.kind, sort: filters.sort })}`),
    getLeak: (id) => get<LeakV2>(`/v2/leaks/${enc(id)}`),
    patchLeak: (id, patch: LeakPatch) => withBody<LeakV2>("PATCH", `/v2/leaks/${enc(id)}`, patch),

    moneySummary: (period) => get<MoneySummary>(`/v2/money/summary${periodQuery(period)}`),
    moneyTrend: (period) => get<MoneyTrend>(`/v2/money/trend${periodQuery(period)}`),
    moneyUpcoming: (days) => get<MoneyUpcoming>(`/v2/money/upcoming${query({ days })}`),
    moneyForecast: (metric, category) =>
      get<MoneyForecast>(`/v2/money/forecast${query({ metric, category })}`),
    moneyAnomalies: (period) => get<AnomalyList>(`/v2/money/anomalies${periodQuery(period)}`),
    moneyHabits: () => get<HabitList>("/v2/money/habits"),
    moneySources: () => get<SourceList>("/v2/money/sources"),

    listCategories: (period) => get<CategoryList>(`/v2/categories${periodQuery(period)}`),
    setCategory: (txId, category: Category) =>
      withBody<CategoryPatchResult>("PATCH", `/v2/transactions/${enc(txId)}/category`, { category }),

    async ask(request: AskRequest, handlers: AskHandlers = {}): Promise<Answer> {
      let answer: Answer | null = null;
      try {
        const response = await send("/v2/ask", {
          method: "POST",
          headers: { "Content-Type": "application/json", Accept: "text/event-stream" },
          body: JSON.stringify(request),
          signal: handlers.signal,
        });
        if (!response.body) {
          throw new BondApiError("El servidor no envió la respuesta en vivo.", 0, "stream_error");
        }
        for await (const frame of readSse(response.body)) {
          if (frame.event === "done") break;
          let payload: unknown;
          try {
            payload = frame.data ? JSON.parse(frame.data) : {};
          } catch {
            throw new BondApiError("Llegó un evento inválido del Consultor.", 0, "stream_error");
          }
          if (frame.event === "step") handlers.onStep?.(payload as AskStep);
          else if (frame.event === "answer") {
            answer = payload as Answer;
            handlers.onAnswer?.(answer);
          } else if (frame.event === "error") {
            throw isErrorBody(payload)
              ? new BondApiError(payload.error.message, 200, payload.error.code)
              : new BondApiError("El Consultor no pudo responder.", 200, "ask_failed");
          }
        }
        if (!answer) {
          throw new BondApiError("La respuesta terminó sin resultado.", 0, "stream_error");
        }
        handlers.onDone?.();
        return answer;
      } catch (err) {
        const error = err instanceof Error ? err : new Error(String(err));
        handlers.onError?.(error);
        throw error;
      }
    },
    listConversations: () => get<ConversationList>("/v2/conversations"),
    getConversation: (id) => get<Conversation>(`/v2/conversations/${enc(id)}`),

    listWidgets: () => get<WidgetList>("/v2/widgets"),
    createWidget: (body: WidgetCreate) => withBody<Widget>("POST", "/v2/widgets", body),
    deleteWidget: (id) => del(`/v2/widgets/${enc(id)}`),
    widgetData: (id) => get<WidgetData>(`/v2/widgets/${enc(id)}/data`),

    listProposals: () => get<ProposalList>("/v2/proposals"),
    acceptProposal: (id) => withBody<ProposalResult>("POST", `/v2/proposals/${enc(id)}/accept`),
    dismissProposal: (id, suppress = false) =>
      withBody<ProposalResult>("POST", `/v2/proposals/${enc(id)}/dismiss`, { suppress }),

    listAgents: () => get<AgentList>("/v2/agents"),
    createAgent: (spec: CustomAgentSpec) => withBody<AgentInfo>("POST", "/v2/agents", spec),
    patchAgent: (id, patch: AgentPatch) => withBody<AgentInfo>("PATCH", `/v2/agents/${enc(id)}`, patch),
    deleteAgent: (id) => del(`/v2/agents/${enc(id)}`),
    draftAgent: (text) => withBody<AgentDraft>("POST", "/v2/agents/draft", { text }),
    backtestAgent: (id, spec) =>
      withBody<BacktestResult>("POST", `/v2/agents/${enc(id)}/backtest`, spec ? { spec } : {}),
    agentActivity: (agent, limit) => get<ActivityList>(`/v2/agents/activity${query({ agent, limit })}`),

    listApps: () => get<AppList>("/v2/apps"),
    listAppTemplates: () => get<AppTemplateList>("/v2/apps/templates"),
    appFromTemplate: (family: AppFamily, name?: string) =>
      withBody<AppCard>("POST", "/v2/apps/from-template", { family, name: name ?? null }),
    appVersions: (id) => get<AppVersionList>(`/v2/apps/${enc(id)}/versions`),
    appDiff: (id, from, to) => get<SpecDiffText>(`/v2/apps/${enc(id)}/diff${query({ from, to })}`),
    compareApp: (family) => get<Compare>(`/v2/apps/compare/${enc(family)}`),

    privacySummary: () => get<PrivacySummary>("/v2/privacy/summary"),
    privacyOutbound: (limit) => get<OutboundList>(`/v2/privacy/outbound${query({ limit })}`),
    setAirplane: (enabled) => withBody<AirplaneState>("POST", "/v2/privacy/airplane", { enabled }),
    deleteAllData: async () =>
      (await (await send("/v2/data?confirm=BORRAR", { method: "DELETE" })).json()) as DataDeleted,

    mcpStatus: () => get<McpStatus>("/v2/mcp/status"),
    demoStatus: () => get<DemoStatus>("/v2/demo/status"),
    demoReset: () => withBody<DemoResetResult>("POST", "/v2/demo/reset"),
  };
}
