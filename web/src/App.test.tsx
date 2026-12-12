import { act, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { createV2MockClient } from "./api/v2/mock";
import App, { SEARCH_EVENT } from "./App";
import { buildHash, parseHash } from "./router";
import { createRunStore } from "./store/run";
import { usePeriodStore } from "./store/period";

function setup(store = createRunStore()) {
  const v2 = createV2MockClient({ latencyMs: 0 });
  const view = render(<App store={store} v2={v2} />);
  return { store, v2, ...view };
}

async function go(hash: string) {
  await act(async () => {
    window.location.hash = hash;
    window.dispatchEvent(new HashChangeEvent("hashchange"));
  });
}

beforeEach(() => {
  window.localStorage.clear();
  window.location.hash = "";
  delete document.documentElement.dataset.theme;
  usePeriodStore.getState().setPeriod({ kind: "quarter", ref: "2026-Q4" });
});

describe("router", () => {
  it("parses and builds the hash routes with parameters", () => {
    expect(parseHash("")).toMatchObject({ section: "inicio" });
    expect(parseHash("#/fugas/LK-001")).toMatchObject({ section: "fugas", id: "LK-001" });
    expect(parseHash("#/apps/app-1")).toMatchObject({ section: "apps", id: "app-1" });
    expect(parseHash("#/agentes/crear")).toMatchObject({ section: "agentes", tab: "crear" });
    expect(parseHash("#/dinero/fuentes")).toMatchObject({ section: "dinero", tab: "fuentes" });
    expect(parseHash("#/inicio/c/conv-9")).toMatchObject({ section: "inicio", conversationId: "conv-9" });
    expect(parseHash("#/no-existe")).toMatchObject({ section: "inicio" });
    expect(parseHash("#/agentes/nada")).toMatchObject({ section: "agentes", tab: null });
    expect(buildHash({ section: "fugas", id: "LK-001" })).toBe("#/fugas/LK-001");
    expect(buildHash({ section: "inicio", conversationId: "c1" })).toBe("#/inicio/c/c1");
  });
});

describe("App shell", () => {
  it("renders the five sections, starts on Inicio and in night mode", async () => {
    setup();

    expect(screen.getByRole("heading", { name: "Bond" })).toBeInTheDocument();
    const nav = screen.getByRole("navigation", { name: "Secciones" });
    expect(Array.from(nav.querySelectorAll("a")).map((a) => a.textContent?.replace(/\d+$/, ""))).toEqual([
      "Inicio",
      "Historial",
      "Fugas",
      "Dinero",
      "Apps",
      "Agentes",
    ]);
    expect(within(nav).getByRole("link", { name: "Inicio" })).toHaveAttribute("aria-current", "page");
    expect(screen.getByRole("heading", { name: "Inicio" })).toBeInTheDocument();
    expect(document.documentElement.dataset.theme).toBe("noche");
    expect(
      screen.getByText(/Tus datos se tachan en tu compu antes de salir a internet\./)
    ).toBeInTheDocument();
    await screen.findByTitle(/Esta compu: local · dry · \d+ tachados/);
  });

  it("navigates by hash and shows the open-leaks counter", async () => {
    setup();
    const nav = screen.getByRole("navigation", { name: "Secciones" });

    expect(await within(nav).findByLabelText(/\d+ fugas abiertas/)).toBeInTheDocument();

    await go("#/fugas/LK-001");
    expect(screen.getByRole("heading", { name: "Fugas" })).toBeInTheDocument();
    expect(within(nav).getByRole("link", { name: /Fugas/ })).toHaveAttribute("aria-current", "page");

    await go("#/dinero/fuentes");
    expect(screen.getByRole("heading", { name: "Dinero" })).toBeInTheDocument();

    await go("#/apps");
    expect(screen.getByRole("heading", { name: "Apps" })).toBeInTheDocument();

    await go("#/inicio");
    expect(screen.getByRole("heading", { name: "Inicio" })).toBeInTheDocument();
  });

  it("links the sidebar to hash routes", () => {
    setup();
    const nav = screen.getByRole("navigation", { name: "Secciones" });
    expect(within(nav).getByRole("link", { name: "Dinero" })).toHaveAttribute("href", "#/dinero");
    expect(within(nav).getByRole("link", { name: "Agentes" })).toHaveAttribute("href", "#/agentes");
  });

  it("shows the Agentes tabs and switches between them", async () => {
    setup();
    await go("#/agentes");
    const tabs = screen.getByRole("tablist", { name: "Pestañas de Agentes" });
    expect(within(tabs).getAllByRole("tab").map((t) => t.textContent)).toEqual([
      "Equipo",
      "Actividad",
      "Crear agente",
      "Permisos y privacidad",
      "Conectar",
    ]);
    expect(within(tabs).getByRole("tab", { name: "Equipo" })).toHaveAttribute("aria-selected", "true");

    await go("#/agentes/crear");
    expect(within(tabs).getByRole("tab", { name: "Crear agente" })).toHaveAttribute("aria-selected", "true");
    expect(screen.getByRole("tabpanel", { name: "Crear agente" })).toBeInTheDocument();
  });

  it("collapses the sidebar with the button and remembers the preference", () => {
    setup();
    fireEvent.click(screen.getByRole("button", { name: "Colapsar barra" }));
    expect(screen.getByRole("button", { name: "Expandir barra" })).toHaveAttribute("aria-expanded", "false");
    expect(window.localStorage.getItem("bond.sidebar")).toBe("collapsed");
  });

  it("starts collapsed from the saved preference and survives broken storage", () => {
    window.localStorage.setItem("bond.sidebar", "collapsed");
    const { unmount } = setup();
    expect(screen.getByRole("button", { name: "Expandir barra" })).toBeInTheDocument();
    unmount();

    const spy = vi.spyOn(Storage.prototype, "getItem").mockImplementation(() => {
      throw new Error("blocked");
    });
    const broken = vi.spyOn(Storage.prototype, "setItem").mockImplementation(() => {
      throw new Error("blocked");
    });
    setup();
    expect(screen.getByRole("button", { name: "Colapsar barra" })).toBeInTheDocument();
    spy.mockRestore();
    broken.mockRestore();
  });

  it("collapses on its own when the window gets narrower than 1024 px", () => {
    let listener: ((event: { matches: boolean }) => void) | undefined;
    const original = window.matchMedia;
    window.matchMedia = ((query: string) => ({
      matches: false,
      media: query,
      addEventListener: (_: string, cb: (event: { matches: boolean }) => void) => {
        listener = cb;
      },
      removeEventListener: () => {},
    })) as unknown as typeof window.matchMedia;
    try {
      setup();
      expect(screen.getByRole("button", { name: "Colapsar barra" })).toBeInTheDocument();
      act(() => listener?.({ matches: true }));
      expect(screen.getByRole("button", { name: "Expandir barra" })).toBeInTheDocument();
    } finally {
      window.matchMedia = original;
    }
  });

  it("changes the global period with the kind selector and the arrows", async () => {
    setup();
    await go("#/dinero");
    expect(screen.getByText("T4 2026")).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: "Periodo anterior" }));
    expect(screen.getByText("T3 2026")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Periodo siguiente" }));
    fireEvent.click(screen.getByRole("button", { name: "Periodo siguiente" }));
    expect(screen.getByText("T1 2027")).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: "Año" }));
    expect(screen.getByRole("button", { name: "Año" })).toHaveAttribute("aria-pressed", "true");
    expect(screen.getByText("2027")).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: "Mes" }));
    expect(screen.getByText("Ene 2027")).toBeInTheDocument();
    expect(usePeriodStore.getState().kind).toBe("month");
  });

  it("toggles between night and day and saves the choice", () => {
    setup();
    fireEvent.click(screen.getByRole("button", { name: "Modo claro" }));
    expect(document.documentElement.dataset.theme).toBe("claro");
    expect(window.localStorage.getItem("bond.theme.v3")).toBe("claro");
    fireEvent.click(screen.getByRole("button", { name: "Modo noche" }));
    expect(document.documentElement.dataset.theme).toBe("noche");
  });

  it("fires the search event from the button and from ⌘K", () => {
    setup();
    const handler = vi.fn();
    window.addEventListener(SEARCH_EVENT, handler);
    fireEvent.click(screen.getByRole("button", { name: /Buscar/ }));
    fireEvent.keyDown(document, { key: "k", metaKey: true });
    window.removeEventListener(SEARCH_EVENT, handler);
    expect(handler).toHaveBeenCalledTimes(2);
  });

  it("counts proposals in the bell and lists them", async () => {
    setup();
    const bell = await screen.findByRole("button", { name: /Propuestas de los agentes: [1-9]/ });
    fireEvent.click(bell);
    expect(screen.getByRole("menu", { name: "Propuestas de los agentes" })).toBeInTheDocument();
    expect(screen.getAllByRole("menuitem").length).toBeGreaterThan(0);
  });

  it("shows airplane mode in the indicator", async () => {
    const v2 = createV2MockClient({ latencyMs: 0 });
    await v2.setAirplane(true);
    render(<App store={createRunStore()} v2={v2} />);
    expect(await screen.findByText("Modo avión")).toBeInTheDocument();
  });

  it("survives a failing v2 backend and keeps the shell usable", async () => {
    const failing = createV2MockClient({ latencyMs: 0 });
    const overview = vi.fn(() => Promise.reject(new Error("sin red")));
    const privacySummary = vi.fn(() => Promise.reject(new Error("sin red")));
    render(
      <App
        store={createRunStore()}
        v2={{
          ...failing,
          overview,
          listProposals: () => Promise.reject(new Error("sin red")),
          privacySummary,
        }}
      />
    );
    expect(await screen.findByText("Estado local no disponible")).toBeInTheDocument();
    expect(screen.getByText("No pude revisar el estado de privacidad local.")).toBeInTheDocument();
    expect(screen.getByText("No pude actualizar el contador de fugas.")).toBeInTheDocument();
    expect(screen.getByRole("heading", { name: "Inicio" })).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: "Reintentar resumen" }));
    await waitFor(() => expect(overview).toHaveBeenCalledTimes(2));
    fireEvent.click(screen.getByRole("button", { name: "Reintentar estado local" }));
    await waitFor(() => expect(privacySummary).toHaveBeenCalledTimes(2));
  });

  it("reserves a slot for presentation controls", () => {
    render(
      <App
        store={createRunStore()}
        v2={createV2MockClient({ latencyMs: 0 })}
        presentationSlot={<button type="button">Presentar</button>}
      />
    );
    expect(screen.getByRole("button", { name: "Presentar" })).toBeInTheDocument();
  });

  it("shows a run error banner and resets the run on retry", async () => {
    const store = createRunStore();
    store.setState({
      status: "error",
      errors: [{ code: "run_failed", message: "El análisis no pudo terminar." }],
    });
    setup(store);

    expect(screen.getByRole("alert")).toHaveTextContent("El análisis no pudo terminar.");
    fireEvent.click(screen.getByRole("button", { name: "Reintentar" }));
    await waitFor(() => expect(store.getState().status).toBe("idle"));
  });

  it("shows the agent presence while a run is in progress", () => {
    const store = createRunStore();
    store.setState({ status: "running" });
    setup(store);
    expect(screen.getByRole("status")).toHaveTextContent("Analizando tus estados de cuenta");
  });
});
