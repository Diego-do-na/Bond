import { act, cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import {
  createV2MockClient,
  type ActivityList,
  type AgentList,
  type BondV2Client,
} from "../../../api/v2";
import { ActivityTab } from "./ActivityTab";

afterEach(() => {
  vi.useRealTimers();
  cleanup();
});

function makeMockClient(): BondV2Client {
  return createV2MockClient({ latencyMs: 0, stepIntervalMs: 0 });
}

describe("ActivityTab", () => {
  it("shows loading state with AgentPresence while fetching", () => {
    const client = makeMockClient();
    client.listAgents = vi.fn(() => new Promise<AgentList>(() => {}));
    client.agentActivity = vi.fn(() => new Promise<ActivityList>(() => {}));

    render(<ActivityTab client={client} />);
    expect(screen.getByText(/Leyendo la bitácora/)).toBeInTheDocument();
  });

  it("shows error state and retries on click", async () => {
    const base = makeMockClient();
    const agentActivity = vi
      .fn()
      .mockRejectedValueOnce(new Error("Fallo de red"))
      .mockImplementationOnce(() => base.agentActivity());
    const client: BondV2Client = { ...base, agentActivity };

    render(<ActivityTab client={client} />);

    expect(await screen.findByText("No pudimos cargar la bitácora")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Reintentar" }));
    expect(await screen.findByTestId("replay-bar")).toBeInTheDocument();
    expect(agentActivity).toHaveBeenCalledTimes(2);
  });

  it("shows empty state when no activity exists", async () => {
    const base = makeMockClient();
    const client: BondV2Client = {
      ...base,
      agentActivity: vi.fn(async () => ({ items: [] })),
    };

    render(<ActivityTab client={client} />);
    expect(await screen.findByText("Aún no hay actividad registrada")).toBeInTheDocument();
  });

  it("filters events by agent and run and renders Explain on every event", async () => {
    const client = makeMockClient();
    const { container } = render(<ActivityTab client={client} />);

    await screen.findByTestId("replay-bar");
    expect(container.querySelectorAll("[data-activity-entry]").length).toBe(12);

    // Filter by agent: auditor (4 events in fixture)
    const agentSelect = screen.getByLabelText("Filtrar por agente");
    fireEvent.change(agentSelect, { target: { value: "auditor" } });
    expect(container.querySelectorAll("[data-activity-entry]")).toHaveLength(4);

    // Filter by run: none (0 auditor events without run_id -> empty filter state)
    const runSelect = screen.getByLabelText("Filtrar por corrida");
    fireEvent.change(runSelect, { target: { value: "none" } });
    expect(screen.getByText("Ningún evento coincide con los filtros")).toBeInTheDocument();

    // Clear filters restores all 12 events
    fireEvent.click(screen.getAllByRole("button", { name: "Limpiar filtros" })[0]);
    expect(container.querySelectorAll("[data-activity-entry]")).toHaveLength(12);

    // Expand Explain on an event
    const firstItem = container.querySelector("[data-activity-entry]") as HTMLElement;
    const explainBtn = within(firstItem).getByRole("button", { name: /¿Qué pasó aquí\?/ });
    fireEvent.click(explainBtn);
    expect(within(firstItem).getByRole("button", { name: /Ver traza/ })).toBeInTheDocument();
  });

  it("replays a run on TeamMap with step controls and 1x/4x speed", async () => {
    const client = makeMockClient();
    const { container } = render(<ActivityTab client={client} />);

    const replayBar = await screen.findByTestId("replay-bar");
    // Default run is run-202611 (8 events in fixture, chronological)
    expect(within(replayBar).getByText("Paso 1 de 8")).toBeInTheDocument();
    expect(within(replayBar).getByText(/Llegó 2026-11\.csv/)).toBeInTheDocument();

    // Step forward -> Auditor tool_call
    fireEvent.click(within(replayBar).getByRole("button", { name: "Siguiente" }));
    expect(within(replayBar).getByText("Paso 2 de 8")).toBeInTheDocument();
    expect(container.querySelector('[data-edge="auditor"]')).toHaveAttribute("data-active", "true");
    expect(container.querySelector('[data-agent-node="auditor"]')).toHaveAttribute(
      "data-pulsing",
      "true"
    );

    // Switch speed to 4x and play through to completion
    vi.useFakeTimers();
    const speed4 = within(replayBar).getByRole("button", { name: "4×" });
    fireEvent.click(speed4);
    expect(speed4).toHaveAttribute("aria-pressed", "true");

    fireEvent.click(within(replayBar).getByRole("button", { name: "Reproducir" }));
    await act(async () => {
      vi.advanceTimersByTime(275 * 8);
    });

    expect(within(replayBar).getByText("Paso 8 de 8")).toBeInTheDocument();
    expect(screen.getByText("Repetición completada")).toBeInTheDocument();
  });
});
