import { act, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { createMockClient } from "../../api/mock";
import { createV2MockClient, type BondV2Client } from "../../api/v2";
import { createRunStore } from "../../store/run";
import { usePeriodStore } from "../../store/period";
import { HomeScreen } from "./HomeScreen";
import { ASK_EVENT } from "./homeUtils";

function setup(overrides: Partial<BondV2Client> = {}) {
  const api: BondV2Client = { ...createV2MockClient({ latencyMs: 0, stepIntervalMs: 0 }), ...overrides };
  // Slow enough that the narrated "running" state is observable before the run completes.
  const store = createRunStore(createMockClient({ eventIntervalMs: 40 }));
  const view = render(<HomeScreen api={api} store={store} />);
  return { api, store, ...view };
}

function askInHero(question: string) {
  const box = screen.getByLabelText("Pregunta para Bond");
  fireEvent.change(box, { target: { value: question } });
  fireEvent.keyDown(box, { key: "Enter" });
}

async function waitForAnswers(count: number) {
  await waitFor(() => expect(screen.getAllByRole("button", { name: /Fijar en Inicio|Fijado en Inicio/ })).toHaveLength(count));
}

beforeEach(() => {
  window.localStorage.clear();
  window.sessionStorage.clear();
  window.location.hash = "#/inicio";
  usePeriodStore.getState().setPeriod({ kind: "quarter", ref: "2026-Q4" });
});

afterEach(() => {
  vi.restoreAllMocks();
});

describe("HomeScreen", () => {
  it("shows a source error with a retry when it cannot check whether statements exist", async () => {
    const client = createV2MockClient({ latencyMs: 0 });
    const moneySources = vi
      .fn()
      .mockRejectedValueOnce(new Error("No hubo conexión."))
      .mockImplementation(() => client.moneySources());
    setup({ moneySources });

    expect(await screen.findByText("No hubo conexión.")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Reintentar revisión de datos" }));
    await waitFor(() => expect(moneySources).toHaveBeenCalledTimes(2));
    await waitFor(() => expect(screen.queryByText("No hubo conexión.")).not.toBeInTheDocument());
  });

  it("shows the greeting, the question box and four suggested chips", async () => {
    setup();
    expect(screen.getByRole("heading", { name: "Inicio" })).toBeInTheDocument();
    expect(screen.getByText("Hola")).toBeInTheDocument();
    const chips = screen.getByRole("group", { name: "Preguntas sugeridas" });
    expect(within(chips).getAllByRole("button")).toHaveLength(4);
    await screen.findByRole("heading", { name: "Bond notó" });
  });

  it("Shift+Enter keeps writing; Enter asks and paints the answer in blocks", async () => {
    const { api } = setup();
    const askSpy = vi.spyOn(api, "ask");
    const box = screen.getByLabelText("Pregunta para Bond");
    fireEvent.change(box, { target: { value: "¿Cuánto gasté en comida este trimestre?" } });
    fireEvent.keyDown(box, { key: "Enter", shiftKey: true });
    expect(askSpy).not.toHaveBeenCalled();

    fireEvent.keyDown(box, { key: "Enter" });
    expect(askSpy).toHaveBeenCalledWith(
      expect.objectContaining({
        question: "¿Cuánto gasté en comida este trimestre?",
        conversation_id: null,
        period: { kind: "quarter", ref: "2026-Q4" },
      }),
      expect.anything()
    );

    await waitForAnswers(1);
    const turn = screen.getByRole("article", { name: /Pregunta: ¿Cuánto gasté en comida/ });
    expect(turn.querySelector('[data-block="metric"]')).not.toBeNull();
    expect(within(turn).getByRole("list", { name: "Lista de pasos del agente" })).toBeInTheDocument();
    expect(within(turn).getByText("¿Cómo lo calculé?")).toBeInTheDocument();
    expect(window.location.hash).toMatch(/^#\/inicio\/c\/cv-/);
  });

  it("chains questions in the same conversation", async () => {
    const { api } = setup();
    const askSpy = vi.spyOn(api, "ask");
    askInHero("¿Cuánto gasté en comida este trimestre?");
    await waitForAnswers(1);
    const conversationId = (await askSpy.mock.results[0].value).conversation_id;

    const dock = screen.getByLabelText("Pregunta para Bond");
    fireEvent.change(dock, { target: { value: "¿y el trimestre pasado?" } });
    fireEvent.keyDown(dock, { key: "Enter" });

    await waitForAnswers(2);
    expect(askSpy).toHaveBeenLastCalledWith(
      expect.objectContaining({
        question: "¿y el trimestre pasado?",
        conversation_id: conversationId,
        period: { kind: "quarter", ref: "2026-Q4" },
      }),
      expect.anything()
    );
    expect(screen.getAllByRole("article", { name: /^Pregunta:/ })).toHaveLength(2);
  });

  it("pins a pinnable answer as a widget", async () => {
    const { api } = setup();
    const createSpy = vi.spyOn(api, "createWidget");
    askInHero("¿Cuánto gasté en comida este trimestre?");
    await waitForAnswers(1);

    fireEvent.click(screen.getByRole("button", { name: "Fijar en Inicio" }));
    await screen.findByRole("button", { name: "Fijado en Inicio" });
    expect(createSpy).toHaveBeenCalledWith({
      title: "¿Cuánto gasté en comida este trimestre?",
      query: expect.objectContaining({ intent: "spend_total" }),
    });
    expect((await api.listWidgets()).items).toHaveLength(4);
  });

  it("opens a leak from a leak block", async () => {
    setup();
    askInHero("¿Qué fugas tengo abiertas?");
    const buttons = await screen.findAllByRole("button", { name: "Ver fuga" });
    fireEvent.click(buttons[0]);
    expect(window.location.hash).toMatch(/^#\/fugas\/LK-/);
  });

  it("accepts a proposal and opens its route", async () => {
    const { api } = setup();
    const acceptSpy = vi.spyOn(api, "acceptProposal");
    const card = (await screen.findByText("Mañana se cobra Alegra: $449.00")).closest("li")!;
    fireEvent.click(within(card).getByRole("button", { name: "Ver la fuga" }));
    await waitFor(() => expect(window.location.hash).toBe("#/fugas/LK-008"));
    expect(acceptSpy).toHaveBeenCalledWith("pr-001");
  });

  it("accepting create_agent opens Crear agente with the draft prefilled", async () => {
    setup();
    const card = (await screen.findByText(/¿Creo un agente que vigile/)).closest("li")!;
    fireEvent.click(within(card).getByRole("button", { name: "Crear agente" }));
    await waitFor(() => expect(window.location.hash).toMatch(/^#\/agentes\/crear\?draft=/));
    expect(decodeURIComponent(window.location.hash)).toContain("Avísame si gasto más de 2500 en transporte");
    expect(window.sessionStorage.getItem("bond.agentDraft")).toContain("transporte");
  });

  it("suppresses a proposal with 'No vuelvas a sugerir' and hides one with Descartar", async () => {
    const { api } = setup();
    const dismissSpy = vi.spyOn(api, "dismissProposal");
    const title = "Tu recibo de luz salió casi 3 veces más alto";
    await screen.findByText(title);

    fireEvent.click(screen.getByRole("button", { name: `No vuelvas a sugerir: ${title}` }));
    await waitFor(() => expect(screen.queryByText(title)).not.toBeInTheDocument());
    expect(dismissSpy).toHaveBeenCalledWith("pr-002", true);
    expect(screen.getByText("Entendido: no volveré a sugerir eso.")).toBeInTheDocument();

    const other = screen.getByText("Tu prueba de Duolingo ya cobra $229.00 al mes").closest("li")!;
    fireEvent.click(within(other).getByRole("button", { name: "Descartar" }));
    expect(screen.queryByText("Tu prueba de Duolingo ya cobra $229.00 al mes")).not.toBeInTheDocument();
    expect(dismissSpy).toHaveBeenCalledTimes(1);
  });

  it("shows live pinned widgets and lets you remove and reorder them", async () => {
    setup();
    const grid = await screen.findByRole("heading", { name: "Fijados en Inicio" });
    const section = grid.closest("section")!;
    await waitFor(() => expect(within(section).getAllByRole("listitem", { name: /^Widget:/ })).toHaveLength(3));
    const names = () => within(section).getAllByRole("listitem", { name: /^Widget:/ }).map((li) => li.getAttribute("aria-label"));
    expect(names()[0]).toBe("Widget: Comida este trimestre");

    fireEvent.click(within(section).getByRole("button", { name: "Mover después: Comida este trimestre" }));
    expect(names()[1]).toBe("Widget: Comida este trimestre");

    fireEvent.click(within(section).getByRole("button", { name: "Quitar: Balance del año" }));
    await waitFor(() => expect(names()).toHaveLength(2));
  });

  it("first time: offers files or sample data and narrates the analysis", async () => {
    setup({ moneySources: async () => ({ items: [], watch_dir: "./bandeja", watching: false }) });
    const sample = await screen.findByRole("button", { name: "Probar con datos de ejemplo" });
    expect(screen.queryByRole("heading", { name: "Bond notó" })).not.toBeInTheDocument();

    fireEvent.click(sample);
    await screen.findByRole("list", { name: "Lo que van haciendo los agentes" });
    await screen.findByRole("button", { name: "Ver mi Inicio" }, { timeout: 3000 });
  });

  it("asks from the global bond:ask event (⌘K)", async () => {
    setup();
    await screen.findByRole("heading", { name: "Bond notó" });
    act(() => {
      window.dispatchEvent(new CustomEvent(ASK_EVENT, { detail: { question: "¿Qué fugas tengo abiertas?" } }));
    });
    await screen.findByRole("article", { name: "Pregunta: ¿Qué fugas tengo abiertas?" });
    await screen.findAllByRole("button", { name: "Ver fuga" });
  });

  it("shows an error with retry when the Consultor fails", async () => {
    const real = createV2MockClient({ latencyMs: 0, stepIntervalMs: 0 });
    let fail = true;
    setup({
      ask: (req, handlers) => {
        if (fail) {
          fail = false;
          const err = new Error("Se cayó el Consultor.");
          handlers?.onError?.(err);
          return Promise.reject(err);
        }
        return real.ask(req, handlers);
      },
    });
    askInHero("¿Cuánto gasté en comida este trimestre?");
    await screen.findByText("Se cayó el Consultor.");
    fireEvent.click(screen.getByRole("button", { name: "Reintentar" }));
    await waitForAnswers(1);
  });
});
