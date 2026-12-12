import { cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { createV2MockClient, type BondV2Client, type McpStatus } from "../../../api/v2";
import { ConnectTab } from "./ConnectTab";

afterEach(() => {
  cleanup();
  vi.restoreAllMocks();
});

function makeMockClient(): BondV2Client {
  return createV2MockClient({ latencyMs: 0, stepIntervalMs: 0 });
}

describe("ConnectTab", () => {
  it("shows loading state with AgentPresence while checking MCP status", () => {
    const client = makeMockClient();
    client.mcpStatus = vi.fn(() => new Promise<McpStatus>(() => {}));

    render(<ConnectTab client={client} />);
    expect(screen.getByRole("status")).toBeInTheDocument();
    expect(screen.getByText(/Revisando el servidor MCP local/)).toBeInTheDocument();
  });

  it("shows error state and retries on click", async () => {
    const base = makeMockClient();
    const mcpStatus = vi
      .fn()
      .mockRejectedValueOnce(new Error("Error de conexión local"))
      .mockImplementationOnce(() => base.mcpStatus());
    const client: BondV2Client = { ...base, mcpStatus };

    render(<ConnectTab client={client} />);

    expect(
      await screen.findByText("No pudimos revisar el servidor MCP")
    ).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Reintentar" }));
    expect(await screen.findByText("Servidor MCP de Bond")).toBeInTheDocument();
    expect(mcpStatus).toHaveBeenCalledTimes(2);
  });

  it("shows useful empty state when MCP server is unavailable", async () => {
    const base = makeMockClient();
    const client: BondV2Client = {
      ...base,
      mcpStatus: vi.fn(async (): Promise<McpStatus> => ({
        available: false,
        running: false,
        read_only: true,
        transport: "stdio",
        command: "python -m bond.mcp",
        tools: [],
        clients_seen: 0,
        last_call_at: null,
        config_snippet: "",
      })),
    };

    render(<ConnectTab client={client} />);

    expect(
      await screen.findByText("El servidor MCP local todavía no está disponible")
    ).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Volver a revisar" })).toBeInTheDocument();
  });

  it("renders MCP status, read-only tools, Claude Desktop CodePanel, and 3 example questions", async () => {
    const client = makeMockClient();
    const { container } = render(<ConnectTab client={client} />);

    expect(await screen.findByText("Servidor MCP de Bond")).toBeInTheDocument();
    expect(screen.getByText("Servidor MCP listo para conectarse")).toBeInTheDocument();
    expect(screen.getByText("python -m bond.mcp")).toBeInTheDocument();
    expect(screen.getByText("stdio")).toBeInTheDocument();

    // All 5 tools listed and marked read-only
    const toolList = screen.getByRole("list", { name: "Herramientas MCP disponibles" });
    const toolItems = within(toolList).getAllByRole("listitem");
    expect(toolItems).toHaveLength(5);
    for (const tool of ["get_overview", "list_leaks", "get_leak", "money_summary", "ask"]) {
      expect(within(toolList).getByText(tool)).toBeInTheDocument();
    }
    expect(within(toolList).getAllByText("Solo lectura")).toHaveLength(5);

    // Claude Desktop config in CodePanel with copy button
    const codePanel = screen.getByLabelText("Panel de código: Configuración de Claude Desktop");
    expect(codePanel).toBeInTheDocument();
    expect(
      within(codePanel).getByRole("button", { name: "Copiar claude_desktop_config.json" })
    ).toBeInTheDocument();
    expect(within(codePanel).getByText(/mcpServers/)).toBeInTheDocument();

    // 3 example questions
    const examples = container.querySelector('[data-mcp-examples="true"]') as HTMLElement;
    expect(examples.querySelectorAll("article")).toHaveLength(3);
  });

  it("copies an example question and refreshes MCP status with success toasts", async () => {
    const writeText = vi.fn().mockResolvedValue(undefined);
    Object.defineProperty(navigator, "clipboard", {
      value: { writeText },
      configurable: true,
    });

    const client = makeMockClient();
    render(<ConnectTab client={client} />);

    await screen.findByText("Servidor MCP de Bond");

    // Copy first example question
    fireEvent.click(screen.getByRole("button", { name: "Copiar pregunta 1" }));
    expect(await screen.findByText("Pregunta copiada")).toBeInTheDocument();
    expect(writeText).toHaveBeenCalledTimes(1);
    expect(writeText.mock.calls[0][0]).toContain("suscripciones y fugas abiertas");

    // Refresh MCP status
    fireEvent.click(screen.getByRole("button", { name: "Actualizar estado" }));
    expect(
      await screen.findByText("Estado del servidor MCP actualizado")
    ).toBeInTheDocument();
  });
});
