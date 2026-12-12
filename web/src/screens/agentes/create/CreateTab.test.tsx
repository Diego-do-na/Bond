import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import {
  createV2MockClient,
  type AgentDraft,
  type BacktestResult,
  type BondV2Client,
  type CustomAgentSpec,
} from "../../../api/v2";
import { CreateTab } from "./CreateTab";
import {
  AGENT_DRAFT_KEY,
  HIGHLIGHT_AGENT_KEY,
  describeSpecHuman,
  parseAndValidateYaml,
  serializeSpecToYaml,
} from "./specYaml";

function makeMockClient(): BondV2Client {
  return createV2MockClient({ latencyMs: 0, stepIntervalMs: 0 });
}

beforeEach(() => {
  window.location.hash = "#/agentes/crear";
  window.sessionStorage.clear();
});

afterEach(() => {
  cleanup();
  window.sessionStorage.clear();
});

describe("specYaml helpers", () => {
  const sampleSpec: CustomAgentSpec = {
    name: "Vigía del súper",
    goal: "Avisarme si el súper pasa de $4,000 al mes",
    trigger: "on_upload",
    condition: {
      metric: "category_spend",
      target: "Súper",
      op: "gt",
      threshold: "4000.00",
      window: "month",
    },
    effect: "notify",
    permissions: ["read"],
  };

  it("round-trips a valid spec through YAML serialization and parsing", () => {
    const yaml = serializeSpecToYaml(sampleSpec);
    const parsed = parseAndValidateYaml(yaml);
    expect(parsed.errors).toEqual([]);
    expect(parsed.spec).toEqual(sampleSpec);
  });

  it("rejects forbidden permissions and effects", () => {
    const badYaml = [
      "name: Agente agresivo",
      "goal: Cancelar solo",
      "trigger: on_upload",
      "condition:",
      "  metric: category_spend",
      "  target: Súper",
      "  op: gt",
      '  threshold: "1000.00"',
      "  window: month",
      "effect: execute",
      "permissions:",
      "  - read",
      "  - write",
    ].join("\n");

    const parsed = parseAndValidateYaml(badYaml);
    expect(parsed.spec).toBeNull();
    expect(parsed.errors.some((e) => /Efecto no permitido/i.test(e))).toBe(true);
    expect(parsed.errors.some((e) => /Permisos no permitidos/i.test(e))).toBe(true);
  });

  it("requires propose permission when effect is propose", () => {
    const yaml = serializeSpecToYaml({
      ...sampleSpec,
      effect: "propose",
      permissions: ["read"],
    });
    const parsed = parseAndValidateYaml(yaml);
    expect(parsed.spec).toBeNull();
    expect(parsed.errors.some((e) => /propose/i.test(e))).toBe(true);
  });

  it("produces human Spanish summary for trigger, condition, effect, and permissions", () => {
    const summary = describeSpecHuman(sampleSpec);
    expect(summary.triggerLabel).toContain("Al subir");
    expect(summary.conditionLabel).toContain("Súper");
    expect(summary.conditionLabel).toContain("4,000.00");
    expect(summary.effectLabel).toContain("Avisarte");
    expect(summary.permissionsBadges).toEqual(["Solo lectura"]);
  });
});

describe("CreateTab", () => {
  it("renders the 4 steps, 4 templates, and useful empty state initially", () => {
    const client = makeMockClient();
    render(<CreateTab client={client} />);

    expect(screen.getByText("Vigila suscripciones")).toBeInTheDocument();
    expect(screen.getByText("Resumen semanal")).toBeInTheDocument();
    expect(screen.getByText("Alerta por categoría")).toBeInTheDocument();
    expect(screen.getByText("Negociador de retención")).toBeInTheDocument();
    expect(screen.getByText("Aquí aparecerá la spec de tu agente")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Generar spec" })).toBeDisabled();
    expect(screen.getByRole("button", { name: "Activar agente" })).toBeDisabled();
  });

  it("generates YAML in CodePanel and human summary when a template is clicked", async () => {
    const client = makeMockClient();
    const draftSpy = vi.spyOn(client, "draftAgent");

    render(<CreateTab client={client} />);
    fireEvent.click(screen.getByRole("button", { name: /Alerta por categoría/i }));

    expect(draftSpy).toHaveBeenCalledWith("Avísame si gasto más de $4,000 en súper al mes");
    expect(await screen.findByText("Spec válida")).toBeInTheDocument();
    expect(screen.getByLabelText("Panel de código: agente.yaml")).toBeInTheDocument();
    expect(screen.getByText("Al subir un estado de cuenta")).toBeInTheDocument();
    expect(screen.getByText("¿Cómo lo entendí?")).toBeInTheDocument();
  });

  it("prefills from a proposal via hash query or sessionStorage and auto-generates spec", async () => {
    window.location.hash =
      "#/agentes/crear?draft=" +
      encodeURIComponent("Avísame si gasto más de 2500 en transporte al mes");
    window.sessionStorage.setItem(
      AGENT_DRAFT_KEY,
      "Avísame si gasto más de 2500 en transporte al mes"
    );

    const client = makeMockClient();
    const draftSpy = vi.spyOn(client, "draftAgent");

    render(<CreateTab client={client} />);

    expect(screen.getByText("Prellenado desde una propuesta")).toBeInTheDocument();
    await waitFor(() => {
      expect(draftSpy).toHaveBeenCalledWith("Avísame si gasto más de 2500 en transporte al mes");
    });
    expect(await screen.findByText("Spec válida")).toBeInTheDocument();
    expect(window.sessionStorage.getItem(AGENT_DRAFT_KEY)).toBeNull();
  });

  it("prefills directly when initialSpec is provided", () => {
    const client = makeMockClient();
    const spec: CustomAgentSpec = {
      name: "Vigía de gasolina",
      goal: "Avisarme si gasto más de $2,500 en transporte al mes",
      trigger: "on_upload",
      condition: {
        metric: "category_spend",
        target: "Transporte",
        op: "gt",
        threshold: "2500.00",
        window: "month",
      },
      effect: "notify",
      permissions: ["read"],
    };

    render(<CreateTab client={client} initialSpec={spec} />);
    expect(screen.getByText("Spec válida")).toBeInTheDocument();
    expect(screen.getAllByText("Vigía de gasolina").length).toBeGreaterThanOrEqual(1);
    expect(screen.getByLabelText("Panel de código: agente.yaml")).toBeInTheDocument();
  });

  it("validates YAML edits live and blocks backtest/activation when invalid", async () => {
    const client = makeMockClient();
    render(<CreateTab client={client} />);

    fireEvent.click(screen.getByRole("button", { name: /Alerta por categoría/i }));
    expect(await screen.findByText("Spec válida")).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: "Editar YAML" }));
    const editor = screen.getByLabelText("Editor YAML (agente.yaml)") as HTMLTextAreaElement;

    // Invalid edit: forbidden permission
    fireEvent.change(editor, {
      target: {
        value: editor.value.replace("- read", "- read\n  - send_email"),
      },
    });

    expect(screen.getByRole("alert")).toHaveTextContent(/Permisos no permitidos/i);
    expect(screen.getByRole("button", { name: "Probar contra mi historial" })).toBeDisabled();
    expect(screen.getByRole("button", { name: "Activar agente" })).toBeDisabled();

    // Restore valid YAML
    fireEvent.click(screen.getByRole("button", { name: "Restaurar YAML" }));
    expect(screen.getByText("Spec válida")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Probar contra mi historial" })).toBeEnabled();
  });

  it("runs backtest against history and renders BarChart with fired count", async () => {
    const client = makeMockClient();
    const backtestSpy = vi.spyOn(client, "backtestAgent");

    render(<CreateTab client={client} />);
    fireEvent.click(screen.getByRole("button", { name: /Alerta por categoría/i }));
    expect(await screen.findByText("Spec válida")).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: "Probar contra mi historial" }));

    await waitFor(() => expect(backtestSpy).toHaveBeenCalledTimes(1));
    expect(
      await screen.findByRole("img", { name: "Prueba histórica por periodo" })
    ).toBeInTheDocument();
    expect(screen.getByText(/en 6 periodos/i)).toBeInTheDocument();
  });

  it("shows empty state when backtest returns zero historical periods", async () => {
    const base = makeMockClient();
    const client: BondV2Client = {
      ...base,
      backtestAgent: vi.fn(async (): Promise<BacktestResult> => ({ hits: [], fired_count: 0 })),
    };

    render(<CreateTab client={client} />);
    fireEvent.click(screen.getByRole("button", { name: /Alerta por categoría/i }));
    expect(await screen.findByText("Spec válida")).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: "Probar contra mi historial" }));
    expect(await screen.findByText("Aún no hay periodos en tu historial")).toBeInTheDocument();
  });

  it("requires explicit permission confirmation before activating and navigates to Equipo", async () => {
    const client = makeMockClient();
    const createSpy = vi.spyOn(client, "createAgent");

    render(<CreateTab client={client} />);
    fireEvent.click(screen.getByRole("button", { name: /Alerta por categoría/i }));
    expect(await screen.findByText("Spec válida")).toBeInTheDocument();

    const activateBtn = screen.getByRole("button", { name: "Activar agente" });
    expect(activateBtn).toBeDisabled();

    const checkbox = screen.getByRole("checkbox", { name: /solo puede leer y proponer/i });
    fireEvent.click(checkbox);
    expect(activateBtn).toBeEnabled();

    fireEvent.click(activateBtn);

    await waitFor(() => expect(createSpy).toHaveBeenCalledTimes(1));
    expect(await screen.findByTestId("create-success")).toBeInTheDocument();
    expect(window.location.hash).toMatch(/^#\/agentes\/equipo\?highlight=ag-/);
    expect(window.sessionStorage.getItem(HIGHLIGHT_AGENT_KEY)).toMatch(/^ag-/);
  });

  it("shows AgentPresence while drafting and recovers from draft errors on retry", async () => {
    const base = makeMockClient();
    let resolveDraft!: (d: AgentDraft) => void;
    const draftAgent = vi
      .fn()
      .mockRejectedValueOnce(new Error("No entendí el objetivo"))
      .mockImplementationOnce(
        () =>
          new Promise<AgentDraft>((resolve) => {
            resolveDraft = resolve;
          })
      );
    const client: BondV2Client = { ...base, draftAgent };

    render(<CreateTab client={client} />);
    const textarea = screen.getByLabelText("Objetivo del agente");
    fireEvent.change(textarea, {
      target: { value: "Avísame si gasto más de 3000 en comida al mes" },
    });
    fireEvent.click(screen.getByRole("button", { name: "Generar spec" }));

    expect(await screen.findByText("No pudimos generar la spec")).toBeInTheDocument();
    expect(screen.getByText("No entendí el objetivo")).toBeInTheDocument();

    // Retry -> stays in loading with AgentPresence
    fireEvent.click(screen.getByRole("button", { name: "Intentar de nuevo" }));
    expect(
      await screen.findByText(/Traduciendo tu objetivo a una spec YAML declarativa/)
    ).toBeInTheDocument();

    const okDraft = await base.draftAgent("Avísame si gasto más de 3000 en comida al mes");
    resolveDraft(okDraft);

    expect(await screen.findByText("Spec válida")).toBeInTheDocument();
    expect(draftAgent).toHaveBeenCalledTimes(2);
  });
});
