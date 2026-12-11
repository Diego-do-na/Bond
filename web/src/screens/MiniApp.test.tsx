import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import {
  createMockActions,
  createMockClient,
  createMockMiniAppSpec,
  type BondClient,
} from "../api";
import { createRunStore } from "../store/run";
import { encodeQrMatrix, MiniApp } from "./MiniApp";

function createStoreWithSpec() {
  const base = createMockClient({ eventIntervalMs: 5000 });
  const client: BondClient = {
    ...base,
    subscribeEvents: vi.fn(() => () => {}),
  };
  const store = createRunStore(client);
  const spec = createMockMiniAppSpec("app-cotizador-001");
  store.setState({
    step: "miniapp",
    runId: "run-demo-001",
    status: "completed",
    spec,
    url: null,
  });
  return { store, client, spec };
}

describe("MiniApp screen", () => {
  it("renders the proposed spec legibly with name, description, tables, field chips, and views", () => {
    const { store, spec } = createStoreWithSpec();

    render(<MiniApp useStore={store} />);

    expect(
      screen.getByRole("heading", { name: "Tu mini-app propia" })
    ).toBeInTheDocument();

    const preview = screen.getByTestId("spec-preview");
    expect(within(preview).getByText(spec.name)).toBeInTheDocument();
    expect(within(preview).getByText(spec.description)).toBeInTheDocument();
    expect(within(preview).getByTestId("spec-version-badge")).toHaveTextContent(
      "Versión 1"
    );

    // Tables and field chips
    const cotizacionesTable = within(preview).getByTestId(
      "spec-table-cotizaciones"
    );
    expect(
      within(cotizacionesTable).getByText("Cotizaciones")
    ).toBeInTheDocument();
    expect(
      within(cotizacionesTable).getByTestId("field-chip-cotizaciones-subtotal")
    ).toHaveTextContent("cantidad * precio_unitario");
    expect(
      within(cotizacionesTable).getByTestId("field-chip-cotizaciones-cliente")
    ).toHaveTextContent("→ clientes");

    // Views
    const viewsList = within(preview).getByRole("list", {
      name: "Vistas de la mini-app",
    });
    expect(within(viewsList).getByText("Cotizaciones")).toBeInTheDocument();
    expect(within(viewsList).getByText("Nueva cotización")).toBeInTheDocument();
    expect(
      within(viewsList).getByText("Detalle de cotización")
    ).toBeInTheDocument();
  });

  it("publishes the mini-app with progress, then shows the URL, 'Abrir' link in a new tab, and QR code", async () => {
    const base = createMockClient({ eventIntervalMs: 5000 });
    let resolvePublish!: (value: { url: string; spec_id: string }) => void;
    const publishPromise = new Promise<{ url: string; spec_id: string }>(
      (resolve) => {
        resolvePublish = resolve;
      }
    );

    const publishSpy = vi.fn().mockReturnValue(publishPromise);
    const client: BondClient = {
      ...base,
      publishApp: publishSpy,
      subscribeEvents: vi.fn(() => () => {}),
    };

    const store = createRunStore(client);
    const spec = createMockMiniAppSpec("app-cotizador-001");
    store.setState({
      step: "miniapp",
      runId: "run-demo-001",
      status: "completed",
      spec,
      url: null,
    });

    render(<MiniApp useStore={store} />);

    const publishBtn = screen.getByRole("button", { name: "Publicar" });
    fireEvent.click(publishBtn);

    // Shows progress while publishApp is in flight
    expect(
      screen.getByText(/Publicando tu mini-app en línea/i)
    ).toBeInTheDocument();
    expect(publishSpy).toHaveBeenCalledWith("app-cotizador-001");

    resolvePublish({
      spec_id: "app-cotizador-001",
      url: "https://bond-host.example.mx/apps/app-cotizador-001",
    });

    await waitFor(() => {
      expect(screen.getByTestId("miniapp-url")).toHaveTextContent(
        "https://bond-host.example.mx/apps/app-cotizador-001"
      );
    });

    const openLink = screen.getByRole("link", { name: "Abrir" });
    expect(openLink).toHaveAttribute(
      "href",
      "https://bond-host.example.mx/apps/app-cotizador-001"
    );
    expect(openLink).toHaveAttribute("target", "_blank");
    expect(openLink).toHaveAttribute("rel", "noopener noreferrer");

    const qrSvg = screen.getByTestId("miniapp-qr");
    expect(qrSvg.tagName.toLowerCase()).toBe("svg");
    expect(qrSvg.querySelector("path")?.getAttribute("d")?.length).toBeGreaterThan(
      50
    );
  });

  it("applies natural-language edits via editApp, increments version, and shows 'Versión N aplicada'", async () => {
    const { store } = createStoreWithSpec();

    render(<MiniApp useStore={store} />);

    // Publish first with the real mock client
    fireEvent.click(screen.getByRole("button", { name: "Publicar" }));
    await waitFor(() => {
      expect(screen.getByTestId("miniapp-url")).toHaveTextContent(
        "https://bond-host.example.mx/apps/app-cotizador-001"
      );
    });

    // Request a natural-language change
    const input = screen.getByLabelText("Pide un cambio…");
    fireEvent.change(input, { target: { value: "agrega campo de descuento" } });
    fireEvent.click(screen.getByRole("button", { name: "Aplicar cambio" }));

    await waitFor(() => {
      expect(screen.getByTestId("miniapp-version-applied")).toHaveTextContent(
        "Versión 2 aplicada"
      );
    });

    expect(screen.getByTestId("spec-version-badge")).toHaveTextContent(
      "Versión 2"
    );
    expect(
      screen.getByTestId("field-chip-cotizaciones-descuento")
    ).toHaveTextContent("Descuento (%)");
    expect(screen.getByTestId("miniapp-url")).toHaveTextContent("?v=2");

    // Second edit bumps to version 3
    fireEvent.change(input, { target: { value: "agrega notas internas" } });
    fireEvent.click(screen.getByRole("button", { name: "Aplicar cambio" }));

    await waitFor(() => {
      expect(screen.getByTestId("miniapp-version-applied")).toHaveTextContent(
        "Versión 3 aplicada"
      );
    });
    expect(screen.getByTestId("spec-version-badge")).toHaveTextContent(
      "Versión 3"
    );
  });

  it("navigates to summary step and fires onViewSummary when clicking 'Ver resumen'", () => {
    const { store } = createStoreWithSpec();
    const onViewSummary = vi.fn();

    render(<MiniApp useStore={store} onViewSummary={onViewSummary} />);

    fireEvent.click(screen.getByRole("link", { name: "Ver resumen" }));

    expect(store.getState().step).toBe("summary");
    expect(onViewSummary).toHaveBeenCalledTimes(1);
  });

  it("auto-proposes a mini-app when spec is empty and a replaceable action exists", async () => {
    const base = createMockClient({ eventIntervalMs: 5000 });
    const client: BondClient = {
      ...base,
      subscribeEvents: vi.fn(() => () => {}),
    };
    const store = createRunStore(client);
    store.setState({
      step: "miniapp",
      runId: "run-demo-001",
      status: "completed",
      actions: createMockActions(),
      spec: null,
      url: null,
    });

    render(<MiniApp useStore={store} />);

    await waitFor(() => {
      expect(screen.getByTestId("spec-preview")).toBeInTheDocument();
    });
    expect(screen.getByText("Cotizador Bond")).toBeInTheDocument();
  });

  it("encodes URLs into a valid square QR matrix with 7x7 corner finder patterns", () => {
    const matrix = encodeQrMatrix(
      "https://bond-host.example.mx/apps/app-cotizador-001"
    );
    const n = matrix.length;
    expect(n).toBeGreaterThanOrEqual(21);
    expect(matrix.every((row) => row.length === n)).toBe(true);
    // Top-left finder center (3,3) and outer corner (0,0) are dark; separator (7,0) is light
    expect(matrix[0][0]).toBe(true);
    expect(matrix[3][3]).toBe(true);
    expect(matrix[7][0]).toBe(false);
    // Top-right and bottom-left finder centers are dark
    expect(matrix[3][n - 4]).toBe(true);
    expect(matrix[n - 4][3]).toBe(true);
  });
});
