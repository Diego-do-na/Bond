import { afterEach, describe, expect, it, vi } from "vitest";
import { createMockClient } from "../api";
import {
  createRunStore,
  selectCoordinatorDecisions,
  selectEventsByAgent,
  selectExecutedActions,
  selectStepNumber,
} from "./run";

afterEach(() => {
  vi.useRealTimers();
});

describe("run store", () => {
  it("transitions Subir -> Tachado -> Agentes -> Reporte with the mock client", async () => {
    vi.useFakeTimers();
    const mock = createMockClient({ eventIntervalMs: 20 });
    const store = createRunStore(mock);

    // 1. Subir (initial state)
    expect(store.getState().step).toBe("upload");
    expect(store.getState().status).toBe("idle");
    expect(selectStepNumber(store.getState())).toBe(1);

    // 2. startRun -> Tachado
    const runId = await store.getState().startRun("demo");
    expect(runId).toBe("run-demo-001");
    expect(store.getState().step).toBe("privacy");
    expect(store.getState().status).toBe("redacting");
    expect(selectStepNumber(store.getState())).toBe(2);

    // 3. Privacy finishes -> Agentes
    await vi.advanceTimersByTimeAsync(45);
    expect(store.getState().step).toBe("agents");
    expect(store.getState().status).toBe("running");
    expect(store.getState().privacyCounts.names).toBe(3);
    expect(store.getState().privacyCounts.clabes).toBe(1);
    expect(selectStepNumber(store.getState())).toBe(3);

    // 4. Remaining agent events stream in -> Coordinator finishes -> Reporte
    await vi.advanceTimersByTimeAsync(400);

    const finalState = store.getState();
    expect(finalState.step).toBe("report");
    expect(finalState.status).toBe("completed");
    expect(selectStepNumber(finalState)).toBe(4);
    expect(finalState.report).not.toBeNull();
    expect(finalState.report?.leaks).toHaveLength(5);
    expect(finalState.report?.total_annual).toBe("17551.00");
    expect(finalState.actions).toHaveLength(5);

    // Coordinator decisions selector
    const decisions = selectCoordinatorDecisions(finalState);
    expect(decisions).toHaveLength(3);
    expect(decisions.map((d) => d.merchant)).toEqual([
      "Sports World",
      "Canva",
      "Telcel",
    ]);
    expect(decisions.map((d) => d.actionKind)).toEqual([
      "cancel_email",
      "replace_with_miniapp",
      "claim_email",
    ]);

    // Events by agent selector
    expect(selectEventsByAgent(finalState, "auditor")).toHaveLength(2);
  });

  it("supports Reporte -> Acciones -> Mini-app -> Resumen transitions and mutations", async () => {
    vi.useFakeTimers();
    const mock = createMockClient({ eventIntervalMs: 10 });
    const store = createRunStore(mock);

    await store.getState().startRun("demo");
    await store.getState().loadPrivacySample();
    expect(store.getState().privacySample).toHaveLength(3);

    await vi.advanceTimersByTimeAsync(300);
    expect(store.getState().step).toBe("report");

    // Move to Acciones and confirm one email action
    store.getState().nextStep();
    expect(store.getState().step).toBe("actions");

    const updated = await store.getState().confirmAction("act-sportsworld");
    expect(updated?.status).toBe("sent");
    expect(selectExecutedActions(store.getState())).toHaveLength(1);

    // Propose, publish, and edit Mini-app
    const spec = await store.getState().proposeApp("leak-canva");
    expect(spec?.id).toBe("app-cotizador-001");
    expect(store.getState().step).toBe("miniapp");

    const url = await store.getState().publishApp();
    expect(url).toContain("app-cotizador-001");
    expect(store.getState().url).toBe(url);

    const edited = await store.getState().editApp("agrega campo de descuento");
    expect(edited?.version).toBe(2);
    expect(store.getState().spec?.version).toBe(2);

    // Advance to Resumen
    store.getState().nextStep();
    expect(store.getState().step).toBe("summary");
    expect(selectStepNumber(store.getState())).toBe(7);

    // Reset returns cleanly to Subir
    store.getState().reset();
    expect(store.getState().step).toBe("upload");
    expect(store.getState().runId).toBeNull();
    expect(store.getState().events).toEqual([]);
    expect(store.getState().report).toBeNull();
  });

  it("records errors cleanly and allows clearing them", async () => {
    const mock = createMockClient();
    const store = createRunStore(mock);

    const runId = await store.getState().startRun([]);
    expect(runId).toBeNull();
    expect(store.getState().status).toBe("error");
    expect(store.getState().errors).toHaveLength(1);
    expect(store.getState().errors[0].code).toBe("no_files");

    store.getState().clearErrors();
    expect(store.getState().errors).toEqual([]);
  });
});
