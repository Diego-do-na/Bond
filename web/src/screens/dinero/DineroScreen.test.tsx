import { act, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import {
  BondApiError,
  createV2MockClient,
  type BondV2Client,
} from "../../api/v2";
import { usePeriodStore } from "../../store/period";
import { DineroScreen } from "./DineroScreen";

function makeClient(): BondV2Client {
  return createV2MockClient({ latencyMs: 0, stepIntervalMs: 0 });
}

describe("DineroScreen", () => {
  beforeEach(() => {
    window.location.hash = "#/dinero";
    usePeriodStore.getState().setPeriod({ kind: "month", ref: "2026-11" });
  });

  afterEach(() => {
    vi.restoreAllMocks();
  });

  it("renders KPIs, Donut categories, forecast LineChart, top merchants, calendar with lowest-margin day, anomalies, habits and TraceLinks", async () => {
    const client = makeClient();
    render(<DineroScreen v2={client} />);

    // Wait for November 2026 summary to render ($30,100.00 income, $14,328.97 expenses)
    expect(await screen.findAllByText("$30,100.00")).not.toHaveLength(0);
    expect(screen.getAllByText("$14,328.97").length).toBeGreaterThan(0);
    expect(screen.getAllByText("$15,771.03").length).toBeGreaterThan(0);

    // Donut & category list
    expect(screen.getByRole("img", { name: "Distribución de gastos por categoría" })).toBeInTheDocument();
    expect(screen.getByRole("list", { name: "Lista de categorías" })).toBeInTheDocument();

    // Forecast LineChart with interval band
    expect(
      screen.getByRole("img", { name: "Tendencia de 6 periodos y pronóstico con banda" })
    ).toBeInTheDocument();
    expect(screen.getByTestId("band")).toBeInTheDocument();

    // Top normalized merchants
    expect(screen.getByText("Top comercios normalizados")).toBeInTheDocument();
    expect(screen.getAllByText("Walmart").length).toBeGreaterThan(0);
    expect(screen.getByText("WALMART SUPERCENTER")).toBeInTheDocument();

    // Upcoming calendar + lowest margin day marked
    expect(screen.getByText("Próximos cargos y saldo proyectado")).toBeInTheDocument();
    const lowestBox = screen.getByTestId("lowest-margin-day");
    expect(within(lowestBox).getByText("Día de menor margen")).toBeInTheDocument();
    expect(within(lowestBox).getByText("14 dic 2026")).toBeInTheDocument();
    expect(within(lowestBox).getByText("$87,007.39")).toBeInTheDocument();

    // Anomalies & Habits cards with Explain
    expect(screen.getByText("Anomalías detectadas")).toBeInTheDocument();
    expect(screen.getByText(/recibo de luz de noviembre/i)).toBeInTheDocument();
    expect(screen.getByText("Cambios de hábito")).toBeInTheDocument();
    expect(screen.getByText(/Desde agosto pagas/i)).toBeInTheDocument();

    // TraceLink badges present
    expect(screen.getAllByText(/\[\d+ mov\.\]/).length).toBeGreaterThan(3);
  });

  it("recalculates when the global period changes", async () => {
    const client = makeClient();
    const summarySpy = vi.spyOn(client, "moneySummary");

    render(<DineroScreen v2={client} />);

    // Initial period: Nov 2026 ($30,100.00 income)
    expect(await screen.findAllByText("$30,100.00")).not.toHaveLength(0);
    expect(summarySpy).toHaveBeenCalledWith({ kind: "month", ref: "2026-11" });

    // Switch global period to Oct 2026 ($25,000.00 income, $13,444.59 expenses)
    act(() => {
      usePeriodStore.getState().setPeriod({ kind: "month", ref: "2026-10" });
    });

    await waitFor(() => {
      expect(summarySpy).toHaveBeenCalledWith({ kind: "month", ref: "2026-10" });
    });
    expect(await screen.findAllByText("$13,444.59")).not.toHaveLength(0);
    expect(screen.getAllByText("$25,000.00").length).toBeGreaterThan(0);
  });

  it("allows inline category correction with 'Aplicar a este comercio' and shows 'Bond aprendió' toast", async () => {
    const client = makeClient();
    const setCategorySpy = vi.spyOn(client, "setCategory");

    render(<DineroScreen v2={client} />);

    // Open inline editor for "Comida"
    const editBtn = await screen.findByRole("button", {
      name: "Corregir categoría Comida",
    });
    fireEvent.click(editBtn);

    const editor = screen.getByTestId("category-editor-Comida");
    const categorySelect = within(editor).getByLabelText("Nueva categoría") as HTMLSelectElement;
    fireEvent.change(categorySelect, { target: { value: "Súper" } });

    const applyCheckbox = within(editor).getByRole("checkbox") as HTMLInputElement;
    expect(applyCheckbox.checked).toBe(true);
    expect(within(editor).getByText(/Aplicar a este comercio/i)).toBeInTheDocument();

    fireEvent.click(within(editor).getByRole("button", { name: "Guardar cambio" }));

    await waitFor(() => {
      expect(setCategorySpy).toHaveBeenCalledTimes(1);
    });
    expect(setCategorySpy.mock.calls[0]?.[1]).toBe("Súper");

    // Toast "Bond aprendió" appears
    expect(await screen.findByText("Bond aprendió")).toBeInTheDocument();
  });

  it("renders loading state with AgentPresence while fetching", () => {
    const client = makeClient();
    const pending = () => new Promise<never>(() => {});
    vi.spyOn(client, "moneySummary").mockImplementation(pending);
    vi.spyOn(client, "moneyTrend").mockImplementation(pending);
    vi.spyOn(client, "moneyForecast").mockImplementation(pending);
    vi.spyOn(client, "moneyUpcoming").mockImplementation(pending);
    vi.spyOn(client, "moneyAnomalies").mockImplementation(pending);
    vi.spyOn(client, "moneyHabits").mockImplementation(pending);
    vi.spyOn(client, "moneySources").mockImplementation(pending);

    render(<DineroScreen v2={client} />);

    expect(screen.getByRole("status")).toBeInTheDocument();
    expect(screen.getByText("Analizando tus movimientos…")).toBeInTheDocument();
  });

  it("renders error state with retry and recovers on retry", async () => {
    const client = makeClient();
    const summarySpy = vi
      .spyOn(client, "moneySummary")
      .mockRejectedValueOnce(new BondApiError("Falla temporal del servidor.", 500, "internal_server_error"));

    render(<DineroScreen v2={client} />);

    expect(
      await screen.findByText("No pudimos cargar tu resumen de dinero")
    ).toBeInTheDocument();
    expect(screen.getByText("Falla temporal del servidor.")).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: "Reintentar" }));

    await waitFor(() => {
      expect(summarySpy).toHaveBeenCalledTimes(2);
    });
    expect(await screen.findAllByText("$30,100.00")).not.toHaveLength(0);
  });

  it("renders useful empty state when period has no data (404 no_data)", async () => {
    const client = makeClient();
    usePeriodStore.getState().setPeriod({ kind: "month", ref: "2025-01" });

    render(<DineroScreen v2={client} />);

    expect(await screen.findByText("Sin movimientos en Ene 2025")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Ir a Fuentes" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Ver noviembre 2026" })).toBeInTheDocument();
  });

  it("renders Fuentes tab (#/dinero/fuentes) with sources list, watched folder status, and Dropzone upload", async () => {
    window.location.hash = "#/dinero/fuentes";
    const client = makeClient();
    const onUploadFiles = vi.fn().mockResolvedValue(undefined);

    render(<DineroScreen v2={client} onUploadFiles={onUploadFiles} />);

    // Loaded statements table
    expect(await screen.findByText("2026-11.csv")).toBeInTheDocument();
    expect(screen.getAllByText("Banco Ficticio").length).toBeGreaterThan(0);

    // Watched folder status
    expect(screen.getByText("Vigilancia activa")).toBeInTheDocument();
    expect(screen.getByTestId("watch-dir-path")).toHaveTextContent("./bandeja");

    // Upload via Dropzone input
    const fileInput = screen.getByLabelText(
      "Seleccionar archivos de estado de cuenta (.csv, .pdf)"
    ) as HTMLInputElement;
    const csvFile = new File(["fecha,monto\n2026-12-01,100.00\n"], "2026-12.csv", {
      type: "text/csv",
    });

    fireEvent.change(fileInput, { target: { files: [csvFile] } });

    await waitFor(() => {
      expect(onUploadFiles).toHaveBeenCalledWith([csvFile]);
    });
    expect(await screen.findByText("Archivos cargados")).toBeInTheDocument();
  });
});
