import { afterEach, describe, expect, it, vi } from "vitest";
import { cleanup, render, screen, waitFor } from "@testing-library/react";
import App from "./App";
import { parseHash } from "./router";
import * as api from "./api";

vi.mock("./api", async (importOriginal) => {
  const actual = await importOriginal<typeof import("./api")>();
  return { ...actual, getSpec: vi.fn(), listRows: vi.fn() };
});

afterEach(() => {
  cleanup();
  vi.resetAllMocks();
  vi.unstubAllGlobals();
  window.location.hash = "";
});

const spec: api.MiniAppSpec = {
  id: "cotizador",
  name: "Cotizador",
  description: "Administra cotizaciones.",
  version: 1,
  tables: [{ name: "cotizaciones", label: "Cotizaciones", fields: [{ name: "cliente", label: "Cliente", type: "text" }] }],
  views: [{ name: "cotizaciones_list", kind: "list", table: "cotizaciones", columns: ["cliente"], title: "Cotizaciones" }],
};

describe("hash router", () => {
  it("parses app and view identifiers", () => {
    expect(parseHash("#/apps/cotizador/cotizaciones_list")).toEqual({
      route: { appId: "cotizador", viewName: "cotizaciones_list" },
      error: null,
    });
  });

  it("rejects paths outside the mini-app route", () => {
    expect(parseHash("#/not-an-app").route).toBeNull();
  });
});

describe("runtime", () => {
  it("loads a view and its rows", async () => {
    window.location.hash = "#/apps/cotizador/cotizaciones_list";
    vi.mocked(api.getSpec).mockResolvedValue(spec);
    vi.mocked(api.listRows).mockResolvedValue([{ id: 1, cliente: "Cafetería La Esquina" }]);

    render(<App />);

    expect(screen.getByText("Cargando tu mini-app…")).toBeInTheDocument();
    expect(await screen.findByText("Cafetería La Esquina")).toBeInTheDocument();
    expect(api.listRows).toHaveBeenCalledWith("cotizador", "cotizaciones");
  });

  it("shows a Spanish error when the API fails", async () => {
    window.location.hash = "#/apps/cotizador/cotizaciones_list";
    vi.mocked(api.getSpec).mockRejectedValue(new Error("Servicio no disponible"));

    render(<App />);

    await waitFor(() => expect(screen.getByRole("alert")).toBeInTheDocument());
    expect(screen.getByText("Servicio no disponible")).toBeInTheDocument();
  });
});

describe("API client", () => {
  it("uses the current origin and the host write contract", async () => {
    const fetchMock = vi.fn().mockResolvedValue({
      ok: true,
      status: 200,
      json: async () => ({ id: 1 }),
    });
    vi.stubGlobal("fetch", fetchMock);

    await api.createRow("cotizador", "cotizaciones", { cliente: "Estudio Nopal" });
    await api.updateRow("cotizador", "cotizaciones", 1, { cliente: "Cafetería" });
    await api.deleteRow("cotizador", "cotizaciones", 1);
    await api.edit("cotizador", "agrega descuento");

    const calls = fetchMock.mock.calls;
    expect(calls.map(([url, init]) => [String(url), init?.method ?? "GET"])).toEqual([
      [`${window.location.origin}/apps/cotizador/cotizaciones`, "POST"],
      [`${window.location.origin}/apps/cotizador/cotizaciones/1`, "PUT"],
      [`${window.location.origin}/apps/cotizador/cotizaciones/1`, "DELETE"],
      [`${window.location.origin}/apps/cotizador/edit`, "POST"],
    ]);
    expect(JSON.parse(calls[0][1]?.body as string)).toEqual({ cliente: "Estudio Nopal" });
    expect(JSON.parse(calls[3][1]?.body as string)).toEqual({ instruction: "agrega descuento" });
  });
});
