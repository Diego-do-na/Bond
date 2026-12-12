import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { createV2MockClient, type BondV2Client } from "../../api/v2";
import { FugasScreen } from "./FugasScreen";

function makeClient() {
  return createV2MockClient({ latencyMs: 0, stepIntervalMs: 0 });
}

beforeEach(() => {
  window.location.hash = "#/fugas";
  window.localStorage.clear();
});

afterEach(() => {
  cleanup();
  vi.restoreAllMocks();
});

describe("FugasScreen", () => {
  it("shows loading state with AgentPresence before data resolves", async () => {
    let resolveOverview!: (v: Awaited<ReturnType<BondV2Client["overview"]>>) => void;
    const base = makeClient();
    const v2: BondV2Client = {
      ...base,
      overview: () =>
        new Promise((resolve) => {
          resolveOverview = resolve;
        }),
    };

    render(<FugasScreen v2={v2} />);
    expect(screen.getByRole("status")).toHaveTextContent(/Auditor revisando fugas/i);

    const ov = await base.overview();
    resolveOverview(ov);

    await waitFor(() => {
      expect(screen.getByText("Ahorro detectado")).toBeInTheDocument();
    });
  });

  it("shows error state with retry and recovers when retry succeeds", async () => {
    const base = makeClient();
    let fail = true;
    const v2: BondV2Client = {
      ...base,
      listLeaks: (filters) => {
        if (fail) {
          return Promise.reject(new Error("Servidor no disponible"));
        }
        return base.listLeaks(filters);
      },
    };

    render(<FugasScreen v2={v2} />);

    const alert = await screen.findByRole("alert");
    expect(alert).toHaveTextContent("No pudimos cargar tus fugas");
    expect(alert).toHaveTextContent("Servidor no disponible");

    fail = false;
    fireEvent.click(screen.getByRole("button", { name: "Reintentar" }));

    await waitFor(() => {
      expect(screen.getByText("Duolingo")).toBeInTheDocument();
    });
  });

  it("shows useful global empty state when there are no leaks", async () => {
    const base = makeClient();
    const v2: BondV2Client = {
      ...base,
      listLeaks: async () => ({ items: [], counts: {} }),
      overview: async () => ({
        period: { kind: "month", ref: "2026-11" },
        detected_annual: "0.00",
        detected_monthly: "0.00",
        confirmed_annual: "0.00",
        achieved_annual: "0.00",
        leaks_open: 0,
        actions_pending: 0,
        next_avoidable: null,
      }),
    };

    render(<FugasScreen v2={v2} />);

    expect(
      await screen.findByText("No detectamos fugas todavía")
    ).toBeInTheDocument();
    const cta = screen.getByRole("button", { name: "Ir a Fuentes" });
    fireEvent.click(cta);
    expect(window.location.hash).toBe("#/dinero/fuentes");
  });

  it("renders KPI row with verified savings Explain, 4 status tabs, and dense table", async () => {
    const v2 = makeClient();
    render(<FugasScreen v2={v2} />);

    expect(await screen.findByText("Ahorro detectado")).toBeInTheDocument();
    expect(screen.getByText("Ahorro confirmado")).toBeInTheDocument();
    expect(screen.getByText("Ahorro conseguido (verificado)")).toBeInTheDocument();

    // Expand Explain on verified savings KPI
    const explainBtn = screen.getByRole("button", {
      name: /¿Cómo calculé el ahorro verificado\?/i,
    });
    expect(explainBtn).toHaveTextContent(/Telcel/);
    fireEvent.click(explainBtn);
    expect(screen.getByText(/Suma anual de fugas en estado resolved_verified/i)).toBeInTheDocument();

    // Verify all 4 tabs and their fixture counts (6 pending, 2 sent, 2 resolved, 1 ignored)
    const tablist = screen.getByRole("tablist", { name: "Estados de fugas" });
    expect(within(tablist).getByRole("tab", { name: /Por aprobar\s*6/ })).toHaveAttribute(
      "aria-selected",
      "true"
    );
    expect(within(tablist).getByRole("tab", { name: /Enviadas\s*2/ })).toBeInTheDocument();
    expect(within(tablist).getByRole("tab", { name: /Resueltas\s*2/ })).toBeInTheDocument();
    expect(within(tablist).getByRole("tab", { name: /Ignoradas\s*1/ })).toBeInTheDocument();

    // Dense table displays ID mono, merchant, badge, short decision, monthly, annual, confidence, action
    const table = screen.getByRole("table");
    expect(within(table).getByText("LK-009")).toBeInTheDocument();
    expect(within(table).getByText("Duolingo")).toBeInTheDocument();
    expect(within(table).getByText("Prueba convertida")).toBeInTheDocument();
    expect(
      within(table).getByText("Una prueba de $10.00 se volvió un cargo de $229.00 al mes.")
    ).toBeInTheDocument();
    expect(within(table).getByText("87%")).toBeInTheDocument();
  });

  it("filters by all 7 leak kinds (including the 3 new v2 kinds) and toggles sort order", async () => {
    const v2 = makeClient();
    const listSpy = vi.spyOn(v2, "listLeaks");

    render(<FugasScreen v2={v2} />);
    await screen.findByText("Duolingo");

    const select = screen.getByLabelText("Filtrar por tipo de fuga");
    // Confirm the 3 new v2 kinds exist as filter options
    expect(within(select).getByRole("option", { name: "Prueba convertida" })).toBeInTheDocument();
    expect(within(select).getByRole("option", { name: "Comisión FX" })).toBeInTheDocument();
    expect(within(select).getByRole("option", { name: "Servicio duplicado" })).toBeInTheDocument();

    // Filter by fx_fee (new v2 kind)
    fireEvent.change(select, { target: { value: "fx_fee" } });
    await waitFor(() => {
      expect(screen.getByText("LK-010")).toBeInTheDocument();
      expect(screen.queryByText("LK-009")).not.toBeInTheDocument();
    });

    // Clear filter and switch to "Más fácil primero"
    fireEvent.change(select, { target: { value: "" } });
    await screen.findByText("LK-009");

    const easyBtn = screen.getByRole("button", { name: "Más fácil primero" });
    fireEvent.click(easyBtn);

    await waitFor(() => {
      expect(easyBtn).toHaveAttribute("aria-pressed", "true");
      expect(listSpy).toHaveBeenLastCalledWith({ kind: undefined, sort: "easy" });
    });

    // First row in Por aprobar sorted by ease should be ease=1 (Duolingo $2,748/yr)
    const rows = within(screen.getByRole("table")).getAllByRole("row").slice(1);
    expect(rows[0]).toHaveTextContent("LK-009");
  });

  it("opens Drawer on #/fugas/:id with Timeline, Explain, calibrated confidence, email preview and confirm_token send flow", async () => {
    const v2 = makeClient();
    render(<FugasScreen v2={v2} />);

    await screen.findByText("Duolingo");

    // Click row for LK-009 (Duolingo)
    fireEvent.click(screen.getByText("Duolingo"));
    expect(window.location.hash).toBe("#/fugas/LK-009");

    const dialog = await screen.findByRole("dialog");
    expect(within(dialog).getByText("LK-009")).toBeInTheDocument();
    expect(within(dialog).getByText("Línea de tiempo de cargos")).toBeInTheDocument();
    expect(within(dialog).getByText("Confianza calibrada")).toBeInTheDocument();
    expect(within(dialog).getByText(/Detector: 90% · Calibrada: 87%/)).toBeInTheDocument();
    expect(within(dialog).getByText("¿Cómo lo detectó Bond?")).toBeInTheDocument();

    // Ghost/free_trial leak should NOT show formal PROFECO/bank claim
    expect(within(dialog).queryByText(/Reclamo formal/i)).not.toBeInTheDocument();

    // Fill email profile fields and check live preview update
    fireEvent.change(within(dialog).getByLabelText("Tu nombre"), {
      target: { value: "María Pérez" },
    });
    fireEvent.change(within(dialog).getByLabelText("Tu correo"), {
      target: { value: "maria@ejemplo.com" },
    });
    fireEvent.change(within(dialog).getByLabelText("Últimos 4 dígitos"), {
      target: { value: "9182" },
    });

    const preview = within(dialog).getByLabelText("Borrador de correo");
    expect(preview).toHaveTextContent("María Pérez");
    expect(preview).toHaveTextContent("maria@ejemplo.com");
    expect(preview).toHaveTextContent("9182");

    // 2-step confirm_token flow: Enviar correo -> Confirmar envío
    fireEvent.click(within(dialog).getByRole("button", { name: "Enviar correo" }));
    expect(
      within(dialog).getByText(/Confirmar envío con token de seguridad/i)
    ).toBeInTheDocument();
    expect(within(dialog).getByText(/confirm_token:/i)).toBeInTheDocument();

    fireEvent.click(within(dialog).getByRole("button", { name: "Confirmar envío" }));

    // Success toast appears and LK-009 moves from Por aprobar (6->5) to Enviadas (2->3)
    await waitFor(() => {
      expect(screen.getByText("Correo enviado para Duolingo")).toBeInTheDocument();
    });

    const tablist = screen.getByRole("tablist", { name: "Estados de fugas" });
    expect(within(tablist).getByRole("tab", { name: /Por aprobar\s*5/ })).toBeInTheDocument();
    expect(within(tablist).getByRole("tab", { name: /Enviadas\s*3/ })).toBeInTheDocument();

    // Close drawer and verify LK-009 is now in Enviadas tab
    fireEvent.click(within(dialog).getByRole("button", { name: "Cerrar detalle de fuga" }));
    expect(window.location.hash).toBe("#/fugas");

    fireEvent.click(within(tablist).getByRole("tab", { name: /Enviadas/ }));
    expect(within(screen.getByRole("table")).getByText("LK-009")).toBeInTheDocument();
  });

  it("renders downloadable formal PROFECO/bank claim when applicable and supports status transitions", async () => {
    const v2 = makeClient();
    const createUrlMock = vi.fn().mockReturnValue("blob:claim-test");
    const revokeUrlMock = vi.fn();
    Object.defineProperty(URL, "createObjectURL", {
      writable: true,
      configurable: true,
      value: createUrlMock,
    });
    Object.defineProperty(URL, "revokeObjectURL", {
      writable: true,
      configurable: true,
      value: revokeUrlMock,
    });
    const clickSpy = vi
      .spyOn(HTMLAnchorElement.prototype, "click")
      .mockImplementation(() => {});

    render(<FugasScreen v2={v2} />);
    await screen.findByText("LK-006");

    // Open LK-006 (avoidable_fee -> Banco / CONDUSEF formal claim)
    fireEvent.click(screen.getByText("LK-006"));
    const dialog = await screen.findByRole("dialog");

    expect(
      within(dialog).getByText("Reclamo formal (Banco / CONDUSEF)")
    ).toBeInTheDocument();
    expect(within(dialog).getByText("Solo borrador local (dry)")).toBeInTheDocument();

    // Download formal claim document
    fireEvent.click(within(dialog).getByRole("button", { name: "Descargar documento" }));
    expect(createUrlMock).toHaveBeenCalledTimes(1);
    expect(clickSpy).toHaveBeenCalledTimes(1);
    expect(await screen.findByText("Reclamo formal descargado")).toBeInTheDocument();

    // Mark as resolved -> moves to Resueltas (2->3)
    fireEvent.click(within(dialog).getByRole("button", { name: "Marcar resuelta" }));
    await waitFor(() => {
      expect(
        screen.getByText("Comisión bancaria marcada como resuelta")
      ).toBeInTheDocument();
    });

    const tablist = screen.getByRole("tablist", { name: "Estados de fugas" });
    expect(within(tablist).getByRole("tab", { name: /Resueltas\s*3/ })).toBeInTheDocument();
  });

  it("supports discarding a leak to Ignoradas and reactivating it back to Por aprobar", async () => {
    const v2 = makeClient();
    render(<FugasScreen v2={v2} />);
    await screen.findByText("LK-002");

    // Open Disney+ (LK-002) and click Descartar
    fireEvent.click(screen.getByText("Disney+"));
    const dialog = await screen.findByRole("dialog");

    fireEvent.click(within(dialog).getByRole("button", { name: "Descartar" }));
    await waitFor(() => {
      expect(screen.getByText("Disney+ ignorada")).toBeInTheDocument();
    });

    const tablist = screen.getByRole("tablist", { name: "Estados de fugas" });
    expect(within(tablist).getByRole("tab", { name: /Ignoradas\s*2/ })).toBeInTheDocument();

    // Reactivate directly from the drawer footer
    fireEvent.click(within(dialog).getByRole("button", { name: "Reactivar fuga" }));
    await waitFor(() => {
      expect(screen.getByText("Disney+ reactivada")).toBeInTheDocument();
    });
    expect(within(tablist).getByRole("tab", { name: /Ignoradas\s*1/ })).toBeInTheDocument();
  });

  it("keeps resolved_verified leaks read-only in the Drawer", async () => {
    const v2 = makeClient();
    window.location.hash = "#/fugas/LK-005";

    render(<FugasScreen v2={v2} />);
    const dialog = await screen.findByRole("dialog");

    expect(within(dialog).getByText("Telcel")).toBeInTheDocument();
    expect(
      within(dialog).getByText(/Ahorro verificado con un estado de cuenta posterior/i)
    ).toBeInTheDocument();
    expect(
      within(dialog).queryByRole("button", { name: "Marcar resuelta" })
    ).not.toBeInTheDocument();
    expect(
      within(dialog).queryByRole("button", { name: "Ignorar fuga" })
    ).not.toBeInTheDocument();
  });
});
