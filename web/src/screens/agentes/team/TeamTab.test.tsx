import { cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import {
  createV2MockClient,
  type ActivityList,
  type AgentList,
  type BondV2Client,
} from "../../../api/v2";
import { TeamTab } from "./TeamTab";

afterEach(() => {
  cleanup();
});

function makeMockClient(): BondV2Client {
  return createV2MockClient({ latencyMs: 0, stepIntervalMs: 0 });
}

describe("TeamTab", () => {
  it("shows loading state with AgentPresence while fetching", () => {
    const client = makeMockClient();
    client.listAgents = vi.fn(() => new Promise<AgentList>(() => {}));
    client.agentActivity = vi.fn(() => new Promise<ActivityList>(() => {}));

    render(<TeamTab client={client} />);
    expect(screen.getByText(/Consultando el estado del equipo/)).toBeInTheDocument();
  });

  it("shows error state and retries on click", async () => {
    const base = makeMockClient();
    const listAgents = vi
      .fn()
      .mockRejectedValueOnce(new Error("Servidor no disponible"))
      .mockImplementationOnce(() => base.listAgents());
    const client: BondV2Client = { ...base, listAgents };

    render(<TeamTab client={client} />);

    expect(await screen.findByText("No pudimos cargar el equipo de agentes")).toBeInTheDocument();
    expect(screen.getByText("Servidor no disponible")).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: "Reintentar" }));
    expect(await screen.findByTestId("team-map")).toBeInTheDocument();
    expect(listAgents).toHaveBeenCalledTimes(2);
  });

  it("shows useful empty state when no agents exist", async () => {
    const base = makeMockClient();
    const client: BondV2Client = {
      ...base,
      listAgents: vi.fn(async () => ({ items: [] })),
    };

    render(<TeamTab client={client} />);
    expect(await screen.findByText("Aún no hay agentes activos")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Crear agente propio" })).toBeInTheDocument();
  });

  it("renders TeamMap topology with background slot and all agent cards", async () => {
    const client = makeMockClient();
    const { container } = render(<TeamTab client={client} />);

    const map = await screen.findByTestId("team-map");
    expect(map.querySelector('[data-slot="team-map-background"]')).toBeInTheDocument();

    // Topology rings: coordinator at center, 4 builtin spokes inner, custom agent outer
    expect(container.querySelector('[data-agent-node="coordinator"]')).toHaveAttribute(
      "data-ring",
      "center"
    );
    for (const id of ["auditor", "negotiator", "builder", "consultor"]) {
      expect(container.querySelector(`[data-agent-node="${id}"]`)).toHaveAttribute(
        "data-ring",
        "inner"
      );
    }
    expect(container.querySelector('[data-agent-node="ag-001"]')).toHaveAttribute(
      "data-ring",
      "outer"
    );

    // Cards rendered for all 6 agents
    const auditorCard = container.querySelector('[data-agent-card="auditor"]') as HTMLElement;
    expect(auditorCard).toBeInTheDocument();
    expect(within(auditorCard).getByText("Detecta fugas en tus movimientos")).toBeInTheDocument();
    expect(within(auditorCard).getByText("leaks.recurrence")).toBeInTheDocument();
    expect(within(auditorCard).getByText("Solo lectura")).toBeInTheDocument();

    // Last 3 decisions render with Explain (L1 short visible, L2 opens on click)
    const firstDecision = within(auditorCard).getByRole("button", {
      name: /Detectó prueba convertida de Duolingo/,
    });
    fireEvent.click(firstDecision);
    expect(within(auditorCard).getByText(/Referencia asociada: LK-009/)).toBeInTheDocument();
  });

  it("focuses a single agent when clicking its node on TeamMap", async () => {
    const client = makeMockClient();
    const { container } = render(<TeamTab client={client} />);

    await screen.findByTestId("team-map");
    const auditorNode = container.querySelector('[data-agent-node="auditor"]') as Element;
    fireEvent.click(auditorNode);

    expect(container.querySelectorAll("[data-agent-card]")).toHaveLength(1);
    expect(container.querySelector('[data-agent-card="auditor"]')).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: /Mostrar todos/ }));
    expect(container.querySelectorAll("[data-agent-card]")).toHaveLength(6);
  });

  it("pauses an agent via Toggle and edits its token budget via Meter form", async () => {
    const client = makeMockClient();
    const patchSpy = vi.spyOn(client, "patchAgent");
    const { container } = render(<TeamTab client={client} />);

    await screen.findByTestId("team-map");
    const auditorCard = container.querySelector('[data-agent-card="auditor"]') as HTMLElement;

    // Pause toggle
    const pauseSwitch = within(auditorCard).getByRole("switch", { name: "Pausar Auditor" });
    expect(pauseSwitch).toHaveAttribute("aria-checked", "false");
    fireEvent.click(pauseSwitch);

    await waitFor(() => {
      expect(patchSpy).toHaveBeenCalledWith("auditor", { paused: true });
    });
    expect(await screen.findByText("Auditor pausado")).toBeInTheDocument();
    expect(pauseSwitch).toHaveAttribute("aria-checked", "true");

    // Edit budget
    fireEvent.click(within(auditorCard).getByRole("button", { name: "Editar presupuesto" }));
    const input = within(auditorCard).getByLabelText("Nuevo límite para Auditor");
    fireEvent.change(input, { target: { value: "350000" } });
    fireEvent.click(within(auditorCard).getByRole("button", { name: "Guardar" }));

    await waitFor(() => {
      expect(patchSpy).toHaveBeenCalledWith("auditor", { budget_tokens: 350000 });
    });
    expect(await screen.findByText("Presupuesto de Auditor actualizado")).toBeInTheDocument();
    expect(
      within(auditorCard).getByRole("meter", { name: "Presupuesto de tokens · Auditor" })
    ).toHaveAttribute("aria-valuemax", "350000");
  });
});
