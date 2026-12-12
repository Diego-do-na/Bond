/**
 * Fake `BondV2Client` backed by `./fixtures/*.json` (built from `data/synthetic`).
 *
 * - Realistic latency (`latencyMs`, default 250 ms) and streamed Consultor steps
 *   (`stepIntervalMs`, default 350 ms). Pass `0` for both in tests.
 * - In-memory state: leak status changes, widgets, proposals, agents and conversations
 *   persist for the lifetime of the client.
 * - `ask` understands simple Spanish questions (intent + category + period) and chained
 *   ones ("¿y el trimestre pasado?", "¿y en súper?") by reusing the previous turn's context.
 */

import {
  BondApiError,
  CATEGORIES,
  type ActivityList,
  type AgentDraft,
  type AgentInfo,
  type AgentList,
  type Answer,
  type AnswerBlock,
  type AnomalyList,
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
  type Compare,
  type Conversation,
  type CustomAgentSpec,
  type Explain,
  type HabitList,
  type LeakList,
  type LeakStatus,
  type LeakV2,
  type McpStatus,
  type MoneyForecast,
  type MoneySummary,
  type MoneyTrend,
  type MoneyUpcoming,
  type OutboundList,
  type Overview,
  type Period,
  type PeriodQuery,
  type PrivacySummary,
  type Proposal,
  type ProposalList,
  type SourceList,
  type SpecDiffText,
  type Transaction,
  type Widget,
  type WidgetData,
  type WidgetIntent,
  type WidgetList,
  type WidgetQuery,
} from "./types";

// --- fixtures -------------------------------------------------------------------------

const FILES = import.meta.glob("./fixtures/*.json", { eager: true, import: "default" }) as Record<
  string,
  unknown
>;

/** Deep copy of a fixture so mutations never leak between clients. */
export function fixture<T>(name: string): T {
  const value = FILES[`./fixtures/${name}.json`];
  if (value === undefined) throw new Error(`Fixture not found: ${name}`);
  return JSON.parse(JSON.stringify(value)) as T;
}

// --- helpers ------------------------------------------------------------------------

export interface V2MockOptions {
  /** Simulated HTTP latency in ms (default 250). */
  latencyMs?: number;
  /** Delay between streamed `step` events of `ask` in ms (default 350). */
  stepIntervalMs?: number;
  /** "Now" for new records (default `new Date()`). */
  now?: () => Date;
}

const MONTH_NAMES = [
  "enero", "febrero", "marzo", "abril", "mayo", "junio",
  "julio", "agosto", "septiembre", "octubre", "noviembre", "diciembre",
];

const cents = (money: string): number => Math.round(Number(money) * 100);
const money = (c: number): string => (c / 100).toFixed(2);
const mxn = (c: number): string =>
  `$${(c / 100).toLocaleString("en-US", { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`;

function normalize(text: string): string {
  return text.toLowerCase().normalize("NFD").replace(/[̀-ͯ]/g, "").replace(/[¿?¡!.,]/g, " ");
}

function sleep(ms: number, signal?: AbortSignal): Promise<void> {
  if (ms <= 0) return signal?.aborted ? Promise.reject(abortError()) : Promise.resolve();
  return new Promise((resolve, reject) => {
    const timer = setTimeout(resolve, ms);
    signal?.addEventListener("abort", () => {
      clearTimeout(timer);
      reject(abortError());
    });
  });
}

function abortError(): Error {
  const err = new Error("Se canceló la pregunta.");
  err.name = "AbortError";
  return err;
}

function notFound(what: string): BondApiError {
  return new BondApiError(`${what} no existe.`, 404, "not_found");
}

function monthsOf(period: Period): string[] {
  if (period.kind === "month") return [period.ref];
  if (period.kind === "year") {
    return Array.from({ length: 12 }, (_, i) => `${period.ref}-${String(i + 1).padStart(2, "0")}`);
  }
  const [year, q] = period.ref.split("-Q");
  const first = (Number(q) - 1) * 3 + 1;
  return [0, 1, 2].map((i) => `${year}-${String(first + i).padStart(2, "0")}`);
}

export function shiftPeriod(period: Period, delta: number): Period {
  if (period.kind === "year") return { kind: "year", ref: String(Number(period.ref) + delta) };
  if (period.kind === "month") {
    const [y, m] = period.ref.split("-").map(Number);
    const index = y * 12 + (m - 1) + delta;
    return { kind: "month", ref: `${Math.floor(index / 12)}-${String((index % 12) + 1).padStart(2, "0")}` };
  }
  const [y, q] = period.ref.split("-Q").map(Number);
  const index = y * 4 + (q - 1) + delta;
  return { kind: "quarter", ref: `${Math.floor(index / 4)}-Q${(index % 4) + 1}` };
}

function periodOfMonth(kind: Period["kind"], month: string): Period {
  const [y, m] = month.split("-").map(Number);
  if (kind === "month") return { kind, ref: month };
  if (kind === "year") return { kind, ref: String(y) };
  return { kind, ref: `${y}-Q${Math.floor((m - 1) / 3) + 1}` };
}

export function periodLabel(period: Period): string {
  if (period.kind === "month") {
    const [y, m] = period.ref.split("-").map(Number);
    return `${MONTH_NAMES[m - 1]} ${y}`;
  }
  if (period.kind === "quarter") {
    const [y, q] = period.ref.split("-Q");
    return `${q}.º trimestre ${y}`;
  }
  return period.ref;
}

// --- question parsing ---------------------------------------------------------------

export interface AskContext {
  intent: WidgetIntent;
  category: Category | null;
  period: Period;
}

const CATEGORY_WORDS: [RegExp, Category][] = [
  [/\b(comida|restaurante|oxxo|antojo)/, "Comida"],
  [/\b(super|despensa|walmart|soriana)/, "Súper"],
  [/\b(gasolina|transporte|pemex|uber)/, "Transporte"],
  [/\b(suscrip|gimnasio|spotify|canva|apple music)/, "Suscripciones"],
  [/\b(entretenimiento|streaming|netflix|disney|hbo)/, "Entretenimiento"],
  [/\b(servicios|luz|cfe|telefono|celular|telcel)/, "Servicios"],
  [/\b(comision)/, "Comisiones"],
  [/\b(educacion|duolingo|cursos?)/, "Educación"],
  [/\b(salud|farmacia|doctor)/, "Salud"],
  [/\b(compras|ropa|amazon)/, "Compras"],
  [/\b(transferencia)/, "Transferencias"],
];

const INTENT_WORDS: [RegExp, WidgetIntent][] = [
  [/\bfugas?\b|\bahorrar\b|\bme estan cobrando\b/, "leaks_summary"],
  [/\b(proxim|viene|vienen|por cobrar|me van a cobrar)/, "upcoming_charges"],
  [/\b(ingres|gane|nomina|me entro|entraron|cobre)/, "income_total"],
  [/\b(balance|ahorre|me sobro|saldo)/, "balance"],
  [/\b(en que se me va|en que gasto|por categoria|categorias|reparte)/, "spend_by_category"],
  [/\b(comercios|donde compro|en donde gasto|top)/, "top_merchants"],
  [/\b(como va|tendencia|por mes|evolucion|cada mes)/, "spend_trend"],
  [/\b(cuanto|gaste|gasto|gastado|pague)/, "spend_total"],
];

export function parseQuestion(
  question: string,
  previous: AskContext | null,
  latestMonth: string,
  explicitPeriod?: Period | null
): AskContext {
  const q = ` ${normalize(question)} `;
  const intent = INTENT_WORDS.find(([re]) => re.test(q))?.[1] ?? null;
  const category = CATEGORY_WORDS.find(([re]) => re.test(q))?.[1] ?? null;

  let period: Period | null = explicitPeriod ?? null;
  const base = previous?.period ?? { kind: "month" as const, ref: latestMonth };
  const past = /\b(pasad[oa]|anterior)\b/.test(q);
  const monthIndex = MONTH_NAMES.findIndex((name) => q.includes(` ${name} `) || q.includes(` ${name}?`));
  if (!period) {
    if (monthIndex >= 0) {
      period = { kind: "month", ref: `${latestMonth.slice(0, 4)}-${String(monthIndex + 1).padStart(2, "0")}` };
    } else if (/\btrimestre\b/.test(q)) {
      const current =
        base.kind === "quarter" && past ? base : periodOfMonth("quarter", latestMonth);
      period = past ? shiftPeriod(current, -1) : current;
    } else if (/\bano\b|\banual\b/.test(q)) {
      const current = base.kind === "year" && past ? base : periodOfMonth("year", latestMonth);
      period = past ? shiftPeriod(current, -1) : current;
    } else if (/\bmes\b/.test(q)) {
      const current = base.kind === "month" && past ? base : { kind: "month" as const, ref: latestMonth };
      period = past ? shiftPeriod(current, -1) : current;
    } else if (past && previous) {
      period = shiftPeriod(previous.period, -1);
    }
  }

  const chained = previous !== null && (/^\s*y\b/.test(q) || intent === null);
  const resolvedIntent: WidgetIntent = intent ?? (chained ? previous!.intent : "spend_total");
  return {
    intent: resolvedIntent,
    category: category ?? (chained ? previous!.category : null),
    period:
      period ??
      (chained
        ? previous!.period
        : resolvedIntent === "spend_trend" || resolvedIntent === "spend_by_category"
          ? periodOfMonth("year", latestMonth)
          : { kind: "month", ref: latestMonth }),
  };
}

// --- the mock -------------------------------------------------------------------------

export function createV2MockClient(options: V2MockOptions = {}): BondV2Client {
  const latency = options.latencyMs ?? 250;
  const stepInterval = options.stepIntervalMs ?? 350;
  const now = options.now ?? (() => new Date());
  const iso = () => now().toISOString();

  const summaries = fixture<Record<string, MoneySummary>>("money_summary");
  const transactions = fixture<{ items: Transaction[] }>("transactions").items;
  const leaks = fixture<LeakList>("leaks").items;
  const widgets = fixture<WidgetList>("widgets").items;
  const widgetData = fixture<Record<string, WidgetData>>("widget_data");
  const proposals = fixture<ProposalList>("proposals").items;
  const agents = fixture<AgentList>("agents").items;
  const conversations = fixture<{ items: Conversation[] }>("conversations").items;
  const apps = fixture<AppList>("apps").items;
  const versions = fixture<Record<string, AppVersionList>>("app_versions");
  const diffs = fixture<Record<string, SpecDiffText[]>>("app_diffs");
  const compares = fixture<Partial<Record<AppFamily, Compare>>>("app_compare");
  const privacy = fixture<PrivacySummary>("privacy_summary");
  const outbound = fixture<OutboundList>("outbound").items;
  const contexts = new Map<string, AskContext>();
  let counter = 0;
  const nextId = (prefix: string) => `${prefix}-m${String(++counter).padStart(3, "0")}`;

  const latestMonth = transactions.reduce((max, t) => (t.date > max ? t.date : max), "").slice(0, 7);
  const allMonths = Array.from(new Set(transactions.map((t) => t.date.slice(0, 7)))).sort();

  async function respond<T>(value: T | (() => T)): Promise<T> {
    await sleep(latency);
    const result = typeof value === "function" ? (value as () => T)() : value;
    return JSON.parse(JSON.stringify(result ?? null)) as T;
  }

  function resolvePeriod(period?: PeriodQuery): Period {
    const kind = period?.kind ?? "month";
    return { kind, ref: period?.ref ?? periodOfMonth(kind, latestMonth).ref };
  }

  function summaryFor(period?: PeriodQuery): MoneySummary {
    const p = resolvePeriod(period);
    const found = summaries[`${p.kind}:${p.ref}`];
    if (!found) {
      throw new BondApiError("No hay movimientos en ese periodo.", 404, "no_data");
    }
    return found;
  }

  function txIn(months: string[], category: Category | null, sign: 1 | -1 = 1): Transaction[] {
    return transactions.filter(
      (t) =>
        months.includes(t.date.slice(0, 7)) &&
        (category === null || t.category === category) &&
        Math.sign(Number(t.amount)) === sign
    );
  }

  const sum = (rows: Transaction[]) => rows.reduce((acc, t) => acc + cents(t.amount), 0);

  function leakAnnual(statuses: LeakStatus[]): number {
    return leaks.filter((l) => statuses.includes(l.status)).reduce((a, l) => a + cents(l.annual_amount), 0);
  }

  function findLeak(id: string): LeakV2 {
    const leak = leaks.find((l) => l.id === id);
    if (!leak) throw notFound("La fuga");
    return leak;
  }

  function findAgent(id: string): AgentInfo {
    const agent = agents.find((a) => a.id === id);
    if (!agent) throw notFound("El agente");
    return agent;
  }

  // --- Consultor ---------------------------------------------------------------------

  function explainFor(ctx: AskContext, rows: number, short: string, chained: boolean): Explain {
    const scope = `${ctx.category ?? "todas las categorías"} · ${periodLabel(ctx.period)}`;
    return {
      short,
      detail: chained
        ? `Reutilicé el contexto de la pregunta anterior y lo ajusté: ${scope}. Revisé ${rows} movimientos.`
        : `Interpreté la pregunta como ${ctx.intent} sobre ${scope} y revisé ${rows} movimientos.`,
      method: "Reglas de intención + categoría + periodo; sumas directas sobre el workspace (modo demo).",
      trace: [
        { step: 1, tool: "consultor.parse", input: { chained }, output_summary: `intent=${ctx.intent}`, ms: 3 },
        {
          step: 2,
          tool: "workspace.query",
          input: { category: ctx.category, period: `${ctx.period.kind}:${ctx.period.ref}` },
          output_summary: `${rows} movimientos`,
          ms: 7,
        },
        { step: 3, tool: "consultor.compose", input: {}, output_summary: "bloques listos", ms: 2 },
      ],
    };
  }

  function compose(ctx: AskContext, chained: boolean): Omit<Answer, "conversation_id" | "turn_id"> {
    const months = monthsOf(ctx.period).filter((m) => allMonths.includes(m));
    const label = periodLabel(ctx.period);
    const pinnable = (intent: WidgetIntent, metric: WidgetQuery["slots"]["metric"]): WidgetQuery => ({
      intent,
      slots: { metric, category: ctx.category, merchant: null, period: ctx.period },
    });
    const previousSuggestion: AnswerBlock = {
      type: "suggestion",
      text: `¿Y el periodo anterior?`,
      action: "ask",
      value: `¿y el ${ctx.period.kind === "month" ? "mes" : ctx.period.kind === "quarter" ? "trimestre" : "año"} pasado?`,
    };

    if (months.length === 0 && ctx.intent !== "leaks_summary" && ctx.intent !== "upcoming_charges") {
      const text = `No tengo movimientos de ${label}. Tus datos van de ${periodLabel({ kind: "month", ref: allMonths[0] })} a ${periodLabel({ kind: "month", ref: latestMonth })}.`;
      return {
        blocks: [
          { type: "text", text, tx_refs: [] },
          { type: "suggestion", text: "Subir otro estado de cuenta", action: "open", value: "#/dinero/fuentes" },
        ],
        explain: explainFor(ctx, 0, text, chained),
        pinnable: null,
        tx_refs: [],
      };
    }

    switch (ctx.intent) {
      case "leaks_summary": {
        const open = leaks.filter((l) => ["detected", "proposed", "sent"].includes(l.status));
        const top = [...open].sort((a, b) => cents(b.annual_amount) - cents(a.annual_amount)).slice(0, 3);
        const total = open.reduce((a, l) => a + cents(l.annual_amount), 0);
        const short = `Tienes ${open.length} fugas abiertas por ${mxn(total)} al año.`;
        return {
          blocks: [
            { type: "metric", label: "Fugas abiertas (anual)", value: money(total), unit: "MXN", delta: null, delta_label: null, tx_refs: [] },
            ...top.map<AnswerBlock>((l) => ({
              type: "leak", leak_id: l.id, kind: l.kind, merchant: l.merchant,
              annual_amount: l.annual_amount, status: l.status, summary: l.summary,
            })),
            { type: "suggestion", text: "Ver todas las fugas", action: "open", value: "#/fugas" },
          ],
          explain: explainFor(ctx, open.length, short, chained),
          pinnable: pinnable("leaks_summary", "leaks_annual"),
          tx_refs: top.flatMap((l) => l.evidence),
        };
      }
      case "upcoming_charges": {
        const upcoming = fixture<MoneyUpcoming>("money_upcoming");
        const charges = upcoming.items.filter((i) => cents(i.amount) > 0);
        const short = `Vienen ${charges.length} cargos recurrentes en los próximos 30 días.`;
        return {
          blocks: [
            { type: "text", text: short, tx_refs: [] },
            {
              type: "table", title: "Próximos cargos",
              columns: [
                { key: "fecha", label: "Fecha", format: "date" },
                { key: "comercio", label: "Comercio", format: "text" },
                { key: "monto", label: "Monto", format: "money" },
              ],
              rows: charges.map((c) => ({ fecha: c.date, comercio: c.merchant, monto: c.amount })),
              tx_refs: [],
            },
          ],
          explain: { ...upcoming.explain, short },
          pinnable: pinnable("upcoming_charges", "spend"),
          tx_refs: [],
        };
      }
      case "income_total": {
        const rows = txIn(months, null, -1);
        const total = -sum(rows);
        const short = `En ${label} entraron ${mxn(total)} en ${rows.length} abonos.`;
        return {
          blocks: [
            { type: "metric", label: `Ingresos · ${label}`, value: money(total), unit: "MXN", delta: null, delta_label: null, tx_refs: rows.map((t) => t.id) },
            { type: "text", text: short, tx_refs: rows.map((t) => t.id) },
            previousSuggestion,
          ],
          explain: explainFor(ctx, rows.length, short, chained),
          pinnable: pinnable("income_total", "income"),
          tx_refs: rows.map((t) => t.id),
        };
      }
      case "balance": {
        const income = -sum(txIn(months, null, -1));
        const spent = sum(txIn(months, null, 1));
        const short = `En ${label} te quedaron ${mxn(income - spent)} (ingresos − gastos).`;
        return {
          blocks: [
            { type: "metric", label: `Balance · ${label}`, value: money(income - spent), unit: "MXN", delta: null, delta_label: null, tx_refs: [] },
            {
              type: "chart", title: "Ingresos y gastos", kind: "bar", unit: "MXN", x: months,
              series: [
                { name: "Ingresos", data: months.map((m) => -sum(txIn([m], null, -1)) / 100) },
                { name: "Gastos", data: months.map((m) => sum(txIn([m], null, 1)) / 100) },
              ],
            },
            previousSuggestion,
          ],
          explain: explainFor(ctx, txIn(months, null, 1).length, short, chained),
          pinnable: pinnable("balance", "balance"),
          tx_refs: [],
        };
      }
      case "spend_by_category": {
        const totals = new Map<Category, number>();
        for (const t of txIn(months, null, 1)) {
          const cat = (t.category ?? "Otros") as Category;
          totals.set(cat, (totals.get(cat) ?? 0) + cents(t.amount));
        }
        const ranked = [...totals.entries()].sort((a, b) => b[1] - a[1]);
        const all = ranked.reduce((a, [, v]) => a + v, 0) || 1;
        const short = ranked.length
          ? `En ${label} tu categoría más grande fue ${ranked[0][0]} (${Math.round((ranked[0][1] / all) * 100)} % del gasto).`
          : `No hay gastos en ${label}.`;
        return {
          blocks: [
            {
              type: "chart", title: `Gasto por categoría · ${label}`, kind: "donut", unit: "MXN",
              x: ranked.slice(0, 6).map(([c]) => c),
              series: [{ name: label, data: ranked.slice(0, 6).map(([, v]) => v / 100) }],
            },
            {
              type: "table", title: "Categorías",
              columns: [
                { key: "categoria", label: "Categoría", format: "text" },
                { key: "monto", label: "Monto", format: "money" },
                { key: "parte", label: "Parte", format: "pct" },
              ],
              rows: ranked.map(([c, v]) => ({ categoria: c, monto: money(v), parte: Math.round((v / all) * 1000) / 1000 })),
              tx_refs: [],
            },
            { type: "text", text: short, tx_refs: [] },
          ],
          explain: explainFor(ctx, txIn(months, null, 1).length, short, chained),
          pinnable: pinnable("spend_by_category", "spend"),
          tx_refs: [],
        };
      }
      case "top_merchants": {
        const totals = new Map<string, { c: number; n: number }>();
        for (const t of txIn(months, ctx.category, 1)) {
          if (t.category === "Transferencias") continue;
          const key = t.merchant ?? "Otro";
          const prev = totals.get(key) ?? { c: 0, n: 0 };
          totals.set(key, { c: prev.c + cents(t.amount), n: prev.n + 1 });
        }
        const ranked = [...totals.entries()].sort((a, b) => b[1].c - a[1].c).slice(0, 8);
        const short = `Donde más gastaste en ${label} fue ${ranked[0]?.[0] ?? "—"}.`;
        return {
          blocks: [
            {
              type: "table", title: `Top comercios · ${label}`,
              columns: [
                { key: "comercio", label: "Comercio", format: "text" },
                { key: "monto", label: "Total", format: "money" },
                { key: "movs", label: "Mov.", format: "count" },
              ],
              rows: ranked.map(([name, v]) => ({ comercio: name, monto: money(v.c), movs: v.n })),
              tx_refs: [],
            },
            { type: "text", text: short, tx_refs: [] },
          ],
          explain: explainFor(ctx, ranked.length, short, chained),
          pinnable: pinnable("top_merchants", "spend"),
          tx_refs: [],
        };
      }
      case "spend_trend": {
        const series = allMonths.map((m) => sum(txIn([m], ctx.category, 1)) / 100);
        const name = ctx.category ?? "Gasto total";
        const last = series[series.length - 1];
        const prev = series[series.length - 2] ?? last;
        const short = `${name}: ${mxn(last * 100)} en ${periodLabel({ kind: "month", ref: latestMonth })}, ${
          last >= prev ? "arriba" : "abajo"
        } de ${mxn(prev * 100)} del mes anterior.`;
        const latestRows = txIn([latestMonth], ctx.category, 1);
        return {
          blocks: [
            { type: "chart", title: `${name} por mes`, kind: "line", unit: "MXN", x: allMonths, series: [{ name, data: series }] },
            {
              type: "metric", label: `${name} · ${periodLabel({ kind: "month", ref: latestMonth })}`,
              value: (Math.round(last * 100) / 100).toFixed(2), unit: "MXN",
              delta: (Math.round((last - prev) * 100) / 100).toFixed(2), delta_label: "contra el mes anterior",
              tx_refs: latestRows.map((t) => t.id),
            },
            { type: "text", text: short, tx_refs: [] },
          ],
          explain: explainFor(ctx, transactions.length, short, chained),
          pinnable: pinnable("spend_trend", "spend"),
          tx_refs: latestRows.map((t) => t.id),
        };
      }
      case "spend_total":
      default: {
        const rows = txIn(months, ctx.category, 1);
        const total = sum(rows);
        const prevPeriod = shiftPeriod(ctx.period, -1);
        const prevMonths = monthsOf(prevPeriod).filter((m) => allMonths.includes(m));
        const prevTotal = prevMonths.length ? sum(txIn(prevMonths, ctx.category, 1)) : null;
        const what = ctx.category ? `en ${ctx.category}` : "en total";
        const partial = ctx.period.kind !== "month" && months.length < monthsOf(ctx.period).length;
        const short = `En ${label} gastaste ${mxn(total)} ${what} en ${rows.length} movimientos${partial ? " (periodo con datos parciales)" : ""}.`;
        const blocks: AnswerBlock[] = [
          {
            type: "metric", label: `${ctx.category ?? "Gasto"} · ${label}`, value: money(total), unit: "MXN",
            delta: prevTotal === null ? null : money(total - prevTotal),
            delta_label: prevTotal === null ? null : `contra ${periodLabel(prevPeriod)}`,
            tx_refs: rows.map((t) => t.id),
          },
        ];
        if (months.length > 1) {
          blocks.push({
            type: "chart", title: `${ctx.category ?? "Gasto"} por mes`, kind: "bar", unit: "MXN", x: months,
            series: [{ name: ctx.category ?? "Gasto", data: months.map((m) => sum(txIn([m], ctx.category, 1)) / 100) }],
          });
        }
        blocks.push({ type: "text", text: short, tx_refs: rows.map((t) => t.id) }, previousSuggestion);
        return {
          blocks,
          explain: explainFor(ctx, rows.length, short, chained),
          pinnable: pinnable("spend_total", "spend"),
          tx_refs: rows.map((t) => t.id),
        };
      }
    }
  }

  async function ask(request: AskRequest, handlers: AskHandlers = {}): Promise<Answer> {
    const { signal } = handlers;
    try {
      const question = request.question.trim();
      if (!question) throw new BondApiError("Escribe una pregunta.", 422, "validation_error");
      let conversation = request.conversation_id
        ? conversations.find((c) => c.id === request.conversation_id)
        : undefined;
      if (request.conversation_id && !conversation) throw notFound("La conversación");
      const previous = conversation ? contexts.get(conversation.id) ?? contextFromTurns(conversation) : null;
      const ctx = parseQuestion(question, previous, latestMonth, request.period);
      const chained = previous !== null && (ctx.intent === previous.intent || ctx.category === previous.category);

      const steps: AskStep[] = [
        { agent: "consultor", tool: "consultor.parse", summary: `Entendí: ${ctx.intent} · ${ctx.category ?? "todo"} · ${periodLabel(ctx.period)}${chained ? " (con el contexto anterior)" : ""}` },
        { agent: "consultor", tool: "workspace.query", summary: `Busco movimientos de ${periodLabel(ctx.period)}` },
        { agent: "consultor", tool: "insights.aggregate", summary: "Sumo y comparo con el periodo anterior" },
        { agent: "consultor", tool: "consultor.compose", summary: "Armo la respuesta con la traza" },
      ];
      await sleep(latency, signal);
      for (const step of steps) {
        handlers.onStep?.(step);
        await sleep(stepInterval, signal);
      }

      const at = iso();
      if (!conversation) {
        conversation = { id: nextId("cv"), title: question.slice(0, 60), created_at: at, updated_at: at, turns: [] };
        conversations.unshift(conversation);
      }
      const turnId = `${conversation.id}-t${conversation.turns.length + 1}`;
      const answer: Answer = { conversation_id: conversation.id, turn_id: turnId, ...compose(ctx, chained) };
      conversation.turns.push({ turn_id: turnId, question, answer, created_at: at });
      conversation.updated_at = at;
      contexts.set(conversation.id, ctx);
      outbound.unshift({
        ts: at, agent: "consultor", destination: "claude", chars: question.length + 180, redacted: true,
        preview: `Pregunta: ${question.slice(0, 120)} · intent=${ctx.intent}`,
      });

      const copy = JSON.parse(JSON.stringify(answer)) as Answer;
      handlers.onAnswer?.(copy);
      handlers.onDone?.();
      return copy;
    } catch (err) {
      const error = err instanceof Error ? err : new Error(String(err));
      handlers.onError?.(error);
      throw error;
    }
  }

  function contextFromTurns(conversation: Conversation): AskContext | null {
    const last = conversation.turns[conversation.turns.length - 1];
    const query = last?.answer.pinnable;
    if (!query) return null;
    return { intent: query.intent, category: query.slots.category ?? null, period: query.slots.period };
  }

  // --- widgets -------------------------------------------------------------------------

  function computeWidget(widget: Widget): WidgetData {
    const stored = widgetData[widget.id];
    if (stored) return { ...stored, computed_at: iso() };
    const ctx: AskContext = {
      intent: widget.query.intent,
      category: widget.query.slots.category ?? null,
      period: widget.query.slots.period,
    };
    const composed = compose(ctx, false);
    return {
      widget_id: widget.id,
      computed_at: iso(),
      blocks: composed.blocks.filter((b) => b.type !== "suggestion"),
      explain: composed.explain,
    };
  }

  // --- client ----------------------------------------------------------------------------

  return {
    overview: (period) =>
      respond<Overview>(() => {
        const base = fixture<Overview>("overview");
        const open = leaks.filter((l) => ["detected", "proposed", "sent"].includes(l.status));
        const notIgnored = leaks.filter((l) => l.status !== "ignored");
        return {
          ...base,
          period: resolvePeriod(period),
          detected_annual: money(notIgnored.reduce((a, l) => a + cents(l.annual_amount), 0)),
          detected_monthly: money(notIgnored.reduce((a, l) => a + cents(l.monthly_amount), 0)),
          confirmed_annual: money(leakAnnual(["sent", "resolved", "resolved_verified"])),
          achieved_annual: money(leakAnnual(["resolved_verified"])),
          leaks_open: open.length,
          actions_pending: leaks.filter((l) => l.status === "proposed").length,
          next_avoidable: open.some((l) => l.id === base.next_avoidable?.leak_id) ? base.next_avoidable : null,
        };
      }),

    listLeaks: (filters = {}) =>
      respond<LeakList>(() => {
        let items = leaks.filter(
          (l) => (!filters.status || l.status === filters.status) && (!filters.kind || l.kind === filters.kind)
        );
        items = [...items].sort((a, b) =>
          filters.sort === "easy"
            ? a.ease - b.ease || cents(b.annual_amount) - cents(a.annual_amount)
            : cents(b.annual_amount) - cents(a.annual_amount)
        );
        const counts: LeakList["counts"] = {};
        for (const l of leaks) counts[l.status] = (counts[l.status] ?? 0) + 1;
        return { items, counts };
      }),
    getLeak: (id) => respond(() => findLeak(id)),
    patchLeak: (id, patch) =>
      respond(() => {
        const leak = findLeak(id);
        if (patch.status === "resolved_verified") {
          throw new BondApiError(
            "Solo un estado de cuenta posterior puede verificar el ahorro.",
            409,
            "invalid_transition"
          );
        }
        leak.status = patch.status;
        leak.status_changed_at = iso();
        return leak;
      }),

    moneySummary: (period) => respond(() => summaryFor(period)),
    moneyTrend: () => respond(() => fixture<MoneyTrend>("money_trend")),
    moneyUpcoming: (days = 30) =>
      respond(() => {
        const data = fixture<MoneyUpcoming>("money_upcoming");
        const limit = new Date(now().getTime() + days * 86400000).toISOString().slice(0, 10);
        return { ...data, items: data.items.filter((i) => i.date <= limit || days >= 30) };
      }),
    moneyForecast: () => respond(() => fixture<MoneyForecast>("money_forecast")),
    moneyAnomalies: () => respond(() => fixture<AnomalyList>("money_anomalies")),
    moneyHabits: () => respond(() => fixture<HabitList>("money_habits")),
    moneySources: () => respond(() => fixture<SourceList>("money_sources")),

    listCategories: () => respond(() => fixture<CategoryList>("categories")),
    setCategory: (txId, category) =>
      respond(() => {
        const tx = transactions.find((t) => t.id === txId);
        if (!tx) throw notFound("El movimiento");
        if (!CATEGORIES.includes(category)) {
          throw new BondApiError("La categoría no es válida.", 422, "validation_error");
        }
        const previous = (tx.category ?? null) as Category | null;
        const similar = transactions.filter((t) => t.id !== tx.id && t.merchant === tx.merchant);
        tx.category = category;
        similar.forEach((t) => (t.category = category));
        return { tx_id: txId, category, previous_category: previous, learned: true, similar_updated: similar.length };
      }),

    ask,
    listConversations: () =>
      respond(() => ({
        items: [...conversations]
          .sort((a, b) => b.updated_at.localeCompare(a.updated_at))
          .map((c) => ({
            id: c.id,
            title: c.title,
            updated_at: c.updated_at,
            turns_count: c.turns.length,
            last_question: c.turns[c.turns.length - 1]?.question ?? "",
          })),
      })),
    getConversation: (id) =>
      respond(() => {
        const conversation = conversations.find((c) => c.id === id);
        if (!conversation) throw notFound("La conversación");
        return conversation;
      }),

    listWidgets: () => respond(() => ({ items: widgets })),
    createWidget: (body) =>
      respond(() => {
        if (!body.title.trim()) throw new BondApiError("El campo title es obligatorio.", 422, "validation_error");
        const widget: Widget = { id: nextId("wg"), title: body.title, query: body.query, created_at: iso() };
        widgets.push(widget);
        return widget;
      }),
    deleteWidget: (id) =>
      respond(() => {
        const index = widgets.findIndex((w) => w.id === id);
        if (index === -1) throw notFound("El widget");
        widgets.splice(index, 1);
        return undefined;
      }),
    widgetData: (id) =>
      respond(() => {
        const widget = widgets.find((w) => w.id === id);
        if (!widget) throw notFound("El widget");
        return computeWidget(widget);
      }),

    listProposals: () => respond(() => ({ items: proposals })),
    acceptProposal: (id) =>
      respond(() => {
        const proposal = takeProposal(id);
        const result: Record<string, unknown> = {};
        if (typeof proposal.payload.leak_id === "string") result.route = `#/fugas/${proposal.payload.leak_id}`;
        if (proposal.kind === "create_agent") result.route = "#/agentes/crear";
        if (proposal.kind === "anomaly") result.route = "#/dinero";
        if (proposal.kind === "budget") result.route = "#/agentes";
        return { proposal_id: id, status: "accepted" as const, result };
      }),
    dismissProposal: (id) =>
      respond(() => {
        takeProposal(id);
        return { proposal_id: id, status: "dismissed" as const, result: {} };
      }),

    listAgents: () => respond(() => ({ items: agents })),
    createAgent: (spec) =>
      respond(() => {
        if (spec.permissions.some((p) => p !== "read" && p !== "propose")) {
          throw new BondApiError("Los agentes propios solo pueden leer o proponer.", 422, "validation_error");
        }
        const agent: AgentInfo = {
          id: nextId("ag"), name: spec.name, role: `Agente propio: ${spec.goal}`, builtin: false, status: "idle",
          tools: ["workspace.query"], permissions: [...spec.permissions], budget_tokens: 20000, used_tokens: 0,
          metrics: { decisions: 0, leaks_found: 0, money_detected: "0.00" }, last_decisions: [], spec,
        };
        agents.push(agent);
        return agent;
      }),
    patchAgent: (id, patch) =>
      respond(() => {
        const agent = findAgent(id);
        if (patch.paused !== undefined && patch.paused !== null) agent.status = patch.paused ? "paused" : "idle";
        if (patch.budget_tokens !== undefined && patch.budget_tokens !== null) agent.budget_tokens = patch.budget_tokens;
        return agent;
      }),
    deleteAgent: (id) =>
      respond(() => {
        const agent = findAgent(id);
        if (agent.builtin) {
          throw new BondApiError("Los agentes de Bond no se pueden borrar; puedes pausarlos.", 409, "builtin_agent");
        }
        agents.splice(agents.indexOf(agent), 1);
        return undefined;
      }),
    draftAgent: (text) =>
      respond<AgentDraft>(() => {
        const draft = fixture<AgentDraft>("agent_draft");
        const t = normalize(text);
        const category = CATEGORY_WORDS.find(([re]) => re.test(` ${t} `))?.[1];
        const amount = t.match(/(\d[\d,]*(?:\.\d+)?)/)?.[1]?.replace(/,/g, "");
        if (!category && !amount) return draft;
        const spec: CustomAgentSpec = {
          ...draft.spec,
          name: `Vigía de ${(category ?? "gasto").toLowerCase()}`,
          goal: text.slice(0, 280),
          condition: {
            ...draft.spec.condition,
            target: category ?? draft.spec.condition.target,
            threshold: amount ? Number(amount).toFixed(2) : draft.spec.condition.threshold,
            window: /trimestre/.test(t) ? "quarter" : "month",
          },
        };
        const yaml = [
          `name: ${spec.name}`, `goal: ${spec.goal}`, `trigger: ${spec.trigger}`, "condition:",
          `  metric: ${spec.condition.metric}`, `  target: ${spec.condition.target}`, `  op: ${spec.condition.op}`,
          `  threshold: "${spec.condition.threshold}"`, `  window: ${spec.condition.window}`,
          `effect: ${spec.effect}`, "permissions:", ...spec.permissions.map((p) => `  - ${p}`), "",
        ].join("\n");
        return { ...draft, spec, yaml, explain: { ...draft.explain, short: `Entendí: avisar cuando ${spec.condition.target} pase de $${spec.condition.threshold}.` } };
      }),
    backtestAgent: (id, spec) =>
      respond<BacktestResult>(() => {
        const effective = spec ?? findAgent(id).spec;
        if (!effective) throw new BondApiError("Este agente no tiene una spec para probar.", 422, "validation_error");
        const { condition } = effective;
        const threshold = condition.threshold ? cents(condition.threshold) : 0;
        const hits = allMonths.map((m) => {
          const rows = transactions.filter(
            (t) =>
              t.date.startsWith(m) &&
              Number(t.amount) > 0 &&
              (condition.metric === "merchant_spend" ? t.merchant === condition.target : t.category === condition.target)
          );
          const value = sum(rows);
          const fire = condition.op === "lt" ? value < threshold : condition.op === "gte" ? value >= threshold : value > threshold;
          return { period: m, value: money(value), would_fire: fire };
        });
        return { hits, fired_count: hits.filter((h) => h.would_fire).length };
      }),
    agentActivity: (agent, limit = 50) =>
      respond<ActivityList>(() => {
        const items = fixture<ActivityList>("agent_activity").items.filter((e) => !agent || e.agent === agent);
        return { items: items.slice(0, limit) };
      }),

    listApps: () => respond(() => ({ items: apps })),
    listAppTemplates: () => respond(() => fixture<AppTemplateList>("app_templates")),
    appFromTemplate: (family, name) =>
      respond<AppCard>(() => {
        const template = fixture<AppTemplateList>("app_templates").items.find((t) => t.family === family);
        if (!template) throw notFound("La plantilla");
        const at = iso();
        const app: AppCard = {
          id: nextId(`app-${family}`), name: name ?? template.name, description: template.description, family,
          version: 1, url: null, source_leak_id: null, saas_replaced: null, saas_annual: null,
          created_at: at, updated_at: at,
        };
        apps.push(app);
        versions[app.id] = { items: [{ version: 1, created_at: at, summary: "Creada desde la plantilla", author: "builder" }] };
        return app;
      }),
    appVersions: (id) =>
      respond(() => {
        if (!versions[id]) throw notFound("La app");
        return versions[id];
      }),
    appDiff: (id, from, to) =>
      respond(() => {
        const list = diffs[id];
        if (!list || list.length === 0) throw notFound("El cambio");
        const found = list.find((d) => (from === undefined || d.from === from) && (to === undefined || d.to === to));
        if (!found) throw notFound("El cambio");
        return found;
      }),
    compareApp: (family) =>
      respond(() => {
        const found = compares[family];
        if (!found) throw notFound("La comparativa");
        return found;
      }),

    privacySummary: () =>
      respond(() => ({
        ...privacy,
        outbound_count: outbound.length,
        outbound_chars: outbound.reduce((a, e) => a + e.chars, 0),
        last_outbound_at: outbound[0]?.ts ?? null,
      })),
    privacyOutbound: (limit = 100) => respond(() => ({ items: outbound.slice(0, limit) })),
    setAirplane: (enabled) =>
      respond(() => {
        privacy.airplane = enabled;
        privacy.mode = "dry";
        return { airplane: enabled, mode: privacy.mode };
      }),
    deleteAllData: () =>
      respond(() => {
        const deleted = {
          transactions: transactions.length, leaks: leaks.length, conversations: conversations.length,
          widgets: widgets.length, outbound_log: outbound.length,
        };
        transactions.length = 0;
        leaks.length = 0;
        conversations.length = 0;
        widgets.length = 0;
        outbound.length = 0;
        return { deleted };
      }),

    mcpStatus: () => respond(() => fixture<McpStatus>("mcp_status")),
    demoStatus: () => respond(() => ({ enabled: true })),
    demoReset: () =>
      respond(() => ({
        status: "ok" as const,
        seeded: { runs: 5, widgets: 3, custom_agents: 1, apps: 1, verified_leaks: 1 },
      })),
  };

  function takeProposal(id: string): Proposal {
    const index = proposals.findIndex((p) => p.id === id);
    if (index === -1) throw notFound("La propuesta");
    return proposals.splice(index, 1)[0];
  }
}
