import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import type { AskStep, Explain as ExplainData, Transaction } from "../../api/v2";
import { AgentSteps, Explain, TraceLink } from ".";

const sampleExplain: ExplainData = {
  short: "Sumé 5 cargos de Comida de octubre y noviembre.",
  detail:
    "Tomé los cargos con categoría Comida (corregida o del clasificador) del 1 de octubre al 30 de noviembre de 2026.",
  method: "Interpreté la pregunta con reglas (intención + categoría + periodo) y sumé los movimientos.",
  trace: [
    {
      step: 1,
      tool: "consultor.parse",
      input: { chained: false },
      output_summary: "intent=spend_total categoría=Comida periodo=2026-Q4",
      ms: 3,
    },
    {
      step: 2,
      tool: "workspace.query",
      input: { category: "Comida", period: "quarter:2026-Q4" },
      output_summary: "5 movimientos",
      ms: 6,
    },
    {
      step: 3,
      tool: "consultor.compose",
      input: {},
      output_summary: "4 bloques",
      ms: 2,
    },
  ],
};

const sampleTransactions: Transaction[] = [
  {
    id: "tx-1",
    date: "2026-10-06",
    amount: "85.50",
    currency: "MXN",
    description: "OXXO REFORMA",
    merchant: "OXXO",
    category: "Comida",
    source: "2026-10.csv",
    raw_hash: "h1",
  },
  {
    id: "tx-2",
    date: "2026-11-14",
    amount: "120.00",
    currency: "MXN",
    description: "TAQUERIA EL PASO",
    merchant: "Taquería El Paso",
    category: "Comida",
    source: "2026-11.csv",
    raw_hash: "h2",
  },
];

describe("Explain", () => {
  it("keeps the short line always visible and expands detail and trace in 3 levels", () => {
    render(<Explain explain={sampleExplain} />);

    // Level 1 visible, level 2 hidden
    expect(screen.getByText(sampleExplain.short)).toBeInTheDocument();
    expect(screen.queryByText(sampleExplain.detail)).not.toBeInTheDocument();

    const toggle = screen.getByRole("button", { name: /¿Cómo lo calculé\?/i });
    expect(toggle).toHaveAttribute("aria-expanded", "false");

    // Open Level 2
    fireEvent.click(toggle);
    expect(toggle).toHaveAttribute("aria-expanded", "true");
    expect(screen.getByText(sampleExplain.detail)).toBeInTheDocument();
    expect(screen.getByText(sampleExplain.method)).toBeInTheDocument();
    expect(screen.getByText("3 pasos · 11 ms")).toBeInTheDocument();

    // Level 3 hidden until "Ver traza" is clicked
    expect(screen.queryByRole("list", { name: "Pasos de la traza" })).not.toBeInTheDocument();
    const traceBtn = screen.getByRole("button", { name: "Ver traza" });
    fireEvent.click(traceBtn);

    // Level 3 shows steps (tool, input, output, ms) and CodePanel with traza.json
    const stepList = screen.getByRole("list", { name: "Pasos de la traza" });
    expect(within(stepList).getByText("consultor.parse")).toBeInTheDocument();
    expect(within(stepList).getByText("workspace.query")).toBeInTheDocument();
    expect(within(stepList).getByText("5 movimientos")).toBeInTheDocument();
    expect(within(stepList).getByText("6 ms")).toBeInTheDocument();
    expect(
      within(stepList).getByText('entrada: {"category":"Comida","period":"quarter:2026-Q4"}')
    ).toBeInTheDocument();

    const codePanel = screen.getByRole("region", { name: /Panel de código: Traza técnica/i });
    expect(within(codePanel).getByRole("tab", { name: /traza\.json/i })).toBeInTheDocument();
    expect(codePanel.textContent).toContain('"workspace.query"');
    expect(codePanel.textContent).toContain('"total_ms": 11');

    // Toggle trace off
    fireEvent.click(screen.getByRole("button", { name: "Ocultar traza" }));
    expect(screen.queryByRole("list", { name: "Pasos de la traza" })).not.toBeInTheDocument();
  });

  it("handles empty trace arrays and missing explain gracefully", () => {
    const { rerender } = render(
      <Explain explain={{ ...sampleExplain, trace: [] }} defaultOpen />
    );
    expect(screen.getByText(/Sin pasos técnicos registrados/i)).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Ver traza" })).not.toBeInTheDocument();

    rerender(<Explain explain={null} />);
    expect(screen.getByText(/Sin explicación disponible/i)).toBeInTheDocument();
  });
});

describe("TraceLink", () => {
  it("wraps a figure with [N mov.] and shows fixture transactions in a popover", () => {
    render(<TraceLink txRefs={["t10-06", "t10-26", "t10-06"]}>$186.13</TraceLink>);

    const trigger = screen.getByRole("button", { name: "Ver 2 movimientos de respaldo" });
    expect(trigger).toHaveTextContent("$186.13");
    expect(trigger).toHaveTextContent("[2 mov.]");

    fireEvent.click(trigger);
    const dialog = screen.getByRole("dialog", { name: /¿De dónde sale\?/i });
    expect(within(dialog).getByText("2 movimientos")).toBeInTheDocument();
    expect(within(dialog).getAllByText("OXXO").length).toBeGreaterThanOrEqual(2);
    expect(within(dialog).getByText("Total respaldado")).toBeInTheDocument();

    // Closes on Escape
    fireEvent.keyDown(document, { key: "Escape" });
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
  });

  it("uses explicit transactions prop, handles missing IDs, and expands with Ver todos", () => {
    render(
      <TraceLink
        txRefs={["tx-1", "tx-2", "tx-unknown"]}
        transactions={sampleTransactions}
        maxVisible={2}
      >
        $205.50
      </TraceLink>
    );

    fireEvent.click(screen.getByRole("button", { name: "Ver 3 movimientos de respaldo" }));
    const dialog = screen.getByRole("dialog");
    expect(within(dialog).getByText("OXXO")).toBeInTheDocument();
    expect(within(dialog).getByText("Taquería El Paso")).toBeInTheDocument();
    expect(within(dialog).queryByText("tx-unknown")).not.toBeInTheDocument();

    fireEvent.click(within(dialog).getByRole("button", { name: "Ver todos (3)" }));
    expect(within(dialog).getByText("tx-unknown")).toBeInTheDocument();
    expect(within(dialog).getByText("Referencia de movimiento")).toBeInTheDocument();
  });

  it("supports async resolveTransactions with error and retry states", async () => {
    const resolver = vi
      .fn<(ids: readonly string[]) => Promise<readonly Transaction[]>>()
      .mockRejectedValueOnce(new Error("Sin conexión local"))
      .mockResolvedValueOnce(sampleTransactions);

    render(
      <TraceLink txRefs={["tx-1", "tx-2"]} resolveTransactions={resolver}>
        $205.50
      </TraceLink>
    );

    fireEvent.click(screen.getByRole("button", { name: "Ver 2 movimientos de respaldo" }));

    await waitFor(() => {
      expect(screen.getByRole("alert")).toHaveTextContent("Sin conexión local");
    });

    fireEvent.click(screen.getByRole("button", { name: "Reintentar" }));
    await waitFor(() => {
      expect(screen.getByText("Taquería El Paso")).toBeInTheDocument();
    });
    expect(resolver).toHaveBeenCalledTimes(2);
  });

  it("renders plain children or null when txRefs is empty", () => {
    const { container, rerender } = render(<TraceLink txRefs={[]}>$0.00</TraceLink>);
    expect(screen.queryByRole("button")).not.toBeInTheDocument();
    expect(container.textContent).toBe("$0.00");

    rerender(<TraceLink txRefs={[]} />);
    expect(container.firstChild).toBeNull();
  });
});

describe("AgentSteps", () => {
  const sseSteps: AskStep[] = [
    {
      agent: "consultor",
      tool: "consultor.parse",
      summary: "Entendí: gasto en Comida · 4.º trimestre 2026",
    },
    {
      agent: "consultor",
      tool: "workspace.query",
      summary: "Revisé 5 movimientos",
    },
  ];

  it("renders live streaming state with AgentPresence working and marks last step active", () => {
    const { rerender } = render(<AgentSteps steps={[]} live />);

    const status = screen.getByRole("status");
    expect(status).toHaveAttribute("data-state", "working");
    expect(status).toHaveTextContent("Consultor");
    expect(status).toHaveTextContent("Analizando tu pregunta…");

    rerender(<AgentSteps steps={sseSteps} live />);
    const items = screen.getAllByRole("listitem");
    expect(items).toHaveLength(2);
    expect(items[0]).toHaveAttribute("data-step-status", "done");
    expect(items[1]).toHaveAttribute("data-step-status", "working");
    expect(screen.getByText("workspace.query")).toBeInTheDocument();
  });

  it("transitions to done when live becomes false and supports collapsing", () => {
    render(<AgentSteps steps={sseSteps} live={false} collapsible />);

    const status = screen.getByRole("status");
    expect(status).toHaveAttribute("data-state", "done");
    expect(status).toHaveTextContent("2 pasos completados");

    const collapseBtn = screen.getByRole("button", { name: "Ocultar pasos" });
    fireEvent.click(collapseBtn);
    expect(screen.queryByRole("list", { name: "Lista de pasos del agente" })).not.toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: "Ver pasos" }));
    expect(screen.getByRole("list", { name: "Lista de pasos del agente" })).toBeInTheDocument();
  });

  it("renders idle empty state and error state with retry button", () => {
    const onRetry = vi.fn();
    const { rerender } = render(<AgentSteps steps={[]} live={false} />);
    expect(screen.getByRole("status")).toHaveAttribute("data-state", "idle");
    expect(screen.getByText("Sin pasos en ejecución.")).toBeInTheDocument();

    rerender(
      <AgentSteps
        steps={sseSteps}
        live={false}
        error="Se cortó la conexión del Consultor."
        onRetry={onRetry}
      />
    );
    expect(screen.getByRole("status")).toHaveAttribute("data-state", "error");
    expect(screen.getByText("Se cortó la conexión del Consultor.")).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: "Reintentar" }));
    expect(onRetry).toHaveBeenCalledTimes(1);
  });
});
