import { afterEach, describe, expect, it, vi } from "vitest";
import { act, cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import ListView from "./ListView";
import { formatDate, formatMoney, formatValue, isMoneyField } from "../format";
import * as api from "../api";

vi.mock("../api", async (importOriginal) => {
  const actual = await importOriginal<typeof import("../api")>();
  return { ...actual, listRows: vi.fn() };
});

afterEach(() => {
  cleanup();
  vi.useRealTimers();
  vi.resetAllMocks();
});

const spec: api.MiniAppSpec = {
  id: "cotizador",
  name: "Cotizador",
  description: "Crea cotizaciones.",
  version: 1,
  tables: [
    { name: "clientes", label: "Clientes", fields: [{ name: "nombre", label: "Nombre", type: "text", required: true }] },
    {
      name: "productos",
      label: "Productos",
      fields: [
        { name: "nombre", label: "Nombre", type: "text", required: true },
        { name: "precio", label: "Precio", type: "money", required: true },
        { name: "unidad", label: "Unidad", type: "select", options: ["pza", "hr"] },
        { name: "activo", label: "Activo", type: "bool" },
      ],
    },
    {
      name: "cotizaciones",
      label: "Cotizaciones",
      fields: [
        { name: "cliente", label: "Cliente", type: "ref", ref_table: "clientes", required: true },
        { name: "fecha", label: "Fecha", type: "date", required: true },
        { name: "subtotal", label: "Subtotal", type: "computed", formula: "sum(partidas.total)" },
        { name: "iva", label: "IVA", type: "computed", formula: "round(subtotal*0.16,2)" },
        { name: "total", label: "Total", type: "computed", formula: "subtotal+iva" },
        { name: "estado", label: "Estado", type: "select", options: ["borrador", "enviada"] },
      ],
    },
    {
      name: "partidas",
      label: "Partidas",
      fields: [
        { name: "cotizacion", label: "Cotización", type: "ref", ref_table: "cotizaciones" },
        { name: "cantidad", label: "Cantidad", type: "number" },
        { name: "precio_unitario", label: "Precio unitario", type: "money" },
        { name: "total", label: "Importe", type: "computed", formula: "cantidad*precio_unitario" },
      ],
    },
  ],
  views: [
    { name: "productos_list", kind: "list", table: "productos", columns: null, title: "Productos" },
    { name: "productos_form", kind: "form", table: "productos", columns: null, title: "Nuevo producto" },
    { name: "cotizaciones_list", kind: "list", table: "cotizaciones", columns: ["cliente", "fecha", "total", "estado"], title: "Cotizaciones" },
    { name: "cotizaciones_form", kind: "form", table: "cotizaciones", columns: null, title: "Nueva cotización" },
    { name: "cotizaciones_detail", kind: "detail", table: "cotizaciones", columns: null, title: "Detalle" },
  ],
};

const productos: api.Row[] = [
  { id: 1, nombre: "Diseño de logotipo", precio: "3500.00", unidad: "srv", activo: true },
  { id: 2, nombre: "Tarjetas", precio: "1280.5", unidad: "pza", activo: false },
];

function view(name: string): api.ViewConfig {
  return spec.views.find((candidate) => candidate.name === name)!;
}

describe("format helpers", () => {
  it("formats money, dates and computed money in es-MX", () => {
    expect(formatMoney("1624")).toBe("$1,624.00");
    expect(formatMoney("-12.5")).toMatch(/^-\$12\.50$/);
    expect(formatMoney("12345678901234567.89")).toBe("$12,345,678,901,234,567.89");
    expect(formatDate("2026-12-05")).toBe("05/12/2026");
    expect(formatDate(null)).toBe("—");
    const cotizaciones = spec.tables[2];
    expect(isMoneyField(spec, cotizaciones, cotizaciones.fields[4])).toBe(true);
    expect(formatValue(spec, cotizaciones, cotizaciones.fields[0], 2, { clientes: { "2": "Estudio Nopal" } })).toBe("Estudio Nopal");
    expect(formatValue(spec, cotizaciones, cotizaciones.fields[0], 9)).toBe("#9");
  });
});

describe("ListView", () => {
  it("renders the columns by type", async () => {
    const fetchRows = vi.fn().mockResolvedValue(productos);
    render(<ListView appId="cotizador" spec={spec} view={view("productos_list")} fetchRows={fetchRows} />);

    const table = await screen.findByRole("table");
    expect(within(table).getByRole("columnheader", { name: "Precio" })).toBeInTheDocument();
    const [first, second] = within(table).getAllByRole("row").slice(1);
    expect(within(first).getByText("$3,500.00")).toBeInTheDocument();
    expect(within(first).getByText("✓")).toBeInTheDocument();
    expect(within(second).getByText("$1,280.50")).toBeInTheDocument();
    expect(within(second).getByText("—")).toBeInTheDocument();
    expect(within(table).getAllByText("Precio", { selector: "th" })).toHaveLength(1);
    expect(first.querySelector('td[data-label="Precio"]')).toHaveTextContent("$3,500.00");
    expect(fetchRows).toHaveBeenCalledWith("");
  });

  it("shows ref labels, dates and computed money", async () => {
    vi.mocked(api.listRows).mockImplementation(async (_app, table) =>
      (table === "clientes" ? { rows: [{ id: 2, nombre: "Estudio Nopal" }], total: 1 } : { rows: [], total: 0 }) as unknown as api.Row[],
    );
    const fetchRows = vi.fn().mockResolvedValue([{ id: 7, cliente: 2, fecha: "2026-12-05", total: "1624.00", estado: "borrador" }]);
    render(<ListView appId="cotizador" spec={spec} view={view("cotizaciones_list")} fetchRows={fetchRows} />);

    expect(await screen.findByText("Estudio Nopal")).toBeInTheDocument();
    expect(screen.getByText("05/12/2026")).toBeInTheDocument();
    expect(screen.getByText("$1,624.00")).toBeInTheDocument();
    expect(screen.getAllByRole("columnheader").map((th) => th.textContent)).toEqual(["Cliente", "Fecha", "Total", "Estado"]);
  });

  it("searches with debounce", async () => {
    vi.useFakeTimers();
    const fetchRows = vi.fn(async (q: string) => (q ? productos.filter((row) => String(row.nombre).includes(q)) : productos));
    render(<ListView appId="cotizador" spec={spec} view={view("productos_list")} fetchRows={fetchRows} debounceMs={300} />);
    await act(async () => {
      await vi.advanceTimersByTimeAsync(0);
    });
    expect(screen.getAllByRole("row")).toHaveLength(3);

    const search = screen.getByLabelText("Buscar en productos");
    fireEvent.change(search, { target: { value: "T" } });
    fireEvent.change(search, { target: { value: "Tar" } });
    await act(async () => {
      await vi.advanceTimersByTimeAsync(299);
    });
    expect(fetchRows).toHaveBeenCalledTimes(1);
    await act(async () => {
      await vi.advanceTimersByTimeAsync(1);
    });
    expect(fetchRows).toHaveBeenCalledTimes(2);
    expect(fetchRows).toHaveBeenLastCalledWith("Tar");
    expect(screen.getAllByRole("row")).toHaveLength(2);
    expect(screen.getByText("Tarjetas")).toBeInTheDocument();

    fireEvent.change(search, { target: { value: "zzz" } });
    await act(async () => {
      await vi.advanceTimersByTimeAsync(300);
    });
    expect(screen.getByText("Sin resultados")).toBeInTheDocument();
  });

  it("navigates to the form with Nuevo and to the detail on row click", async () => {
    const navigate = vi.fn();
    const fetchRows = vi.fn().mockResolvedValue([{ id: 7, cliente: 2, fecha: "2026-12-05", total: "1624.00", estado: "borrador" }]);
    vi.mocked(api.listRows).mockResolvedValue([]);
    render(<ListView appId="cotizador" spec={spec} view={view("cotizaciones_list")} fetchRows={fetchRows} navigate={navigate} />);

    const nuevo = screen.getByRole("link", { name: "Nuevo" });
    expect(nuevo).toHaveAttribute("href", "#/apps/cotizador/cotizaciones_form");
    fireEvent.click(nuevo);
    expect(navigate).toHaveBeenLastCalledWith("#/apps/cotizador/cotizaciones_form");

    const row = (await screen.findByText("05/12/2026")).closest("tr")!;
    fireEvent.click(row);
    expect(navigate).toHaveBeenLastCalledWith("#/apps/cotizador/cotizaciones_detail/7");
    expect(within(row).getByRole("link")).toHaveAttribute("href", "#/apps/cotizador/cotizaciones_detail/7");
  });

  it("falls back to the form in edit mode when there is no detail view", async () => {
    const navigate = vi.fn();
    render(
      <ListView appId="cotizador" spec={spec} view={view("productos_list")} fetchRows={async () => productos} navigate={navigate} />,
    );
    fireEvent.click((await screen.findByText("Tarjetas")).closest("tr")!);
    expect(navigate).toHaveBeenLastCalledWith("#/apps/cotizador/productos_form/2");
  });

  it("shows the empty state and host errors in Spanish", async () => {
    const { unmount } = render(
      <ListView appId="cotizador" spec={spec} view={view("productos_list")} fetchRows={async () => []} />,
    );
    expect(await screen.findByText("Sin registros todavía")).toBeInTheDocument();
    unmount();

    render(
      <ListView
        appId="cotizador"
        spec={spec}
        view={view("productos_list")}
        fetchRows={async () => {
          throw new Error("La mini-app no existe.");
        }}
      />,
    );
    await waitFor(() => expect(screen.getByRole("alert")).toHaveTextContent("La mini-app no existe."));
  });
});
