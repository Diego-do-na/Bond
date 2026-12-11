/**
 * Deterministic in-memory mock of `BondClient` for unit tests and offline UI development.
 *
 * Replays a complete Bond run based on the synthetic corpus (`data/synthetic/README.md`):
 * - Privacy redaction counts & 3 before/after sample lines (already regex-redacted).
 * - Timed `AgentEvent` stream: `privacy` -> `coordinator` -> `auditor` -> `negotiator`
 *   -> `builder` -> coordinator `decision` events -> `coordinator` `finished`.
 * - Report with 5 planted leaks (Sports World, Disney+, Canva, Spotify, Telcel).
 * - Proposed actions (`cancel_email`, `claim_email`, `replace_with_miniapp`, `ignore`).
 * - Cotizador `MiniAppSpec` with publish and natural-language edit (e.g., adding a
 *   discount field bumps `version`).
 */

import {
  BondApiError,
  type Action,
  type AgentEvent,
  type BondClient,
  type CreateRunInput,
  type CreateRunResponse,
  type EditAppResponse,
  type HealthResponse,
  type MiniAppSpec,
  type PrivacyCounts,
  type PrivacySampleLine,
  type PrivacySampleResponse,
  type PublishAppResponse,
  type Report,
  type RunInfo,
  type RunStatus,
  type SubscribeOptions,
} from "./types";

export interface MockClientOptions {
  /** Delay in milliseconds between replayed `AgentEvent` emissions (default: 40). */
  eventIntervalMs?: number;
  /** Optional simulated HTTP latency in milliseconds (default: 0). */
  latencyMs?: number;
  /** Override the generated run ID (default: `"run-demo-001"`). */
  runId?: string;
}

export const MOCK_PRIVACY_COUNTS: PrivacyCounts = {
  names: 3,
  clabes: 1,
  cards: 1,
  emails: 1,
  phones: 1,
  rfcs: 1,
};

export const MOCK_PRIVACY_SAMPLE: PrivacySampleLine[] = [
  {
    before: "SPEI RECIBIDO [CLABE] REF 482910 JUAN CARLOS PEREZ",
    after: "SPEI RECIBIDO [CLABE] REF 482910 [NOMBRE]",
  },
  {
    before: "PAGO TARJETA [TARJETA] CORREO [EMAIL] SPORTS WORLD",
    after: "PAGO TARJETA [TARJETA] CORREO [EMAIL] SPORTS WORLD",
  },
  {
    before: "CARGO TELCEL [TEL] RFC [RFC] FACTURA MENSUAL",
    after: "CARGO TELCEL [TEL] RFC [RFC] FACTURA MENSUAL",
  },
];

export function createMockReport(runId: string): Report {
  return {
    run_id: runId,
    period_start: "2026-06-01",
    period_end: "2026-11-30",
    transactions_count: 147,
    total_monthly: "1920.00",
    total_annual: "17551.00",
    leaks: [
      {
        id: "leak-sportsworld",
        kind: "ghost_subscription",
        merchant: "Sports World",
        monthly_amount: "1099.00",
        annual_amount: "13188.00",
        confidence: 0.9,
        evidence: ["tx-sw-06", "tx-sw-07", "tx-sw-08", "tx-sw-09", "tx-sw-10", "tx-sw-11"],
        summary: "Cargo mensual fijo de $1,099.00 MXN en Sports World durante 6 meses consecutivos.",
        details: { months: 6, category: "gym" },
      },
      {
        id: "leak-disney",
        kind: "ghost_subscription",
        merchant: "Disney+",
        monthly_amount: "159.00",
        annual_amount: "1908.00",
        confidence: 0.85,
        evidence: ["tx-dp-06", "tx-dp-07", "tx-dp-08", "tx-dp-09", "tx-dp-10", "tx-dp-11"],
        summary: "Suscripción recurrente de Disney+ por $159.00 MXN/mes junto con otros servicios de streaming.",
        details: { months: 6, category: "streaming" },
      },
      {
        id: "leak-canva",
        kind: "ghost_subscription",
        merchant: "Canva",
        monthly_amount: "149.00",
        annual_amount: "1788.00",
        confidence: 0.8,
        evidence: ["tx-cv-06", "tx-cv-07", "tx-cv-08", "tx-cv-09", "tx-cv-10", "tx-cv-11"],
        summary: "Suscripción de software Canva por $149.00 MXN/mes reemplazable por una mini-app propia.",
        details: { months: 6, category: "software", replaceable: true },
      },
      {
        id: "leak-telcel",
        kind: "duplicate_charge",
        merchant: "Telcel",
        monthly_amount: "499.00",
        annual_amount: "499.00",
        confidence: 0.95,
        evidence: ["tx-tc-10a", "tx-tc-10b"],
        summary: "Dos cargos idénticos de Telcel por $499.00 MXN el 20 de octubre de 2026.",
        details: { date: "2026-10-20", occurrences: 2 },
      },
      {
        id: "leak-spotify",
        kind: "price_increase",
        merchant: "Spotify",
        monthly_amount: "14.00",
        annual_amount: "168.00",
        confidence: 0.9,
        evidence: ["tx-sp-08", "tx-sp-09", "tx-sp-10", "tx-sp-11"],
        summary: "Spotify subió de $115.00 a $129.00 MXN (+12.2%) desde septiembre de 2026.",
        details: { old_price: "115.00", new_price: "129.00", since: "2026-09-05" },
      },
    ],
  };
}

export function createMockActions(): Action[] {
  return [
    {
      id: "act-sportsworld",
      leak_id: "leak-sportsworld",
      kind: "cancel_email",
      status: "proposed",
      rationale: "Suscripción de gimnasio con confianza alta (0.90) y ahorro anual de $13,188.00 MXN.",
      payload: {
        to: "bajas@sportsworld.example.mx",
        subject: "Solicitud de cancelación de membresía — Sports World",
        body: "Estimado equipo de Sports World, solicito la baja definitiva de mi membresía mensual.",
        steps: [
          "Enviar correo de cancelación con los últimos 4 dígitos de tu tarjeta.",
          "Guardar el número de folio de confirmación.",
        ],
      },
      executed_at: null,
      result: null,
    },
    {
      id: "act-disney",
      leak_id: "leak-disney",
      kind: "cancel_email",
      status: "proposed",
      rationale: "Suscripción de streaming duplicada en categoría con ahorro anual de $1,908.00 MXN.",
      payload: {
        to: "soporte@disneyplus.example.mx",
        subject: "Solicitud de baja de suscripción — Disney+",
        body: "Hola, solicito cancelar mi suscripción mensual de Disney+ a partir del próximo corte.",
        steps: [
          "Confirmar envío del correo de baja.",
          "Verificar cancelación en tu cuenta antes de la fecha de corte.",
        ],
      },
      executed_at: null,
      result: null,
    },
    {
      id: "act-canva",
      leak_id: "leak-canva",
      kind: "replace_with_miniapp",
      status: "proposed",
      rationale: "Software SaaS reemplazable por un cotizador propio sin renta mensual ($1,788.00 MXN/año).",
      payload: {
        app_spec_id: "app-cotizador-001",
      },
      executed_at: null,
      result: null,
    },
    {
      id: "act-telcel",
      leak_id: "leak-telcel",
      kind: "claim_email",
      status: "proposed",
      rationale: "Cargo duplicado el mismo día por $499.00 MXN; aplica reclamo formal de reverso.",
      payload: {
        to: "aclaraciones@telcel.example.mx",
        subject: "Reclamo por cargo duplicado — $499.00 MXN (20/10/2026)",
        body: "Solicito el reverso del segundo cargo de $499.00 MXN efectuado el 20/10/2026 en un plazo máximo de 10 días hábiles.",
        steps: [
          "Enviar correo de aclaración con las fechas y montos.",
          "Revisar el abono en tu estado de cuenta en máximo 10 días hábiles.",
        ],
      },
      executed_at: null,
      result: null,
    },
    {
      id: "act-spotify",
      leak_id: "leak-spotify",
      kind: "ignore",
      status: "skipped",
      rationale: "Aumento anual de $168.00 MXN por debajo del umbral de $300.00 MXN; se reporta sin cancelar.",
      payload: {},
      executed_at: null,
      result: null,
    },
  ];
}

export function createMockMiniAppSpec(specId = "app-cotizador-001"): MiniAppSpec {
  return {
    id: specId,
    name: "Cotizador Bond",
    description: "Cotizador ligero con clientes, productos y cálculo automático de subtotal, IVA 16% y total.",
    version: 1,
    tables: [
      {
        name: "clientes",
        label: "Clientes",
        fields: [
          { name: "nombre", label: "Nombre", type: "text", required: true, options: null, ref_table: null, formula: null },
          { name: "correo", label: "Correo", type: "text", required: false, options: null, ref_table: null, formula: null },
        ],
      },
      {
        name: "productos",
        label: "Productos",
        fields: [
          { name: "nombre", label: "Producto", type: "text", required: true, options: null, ref_table: null, formula: null },
          { name: "precio", label: "Precio unitario", type: "money", required: true, options: null, ref_table: null, formula: null },
        ],
      },
      {
        name: "cotizaciones",
        label: "Cotizaciones",
        fields: [
          { name: "cliente", label: "Cliente", type: "ref", required: true, options: null, ref_table: "clientes", formula: null },
          { name: "fecha", label: "Fecha", type: "date", required: true, options: null, ref_table: null, formula: null },
          { name: "cantidad", label: "Cantidad", type: "number", required: true, options: null, ref_table: null, formula: null },
          { name: "precio_unitario", label: "Precio unitario", type: "money", required: true, options: null, ref_table: null, formula: null },
          { name: "subtotal", label: "Subtotal", type: "computed", required: false, options: null, ref_table: null, formula: "cantidad * precio_unitario" },
          { name: "iva", label: "IVA (16%)", type: "computed", required: false, options: null, ref_table: null, formula: "subtotal * 0.16" },
          { name: "total", label: "Total", type: "computed", required: false, options: null, ref_table: null, formula: "subtotal + iva" },
        ],
      },
    ],
    views: [
      { name: "cotizaciones_list", kind: "list", table: "cotizaciones", columns: ["cliente", "fecha", "total"], title: "Cotizaciones" },
      { name: "cotizaciones_form", kind: "form", table: "cotizaciones", columns: null, title: "Nueva cotización" },
      { name: "cotizaciones_detail", kind: "detail", table: "cotizaciones", columns: null, title: "Detalle de cotización" },
    ],
    seed: {
      clientes: [
        { nombre: "Taller Norte", correo: "contacto@tallernorte.example.mx" },
        { nombre: "Café Sur", correo: "hola@cafesur.example.mx" },
      ],
      productos: [
        { nombre: "Diseño de catálogo", precio: "2500.00" },
        { nombre: "Asesoría mensual", precio: "1800.00" },
      ],
      cotizaciones: [
        { cliente: "Taller Norte", fecha: "2026-11-15", cantidad: 2, precio_unitario: "2500.00" },
      ],
    },
  };
}

export function createMockEvents(runId: string): AgentEvent[] {
  const baseTs = Date.parse("2026-12-10T18:00:00.000Z");
  const tsAt = (offsetSec: number) => new Date(baseTs + offsetSec * 1000).toISOString();

  return [
    {
      run_id: runId,
      ts: tsAt(0),
      agent: "privacy",
      type: "started",
      message: "Tachando datos personales en tu equipo antes de analizar.",
      data: {},
    },
    {
      run_id: runId,
      ts: tsAt(1),
      agent: "privacy",
      type: "finished",
      message: "Se tacharon 3 nombres, 1 CLABE, 1 tarjeta, 1 correo, 1 teléfono y 1 RFC.",
      data: { privacy_counts: { ...MOCK_PRIVACY_COUNTS } },
    },
    {
      run_id: runId,
      ts: tsAt(2),
      agent: "coordinator",
      type: "started",
      message: "Coordinador listo: analizando 147 movimientos de junio a noviembre 2026.",
      data: { transactions_count: 147 },
    },
    {
      run_id: runId,
      ts: tsAt(3),
      agent: "auditor",
      type: "tool_call",
      message: "Ejecutando detect_leaks sobre el historial tachado.",
      data: { tool: "detect_leaks" },
    },
    {
      run_id: runId,
      ts: tsAt(4),
      agent: "auditor",
      type: "tool_result",
      message: "Se detectaron 5 fugas con un ahorro potencial de $17,551.00 MXN al año.",
      data: { tool: "detect_leaks", leaks_count: 5 },
    },
    {
      run_id: runId,
      ts: tsAt(5),
      agent: "negotiator",
      type: "tool_call",
      message: "Redactando correos de baja y reclamo en español de México.",
      data: { tool: "draft_cancel_email" },
    },
    {
      run_id: runId,
      ts: tsAt(6),
      agent: "builder",
      type: "tool_call",
      message: "Evaluando si Canva puede reemplazarse por una mini-app propia.",
      data: { tool: "evaluate_replacement", merchant: "Canva" },
    },
    {
      run_id: runId,
      ts: tsAt(7),
      agent: "coordinator",
      type: "decision",
      message: "Sports World: cancelar por correo ($13,188.00 MXN/año).",
      data: {
        leak_id: "leak-sportsworld",
        merchant: "Sports World",
        action_kind: "cancel_email",
        rationale: "Suscripción de gimnasio con confianza alta (0.90) y ahorro anual de $13,188.00 MXN.",
      },
    },
    {
      run_id: runId,
      ts: tsAt(8),
      agent: "coordinator",
      type: "decision",
      message: "Canva: reemplazar por mini-app Cotizador ($1,788.00 MXN/año).",
      data: {
        leak_id: "leak-canva",
        merchant: "Canva",
        action_kind: "replace_with_miniapp",
        rationale: "Software SaaS reemplazable por un cotizador propio sin renta mensual.",
      },
    },
    {
      run_id: runId,
      ts: tsAt(9),
      agent: "coordinator",
      type: "decision",
      message: "Telcel: enviar reclamo por cargo duplicado ($499.00 MXN).",
      data: {
        leak_id: "leak-telcel",
        merchant: "Telcel",
        action_kind: "claim_email",
        rationale: "Cargo duplicado el mismo día por $499.00 MXN; aplica reclamo formal de reverso.",
      },
    },
    {
      run_id: runId,
      ts: tsAt(10),
      agent: "coordinator",
      type: "finished",
      message: "Análisis completo. Reporte y acciones listos para revisar.",
      data: { leaks_count: 5, actions_count: 5 },
    },
  ];
}

export function createMockClient(options: MockClientOptions = {}): BondClient {
  const eventIntervalMs = options.eventIntervalMs ?? 40;
  const latencyMs = options.latencyMs ?? 0;
  const defaultRunId = options.runId ?? "run-demo-001";

  let currentStatus: RunStatus = "pending";
  let actionsState: Action[] = createMockActions();
  const specs = new Map<string, MiniAppSpec>([
    ["app-cotizador-001", createMockMiniAppSpec("app-cotizador-001")],
  ]);

  const delay = async () => {
    if (latencyMs > 0) {
      await new Promise((resolve) => setTimeout(resolve, latencyMs));
    }
  };

  return {
    async health(): Promise<HealthResponse> {
      await delay();
      return { status: "ok", mode: "dry", ollama: false };
    },

    async createRun(input: CreateRunInput): Promise<CreateRunResponse> {
      await delay();
      if (Array.isArray(input) && input.length === 0) {
        throw new BondApiError(
          "Debes seleccionar al menos un archivo CSV o PDF.",
          400,
          "no_files"
        );
      }
      currentStatus = "redacting";
      actionsState = createMockActions();
      return { run_id: defaultRunId };
    },

    async getRun(runId: string): Promise<RunInfo> {
      await delay();
      return {
        run_id: runId,
        status: currentStatus,
        privacy_counts: { ...MOCK_PRIVACY_COUNTS },
        period_start: "2026-06-01",
        period_end: "2026-11-30",
        transactions_count: 147,
        error: null,
      };
    },

    async getPrivacySample(runId: string): Promise<PrivacySampleResponse> {
      await delay();
      return {
        run_id: runId,
        samples: MOCK_PRIVACY_SAMPLE.map((line) => ({ ...line })),
      };
    },

    async getReport(runId: string): Promise<Report> {
      await delay();
      return createMockReport(runId);
    },

    async getActions(_runId: string): Promise<Action[]> {
      await delay();
      return actionsState.map((action) => ({
        ...action,
        payload: { ...action.payload },
        result: action.result ? { ...action.result } : null,
      }));
    },

    async confirmAction(
      actionId: string,
      _payload?: Record<string, unknown>
    ): Promise<Action> {
      await delay();
      const idx = actionsState.findIndex((a) => a.id === actionId);
      if (idx === -1) {
        throw new BondApiError(
          `No se encontró la acción ${actionId}.`,
          404,
          "action_not_found"
        );
      }
      const updated: Action = {
        ...actionsState[idx],
        status: "sent",
        executed_at: new Date().toISOString(),
        result: {
          provider: "dry",
          message_id: `dry-${actionId}`,
        },
      };
      actionsState[idx] = updated;
      return { ...updated };
    },

    async proposeApp(_leakId: string): Promise<MiniAppSpec> {
      await delay();
      const spec = createMockMiniAppSpec("app-cotizador-001");
      specs.set(spec.id, spec);
      return structuredClone(spec);
    },

    async publishApp(specId: string): Promise<PublishAppResponse> {
      await delay();
      const spec = specs.get(specId);
      if (!spec) {
        throw new BondApiError(
          `No se encontró la mini-app ${specId}.`,
          404,
          "spec_not_found"
        );
      }
      return {
        spec_id: spec.id,
        url: `https://bond-host.example.mx/apps/${spec.id}`,
      };
    },

    async editApp(specId: string, instruction: string): Promise<EditAppResponse> {
      await delay();
      const existing = specs.get(specId);
      if (!existing) {
        throw new BondApiError(
          `No se encontró la mini-app ${specId}.`,
          404,
          "spec_not_found"
        );
      }
      const next = structuredClone(existing);
      next.version += 1;

      const cotizaciones = next.tables.find((t) => t.name === "cotizaciones");
      if (cotizaciones) {
        const lower = instruction.toLowerCase();
        const fieldName = lower.includes("descuento")
          ? "descuento"
          : `campo_v${next.version}`;
        const label = lower.includes("descuento")
          ? "Descuento (%)"
          : instruction.trim().slice(0, 32) || `Campo ${next.version}`;
        if (!cotizaciones.fields.some((f) => f.name === fieldName)) {
          cotizaciones.fields.push({
            name: fieldName,
            label,
            type: lower.includes("descuento") ? "number" : "text",
            required: false,
            options: null,
            ref_table: null,
            formula: null,
          });
        }
      }

      specs.set(specId, next);
      return {
        spec: structuredClone(next),
        url: `https://bond-host.example.mx/apps/${next.id}?v=${next.version}`,
      };
    },

    subscribeEvents(
      runId: string,
      onEvent: (event: AgentEvent) => void,
      subscribeOptions: SubscribeOptions = {}
    ): () => void {
      const events = createMockEvents(runId);
      const timers: ReturnType<typeof setTimeout>[] = [];
      let cancelled = false;

      events.forEach((event, index) => {
        const timer = setTimeout(() => {
          if (cancelled) return;
          if (event.agent === "privacy" && event.type === "finished") {
            currentStatus = "running";
          } else if (event.agent === "coordinator" && event.type === "finished") {
            currentStatus = "completed";
          }
          onEvent(event);
          if (index === events.length - 1) {
            subscribeOptions.onClose?.();
          }
        }, eventIntervalMs * (index + 1));
        timers.push(timer);
      });

      return () => {
        if (cancelled) return;
        cancelled = true;
        for (const timer of timers) {
          clearTimeout(timer);
        }
        subscribeOptions.onClose?.();
      };
    },
  };
}

/** Default mock client instance for quick offline usage. */
export const mockClient: BondClient = createMockClient();
