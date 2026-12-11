import { describe, expect, it } from "vitest";

import { createV2MockClient, parseQuestion, shiftPeriod } from "./mock";
import type { AskStep, MetricBlock } from "./types";

const fast = () => createV2MockClient({ latencyMs: 0, stepIntervalMs: 0 });

describe("v2 mock", () => {
  it("answers a chained question reusing the previous context", async () => {
    const api = fast();
    const steps: AskStep[] = [];
    const first = await api.ask(
      { question: "¿Cuánto gasté en comida este trimestre?" },
      { onStep: (s) => steps.push(s) }
    );
    expect(steps.length).toBeGreaterThanOrEqual(3);
    expect(steps.every((s) => s.agent === "consultor")).toBe(true);
    expect(first.pinnable?.slots).toMatchObject({ category: "Comida", period: { kind: "quarter", ref: "2026-Q4" } });

    const second = await api.ask({ question: "¿y el trimestre pasado?", conversation_id: first.conversation_id });
    expect(second.conversation_id).toBe(first.conversation_id);
    expect(second.pinnable?.slots).toMatchObject({ category: "Comida", period: { kind: "quarter", ref: "2026-Q3" } });
    const metric = second.blocks.find((b): b is MetricBlock => b.type === "metric");
    expect(metric?.value).toMatch(/^\d+\.\d{2}$/);

    const third = await api.ask({ question: "¿y en súper?", conversation_id: first.conversation_id });
    expect(third.pinnable?.slots).toMatchObject({ category: "Súper", period: { kind: "quarter", ref: "2026-Q3" } });

    const conv = await api.getConversation(first.conversation_id);
    expect(conv.turns).toHaveLength(3);
  });

  it("parses periods and shifts them", () => {
    expect(shiftPeriod({ kind: "quarter", ref: "2026-Q1" }, -1)).toEqual({ kind: "quarter", ref: "2025-Q4" });
    expect(shiftPeriod({ kind: "month", ref: "2026-01" }, -1)).toEqual({ kind: "month", ref: "2025-12" });
    expect(parseQuestion("¿cuánto gasté el mes pasado?", null, "2026-11").period).toEqual({ kind: "month", ref: "2026-10" });
    expect(parseQuestion("¿cuánto gasté en octubre?", null, "2026-11").period).toEqual({ kind: "month", ref: "2026-10" });
  });

  it("keeps leak state and recomputes the overview", async () => {
    const api = fast();
    const before = await api.overview();
    await api.patchLeak("LK-002", { status: "ignored" });
    const after = await api.overview();
    expect(Number(after.detected_annual)).toBeLessThan(Number(before.detected_annual));
    await expect(api.getLeak("LK-999")).rejects.toMatchObject({ status: 404, code: "not_found" });
  });

  it("serves every fixture-backed screen", async () => {
    const api = fast();
    expect((await api.listLeaks()).items).toHaveLength(11);
    expect((await api.listWidgets()).items).toHaveLength(3);
    expect((await api.listAgents()).items).toHaveLength(6);
    expect((await api.listApps()).items).toHaveLength(3);
    expect((await api.listProposals()).items).toHaveLength(6);
    expect((await api.privacyOutbound()).items).toHaveLength(10);
    expect((await api.listConversations()).items).toHaveLength(4);
    expect((await api.widgetData("wg-001")).blocks.length).toBeGreaterThan(0);
    const backtest = await api.backtestAgent("ag-001");
    expect(backtest.hits).toHaveLength(6);
  });
});
