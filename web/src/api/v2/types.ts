/**
 * TypeScript mirror of the frozen v2 contract (`src/bond/api/v2/schemas.py`,
 * `docs/contratos-v2.md`). Change only through a new task.
 *
 * - `MoneyString`: decimal string with exactly 2 places (`"1099.00"`); positive = charge.
 * - Dates `YYYY-MM-DD`; datetimes ISO 8601 with offset.
 * - List endpoints return `{ items: [...] }`.
 * - Errors: `{ error: { code, message } }` -> `BondApiError` (same as v1).
 */

import type { Leak, LeakKind as LeakKindV1, MoneyString, Transaction } from "../types";

export type { MoneyString, Transaction };
export { BondApiError } from "../types";

// --- primitives ---------------------------------------------------------------

export type LeakKind =
  | LeakKindV1
  | "free_trial_converted"
  | "fx_fee"
  | "overlapping_service";

export type LeakStatus =
  | "detected"
  | "proposed"
  | "sent"
  | "resolved"
  | "resolved_verified"
  | "ignored";

export const LEAK_STATUSES: readonly LeakStatus[] = [
  "detected",
  "proposed",
  "sent",
  "resolved",
  "resolved_verified",
  "ignored",
];

export type Category =
  | "Comida"
  | "Súper"
  | "Transporte"
  | "Servicios"
  | "Suscripciones"
  | "Entretenimiento"
  | "Salud"
  | "Compras"
  | "Educación"
  | "Comisiones"
  | "Transferencias"
  | "Ingresos"
  | "Otros";

export const CATEGORIES: readonly Category[] = [
  "Comida",
  "Súper",
  "Transporte",
  "Servicios",
  "Suscripciones",
  "Entretenimiento",
  "Salud",
  "Compras",
  "Educación",
  "Comisiones",
  "Transferencias",
  "Ingresos",
  "Otros",
];

/** Built-in: coordinator, auditor, negotiator, builder, consultor. Custom: `ag-…`. */
export type AgentId = string;
export const BUILTIN_AGENTS = [
  "coordinator",
  "auditor",
  "negotiator",
  "builder",
  "consultor",
] as const;

export type PeriodKind = "month" | "quarter" | "year";

/** `month` → `"2026-11"`, `quarter` → `"2026-Q4"`, `year` → `"2026"`. */
export interface Period {
  kind: PeriodKind;
  ref: string;
}

export interface TraceStep {
  step: number;
  tool: string;
  input: Record<string, unknown>;
  output_summary: string;
  ms: number;
}

/** Three levels: one plain line, the detail, and the technical trace. */
export interface Explain {
  short: string;
  detail: string;
  method: string;
  trace: TraceStep[];
}

// --- overview --------------------------------------------------------------------

export interface NextAvoidable {
  merchant: string;
  amount: MoneyString;
  date: string;
  leak_id: string;
}

export interface Overview {
  period: Period;
  detected_annual: MoneyString;
  detected_monthly: MoneyString;
  confirmed_annual: MoneyString;
  achieved_annual: MoneyString;
  leaks_open: number;
  actions_pending: number;
  next_avoidable: NextAvoidable | null;
}

// --- leaks ---------------------------------------------------------------------

export interface TimelinePoint {
  date: string;
  amount: MoneyString;
  tx_id: string;
}

export interface LeakV2 extends Omit<Leak, "kind"> {
  kind: LeakKind;
  status: LeakStatus;
  status_changed_at: string;
  calibrated_confidence: number;
  explain: Explain;
  timeline: TimelinePoint[];
  /** 1 = easiest to fix, 3 = hardest. */
  ease: 1 | 2 | 3;
}

export interface LeakList {
  items: LeakV2[];
  counts: Partial<Record<LeakStatus, number>>;
}

export interface LeakFilters {
  status?: LeakStatus;
  kind?: LeakKind;
  sort?: "amount" | "easy";
}

export interface LeakPatch {
  status: LeakStatus;
  note?: string | null;
}

// --- answer blocks -------------------------------------------------------------

export type MetricUnit = "MXN" | "count" | "pct";

export interface TextBlock {
  type: "text";
  text: string;
  tx_refs: string[];
}

export interface MetricBlock {
  type: "metric";
  label: string;
  /** Numeric string; for `MXN` a `MoneyString`. */
  value: string;
  unit: MetricUnit;
  delta: string | null;
  delta_label: string | null;
  tx_refs: string[];
}

export interface ChartSeries {
  name: string;
  /** One value per `x` label. */
  data: number[];
}

export interface ChartBlock {
  type: "chart";
  title: string;
  kind: "bar" | "line" | "donut";
  series: ChartSeries[];
  x: string[];
  unit: MetricUnit;
}

export interface TableColumn {
  key: string;
  label: string;
  format: "text" | "money" | "date" | "count" | "pct";
}

export interface TableBlock {
  type: "table";
  title: string | null;
  columns: TableColumn[];
  rows: Record<string, string | number | null>[];
  tx_refs: string[];
}

export interface LeakBlock {
  type: "leak";
  leak_id: string;
  kind: LeakKind;
  merchant: string;
  annual_amount: MoneyString;
  status: LeakStatus;
  summary: string;
}

export interface SuggestionBlock {
  type: "suggestion";
  text: string;
  action: "ask" | "open" | "create_agent" | "pin";
  /** ask: follow-up question; open: hash route; create_agent: draft text. */
  value: string | null;
}

export type AnswerBlock =
  | TextBlock
  | MetricBlock
  | ChartBlock
  | TableBlock
  | LeakBlock
  | SuggestionBlock;

// --- widgets ---------------------------------------------------------------------

export type WidgetIntent =
  | "spend_total"
  | "spend_by_category"
  | "spend_trend"
  | "top_merchants"
  | "income_total"
  | "balance"
  | "leaks_summary"
  | "upcoming_charges";

export type WidgetMetric = "spend" | "income" | "balance" | "leaks_annual" | "tx_count";

export interface WidgetSlots {
  metric: WidgetMetric;
  category?: Category | null;
  merchant?: string | null;
  period: Period;
}

export interface WidgetQuery {
  intent: WidgetIntent;
  slots: WidgetSlots;
}

export interface Widget {
  id: string;
  title: string;
  query: WidgetQuery;
  created_at: string;
}

export interface WidgetCreate {
  title: string;
  query: WidgetQuery;
}

export interface WidgetList {
  items: Widget[];
}

export interface WidgetData {
  widget_id: string;
  computed_at: string;
  blocks: AnswerBlock[];
  explain: Explain;
}

// --- consultor -------------------------------------------------------------------

export interface AskRequest {
  question: string;
  conversation_id?: string | null;
  period?: Period | null;
}

export interface Answer {
  conversation_id: string;
  turn_id: string;
  blocks: AnswerBlock[];
  explain: Explain;
  pinnable: WidgetQuery | null;
  tx_refs: string[];
}

/** SSE `step` event payload. */
export interface AskStep {
  agent: "consultor";
  tool: string;
  summary: string;
}

export interface ConversationTurn {
  turn_id: string;
  question: string;
  answer: Answer;
  created_at: string;
}

export interface Conversation {
  id: string;
  title: string;
  created_at: string;
  updated_at: string;
  turns: ConversationTurn[];
}

export interface ConversationSummary {
  id: string;
  title: string;
  updated_at: string;
  turns_count: number;
  last_question: string;
}

export interface ConversationList {
  items: ConversationSummary[];
}

export interface AskHandlers {
  onStep?: (step: AskStep) => void;
  onAnswer?: (answer: Answer) => void;
  onError?: (error: Error) => void;
  onDone?: () => void;
  signal?: AbortSignal;
}

// --- proposals -------------------------------------------------------------------

export type ProposalKind =
  | "upcoming_charge"
  | "anomaly"
  | "new_leak"
  | "create_agent"
  | "budget";

export interface Proposal {
  id: string;
  kind: ProposalKind;
  title: string;
  body: string;
  /** Button label. */
  cta: string;
  payload: Record<string, unknown>;
  created_at: string;
}

export interface ProposalList {
  items: Proposal[];
}

export interface ProposalResult {
  proposal_id: string;
  status: "accepted" | "dismissed";
  result: Record<string, unknown>;
}

// --- agents ----------------------------------------------------------------------

export type AgentPermission = "read" | "propose";
export type TriggerKind = "on_upload" | "weekly" | "on_leak";
export type ConditionMetric =
  | "category_spend"
  | "merchant_spend"
  | "new_leak_kind"
  | "anomaly"
  | "subscription_price";

export interface AgentCondition {
  metric: ConditionMetric;
  target?: string | null;
  op: "gt" | "gte" | "lt";
  threshold?: MoneyString | null;
  window: "month" | "quarter";
}

export interface CustomAgentSpec {
  name: string;
  goal: string;
  trigger: TriggerKind;
  condition: AgentCondition;
  effect: "notify" | "propose";
  permissions: AgentPermission[];
}

export interface AgentMetrics {
  decisions: number;
  leaks_found: number;
  money_detected: MoneyString;
}

export interface AgentDecision {
  ts: string;
  summary: string;
  ref: string | null;
}

export interface AgentInfo {
  id: AgentId;
  name: string;
  role: string;
  builtin: boolean;
  status: "idle" | "working" | "paused";
  tools: string[];
  permissions: string[];
  budget_tokens: number;
  used_tokens: number;
  metrics: AgentMetrics;
  /** At most 3, newest first. */
  last_decisions: AgentDecision[];
  /** Only for custom agents. */
  spec: CustomAgentSpec | null;
}

export interface AgentList {
  items: AgentInfo[];
}

export interface AgentPatch {
  paused?: boolean | null;
  budget_tokens?: number | null;
}

export interface AgentDraft {
  spec: CustomAgentSpec;
  yaml: string;
  explain: Explain;
  warnings: string[];
}

export interface BacktestHit {
  period: string;
  value: MoneyString;
  would_fire: boolean;
}

export interface BacktestResult {
  hits: BacktestHit[];
  fired_count: number;
}

export interface ActivityEntry {
  ts: string;
  agent: AgentId;
  type: "started" | "tool_call" | "tool_result" | "decision" | "finished" | "error" | "budget";
  message: string;
  run_id: string | null;
}

export interface ActivityList {
  items: ActivityEntry[];
}

// --- apps ----------------------------------------------------------------------

export type AppFamily =
  | "cotizador"
  | "inventario"
  | "agenda"
  | "gastos_compartidos"
  | "suscripciones"
  | "presupuesto";

export interface AppCard {
  id: string;
  name: string;
  description: string;
  family: AppFamily;
  version: number;
  url: string | null;
  source_leak_id: string | null;
  saas_replaced: string | null;
  saas_annual: MoneyString | null;
  created_at: string;
  updated_at: string;
}

export interface AppList {
  items: AppCard[];
}

export interface AppTemplate {
  family: AppFamily;
  name: string;
  description: string;
  fields_preview: string[];
  saas_examples: string[];
  uses_categories: boolean;
}

export interface AppTemplateList {
  items: AppTemplate[];
}

export interface AppVersion {
  version: number;
  created_at: string;
  summary: string;
  author: "builder" | "user";
}

export interface AppVersionList {
  items: AppVersion[];
}

export interface SpecDiffText {
  from: number;
  to: number;
  /** Unified diff of the spec YAML, for the code panel. */
  unified: string;
}

export interface Compare {
  saas: string;
  saas_annual: MoneyString;
  app_annual: MoneyString;
  covers: string[];
  missing: string[];
}

// --- money ----------------------------------------------------------------------

export interface CategoryAmount {
  category: Category;
  amount: MoneyString;
  share: number;
  tx_count: number;
  delta_pct: number | null;
}

export interface MerchantAmount {
  merchant: string;
  amount: MoneyString;
  tx_count: number;
  variants: string[];
}

export interface MoneySummary {
  period: Period;
  income: MoneyString;
  expenses: MoneyString;
  balance: MoneyString;
  savings_rate: number;
  by_category: CategoryAmount[];
  top_merchants: MerchantAmount[];
  explain: Explain;
}

export interface TrendPoint {
  period: string;
  income: MoneyString;
  expenses: MoneyString;
  balance: MoneyString;
}

export interface MoneyTrend {
  period: Period;
  points: TrendPoint[];
  explain: Explain;
}

export interface UpcomingCharge {
  date: string;
  merchant: string;
  amount: MoneyString;
  category: Category;
  leak_id: string | null;
  confidence: number;
}

export interface BalancePoint {
  date: string;
  balance: MoneyString;
}

export interface MoneyUpcoming {
  items: UpcomingCharge[];
  projected_balance: BalancePoint[];
  explain: Explain;
}

export interface ForecastPoint {
  period: string;
  actual: MoneyString | null;
  forecast: MoneyString | null;
  low: MoneyString | null;
  high: MoneyString | null;
}

export interface MoneyForecast {
  metric: "expenses" | "income" | "balance";
  category: Category | null;
  points: ForecastPoint[];
  explain: Explain;
}

export interface Anomaly {
  id: string;
  date: string;
  merchant: string;
  category: Category;
  amount: MoneyString;
  expected: MoneyString;
  z: number;
  tx_id: string;
  explain: Explain;
}

export interface AnomalyList {
  items: Anomaly[];
}

export interface Habit {
  category: Category;
  changed_at: string;
  before_monthly: MoneyString;
  after_monthly: MoneyString;
  direction: "up" | "down";
  explain: Explain;
}

export interface HabitList {
  items: Habit[];
}

export interface Source {
  run_id: string;
  filename: string;
  bank: string | null;
  period_start: string;
  period_end: string;
  transactions: number;
  loaded_at: string;
  origin: "upload" | "watch_dir" | "demo";
  status: "queued" | "running" | "done" | "failed";
}

export interface SourceList {
  items: Source[];
  watch_dir: string;
  watching: boolean;
}

// --- categories ------------------------------------------------------------------

export interface CategoryInfo {
  name: Category;
  tx_count: number;
  amount: MoneyString;
}

export interface CategoryList {
  items: CategoryInfo[];
}

export interface CategoryPatchResult {
  tx_id: string;
  category: Category;
  previous_category: Category | null;
  learned: boolean;
  similar_updated: number;
}

// --- privacy and MCP ----------------------------------------------------------------

export interface OutboundEntry {
  ts: string;
  agent: AgentId;
  destination: "claude" | "mcp_client";
  chars: number;
  redacted: true;
  /** At most 200 characters, already redacted. */
  preview: string;
}

export interface OutboundList {
  items: OutboundEntry[];
}

export interface RedactionCounts {
  names: number;
  clabes: number;
  cards: number;
  emails: number;
  phones: number;
  rfcs: number;
}

export interface PrivacySample {
  before: string;
  after: string;
}

export interface PrivacySummary {
  mode: "dry" | "live";
  airplane: boolean;
  local_model: string | null;
  local_model_available: boolean;
  redacted: RedactionCounts;
  redacted_total: number;
  outbound_count: number;
  outbound_chars: number;
  last_outbound_at: string | null;
  stored_runs: number;
  stored_transactions: number;
  sample: PrivacySample[];
}

export interface AirplaneState {
  airplane: boolean;
  mode: "dry" | "live";
}

export interface DataDeleted {
  deleted: Record<string, number>;
}

export interface McpStatus {
  available: boolean;
  running: boolean;
  read_only: true;
  transport: "stdio";
  command: string;
  tools: string[];
  clients_seen: number;
  last_call_at: string | null;
  config_snippet: string;
}

export interface DemoStatus {
  enabled: boolean;
}

export interface DemoResetResult {
  status: "ok";
  seeded: Record<string, number>;
}

// --- client --------------------------------------------------------------------

/** Optional period filter shared by Inicio, Fugas and Dinero. */
export type PeriodQuery = Partial<Period>;

export interface BondV2Client {
  overview(period?: PeriodQuery): Promise<Overview>;

  listLeaks(filters?: LeakFilters): Promise<LeakList>;
  getLeak(id: string): Promise<LeakV2>;
  patchLeak(id: string, patch: LeakPatch): Promise<LeakV2>;

  moneySummary(period?: PeriodQuery): Promise<MoneySummary>;
  moneyTrend(period?: PeriodQuery): Promise<MoneyTrend>;
  moneyUpcoming(days?: number): Promise<MoneyUpcoming>;
  moneyForecast(metric?: MoneyForecast["metric"], category?: Category): Promise<MoneyForecast>;
  moneyAnomalies(period?: PeriodQuery): Promise<AnomalyList>;
  moneyHabits(): Promise<HabitList>;
  moneySources(): Promise<SourceList>;

  listCategories(period?: PeriodQuery): Promise<CategoryList>;
  setCategory(txId: string, category: Category): Promise<CategoryPatchResult>;

  /** Streams `step` events, then one `answer`, then `done`. Resolves with the answer. */
  ask(request: AskRequest, handlers?: AskHandlers): Promise<Answer>;
  listConversations(): Promise<ConversationList>;
  getConversation(id: string): Promise<Conversation>;

  listWidgets(): Promise<WidgetList>;
  createWidget(body: WidgetCreate): Promise<Widget>;
  deleteWidget(id: string): Promise<void>;
  widgetData(id: string): Promise<WidgetData>;

  listProposals(): Promise<ProposalList>;
  acceptProposal(id: string): Promise<ProposalResult>;
  dismissProposal(id: string, suppress?: boolean): Promise<ProposalResult>;

  listAgents(): Promise<AgentList>;
  createAgent(spec: CustomAgentSpec): Promise<AgentInfo>;
  patchAgent(id: string, patch: AgentPatch): Promise<AgentInfo>;
  deleteAgent(id: string): Promise<void>;
  draftAgent(text: string): Promise<AgentDraft>;
  backtestAgent(id: string, spec?: CustomAgentSpec): Promise<BacktestResult>;
  agentActivity(agent?: AgentId, limit?: number): Promise<ActivityList>;

  listApps(): Promise<AppList>;
  listAppTemplates(): Promise<AppTemplateList>;
  appFromTemplate(family: AppFamily, name?: string): Promise<AppCard>;
  appVersions(id: string): Promise<AppVersionList>;
  appDiff(id: string, from?: number, to?: number): Promise<SpecDiffText>;
  compareApp(family: AppFamily): Promise<Compare>;

  privacySummary(): Promise<PrivacySummary>;
  privacyOutbound(limit?: number): Promise<OutboundList>;
  setAirplane(enabled: boolean): Promise<AirplaneState>;
  deleteAllData(): Promise<DataDeleted>;

  mcpStatus(): Promise<McpStatus>;
  demoStatus(): Promise<DemoStatus>;
  demoReset(): Promise<DemoResetResult>;
}
