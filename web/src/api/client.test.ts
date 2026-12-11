import { afterEach, describe, expect, it, vi } from "vitest";
import { BondApiError, createApiClient, createMockClient } from "./index";
import type { AgentEvent } from "./types";

class FakeEventSource {
  static instances: FakeEventSource[] = [];

  readonly url: string;
  readyState = 0;
  onopen: ((ev: Event) => unknown) | null = null;
  onmessage: ((ev: MessageEvent) => unknown) | null = null;
  onerror: ((ev: Event) => unknown) | null = null;
  closed = false;

  constructor(url: string) {
    this.url = url;
    FakeEventSource.instances.push(this);
  }

  emitOpen() {
    this.readyState = 1;
    this.onopen?.(new Event("open"));
  }

  emitMessage(data: unknown) {
    const payload = typeof data === "string" ? data : JSON.stringify(data);
    this.onmessage?.(new MessageEvent("message", { data: payload }));
  }

  emitError() {
    this.onerror?.(new Event("error"));
  }

  close() {
    this.closed = true;
    this.readyState = 2;
  }
}

function jsonResponse(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: { "Content-Type": "application/json" },
  });
}

afterEach(() => {
  FakeEventSource.instances = [];
  vi.useRealTimers();
});

describe("createApiClient", () => {
  it("sends multipart files on createRun and parses run_id", async () => {
    const fetchMock = vi.fn<typeof fetch>().mockResolvedValueOnce(
      jsonResponse({ run_id: "run-123" }, 202)
    );
    const client = createApiClient({ baseUrl: "/api", fetchFn: fetchMock });

    const file = new File(["Fecha,Concepto,Cargo\n"], "2026-06.csv", {
      type: "text/csv",
    });
    const res = await client.createRun([file]);

    expect(res).toEqual({ run_id: "run-123" });
    expect(fetchMock).toHaveBeenCalledTimes(1);
    const [url, init] = fetchMock.mock.calls[0];
    expect(url).toBe("/api/runs");
    expect(init?.method).toBe("POST");
    expect(init?.body).toBeInstanceOf(FormData);
    const form = init?.body as FormData;
    expect(form.getAll("files")).toHaveLength(1);
  });

  it("supports demo mode in createRun and rejects empty file arrays", async () => {
    const fetchMock = vi.fn<typeof fetch>().mockResolvedValueOnce(
      jsonResponse({ run_id: "run-demo" }, 202)
    );
    const client = createApiClient({ baseUrl: "/api", fetchFn: fetchMock });

    const demoRes = await client.createRun("demo");
    expect(demoRes).toEqual({ run_id: "run-demo" });
    expect(fetchMock.mock.calls[0][0]).toBe("/api/runs");
    const init = fetchMock.mock.calls[0][1];
    expect(init?.method).toBe("POST");
    expect(JSON.parse(init?.body as string)).toEqual({ demo: true });

    await expect(client.createRun([])).rejects.toMatchObject({
      name: "BondApiError",
      status: 400,
      code: "no_files",
    });
  });

  it("maps structured JSON API errors into BondApiError", async () => {
    const fetchMock = vi.fn<typeof fetch>().mockResolvedValueOnce(
      jsonResponse(
        {
          error: {
            code: "file_too_large",
            message: "El archivo excede 10 MB.",
          },
        },
        413
      )
    );
    const client = createApiClient({ baseUrl: "/api", fetchFn: fetchMock });

    await expect(client.getRun("run-1")).rejects.toEqual(
      expect.objectContaining<Partial<BondApiError>>({
        name: "BondApiError",
        status: 413,
        code: "file_too_large",
        message: "El archivo excede 10 MB.",
      })
    );
  });

  it("calls report, actions, confirm, propose, publish, and edit endpoints", async () => {
    const fetchMock = vi
      .fn<typeof fetch>()
      .mockResolvedValueOnce(jsonResponse({ status: "ok", mode: "dry", ollama: false }))
      .mockResolvedValueOnce(
        jsonResponse({
          id: "act-1",
          leak_id: "leak-1",
          kind: "cancel_email",
          status: "sent",
          rationale: "ok",
          payload: {},
          executed_at: "2026-12-10T18:05:00Z",
          result: { provider: "dry" },
        })
      )
      .mockResolvedValueOnce(
        jsonResponse({
          id: "app-1",
          name: "Cotizador",
          description: "Desc",
          version: 1,
          tables: [],
          views: [],
          seed: {},
        })
      )
      .mockResolvedValueOnce(jsonResponse({ url: "https://host/apps/app-1" }))
      .mockResolvedValueOnce(
        jsonResponse({
          spec: {
            id: "app-1",
            name: "Cotizador",
            description: "Desc",
            version: 2,
            tables: [],
            views: [],
            seed: {},
          },
          url: "https://host/apps/app-1?v=2",
        })
      );

    const client = createApiClient({ baseUrl: "/api", fetchFn: fetchMock });

    expect(await client.health()).toEqual({ status: "ok", mode: "dry", ollama: false });
    const confirmed = await client.confirmAction("act-1", { last4: "1234" });
    expect(confirmed.status).toBe("sent");
    const spec = await client.proposeApp("leak-1");
    expect(spec.id).toBe("app-1");
    const pub = await client.publishApp("app-1");
    expect(pub.url).toBe("https://host/apps/app-1");
    const edited = await client.editApp("app-1", "agrega campo de descuento");
    expect(edited.spec.version).toBe(2);

    expect(fetchMock.mock.calls.map((c) => c[0])).toEqual([
      "/api/health",
      "/api/actions/act-1/confirm",
      "/api/apps/propose",
      "/api/apps/app-1/publish",
      "/api/apps/app-1/edit",
    ]);
  });

  it("streams SSE events, reconnects with backoff, and stops on coordinator finished", () => {
    vi.useFakeTimers();
    const client = createApiClient({
      baseUrl: "/api",
      eventSourceCtor: FakeEventSource as unknown as typeof EventSource,
    });

    const received: AgentEvent[] = [];
    const reconnects: number[] = [];
    const onClose = vi.fn();

    client.subscribeEvents("run-42", (ev) => received.push(ev), {
      maxRetries: 3,
      initialRetryDelayMs: 100,
      onReconnect: (attempt) => reconnects.push(attempt),
      onClose,
    });

    expect(FakeEventSource.instances).toHaveLength(1);
    expect(FakeEventSource.instances[0].url).toBe("/api/runs/run-42/events");

    // Simulate transient error -> should reconnect after 100ms
    FakeEventSource.instances[0].emitError();
    expect(FakeEventSource.instances[0].closed).toBe(true);
    expect(reconnects).toEqual([1]);

    vi.advanceTimersByTime(100);
    expect(FakeEventSource.instances).toHaveLength(2);

    // Emit a regular event and then coordinator finished
    FakeEventSource.instances[1].emitMessage({
      run_id: "run-42",
      ts: "2026-12-10T18:00:00Z",
      agent: "auditor",
      type: "tool_call",
      message: "Detectando fugas",
      data: {},
    });
    FakeEventSource.instances[1].emitMessage({
      run_id: "run-42",
      ts: "2026-12-10T18:00:05Z",
      agent: "coordinator",
      type: "finished",
      message: "Listo",
      data: {},
    });

    expect(received).toHaveLength(2);
    expect(FakeEventSource.instances[1].closed).toBe(true);
    expect(onClose).toHaveBeenCalledTimes(1);
  });

  it("stops reconnecting once maxRetries is exceeded and notifies onError", () => {
    vi.useFakeTimers();
    const client = createApiClient({
      baseUrl: "/api",
      eventSourceCtor: FakeEventSource as unknown as typeof EventSource,
    });

    const onError = vi.fn();
    const onClose = vi.fn();

    client.subscribeEvents("run-err", () => {}, {
      maxRetries: 2,
      initialRetryDelayMs: 50,
      onError,
      onClose,
    });

    // Attempt 1 fails -> schedules retry 1 (50ms)
    FakeEventSource.instances[0].emitError();
    vi.advanceTimersByTime(50);
    // Attempt 2 fails -> schedules retry 2 (100ms)
    FakeEventSource.instances[1].emitError();
    vi.advanceTimersByTime(100);
    // Attempt 3 fails -> retries exhausted
    FakeEventSource.instances[2].emitError();

    expect(onError).toHaveBeenCalledTimes(1);
    expect(onClose).toHaveBeenCalledTimes(1);
  });
});

describe("createMockClient", () => {
  it("replays timed AgentEvents and supports action + mini-app mutations", async () => {
    vi.useFakeTimers();
    const mock = createMockClient({ eventIntervalMs: 25 });

    const { run_id } = await mock.createRun("demo");
    const events: AgentEvent[] = [];
    const unsubscribe = mock.subscribeEvents(run_id, (ev) => events.push(ev));

    vi.advanceTimersByTime(25 * 20);
    expect(events.length).toBeGreaterThanOrEqual(8);
    expect(events[0].agent).toBe("privacy");
    expect(events[events.length - 1]).toMatchObject({
      agent: "coordinator",
      type: "finished",
    });

    unsubscribe();

    const confirmed = await mock.confirmAction("act-sportsworld");
    expect(confirmed.status).toBe("sent");

    const spec = await mock.proposeApp("leak-canva");
    expect(spec.version).toBe(1);

    const published = await mock.publishApp(spec.id);
    expect(published.url).toContain(spec.id);

    const edited = await mock.editApp(spec.id, "agrega campo de descuento");
    expect(edited.spec.version).toBe(2);
    const cotizaciones = edited.spec.tables.find((t) => t.name === "cotizaciones");
    expect(cotizaciones?.fields.some((f) => f.name === "descuento")).toBe(true);
  });
});
