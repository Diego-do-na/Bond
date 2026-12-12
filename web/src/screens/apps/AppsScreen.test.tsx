import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { BondApiError, createV2MockClient, type BondV2Client } from "../../api/v2";
import { AppsScreen } from "./AppsScreen";

function makeClient() {
  return createV2MockClient({ latencyMs: 0, stepIntervalMs: 0 });
}

beforeEach(() => {
  window.location.hash = "#/apps";
  window.localStorage.clear();
});

afterEach(() => {
  cleanup();
  vi.restoreAllMocks();
});

describe("AppsScreen", () => {
  it("shows loading state with AgentPresence before data resolves", async () => {
    let resolveApps!: (v: Awaited<ReturnType<BondV2Client["listApps"]>>) => void;
    const base = makeClient();
    const v2: BondV2Client = {
      ...base,
      listApps: () =>
        new Promise((resolve) => {
          resolveApps = resolve;
        }),
    };

    render(<AppsScreen v2={v2} />);
    expect(screen.getByRole("status")).toHaveTextContent(/Constructor/i);

    const list = await base.listApps();
    resolveApps(list);

    await waitFor(() => {
      expect(screen.getByTestId("apps-gallery")).toBeInTheDocument();
    });
  });

  it("shows error state with retry and recovers when retry succeeds", async () => {
    const base = makeClient();
    let fail = true;
    const v2: BondV2Client = {
      ...base,
      listApps: async () => {
        if (fail) {
          fail = false;
          throw new BondApiError("No se pudo conectar con Bond.", 0, "network_error");
        }
        return base.listApps();
      },
    };

    render(<AppsScreen v2={v2} />);

    await waitFor(() => {
      expect(screen.getByRole("alert")).toHaveTextContent(/No se pudo conectar con Bond/i);
    });

    fireEvent.click(screen.getByRole("button", { name: "Reintentar" }));

    await waitFor(() => {
      expect(screen.getByTestId("apps-gallery")).toBeInTheDocument();
    });
  });

  it("shows useful empty state when the user has no apps yet, keeping the 6-template catalog", async () => {
    const base = makeClient();
    const v2: BondV2Client = {
      ...base,
      listApps: async () => ({ items: [] }),
    };

    render(<AppsScreen v2={v2} />);

    await waitFor(() => {
      expect(screen.getByText("Todavía no tienes apps propias")).toBeInTheDocument();
    });

    const catalog = screen.getByTestId("apps-catalog");
    expect(within(catalog).getAllByRole("article")).toHaveLength(6);
  });

  it("renders gallery with published iframe thumbnails, draft SpecPreview, and publishes a draft", async () => {
    const v2 = makeClient();
    const onPublishApp = vi.fn(async (app) => ({
      url: `http://localhost:8001/a/${app.id}`,
    }));

    render(<AppsScreen v2={v2} onPublishApp={onPublishApp} />);

    await waitFor(() => {
      expect(screen.getByTestId("app-card-app-cotizador")).toBeInTheDocument();
    });

    // Published app renders a live scaled iframe
    const cotizadorCard = screen.getByTestId("app-card-app-cotizador");
    expect(within(cotizadorCard).getByText("Publicada")).toBeInTheDocument();
    expect(within(cotizadorCard).getByTitle("Vista previa de Cotizador")).toBeInTheDocument();

    // Draft app renders SpecPreview and a Publicar button
    const presupuestoCard = screen.getByTestId("app-card-app-presupuesto");
    expect(within(presupuestoCard).getByText("Borrador")).toBeInTheDocument();
    expect(within(presupuestoCard).getByTestId("spec-preview")).toBeInTheDocument();

    fireEvent.click(within(presupuestoCard).getByRole("button", { name: "Publicar" }));

    await waitFor(() => {
      expect(onPublishApp).toHaveBeenCalledTimes(1);
      expect(within(presupuestoCard).getByText("Publicada")).toBeInTheDocument();
    });
    expect(screen.getByText("Presupuesto mensual publicada")).toBeInTheDocument();
  });

  it("renders all 6 templates with honest comparisons and creates a new app on Crear", async () => {
    const v2 = makeClient();
    const spyFromTemplate = vi.spyOn(v2, "appFromTemplate");

    render(<AppsScreen v2={v2} />);

    await waitFor(() => {
      expect(screen.getByTestId("apps-catalog")).toBeInTheDocument();
    });

    const catalog = screen.getByTestId("apps-catalog");
    expect(within(catalog).getByText("Bond puede construir")).toBeInTheDocument();

    const families = [
      "cotizador",
      "inventario",
      "agenda",
      "gastos_compartidos",
      "suscripciones",
      "presupuesto",
    ];
    for (const family of families) {
      const card = within(catalog).getByTestId(`template-card-${family}`);
      expect(within(card).getByText("Cubre")).toBeInTheDocument();
      expect(within(card).getByText("No cubre")).toBeInTheDocument();
      expect(within(card).getByText("$0.00")).toBeInTheDocument();
    }

    // Check honest missing note on Cotizador (no CFDI)
    const cotizadorTpl = within(catalog).getByTestId("template-card-cotizador");
    expect(within(cotizadorTpl).getByText(/CFDI/i)).toBeInTheDocument();

    // Create Inventario from template
    const inventarioTpl = within(catalog).getByTestId("template-card-inventario");
    fireEvent.click(within(inventarioTpl).getByRole("button", { name: "Crear" }));

    await waitFor(() => {
      expect(spyFromTemplate).toHaveBeenCalledWith("inventario");
      expect(screen.getByText("Inventario creada")).toBeInTheDocument();
    });
  });

  it("opens #/apps/:id with embedded app, proposes natural-language diff, discards and applies", async () => {
    window.location.hash = "#/apps/app-cotizador";
    const v2 = makeClient();
    const onEditApp = vi.fn(async (app) => ({
      version: app.version + 1,
      url: app.url,
    }));

    render(<AppsScreen v2={v2} onEditApp={onEditApp} />);

    await waitFor(() => {
      expect(screen.getByTitle("App Cotizador")).toBeInTheDocument();
    });

    // Toggle to SpecPreview structure view and back
    fireEvent.click(screen.getByRole("button", { name: "Estructura" }));
    expect(screen.getByTestId("spec-preview")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "App en vivo" }));
    expect(screen.getByTitle("App Cotizador")).toBeInTheDocument();

    // Natural-language edit -> propose diff v3 -> v4
    const input = screen.getByLabelText("¿Qué quieres cambiar?");
    fireEvent.change(input, { target: { value: "Agrega campo de notas al registro" } });
    fireEvent.click(screen.getByRole("button", { name: "Proponer cambio" }));

    const proposalBox = await screen.findByTestId("edit-proposal-diff");
    expect(proposalBox).toHaveTextContent("Vista previa del cambio: v3 → v4");
    expect(within(proposalBox).getByText(/cotizador\.yaml \(v3 → v4\)/)).toBeInTheDocument();

    // Discard first
    fireEvent.click(within(proposalBox).getByRole("button", { name: "Descartar" }));
    await waitFor(() => {
      expect(screen.queryByTestId("edit-proposal-diff")).not.toBeInTheDocument();
    });
    expect(onEditApp).not.toHaveBeenCalled();

    // Propose again and apply
    fireEvent.click(screen.getByRole("button", { name: "Proponer cambio" }));
    const proposalBox2 = await screen.findByTestId("edit-proposal-diff");
    fireEvent.click(within(proposalBox2).getByRole("button", { name: "Aplicar" }));

    await waitFor(() => {
      expect(onEditApp).toHaveBeenCalledTimes(1);
      expect(screen.getByTestId("edit-applied-banner")).toHaveTextContent("Versión 4 aplicada");
    });

    // Version list now includes v4
    expect(screen.getByTestId("version-item-4")).toBeInTheDocument();
  });

  it("shows version list and compares any two versions in DiffPanel (including v1 -> v3)", async () => {
    window.location.hash = "#/apps/app-cotizador";
    const v2 = makeClient();

    render(<AppsScreen v2={v2} />);

    await waitFor(() => {
      expect(screen.getByTestId("version-item-1")).toBeInTheDocument();
      expect(screen.getByTestId("version-item-2")).toBeInTheDocument();
      expect(screen.getByTestId("version-item-3")).toBeInTheDocument();
    });

    // Default diff is v2 -> v3
    await waitFor(() => {
      expect(screen.getByLabelText("Cambios en cotizador.yaml (v2 → v3)")).toBeInTheDocument();
    });

    // Switch Desde selector to v1 -> compares v1 -> v3
    const fromSelect = screen.getByLabelText("Versión inicial");
    fireEvent.change(fromSelect, { target: { value: "1" } });

    await waitFor(() => {
      expect(screen.getByLabelText("Cambios en cotizador.yaml (v1 → v3)")).toBeInTheDocument();
    });
  });

  it("shows a helpful not-found error state when #/apps/:id does not exist", async () => {
    window.location.hash = "#/apps/app-inexistente";
    const v2 = makeClient();

    render(<AppsScreen v2={v2} />);

    await waitFor(() => {
      expect(screen.getByRole("alert")).toHaveTextContent(/No encontramos esa app/i);
    });

    fireEvent.click(screen.getByRole("button", { name: "Volver a la galería" }));
    expect(window.location.hash).toBe("#/apps");
  });
});
