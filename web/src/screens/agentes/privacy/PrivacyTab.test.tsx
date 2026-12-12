import { cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import {
  createV2MockClient,
  type AgentList,
  type BondV2Client,
  type OutboundList,
  type PrivacySummary,
} from "../../../api/v2";
import { PrivacyTab } from "./PrivacyTab";

afterEach(() => {
  cleanup();
});

function makeMockClient(): BondV2Client {
  return createV2MockClient({ latencyMs: 0, stepIntervalMs: 0 });
}

describe("PrivacyTab", () => {
  it("shows loading state with AgentPresence while fetching", () => {
    const client = makeMockClient();
    client.privacySummary = vi.fn(() => new Promise<PrivacySummary>(() => {}));
    client.privacyOutbound = vi.fn(() => new Promise<OutboundList>(() => {}));
    client.listAgents = vi.fn(() => new Promise<AgentList>(() => {}));

    render(<PrivacyTab client={client} />);
    expect(screen.getByRole("status")).toBeInTheDocument();
    expect(screen.getByText(/Verificando permisos/)).toBeInTheDocument();
  });

  it("shows error state and retries on click", async () => {
    const base = makeMockClient();
    const privacySummary = vi
      .fn()
      .mockRejectedValueOnce(new Error("Servidor local apagado"))
      .mockImplementationOnce(() => base.privacySummary());
    const client: BondV2Client = { ...base, privacySummary };

    render(<PrivacyTab client={client} />);

    expect(
      await screen.findByText("No pudimos cargar permisos y privacidad")
    ).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Reintentar" }));
    expect(
      await screen.findByText("Datos personales que salieron de tu compu: 0")
    ).toBeInTheDocument();
    expect(privacySummary).toHaveBeenCalledTimes(2);
  });

  it("shows useful empty states when there are no stored runs or outbound sends", async () => {
    const base = makeMockClient();
    const emptySummary: PrivacySummary = {
      mode: "dry",
      airplane: false,
      local_model: "qwen3.5:9b",
      local_model_available: false,
      redacted: { names: 0, clabes: 0, cards: 0, emails: 0, phones: 0, rfcs: 0 },
      redacted_total: 0,
      outbound_count: 0,
      outbound_chars: 0,
      last_outbound_at: null,
      stored_runs: 0,
      stored_transactions: 0,
      sample: [],
    };
    const client: BondV2Client = {
      ...base,
      privacySummary: vi.fn(async () => emptySummary),
      privacyOutbound: vi.fn(async () => ({ items: [] })),
    };

    render(<PrivacyTab client={client} />);

    expect(
      await screen.findByText("Tu equipo está limpio y sin movimientos cargados")
    ).toBeInTheDocument();
    expect(screen.getByText("Sin ejemplos de tachado todavía")).toBeInTheDocument();
    expect(screen.getByText("Sin envíos registrados")).toBeInTheDocument();
  });

  it("renders PII counter, read-only permission matrix, 3-line DiffPanel, and outbound monitor", async () => {
    const client = makeMockClient();
    const { container } = render(<PrivacyTab client={client} />);

    expect(
      await screen.findByText("Datos personales que salieron de tu compu: 0")
    ).toBeInTheDocument();

    // Permission matrix columns and agents
    const matrixTable = screen.getByRole("table", {
      name: "Matriz de permisos de agentes de Bond",
    });
    expect(within(matrixTable).getByText("Leer movimientos")).toBeInTheDocument();
    expect(within(matrixTable).getByText("Leer fugas")).toBeInTheDocument();
    expect(within(matrixTable).getByText("Proponer acciones")).toBeInTheDocument();
    expect(within(matrixTable).getByText("Enviar con confirmación")).toBeInTheDocument();
    expect(within(matrixTable).getByText("Salir a la nube")).toBeInTheDocument();
    expect(within(matrixTable).getByText("Coordinador")).toBeInTheDocument();
    expect(within(matrixTable).getByText("Auditor")).toBeInTheDocument();
    expect(within(matrixTable).getByText("Negociador")).toBeInTheDocument();
    expect(within(matrixTable).getByText("Vigía del súper")).toBeInTheDocument();

    // DiffPanel with 3 sample redaction lines
    const diffSection = screen.getByLabelText("Cambios en tachado-muestra.txt");
    expect(diffSection).toBeInTheDocument();
    expect(within(diffSection).getByText(/SPEI A \[NOMBRE\] CLABE \[CLABE\]/)).toBeInTheDocument();
    expect(within(diffSection).getByText(/PAGO TDC \[TARJETA\]/)).toBeInTheDocument();
    expect(within(diffSection).getByText(/REF \[EMAIL\]/)).toBeInTheDocument();

    // Outbound monitor table
    const outboundTable = screen.getByRole("table", {
      name: "Lista de envíos salientes tachados",
    });
    const rows = outboundTable.querySelectorAll("tbody tr");
    expect(rows.length).toBe(10);
    expect(container.querySelector('[data-airplane-banner="true"]')).toBeNull();
  });

  it("toggles airplane mode and blocks cloud exit in the matrix and monitor", async () => {
    const client = makeMockClient();
    const spyAirplane = vi.spyOn(client, "setAirplane");
    const { container } = render(<PrivacyTab client={client} />);

    await screen.findByText("Datos personales que salieron de tu compu: 0");

    const switchBtn = screen.getByRole("switch", { name: "Modo avión" });
    expect(switchBtn).toHaveAttribute("aria-checked", "false");

    fireEvent.click(switchBtn);

    expect(await screen.findByText("Modo avión activado")).toBeInTheDocument();
    expect(spyAirplane).toHaveBeenCalledWith(true);
    expect(switchBtn).toHaveAttribute("aria-checked", "true");
    expect(container.querySelector('[data-airplane-banner="true"]')).toBeInTheDocument();
    expect(screen.getByText("Salida bloqueada (modo avión)")).toBeInTheDocument();

    const matrixTable = screen.getByRole("table", {
      name: "Matriz de permisos de agentes de Bond",
    });
    expect(within(matrixTable).getAllByText("Bloqueado").length).toBeGreaterThanOrEqual(5);

    // Toggle back off
    fireEvent.click(switchBtn);
    expect(await screen.findByText("Modo avión desactivado")).toBeInTheDocument();
    expect(spyAirplane).toHaveBeenCalledWith(false);
    expect(container.querySelector('[data-airplane-banner="true"]')).toBeNull();
  });

  it("requires written BORRAR confirmation and shows a deletion receipt", async () => {
    const client = makeMockClient();
    const spyDelete = vi.spyOn(client, "deleteAllData");
    const { container } = render(<PrivacyTab client={client} />);

    await screen.findByText("Datos personales que salieron de tu compu: 0");

    fireEvent.click(screen.getByRole("button", { name: "Borrar todo" }));

    const confirmBtn = screen.getByRole("button", { name: "Confirmar borrado" });
    expect(confirmBtn).toBeDisabled();

    const input = screen.getByLabelText("Escribe BORRAR para confirmar");
    fireEvent.change(input, { target: { value: "borrar" } });
    expect(confirmBtn).toBeDisabled();

    fireEvent.change(input, { target: { value: "BORRAR" } });
    expect(confirmBtn).toBeEnabled();

    fireEvent.click(confirmBtn);

    expect(await screen.findByText("Datos locales borrados")).toBeInTheDocument();
    expect(spyDelete).toHaveBeenCalledTimes(1);

    const receipt = container.querySelector('[data-delete-receipt="true"]') as HTMLElement;
    expect(receipt).toBeInTheDocument();
    expect(within(receipt).getByText(/Recibo de borrado/)).toBeInTheDocument();
    expect(within(receipt).getByText("Movimientos")).toBeInTheDocument();
    expect(within(receipt).getByText("Fugas")).toBeInTheDocument();
  });

  it("exports a client-side Markdown privacy report", async () => {
    const client = makeMockClient();
    const onDownloadReport = vi.fn();

    render(<PrivacyTab client={client} onDownloadReport={onDownloadReport} />);

    await screen.findByText("Datos personales que salieron de tu compu: 0");

    fireEvent.click(
      screen.getByRole("button", { name: "Exportar reporte de privacidad (.md)" })
    );

    expect(onDownloadReport).toHaveBeenCalledTimes(1);
    const [filename, content] = onDownloadReport.mock.calls[0] as [string, string];
    expect(filename).toMatch(/^bond-reporte-privacidad-\d{4}-\d{2}-\d{2}\.md$/);
    expect(content).toContain("# Reporte de privacidad de Bond");
    expect(content).toContain("Datos personales que salieron de tu compu:** 0");
    expect(content).toContain("## Matriz de permisos (solo lectura)");
    expect(content).toContain("## Monitor de salida");
    expect(screen.getByText("Reporte de privacidad descargado")).toBeInTheDocument();
  });
});
