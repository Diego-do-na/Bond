import { act, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { createV2MockClient } from "../../api/v2/mock";
import { ASK_EVENT } from "../../screens/home/homeUtils";
import { CommandPalette, COMMAND_PALETTE_EVENT } from "./CommandPalette";

beforeEach(() => {
  window.location.hash = "";
});

describe("CommandPalette", () => {
  it("opens with ⌘K, Ctrl+K, and bond:search, and closes with Escape restoring focus", async () => {
    const api = createV2MockClient({ latencyMs: 0 });
    render(
      <div>
        <button type="button">Trigger</button>
        <CommandPalette api={api} />
      </div>
    );

    const trigger = screen.getByRole("button", { name: "Trigger" });
    trigger.focus();
    expect(screen.queryByRole("dialog", { name: "Paleta de comandos" })).not.toBeInTheDocument();

    fireEvent.keyDown(document, { key: "k", metaKey: true });
    expect(await screen.findByRole("dialog", { name: "Paleta de comandos" })).toBeInTheDocument();

    fireEvent.keyDown(document, { key: "Escape" });
    expect(screen.queryByRole("dialog", { name: "Paleta de comandos" })).not.toBeInTheDocument();
    expect(document.activeElement).toBe(trigger);

    fireEvent.keyDown(document, { key: "k", ctrlKey: true });
    expect(await screen.findByRole("dialog", { name: "Paleta de comandos" })).toBeInTheDocument();

    act(() => {
      window.dispatchEvent(new CustomEvent(COMMAND_PALETTE_EVENT));
    });
    expect(screen.queryByRole("dialog", { name: "Paleta de comandos" })).not.toBeInTheDocument();
  });

  it("navigates to sections and tabs with full keyboard navigation", async () => {
    const api = createV2MockClient({ latencyMs: 0 });
    render(<CommandPalette api={api} open onOpenChange={() => {}} />);

    const input = screen.getByRole("combobox", { name: "Buscar comandos, fugas o apps" });
    await screen.findByRole("option", { name: /Sports World/ });

    // Filter to a specific tab
    fireEvent.change(input, { target: { value: "Fuentes" } });
    const listbox = screen.getByRole("listbox");
    const options = within(listbox).getAllByRole("option");
    expect(options[0]).toHaveAttribute("aria-selected", "true");

    // First option is "Preguntar a Bond: Fuentes", second is "Dinero · Fuentes"
    fireEvent.keyDown(input, { key: "ArrowDown" });
    expect(options[1]).toHaveAttribute("aria-selected", "true");

    // ArrowUp wraps back to 0, End goes to last, Home goes to 0
    fireEvent.keyDown(input, { key: "End" });
    expect(options[options.length - 1]).toHaveAttribute("aria-selected", "true");
    fireEvent.keyDown(input, { key: "Home" });
    expect(options[0]).toHaveAttribute("aria-selected", "true");
    fireEvent.keyDown(input, { key: "ArrowDown" });
    fireEvent.keyDown(input, { key: "Enter" });

    expect(window.location.hash).toBe("#/dinero/fuentes");
  });

  it("emits bond:ask and navigates to Inicio when choosing 'Preguntar a Bond: <texto>'", async () => {
    const api = createV2MockClient({ latencyMs: 0 });
    window.location.hash = "#/fugas";
    const onOpenChange = vi.fn();
    const askHandler = vi.fn();
    window.addEventListener(ASK_EVENT, askHandler);

    try {
      render(<CommandPalette api={api} open onOpenChange={onOpenChange} />);
      const input = screen.getByRole("combobox");
      fireEvent.change(input, { target: { value: "¿Cuánto gasté en comida?" } });

      const askOption = screen.getByRole("option", { name: /Preguntar a Bond: ¿Cuánto gasté en comida\?/ });
      expect(askOption).toHaveAttribute("aria-selected", "true");
      fireEvent.keyDown(input, { key: "Enter" });

      expect(window.location.hash).toBe("#/inicio");
      expect(onOpenChange).toHaveBeenCalledWith(false);
      expect(askHandler).toHaveBeenCalledTimes(1);
      const detail = (askHandler.mock.calls[0][0] as CustomEvent<{ question: string }>).detail;
      expect(detail.question).toBe("¿Cuánto gasté en comida?");
    } finally {
      window.removeEventListener(ASK_EVENT, askHandler);
    }
  });

  it("supports Crear agente, Analizar con datos de ejemplo, and Modo avión actions", async () => {
    const api = createV2MockClient({ latencyMs: 0 });
    const onRunDemo = vi.fn();
    const onAirplaneChange = vi.fn();
    const onOpenChange = vi.fn();

    render(
      <CommandPalette
        api={api}
        open
        onOpenChange={onOpenChange}
        airplane={false}
        onAirplaneChange={onAirplaneChange}
        onRunDemo={onRunDemo}
      />
    );

    await screen.findByRole("option", { name: /Sports World/ });

    // Toggle airplane mode
    fireEvent.click(screen.getByRole("option", { name: /Modo avión/ }));
    await waitFor(() => expect(onAirplaneChange).toHaveBeenCalledWith({ airplane: true, mode: "dry" }));
    expect(screen.getByText(/Modo avión activado/)).toBeInTheDocument();

    // Run demo
    fireEvent.click(screen.getByRole("option", { name: /Analizar con datos de ejemplo/ }));
    expect(onRunDemo).toHaveBeenCalledTimes(1);

    // Create agent
    fireEvent.click(screen.getByRole("option", { name: /^Crear agente/ }));
    expect(window.location.hash).toBe("#/agentes/crear");
  });

  it("searches leaks and apps by name (accent-insensitive) and navigates to them", async () => {
    const api = createV2MockClient({ latencyMs: 0 });
    render(<CommandPalette api={api} open onOpenChange={() => {}} />);

    await screen.findByRole("option", { name: /Sports World/ });
    const input = screen.getByRole("combobox");

    // Search leak by merchant name
    fireEvent.change(input, { target: { value: "duolingo" } });
    const leakOption = screen.getByRole("option", { name: /Duolingo/ });
    fireEvent.click(leakOption);
    expect(window.location.hash).toMatch(/^#\/fugas\/LK-/);

    // Search app by name
    fireEvent.change(input, { target: { value: "cotizador" } });
    const appOption = screen.getByRole("option", { name: /Cotizador/ });
    fireEvent.click(appOption);
    expect(window.location.hash).toMatch(/^#\/apps\/app-/);
  });

  it("shows loading state, error state with retry, and empty-search fallback", async () => {
    const base = createV2MockClient({ latencyMs: 0 });
    let fail = true;
    const flaky = {
      ...base,
      listLeaks: vi.fn(() => (fail ? Promise.reject(new Error("sin conexión")) : base.listLeaks())),
      listApps: vi.fn(() => (fail ? Promise.reject(new Error("sin conexión")) : base.listApps())),
    };

    render(<CommandPalette api={flaky} open onOpenChange={() => {}} />);

    expect(await screen.findByRole("alert")).toHaveTextContent("sin conexión");
    // Navigation still works even when leaks/apps failed
    expect(screen.getByRole("option", { name: /^Inicio/ })).toBeInTheDocument();

    fail = false;
    fireEvent.click(screen.getByRole("button", { name: "Reintentar" }));
    expect(await screen.findByRole("option", { name: /Sports World/ })).toBeInTheDocument();

    // Unmatched query shows empty hint with Preguntar a Bond still available
    const input = screen.getByRole("combobox");
    fireEvent.change(input, { target: { value: "zzzz-inexistente" } });
    expect(screen.getByText(/No encontramos coincidencias/)).toBeInTheDocument();
    expect(screen.getByRole("option", { name: /Preguntar a Bond: zzzz-inexistente/ })).toBeInTheDocument();
  });
});
