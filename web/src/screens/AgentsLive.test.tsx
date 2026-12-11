import { act, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { createMockClient } from "../api";
import { createRunStore } from "../store/run";
import { AgentsLive } from "./AgentsLive";

afterEach(() => {
  vi.useRealTimers();
});

describe("AgentsLive screen", () => {
  it("assigns timed mock events to agent columns, timelines decisions, and unlocks report when coordinator finishes", async () => {
    vi.useFakeTimers();
    const store = createRunStore(createMockClient({ eventIntervalMs: 20 }));
    const onViewReport = vi.fn();

    render(<AgentsLive store={store} onViewReport={onViewReport} />);
    const reportButton = screen.getByRole("button", { name: "Ver reporte" });
    expect(reportButton).toBeDisabled();

    await act(async () => {
      await store.getState().startRun("demo");
    });
    await act(async () => {
      await vi.advanceTimersByTimeAsync(220);
    });

    expect(
      screen.getByRole("list", { name: "Eventos: Auditor" })
    ).toHaveTextContent("detect_leaks");
    expect(
      screen.getByRole("list", { name: "Eventos: Negociador" })
    ).toHaveTextContent("draft_cancel_email");
    expect(
      screen.getByRole("list", { name: "Eventos: Constructor" })
    ).toHaveTextContent("evaluate_replacement");
    expect(
      screen.getByRole("list", { name: "Eventos: Coordinador" })
    ).toHaveTextContent("Coordinador listo");
    const timeline = screen.getByRole("region", {
      name: "Decisiones del coordinador",
    });
    expect(timeline).toHaveTextContent(
      /Sports World: enviar baja, porque/i
    );
    expect(timeline).toHaveTextContent(
      /Canva: reemplazar por mini-app, porque/i
    );

    const resultToggle = screen.getByText("1 resultado de herramienta");
    const resultsDetails = resultToggle.closest("details");
    expect(resultsDetails).not.toBeNull();
    expect(resultsDetails?.open).toBe(false);
    fireEvent.click(resultToggle);
    expect(resultsDetails?.open).toBe(true);
    expect(screen.getByText(/Se detectaron 5 fugas/)).toBeInTheDocument();
    expect(reportButton).toBeEnabled();

    fireEvent.click(reportButton);
    expect(store.getState().step).toBe("report");
    expect(onViewReport).toHaveBeenCalledTimes(1);
  });
});
