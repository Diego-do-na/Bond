/**
 * Zustand store managing the lifecycle of a Bond run across all 7 UI steps.
 *
 * State shape:
 * - `step`: active `StepId` (`"upload" | "privacy" | "agents" | "report" | "actions" | "miniapp" | "summary"`).
 * - `runId`: active run identifier returned by `POST /runs`, or `null` before upload.
 * - `status`: `"idle" | "uploading" | "redacting" | "running" | "completed" | "error"`.
 * - `privacyCounts`: redacted PII counters by category (never raw values).
 * - `privacySample`: optional 3-line before/after redaction preview.
 * - `events`: chronological `AgentEvent[]` received over SSE.
 * - `report`: `Report | null` loaded when the coordinator finishes.
 * - `actions`: `Action[]` proposed/executed for the detected leaks.
 * - `spec`: proposed or edited `MiniAppSpec | null`.
 * - `url`: published mini-app URL (`string | null`).
 * - `errors`: list of user-facing errors accumulated during the run.
 * - `loading`: `true` while an explicit user-triggered mutation is in flight.
 *
 * State transitions:
 * 1. `upload` (Subir) --`startRun(files | "demo")`--> `privacy` (Tachado, `status = "redacting"`).
 *    Creates the run via `BondClient.createRun`, fetches initial run metadata, and opens
 *    the SSE stream (`BondClient.subscribeEvents`).
 * 2. `privacy` (Tachado) --SSE `privacy:finished` or `coordinator:started`--> `agents` (Agentes, `status = "running"`).
 *    Updates `privacyCounts` from event payload when provided.
 * 3. `agents` (Agentes) --SSE `coordinator:finished`--> `report` (Reporte, `status = "completed"`).
 *    Closes the SSE stream and loads `report` and `actions` in parallel.
 * 4. `report` (Reporte) --`nextStep()` / `goToStep("actions")`--> `actions` (Acciones).
 *    User confirms actions via `confirmAction(actionId, payload?)`.
 * 5. `actions` (Acciones) --`proposeApp(leakId)` / `goToStep("miniapp")`--> `miniapp` (Mini-app).
 *    User publishes (`publishApp`) and iterates in natural language (`editApp`).
 * 6. `miniapp` (Mini-app) --`nextStep()` / `goToStep("summary")`--> `summary` (Resumen).
 * 7. Any step --`reset()`--> `upload` (unsubscribes active SSE and clears state).
 */

import { create, type StoreApi, type UseBoundStore } from "zustand";
import {
  apiClient,
  BondApiError,
  type Action,
  type ActionKind,
  type AgentEvent,
  type AgentName,
  type BondClient,
  type CreateRunInput,
  type MiniAppSpec,
  type PrivacyCounts,
  type PrivacySampleLine,
  type Report,
} from "../api";
import { BOND_STEPS, type StepId } from "../theme";

export type RunLifecycleStatus =
  | "idle"
  | "uploading"
  | "redacting"
  | "running"
  | "completed"
  | "error";

export interface StoreError {
  code: string;
  message: string;
  step?: StepId;
}

export interface CoordinatorDecision {
  event: AgentEvent;
  leakId: string | null;
  merchant: string | null;
  actionKind: ActionKind | null;
  rationale: string;
  ts: string;
}

export interface RunStoreState {
  step: StepId;
  runId: string | null;
  status: RunLifecycleStatus;
  privacyCounts: PrivacyCounts;
  privacySample: PrivacySampleLine[];
  events: AgentEvent[];
  report: Report | null;
  actions: Action[];
  spec: MiniAppSpec | null;
  url: string | null;
  errors: StoreError[];
  loading: boolean;
}

export interface RunStoreActions {
  setClient(client: BondClient): void;
  goToStep(step: StepId): void;
  nextStep(): void;
  prevStep(): void;
  startRun(input: CreateRunInput): Promise<string | null>;
  handleEvent(event: AgentEvent): void;
  loadPrivacySample(): Promise<void>;
  refreshRun(): Promise<void>;
  loadReport(): Promise<void>;
  loadActions(): Promise<void>;
  confirmAction(
    actionId: string,
    payload?: Record<string, unknown>
  ): Promise<Action | null>;
  proposeApp(leakId: string): Promise<MiniAppSpec | null>;
  publishApp(specId?: string): Promise<string | null>;
  editApp(instruction: string, specId?: string): Promise<MiniAppSpec | null>;
  clearErrors(): void;
  reset(): void;
}

export type RunStore = RunStoreState & RunStoreActions;

const STEP_ORDER: readonly StepId[] = BOND_STEPS.map((s) => s.id);

const INITIAL_STATE: RunStoreState = {
  step: "upload",
  runId: null,
  status: "idle",
  privacyCounts: {},
  privacySample: [],
  events: [],
  report: null,
  actions: [],
  spec: null,
  url: null,
  errors: [],
  loading: false,
};

function toStoreError(err: unknown, step?: StepId): StoreError {
  if (err instanceof BondApiError) {
    return { code: err.code, message: err.message, step };
  }
  if (err instanceof Error) {
    return { code: "unexpected_error", message: err.message, step };
  }
  return {
    code: "unexpected_error",
    message: "Ocurrió un error inesperado.",
    step,
  };
}

function extractPrivacyCounts(
  data: Record<string, unknown>
): PrivacyCounts | null {
  const raw = data.privacy_counts ?? data.counts;
  if (typeof raw !== "object" || raw === null || Array.isArray(raw)) {
    return null;
  }
  const counts: PrivacyCounts = {};
  for (const [key, value] of Object.entries(raw as Record<string, unknown>)) {
    if (typeof value === "number" && Number.isFinite(value)) {
      counts[key] = value;
    }
  }
  return Object.keys(counts).length > 0 ? counts : null;
}

function isActionKind(value: unknown): value is ActionKind {
  return (
    value === "cancel_email" ||
    value === "claim_email" ||
    value === "replace_with_miniapp" ||
    value === "ignore"
  );
}

/**
 * Factory creating an isolated Zustand run store bound to `initialClient`.
 * Useful for tests and offline/demo wiring; app screens can use `useRunStore`.
 */
export function createRunStore(
  initialClient: BondClient = apiClient
): UseBoundStore<StoreApi<RunStore>> {
  let client: BondClient = initialClient;
  let unsubscribeEvents: (() => void) | null = null;

  const stopStream = () => {
    if (unsubscribeEvents) {
      const fn = unsubscribeEvents;
      unsubscribeEvents = null;
      fn();
    }
  };

  return create<RunStore>((set, get) => ({
    ...INITIAL_STATE,

    setClient(nextClient: BondClient) {
      stopStream();
      client = nextClient;
    },

    goToStep(step: StepId) {
      set({ step });
    },

    nextStep() {
      const currentIdx = STEP_ORDER.indexOf(get().step);
      if (currentIdx >= 0 && currentIdx < STEP_ORDER.length - 1) {
        set({ step: STEP_ORDER[currentIdx + 1] });
      }
    },

    prevStep() {
      const currentIdx = STEP_ORDER.indexOf(get().step);
      if (currentIdx > 0) {
        set({ step: STEP_ORDER[currentIdx - 1] });
      }
    },

    async startRun(input: CreateRunInput): Promise<string | null> {
      stopStream();
      set({
        ...INITIAL_STATE,
        step: "upload",
        status: "uploading",
        loading: true,
      });

      try {
        const { run_id } = await client.createRun(input);

        set({
          runId: run_id,
          step: "privacy",
          status: "redacting",
          loading: false,
        });

        // Subscribe to live agent events before fetching initial metadata so
        // fast runs do not miss early events.
        unsubscribeEvents = client.subscribeEvents(
          run_id,
          (event) => {
            get().handleEvent(event);
          },
          {
            onError: (err) => {
              set((state) => ({
                errors: [...state.errors, toStoreError(err, state.step)],
              }));
            },
          }
        );

        // Fetch initial run metadata (privacy counts) in the background.
        client
          .getRun(run_id)
          .then((info) => {
            if (get().runId !== run_id) return;
            if (Object.keys(info.privacy_counts).length > 0) {
              set((state) => ({
                privacyCounts:
                  Object.keys(state.privacyCounts).length > 0
                    ? state.privacyCounts
                    : info.privacy_counts,
              }));
            }
          })
          .catch(() => {
            // Non-fatal: SSE events and completion fetch will populate state.
          });

        return run_id;
      } catch (err) {
        set((state) => ({
          status: "error",
          loading: false,
          errors: [...state.errors, toStoreError(err, "upload")],
        }));
        return null;
      }
    },

    handleEvent(event: AgentEvent) {
      const currentRunId = get().runId;
      if (currentRunId && event.run_id !== currentRunId) {
        return;
      }

      set((state) => {
        const nextEvents = [...state.events, event];
        let nextStep = state.step;
        let nextStatus = state.status;
        let nextPrivacyCounts = state.privacyCounts;
        const nextErrors = [...state.errors];

        if (event.agent === "privacy" && event.type === "finished") {
          const parsedCounts = extractPrivacyCounts(event.data);
          if (parsedCounts) {
            nextPrivacyCounts = parsedCounts;
          }
          if (state.step === "upload" || state.step === "privacy") {
            nextStep = "agents";
          }
          if (state.status === "redacting" || state.status === "uploading") {
            nextStatus = "running";
          }
        } else if (event.agent === "coordinator" && event.type === "started") {
          if (state.step === "upload" || state.step === "privacy") {
            nextStep = "agents";
          }
          if (state.status !== "completed" && state.status !== "error") {
            nextStatus = "running";
          }
        } else if (event.agent === "coordinator" && event.type === "finished") {
          nextStatus = "completed";
        } else if (event.type === "error") {
          nextErrors.push({
            code: "agent_error",
            message: event.message,
            step: state.step,
          });
          if (event.agent === "coordinator") {
            nextStatus = "error";
          }
        }

        return {
          events: nextEvents,
          step: nextStep,
          status: nextStatus,
          privacyCounts: nextPrivacyCounts,
          errors: nextErrors,
        };
      });

      if (event.agent === "coordinator" && event.type === "finished") {
        stopStream();
        const activeRunId = get().runId;
        if (!activeRunId) return;

        void Promise.all([
          client.getReport(activeRunId),
          client.getActions(activeRunId),
        ])
          .then(([report, actions]) => {
            if (get().runId !== activeRunId) return;
            set({
              report,
              actions,
              status: "completed",
              step: "report",
            });
          })
          .catch((err) => {
            if (get().runId !== activeRunId) return;
            set((state) => ({
              status: "error",
              errors: [...state.errors, toStoreError(err, state.step)],
            }));
          });
      }
    },

    async loadPrivacySample(): Promise<void> {
      const runId = get().runId;
      if (!runId) return;
      set({ loading: true });
      try {
        const res = await client.getPrivacySample(runId);
        if (get().runId !== runId) return;
        set({ privacySample: res.samples, loading: false });
      } catch (err) {
        set((state) => ({
          loading: false,
          errors: [...state.errors, toStoreError(err, "privacy")],
        }));
      }
    },

    async refreshRun(): Promise<void> {
      const runId = get().runId;
      if (!runId) return;
      try {
        const info = await client.getRun(runId);
        if (get().runId !== runId) return;
        set((state) => ({
          privacyCounts:
            Object.keys(info.privacy_counts).length > 0
              ? info.privacy_counts
              : state.privacyCounts,
        }));
      } catch (err) {
        set((state) => ({
          errors: [...state.errors, toStoreError(err, state.step)],
        }));
      }
    },

    async loadReport(): Promise<void> {
      const runId = get().runId;
      if (!runId) return;
      set({ loading: true });
      try {
        const report = await client.getReport(runId);
        if (get().runId !== runId) return;
        set({ report, loading: false });
      } catch (err) {
        set((state) => ({
          loading: false,
          errors: [...state.errors, toStoreError(err, "report")],
        }));
      }
    },

    async loadActions(): Promise<void> {
      const runId = get().runId;
      if (!runId) return;
      set({ loading: true });
      try {
        const actions = await client.getActions(runId);
        if (get().runId !== runId) return;
        set({ actions, loading: false });
      } catch (err) {
        set((state) => ({
          loading: false,
          errors: [...state.errors, toStoreError(err, "actions")],
        }));
      }
    },

    async confirmAction(
      actionId: string,
      payload?: Record<string, unknown>
    ): Promise<Action | null> {
      set({ loading: true });
      try {
        const updated = await client.confirmAction(actionId, payload);
        set((state) => ({
          loading: false,
          actions: state.actions.map((item) =>
            item.id === updated.id ? updated : item
          ),
        }));
        return updated;
      } catch (err) {
        set((state) => ({
          loading: false,
          errors: [...state.errors, toStoreError(err, "actions")],
        }));
        return null;
      }
    },

    async proposeApp(leakId: string): Promise<MiniAppSpec | null> {
      set({ loading: true });
      try {
        const spec = await client.proposeApp(leakId);
        set({
          spec,
          url: null,
          step: "miniapp",
          loading: false,
        });
        return spec;
      } catch (err) {
        set((state) => ({
          loading: false,
          errors: [...state.errors, toStoreError(err, "miniapp")],
        }));
        return null;
      }
    },

    async publishApp(specId?: string): Promise<string | null> {
      const targetId = specId ?? get().spec?.id;
      if (!targetId) {
        set((state) => ({
          errors: [
            ...state.errors,
            {
              code: "missing_spec",
              message: "No hay una mini-app propuesta para publicar.",
              step: "miniapp",
            },
          ],
        }));
        return null;
      }

      set({ loading: true });
      try {
        const { url } = await client.publishApp(targetId);
        set({ url, loading: false });
        return url;
      } catch (err) {
        set((state) => ({
          loading: false,
          errors: [...state.errors, toStoreError(err, "miniapp")],
        }));
        return null;
      }
    },

    async editApp(
      instruction: string,
      specId?: string
    ): Promise<MiniAppSpec | null> {
      const targetId = specId ?? get().spec?.id;
      if (!targetId) {
        set((state) => ({
          errors: [
            ...state.errors,
            {
              code: "missing_spec",
              message: "No hay una mini-app activa para editar.",
              step: "miniapp",
            },
          ],
        }));
        return null;
      }

      set({ loading: true });
      try {
        const { spec, url } = await client.editApp(targetId, instruction);
        set({ spec, url, loading: false });
        return spec;
      } catch (err) {
        set((state) => ({
          loading: false,
          errors: [...state.errors, toStoreError(err, "miniapp")],
        }));
        return null;
      }
    },

    clearErrors() {
      set({ errors: [] });
    },

    reset() {
      stopStream();
      set({ ...INITIAL_STATE });
    },
  }));
}

/** Default singleton Zustand store hook for the Bond frontend. */
export const useRunStore = createRunStore(apiClient);

/* -------------------------------------------------------------------------- */
/* Selectors                                                                  */
/* -------------------------------------------------------------------------- */

/**
 * Selects all coordinator decision events (`agent === "coordinator"` and
 * `type === "decision"`), extracting structured metadata for the live panel.
 */
export function selectCoordinatorDecisions(
  state: Pick<RunStoreState, "events">
): CoordinatorDecision[] {
  return state.events
    .filter(
      (event) => event.agent === "coordinator" && event.type === "decision"
    )
    .map((event) => {
      const data = event.data ?? {};
      return {
        event,
        leakId: typeof data.leak_id === "string" ? data.leak_id : null,
        merchant: typeof data.merchant === "string" ? data.merchant : null,
        actionKind: isActionKind(data.action_kind) ? data.action_kind : null,
        rationale:
          typeof data.rationale === "string" ? data.rationale : event.message,
        ts: event.ts,
      };
    });
}

/** Filters events emitted by a specific agent (`coordinator`, `auditor`, etc.). */
export function selectEventsByAgent(
  state: Pick<RunStoreState, "events">,
  agent: AgentName
): AgentEvent[] {
  return state.events.filter((event) => event.agent === agent);
}

/** Returns the 1-based step index (1..7) compatible with `StepIndicator`. */
export function selectStepNumber(state: Pick<RunStoreState, "step">): number {
  const idx = STEP_ORDER.indexOf(state.step);
  return idx >= 0 ? idx + 1 : 1;
}

/** Returns actions already executed (`confirmed` or `sent`). */
export function selectExecutedActions(
  state: Pick<RunStoreState, "actions">
): Action[] {
  return state.actions.filter(
    (action) => action.status === "sent" || action.status === "confirmed"
  );
}
