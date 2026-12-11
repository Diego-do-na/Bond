import { afterEach, describe, expect, it, vi } from "vitest";
import { cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import FormView, { computeRow, evaluateFormula, validateField } from "./FormView";
import * as api from "../api";

vi.mock("../api", async (importOriginal) => {
  const actual = await importOriginal<typeof import("../api")>();
  return { ...actual, listRows: vi.fn(), createRow: vi.fn(), updateRow: vi.fn(), deleteRow: vi.fn() };
});

afterEach(() => {
  cleanup();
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
      ],
    },
    {
      name: "cotizaciones",
      label: "Cotizaciones",
      fields: [
        { name: "cliente", label: "Cliente", type: "ref", ref_table: "clientes", required: true },
        { name: "fecha", label: "Fecha", type: "date", required: true },
        { name: "notas", label: "Notas", type: "text" },
        { name: "urgente", label: "Urgente", type: "bool" },
        { name: "subtotal", label: "Subtotal", type: "computed", formula: "sum(partidas.total)" },
        { name: "iva", label: "IVA (16 %)", type: "computed", formula: "round(subtotal*0.16,2)" },
        { name: "total", label: "Total", type: "computed", formula: "subtotal+iva" },
        { name: "estado", label: "Estado", type: "select", options: ["borrador", "enviada"], required: true },
      ],
    },
    {
      name: "partidas",
      label: "Partidas",
      fields: [
        { name: "cotizacion", label: "Cotización", type: "ref", ref_table: "cotizaciones", required: true },
        { name: "producto", label: "Producto", type: "ref", ref_table: "productos", required: true },
        { name: "cantidad", label: "Cantidad", type: "number", required: true },
        { name: "precio_unitario", label: "Precio unitario", type: "money", required: true },
        { name: "total", label: "Importe", type: "computed", formula: "cantidad*precio_unitario" },
      ],
    },
  ],
  views: [
    { name: "cotizaciones_form", kind: "form", table: "cotizaciones", columns: ["cliente", "fecha", "notas", "urgente", "estado"], title: "Nueva cotización" },
  ],
};
const view = spec.views[0];

const rowsByTable: Record<string, api.Row[]> = {
  clientes: [{ id: 1, nombre: "Cafetería La Esquina" }, { id: 2, nombre: "Estudio Nopal" }],
  productos: [
    { id: 1, nombre: "Diseño de logotipo", precio: "3500.00" },
    { id: 3, nombre: "Tarjetas de presentación", precio: "280.00" },
  ],
  cotizaciones: [{ id: 7, cliente: 2, fecha: "2026-12-05", notas: "Válida 15 días", urgente: false, estado: "borrador", total: "1624.00" }],
  partidas: [
    { id: 11, cotizacion: 7, producto: 1, cantidad: "1.00", precio_unitario: "1000.00" },
    { id: 12, cotizacion: 7, producto: 3, cantidad: "2.00", precio_unitario: "200.00" },
    { id: 13, cotizacion: 99, producto: 3, cantidad: "9.00", precio_unitario: "1.00" },
  ],
};

function mockRows() {
  // The host answers with an envelope; the form must accept it as well as a bare array.
  vi.mocked(api.listRows).mockImplementation(async (_app, table) =>
    ({ rows: rowsByTable[table] ?? [], total: 0 }) as unknown as api.Row[],
  );
}

const change = (element: HTMLElement, value: string) => fireEvent.change(element, { target: { value } });

describe("formula copy", () => {
  it("matches the server grammar and rounds half up", () => {
    expect(evaluateFormula("cantidad*precio_unitario", { cantidad: "2.5", precio_unitario: "320.50" })).toBe("801.25");
    expect(evaluateFormula("round(x*0.16,2)", { x: "0.3125" })).toBe("0.05");
    expect(evaluateFormula("round(x,0)", { x: "-2.5" })).toBe("-3.00");
    expect(evaluateFormula("a/b", { a: "1", b: "0" })).toBe("0.00");
    expect(evaluateFormula("(a+b)*-2", { a: "1", b: "" })).toBe("-2.00");
    expect(evaluateFormula("sum(partidas.total)", {}, { partidas: [{ total: "0.10" }, { total: "0.20" }] })).toBe("0.30");
    expect(evaluateFormula("a+", { a: "1" })).toBeNull();
    expect(evaluateFormula("missing*2", {})).toBeNull();
    expect(evaluateFormula("a*2", { a: "abc" })).toBeNull();
  });

  it("computes dependent fields in order", () => {
    const table = spec.tables[2];
    const row = computeRow(table, { cliente: "1" }, { partidas: [{ total: "1400.00" }] });
    expect(row).toMatchObject({ subtotal: "1400.00", iva: "224.00", total: "1624.00" });
  });

  it("validates fields in Spanish", () => {
    expect(validateField({ name: "a", label: "A", type: "text", required: true }, " ")).toBe("Este campo es obligatorio.");
    expect(validateField({ name: "a", label: "A", type: "money" }, "10.123")).toBe("Usa como máximo 2 decimales.");
    expect(validateField({ name: "a", label: "A", type: "number" }, "1e3")).toBe("Escribe un número válido.");
    expect(validateField({ name: "a", label: "A", type: "date" }, "2026-02-30")).toBe("Escribe una fecha válida (AAAA-MM-DD).");
    expect(validateField({ name: "a", label: "A", type: "money" }, "1,250.5")).toBeNull();
  });
});

describe("FormView", () => {
  it("renders one widget per field type and the computed fields read-only", async () => {
    mockRows();
    render(<FormView appId="cotizador" spec={spec} view={view} />);

    const cliente = screen.getByRole("combobox", { name: "Cliente" });
    expect(await within(cliente).findByRole("option", { name: "Estudio Nopal" })).toBeInTheDocument();
    expect(api.listRows).toHaveBeenCalledWith("cotizador", "clientes");
    expect(screen.getByLabelText("Fecha")).toHaveAttribute("type", "date");
    expect(screen.getByRole("checkbox", { name: "Urgente" })).not.toBeChecked();
    expect(within(screen.getByRole("combobox", { name: "Estado" })).getAllByRole("option")).toHaveLength(3);
    expect(screen.getByLabelText("Total")).toHaveTextContent("$0.00");
    expect(screen.queryByRole("textbox", { name: "Total" })).not.toBeInTheDocument();
    expect(screen.queryByRole("combobox", { name: /Cotización/ })).not.toBeInTheDocument();
  });

  it("shows required errors in Spanish and does not save", async () => {
    mockRows();
    render(<FormView appId="cotizador" spec={spec} view={view} />);
    fireEvent.click(screen.getByRole("button", { name: "Agregar partida" }));
    fireEvent.click(screen.getByRole("button", { name: "Guardar" }));

    expect(await screen.findByRole("alert")).toHaveTextContent("Revisa los campos marcados antes de guardar.");
    expect(screen.getAllByText("Este campo es obligatorio.").length).toBeGreaterThanOrEqual(6);
    expect(screen.getByRole("combobox", { name: "Cliente" })).toHaveAttribute("aria-invalid", "true");
    expect(api.createRow).not.toHaveBeenCalled();
  });

  it("creates a quote with two lines and shows the total with IVA", async () => {
    mockRows();
    vi.mocked(api.createRow).mockImplementation(async (_app, table, values) => ({
      id: table === "cotizaciones" ? 42 : Math.floor(Math.random() * 1000) + 100,
      ...values,
    }));
    const onSaved = vi.fn();
    render(<FormView appId="cotizador" spec={spec} view={view} onSaved={onSaved} />);

    const cliente = screen.getByRole("combobox", { name: "Cliente" });
    await within(cliente).findByRole("option", { name: "Cafetería La Esquina" });
    change(cliente, "1");
    change(screen.getByLabelText("Fecha"), "2026-12-11");
    change(screen.getByRole("combobox", { name: "Estado" }), "borrador");

    fireEvent.click(screen.getByRole("button", { name: "Agregar partida" }));
    fireEvent.click(screen.getByRole("button", { name: "Agregar partida" }));

    const producto1 = screen.getByRole("combobox", { name: "Producto 1" });
    await within(producto1).findByRole("option", { name: "Diseño de logotipo" });
    change(producto1, "1");
    expect(screen.getByRole("textbox", { name: "Precio unitario 1" })).toHaveValue("3500.00");
    change(screen.getByRole("textbox", { name: "Cantidad 1" }), "1");

    const producto2 = screen.getByRole("combobox", { name: "Producto 2" });
    await within(producto2).findByRole("option", { name: "Tarjetas de presentación" });
    change(producto2, "3");
    change(screen.getByRole("textbox", { name: "Cantidad 2" }), "5");

    expect(screen.getByLabelText("Importe 2")).toHaveTextContent("$1,400.00");
    expect(screen.getByLabelText("Subtotal")).toHaveTextContent("$4,900.00");
    expect(screen.getByLabelText("IVA (16 %)")).toHaveTextContent("$784.00");
    expect(screen.getByLabelText("Total")).toHaveTextContent("$5,684.00");

    fireEvent.click(screen.getByRole("button", { name: "Guardar" }));
    await waitFor(() => expect(onSaved).toHaveBeenCalled());

    const calls = vi.mocked(api.createRow).mock.calls;
    expect(calls.map((call) => call[1])).toEqual(["cotizaciones", "partidas", "partidas"]);
    expect(calls[0][2]).toEqual({ cliente: 1, fecha: "2026-12-11", notas: null, urgente: false, estado: "borrador" });
    expect(calls[1][2]).toEqual({ producto: 1, cantidad: "1", precio_unitario: "3500.00", cotizacion: 42 });
    expect(calls[2][2]).toEqual({ producto: 3, cantidad: "5", precio_unitario: "280.00", cotizacion: 42 });
    expect(screen.getByText("Guardado.")).toBeInTheDocument();
  });

  it("does not duplicate the parent when a child fails and the user retries", async () => {
    mockRows();
    let failChild = true;
    vi.mocked(api.createRow).mockImplementation(async (_app, table, values) => {
      if (table === "partidas" && failChild) throw new Error("Cantidad: debe ser un número");
      return { id: table === "cotizaciones" ? 42 : 500, ...values };
    });
    vi.mocked(api.updateRow).mockImplementation(async (_app, _table, id, values) => ({ id, ...values }));
    render(<FormView appId="cotizador" spec={spec} view={view} />);

    const cliente = screen.getByRole("combobox", { name: "Cliente" });
    await within(cliente).findByRole("option", { name: "Estudio Nopal" });
    change(cliente, "2");
    change(screen.getByLabelText("Fecha"), "2026-12-11");
    change(screen.getByRole("combobox", { name: "Estado" }), "enviada");
    fireEvent.click(screen.getByRole("button", { name: "Agregar partida" }));
    const producto = screen.getByRole("combobox", { name: "Producto 1" });
    await within(producto).findByRole("option", { name: "Diseño de logotipo" });
    change(producto, "1");
    change(screen.getByRole("textbox", { name: "Cantidad 1" }), "2");

    fireEvent.click(screen.getByRole("button", { name: "Guardar" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Cantidad: debe ser un número");

    failChild = false;
    fireEvent.click(screen.getByRole("button", { name: "Guardar" }));
    expect(await screen.findByText("Guardado.")).toBeInTheDocument();
    expect(vi.mocked(api.createRow).mock.calls.filter((call) => call[1] === "cotizaciones")).toHaveLength(1);
    expect(api.updateRow).toHaveBeenCalledWith("cotizador", "cotizaciones", 42, expect.objectContaining({ cliente: 2 }));
  });

  it("edits an existing quote: updates kept lines and deletes removed ones", async () => {
    mockRows();
    vi.mocked(api.updateRow).mockImplementation(async (_app, _table, id, values) => ({ id, ...values }));
    vi.mocked(api.deleteRow).mockResolvedValue(undefined);
    render(<FormView appId="cotizador" spec={spec} view={view} rowId={7} />);

    expect(await screen.findByDisplayValue("Válida 15 días")).toBeInTheDocument();
    expect(screen.getAllByRole("listitem")).toHaveLength(2);
    expect(screen.getByLabelText("Total")).toHaveTextContent("$1,624.00");

    fireEvent.click(screen.getByRole("button", { name: "Quitar partida 2" }));
    expect(screen.getByLabelText("Total")).toHaveTextContent("$1,160.00");
    await within(screen.getByRole("combobox", { name: "Cliente" })).findByRole("option", { name: "Estudio Nopal" });
    fireEvent.click(screen.getByRole("button", { name: "Guardar" }));

    expect(await screen.findByText("Guardado.")).toBeInTheDocument();
    expect(api.createRow).not.toHaveBeenCalled();
    expect(api.deleteRow).toHaveBeenCalledWith("cotizador", "partidas", 12);
    expect(api.updateRow).toHaveBeenCalledWith("cotizador", "cotizaciones", 7, expect.objectContaining({ estado: "borrador" }));
    expect(api.updateRow).toHaveBeenCalledWith("cotizador", "partidas", 11, expect.objectContaining({ cotizacion: 7, cantidad: "1.00" }));
  });
});
