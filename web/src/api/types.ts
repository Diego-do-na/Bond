/**
 * TypeScript mirrors of Bond's frozen backend data contracts (`src/bond/core/models.py`,
 * `docs/contratos.md`, and `SPEC.md` sections 4 & 5.9).
 *
 * Conventions:
 * - Monetary amounts arrive from JSON as decimal strings with 2 decimals (e.g. `"219.00"`).
 *   Positive = charge (money going out), negative = credit/deposit.
 * - Dates are ISO-8601 strings (`YYYY-MM-DD` for dates, `YYYY-MM-DDTHH:MM:SS...` for datetimes).
 * - Nullable backend fields without defaults are always present as `T | null`.
 */

/** Decimal monetary amount serialized as a 2-decimal string (e.g. `"219.00"`). */
export type MoneyString = string;

export interface Transaction {
  id: string;
  /** ISO date `YYYY-MM-DD`. */
  date: string;
  /** Positive = charge, negative = credit. */
  amount: MoneyString;
  currency: string;
  /** Already redacted once it leaves `bond.privacy`. */
  description: string;
  merchant: string | null;
  category: string | null;
  source: string;
  /** SHA-256 hex digest of the raw statement line. */
  raw_hash: string;
}

export type LeakKind =
  | "ghost_subscription"
  | "price_increase"
  | "duplicate_charge"
  | "avoidable_fee";

export interface Leak {
  id: string;
  kind: LeakKind;
  merchant: string;
  monthly_amount: MoneyString;
  annual_amount: MoneyString;
  /** Confidence score in `[0, 1]`. */
  confidence: number;
  /** IDs of `Transaction` records supporting this leak. */
  evidence: string[];
  /** Single-sentence user-facing summary in es-MX. */
  summary: string;
  details: Record<string, unknown>;
}

export type ActionKind =
  | "cancel_email"
  | "claim_email"
  | "replace_with_miniapp"
  | "ignore";

export type ActionStatus =
  | "proposed"
  | "confirmed"
  | "sent"
  | "failed"
  | "skipped";

export interface Action {
  id: string;
  leak_id: string;
  kind: ActionKind;
  status: ActionStatus;
  /** Coordinator rationale explaining why this action was chosen. */
  rationale: string;
  /** For email actions: `{ to, subject, body, steps }`; for replace: `{ app_spec_id }`. */
  payload: Record<string, unknown>;
  /** ISO datetime when executed, or `null` if not yet executed. */
  executed_at: string | null;
  /** Execution result (e.g. `{ provider, message_id }`), or `null`. */
  result: Record<string, unknown> | null;
}

export type FieldType =
  | "text"
  | "number"
  | "money"
  | "date"
  | "bool"
  | "select"
  | "ref"
  | "computed";

export interface Field {
  name: string;
  label: string;
  type: FieldType;
  required: boolean;
  options: string[] | null;
  ref_table: string | null;
  formula: string | null;
}

export interface Table {
  name: string;
  label: string;
  fields: Field[];
}

export type ViewKind = "list" | "form" | "detail";

export interface View {
  name: string;
  kind: ViewKind;
  table: string;
  columns: string[] | null;
  title: string;
}

export interface MiniAppSpec {
  id: string;
  name: string;
  description: string;
  version: number;
  tables: Table[];
  views: View[];
  seed: Record<string, Record<string, unknown>[]>;
}

export interface AddField {
  table: string;
  field: Field;
}

export interface RemoveField {
  table: string;
  field_name: string;
}

export interface Rename {
  table: string;
  old: string;
  new: string;
}

export interface SpecDiff {
  add_fields: AddField[];
  remove_fields: RemoveField[];
  add_tables: Table[];
  rename: Rename[];
  change_views: View[];
}

export type AgentName =
  | "coordinator"
  | "auditor"
  | "negotiator"
  | "builder"
  | "privacy";

export type AgentEventType =
  | "started"
  | "tool_call"
  | "tool_result"
  | "decision"
  | "finished"
  | "error";

export interface AgentEvent {
  run_id: string;
  /** ISO datetime of the event. */
  ts: string;
  agent: AgentName;
  type: AgentEventType;
  message: string;
  data: Record<string, unknown>;
}

export interface Report {
  run_id: string;
  /** ISO date `YYYY-MM-DD`. */
  period_start: string;
  /** ISO date `YYYY-MM-DD`. */
  period_end: string;
  leaks: Leak[];
  total_monthly: MoneyString;
  total_annual: MoneyString;
  transactions_count: number;
}

/* -------------------------------------------------------------------------- */
/* API request / response envelopes (SPEC section 5.9)                        */
/* -------------------------------------------------------------------------- */

export interface HealthResponse {
  status: string;
  mode: "dry" | "live";
  ollama: boolean;
}

export type CreateRunInput = File[] | "demo" | { demo: true };

export interface CreateRunResponse {
  run_id: string;
}

/** Counts of redacted PII categories (never contains raw values). */
export type PrivacyCounts = Record<string, number>;

export interface PrivacySampleLine {
  before: string;
  after: string;
}

export interface PrivacySampleResponse {
  run_id?: string;
  samples: PrivacySampleLine[];
}

export type RunStatus =
  | "pending"
  | "ingesting"
  | "redacting"
  | "running"
  | "completed"
  | "failed";

export interface RunInfo {
  run_id: string;
  status: RunStatus;
  privacy_counts: PrivacyCounts;
  period_start: string | null;
  period_end: string | null;
  transactions_count?: number;
  error?: string | null;
}

export interface PublishAppResponse {
  url: string;
  spec_id?: string;
}

export interface EditAppResponse {
  spec: MiniAppSpec;
  url: string;
}

export interface ApiErrorBody {
  error: {
    code: string;
    message: string;
  };
}

export class BondApiError extends Error {
  readonly status: number;
  readonly code: string;

  constructor(message: string, status: number, code = "api_error") {
    super(message);
    this.name = "BondApiError";
    this.status = status;
    this.code = code;
  }
}

export interface SubscribeOptions {
  /** Maximum consecutive reconnection attempts before giving up (default: 5). */
  maxRetries?: number;
  /** Initial backoff delay in ms (default: 500). */
  initialRetryDelayMs?: number;
  /** Upper bound for exponential backoff in ms (default: 8000). */
  maxRetryDelayMs?: number;
  /** Invoked when a stream error occurs or retries are exhausted. */
  onError?: (error: Error) => void;
  /** Invoked when a reconnect attempt is scheduled. */
  onReconnect?: (attempt: number) => void;
  /** Invoked when the stream is closed cleanly or stops retrying. */
  onClose?: () => void;
}

export interface BondClient {
  health(): Promise<HealthResponse>;
  createRun(input: CreateRunInput): Promise<CreateRunResponse>;
  getRun(runId: string): Promise<RunInfo>;
  getPrivacySample(runId: string): Promise<PrivacySampleResponse>;
  getReport(runId: string): Promise<Report>;
  getActions(runId: string): Promise<Action[]>;
  confirmAction(
    actionId: string,
    payload?: Record<string, unknown>
  ): Promise<Action>;
  proposeApp(leakId: string): Promise<MiniAppSpec>;
  publishApp(specId: string): Promise<PublishAppResponse>;
  editApp(specId: string, instruction: string): Promise<EditAppResponse>;
  subscribeEvents(
    runId: string,
    onEvent: (event: AgentEvent) => void,
    options?: SubscribeOptions
  ): () => void;
}
