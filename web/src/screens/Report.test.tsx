import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import {
  createMockClient,
  createMockReport,
  type BondClient,
  type Report as ReportData,
} from "../api";
import type { EvidenceTransaction } from "../components/LeakCard";
import { formatMoney } from "../components/ui";
import { createRunStore } from "../store/run";
import { Report } from "./Report";

const THREE_LEAK_REPORT: ReportData = {
  run_id: "run-report-test-001",
  period_start: "2026-06-01",
  period_end: "2026-11-30",
  transactions_count: 147,
  total_monthly: "1612.00",
  total_annual: "13855.00",
  leaks: [
    {
      id: "leak-sportsworld",
      kind: "ghost_subscription",
      merchant: "Sports World",
      monthly_amount: "1099.00",
      annual_amount: "13188.00",
      confidence: 0.9,
      evidence: ["tx-sw-09", "tx-sw-10"],
      summary:
        "Cargo mensual fijo de $1,099.00 MXN en Sports World durante 6 meses consecutivos.",
      details: { months: 6, category: "gym" },
    },
    {
      id: "leak-telcel",
      kind: "duplicate_charge",
      merchant: "Telcel",
      monthly_amount: "499.00",
      annual_amount: "499.00",
      confidence: 0.95,
      evidence: ["tx-tc-10a", "tx-tc-10b"],
      summary:
        "Dos cargos idénticos de Telcel por $499.00 MXN el 20 de octubre de 2026.",
      details: { date: "2026-10-20", occurrences: 2 },
    },
    {
      id: "leak-spotify",
      kind: "price_increase",
      merchant: "Spotify",
      monthly_amount: "14.00",
      annual_amount: "168.00",
      confidence: 0.85,
      evidence: ["tx-sp-09", "tx-sp-10"],
      summary:
        "Spotify subió de $115.00 a $129.00 MXN (+12.2%) desde septiembre de 2026.",
      details: { old_price: "115.00", new_price: "129.00", since: "2026-09-05" },
    },
  ],
};

const SAMPLE_TRANSACTIONS: EvidenceTransaction[] = [
  {
    id: "tx-sw-09",
    date: "2026-09-03",
    description: "PAGO TARJETA [TARJETA] SPORTS WORLD MENSUALIDAD",
    amount: "1099.00",
    currency: "MXN",
  },
  {
    id: "tx-sw-10",
    date: "2026-10-03",
    description: "PAGO TARJETA [TARJETA] SPORTS WORLD MENSUALIDAD",
    amount: "1099.00",
    currency: "MXN",
  },
  {
    id: "tx-tc-10a",
    date: "2026-10-20",
    description: "CARGO TELCEL [TEL] FACTURA OCTUBRE REF 101",
    amount: "499.00",
    currency: "MXN",
  },
  {
    id: "tx-tc-10b",
    date: "2026-10-20",
    description: "CARGO TELCEL [TEL] FACTURA OCTUBRE REF 102",
    amount: "499.00",
    currency: "MXN",
  },
  {
    id: "tx-sp-09",
    date: "2026-09-05",
    description: "SPOTIFY MEXICO CARGO RECURRENTE [TARJETA]",
    amount: "129.00",
    currency: "MXN",
  },
  {
    id: "tx-sp-10",
    date: "2026-10-05",
    description: "SPOTIFY MEXICO CARGO RECURRENTE [TARJETA]",
    amount: "129.00",
    currency: "MXN",
  },
];

function createStoreWithReport(report: ReportData) {
  const base = createMockClient({ eventIntervalMs: 5000 });
  const client: BondClient = {
    ...base,
    getReport: vi.fn().mockResolvedValue(report),
    subscribeEvents: vi.fn(() => () => {}),
  };
  const store = createRunStore(client);
  store.setState({
    step: "report",
    runId: report.run_id,
    status: "completed",
    report,
  });
  return { store, client };
}

describe("Report screen", () => {
  it("renders 3 leak cards, exact annual and monthly totals, period subtitle, and expands evidence", () => {
    const { store } = createStoreWithReport(THREE_LEAK_REPORT);

    render(<Report useStore={store} transactions={SAMPLE_TRANSACTIONS} />);

    // Header & period subtitle
    expect(
      screen.getByRole("heading", { name: "Reporte de fugas" })
    ).toBeInTheDocument();
    expect(
      screen.getByText(/Periodo analizado: 1 jun 2026 – 30 nov 2026/i)
    ).toBeInTheDocument();
    expect(screen.getByText(/147 movimientos revisados/i)).toBeInTheDocument();

    // Annual & monthly totals
    expect(screen.getByTestId("report-total-annual")).toHaveTextContent(
      `${formatMoney("13855.00")}/año`
    );
    expect(screen.getByTestId("report-total-monthly")).toHaveTextContent(
      `${formatMoney("1612.00")}/mes`
    );
    expect(screen.getByText("3 fugas detectadas")).toBeInTheDocument();

    // Exactly 3 leak cards
    const cards = screen.getAllByRole("article");
    expect(cards).toHaveLength(3);

    // Check first card content: badge, merchant, amounts, confidence bar, summary
    const swCard = screen.getByTestId("leak-card-leak-sportsworld");
    expect(within(swCard).getByText("Suscripción fantasma")).toBeInTheDocument();
    expect(within(swCard).getByText("Sports World")).toBeInTheDocument();
    expect(swCard).toHaveTextContent(`${formatMoney("1099.00")}/mes`);
    expect(swCard).toHaveTextContent(`${formatMoney("13188.00")}/año`);
    expect(within(swCard).getByRole("progressbar")).toHaveAttribute(
      "aria-valuenow",
      "90"
    );
    expect(
      within(swCard).getByText(/Cargo mensual fijo de \$1,099\.00 MXN/i)
    ).toBeInTheDocument();

    // Evidence is collapsed initially
    expect(
      within(swCard).queryByText(/PAGO TARJETA \[TARJETA\] SPORTS WORLD/i)
    ).not.toBeInTheDocument();

    // Expand evidence on Telcel duplicate charge card
    const telcelCard = screen.getByTestId("leak-card-leak-telcel");
    const toggleBtn = within(telcelCard).getByRole("button", {
      name: "Ver evidencia",
    });
    expect(toggleBtn).toHaveAttribute("aria-expanded", "false");

    fireEvent.click(toggleBtn);

    expect(toggleBtn).toHaveAttribute("aria-expanded", "true");
    expect(toggleBtn).toHaveTextContent("Ocultar evidencia");

    const evidenceList = within(telcelCard).getByRole("list", {
      name: /Evidencia de Telcel/i,
    });
    const rows = within(evidenceList).getAllByRole("listitem");
    expect(rows).toHaveLength(2);
    expect(rows[0]).toHaveTextContent("20 oct 2026");
    expect(rows[0]).toHaveTextContent(
      "CARGO TELCEL [TEL] FACTURA OCTUBRE REF 101"
    );
    expect(rows[0]).toHaveTextContent(formatMoney("499.00"));

    // Collapse evidence again
    fireEvent.click(toggleBtn);
    expect(toggleBtn).toHaveAttribute("aria-expanded", "false");
    expect(
      within(telcelCard).queryByRole("list", { name: /Evidencia de Telcel/i })
    ).not.toBeInTheDocument();
  });

  it("works directly with createMockReport from the mock client and renders fallback evidence rows", async () => {
    const mockReport = createMockReport("run-demo-001");
    const base = createMockClient({ eventIntervalMs: 5000 });
    const client: BondClient = {
      ...base,
      subscribeEvents: vi.fn(() => () => {}),
    };
    const store = createRunStore(client);
    store.setState({
      step: "report",
      runId: "run-demo-001",
      status: "completed",
      report: null,
    });

    render(<Report useStore={store} />);

    await waitFor(() => {
      expect(screen.getAllByRole("article")).toHaveLength(
        mockReport.leaks.length
      );
    });

    expect(screen.getByTestId("report-total-annual")).toHaveTextContent(
      `${formatMoney(mockReport.total_annual)}/año`
    );
    expect(screen.getByTestId("report-total-monthly")).toHaveTextContent(
      `${formatMoney(mockReport.total_monthly)}/mes`
    );

    // Expanding evidence without explicit transactions still shows every evidence ID cleanly
    const telcelCard = screen.getByTestId("leak-card-leak-telcel");
    fireEvent.click(
      within(telcelCard).getByRole("button", { name: "Ver evidencia" })
    );
    expect(within(telcelCard).getByText(/tx-tc-10a/)).toBeInTheDocument();
    expect(within(telcelCard).getByText(/tx-tc-10b/)).toBeInTheDocument();
  });

  it("displays a note when a leak is superseded_by another leak", () => {
    const supersededReport: ReportData = {
      run_id: "run-superseded",
      period_start: "2026-06-01",
      period_end: "2026-11-30",
      transactions_count: 80,
      total_monthly: "129.00",
      total_annual: "1548.00",
      leaks: [
        {
          id: "leak-spotify-ghost",
          kind: "ghost_subscription",
          merchant: "Spotify",
          monthly_amount: "129.00",
          annual_amount: "1548.00",
          confidence: 0.9,
          evidence: ["tx-sp-09", "tx-sp-10"],
          summary: "Suscripción recurrente de Spotify por $129.00 MXN/mes.",
          details: {},
        },
        {
          id: "leak-spotify-inc",
          kind: "price_increase",
          merchant: "Spotify",
          monthly_amount: "14.00",
          annual_amount: "168.00",
          confidence: 0.85,
          evidence: ["tx-sp-09", "tx-sp-10"],
          summary: "Spotify subió de $115.00 a $129.00 MXN.",
          details: { superseded_by: "leak-spotify-ghost" },
        },
      ],
    };

    const { store } = createStoreWithReport(supersededReport);
    render(<Report useStore={store} />);

    const incCard = screen.getByTestId("leak-card-leak-spotify-inc");
    const note = within(incCard).getByRole("note");
    expect(note).toHaveTextContent(/Suscripción fantasma/i);
    expect(note).toHaveTextContent(/no se suma dos veces al total/i);
  });

  it("renders a friendly empty state when no leaks were detected", () => {
    const emptyReport: ReportData = {
      run_id: "run-empty",
      period_start: "2026-06-01",
      period_end: "2026-11-30",
      transactions_count: 95,
      total_monthly: "0.00",
      total_annual: "0.00",
      leaks: [],
    };

    const { store } = createStoreWithReport(emptyReport);
    render(<Report useStore={store} />);

    expect(
      screen.getByText(/¡Buenas noticias! No detectamos fugas/i)
    ).toBeInTheDocument();
    expect(screen.queryAllByRole("article")).toHaveLength(0);
    expect(
      screen.getByRole("button", { name: "Ver acciones" })
    ).toBeInTheDocument();
  });

  it("navigates to actions step and notifies onViewActions when clicking 'Ver acciones'", () => {
    const { store } = createStoreWithReport(THREE_LEAK_REPORT);
    const onViewActions = vi.fn();

    render(<Report useStore={store} onViewActions={onViewActions} />);

    fireEvent.click(screen.getByRole("button", { name: "Ver acciones" }));

    expect(store.getState().step).toBe("actions");
    expect(onViewActions).toHaveBeenCalledTimes(1);
  });
});
