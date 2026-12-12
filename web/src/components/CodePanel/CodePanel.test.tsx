import { act, fireEvent, render, screen, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { CodePanel, DiffPanel, diffLines, diffStats, groupDiff, toSideBySide, toUnifiedText, tokenizeLine } from ".";

const agentYaml = [
  "# Agente propio",
  "nombre: vigila-netflix",
  "activo: true",
  "umbral: 199.00",
  "disparador:",
  "  - mensual",
  '  - "nuevo cargo"',
].join("\n");

const traceJson = '{\n  "monto": 129.00,\n  "duplicado": true,\n  "comercio": "Spotify",\n  "nota": null\n}\n';

function tokensOf(container: HTMLElement, type: string): string[] {
  return Array.from(container.querySelectorAll(`[data-token="${type}"]`)).map((el) => el.textContent ?? "");
}

describe("tokenizeLine", () => {
  it("highlights json keys, strings, numbers, keywords and punctuation", () => {
    const tokens = tokenizeLine('  "monto": 129.00, "ok": true, "x": null, "c": "Spotify"', "json");
    const of = (type: string) => tokens.filter((t) => t.type === type).map((t) => t.text);
    expect(of("key")).toEqual(['"monto"', '"ok"', '"x"', '"c"']);
    expect(of("number")).toEqual(["129.00"]);
    expect(of("keyword")).toEqual(["true", "null"]);
    expect(of("string")).toEqual(['"Spotify"']);
    expect(tokens.map((t) => t.text).join("")).toBe('  "monto": 129.00, "ok": true, "x": null, "c": "Spotify"');
  });

  it("highlights yaml keys, scalars, list items and comments", () => {
    expect(tokenizeLine("# comentario", "yaml")).toEqual([{ type: "comment", text: "# comentario" }]);
    const kv = tokenizeLine("umbral: 199.00  # pesos", "yaml");
    expect(kv.find((t) => t.type === "key")?.text).toBe("umbral");
    expect(kv.find((t) => t.type === "number")?.text).toBe("199.00");
    expect(kv.find((t) => t.type === "comment")?.text).toBe("# pesos");
    const item = tokenizeLine('  - "nuevo cargo"', "yaml");
    expect(item.find((t) => t.type === "punct")?.text).toBe("-");
    expect(item.find((t) => t.type === "string")?.text).toBe('"nuevo cargo"');
    expect(tokenizeLine("activo: false", "yml").find((t) => t.type === "keyword")?.text).toBe("false");
    expect(tokenizeLine("url: http://a.b/c#x", "yaml").find((t) => t.type === "string")?.text).toBe("http://a.b/c#x");
  });

  it("leaves text and unknown languages untouched", () => {
    expect(tokenizeLine('{"a": 1}', "text")).toEqual([{ type: "plain", text: '{"a": 1}' }]);
    expect(tokenizeLine("x: 1", "toml")).toEqual([{ type: "plain", text: "x: 1" }]);
    expect(tokenizeLine("", "json")).toEqual([]);
  });
});

describe("diffLines", () => {
  it("computes an LCS line diff with line numbers", () => {
    const lines = diffLines("a\nb\nc\n", "a\nB\nc\nd\n");
    expect(lines).toEqual([
      { type: "context", text: "a", oldNo: 1, newNo: 1 },
      { type: "del", text: "b", oldNo: 2 },
      { type: "add", text: "B", newNo: 2 },
      { type: "context", text: "c", oldNo: 3, newNo: 3 },
      { type: "add", text: "d", newNo: 4 },
    ]);
    expect(diffStats(lines)).toEqual({ added: 2, removed: 1 });
  });

  it("keeps the longest common subsequence when lines move", () => {
    const lines = diffLines("x\na\nb\nc", "a\nb\nc\nx");
    expect(lines.filter((l) => l.type === "context").map((l) => l.text)).toEqual(["a", "b", "c"]);
    expect(diffStats(lines)).toEqual({ added: 1, removed: 1 });
  });

  it("handles empty sides and identical input", () => {
    expect(diffStats(diffLines("", "a\nb"))).toEqual({ added: 2, removed: 0 });
    expect(diffStats(diffLines("a\nb", ""))).toEqual({ added: 0, removed: 2 });
    expect(diffLines("a\r\nb", "a\nb").every((l) => l.type === "context")).toBe(true);
  });

  it("folds long unchanged runs into gaps and pairs rows side by side", () => {
    const from = Array.from({ length: 20 }, (_, i) => `l${i + 1}`).join("\n");
    const to = from.replace("l10", "L10");
    const segments = groupDiff(diffLines(from, to), 2);
    expect(segments.map((s) => [s.kind, s.lines.length])).toEqual([
      ["gap", 7],
      ["lines", 6],
      ["gap", 8],
    ]);
    const rows = toSideBySide(diffLines("a\nb\nc", "a\nB\nB2\nc"));
    expect(rows).toHaveLength(4);
    expect(rows[1].left?.text).toBe("b");
    expect(rows[1].right?.text).toBe("B");
    expect(rows[2].left).toBeUndefined();
    expect(rows[2].right?.text).toBe("B2");
    expect(toUnifiedText("f.txt", diffLines("a\nb", "a\nc"))).toBe("--- a/f.txt\n+++ b/f.txt\n a\n-b\n+c\n");
  });
});

describe("CodePanel", () => {
  afterEach(() => {
    vi.useRealTimers();
    vi.restoreAllMocks();
  });

  it("renders the window, tabs, line numbers and highlighted yaml", () => {
    const { container } = render(
      <CodePanel
        title="Traza del Auditor"
        files={[
          { name: "agente.yaml", language: "yaml", content: agentYaml },
          { name: "entrada.json", language: "json", content: traceJson },
        ]}
      />,
    );
    expect(screen.getByRole("region", { name: "Panel de código: Traza del Auditor" })).toBeInTheDocument();
    const tabs = screen.getAllByRole("tab");
    expect(tabs.map((t) => t.textContent)).toEqual(["YAMLagente.yaml", "JSONentrada.json"]);
    expect(tabs[0]).toHaveAttribute("aria-selected", "true");
    const panel = screen.getByRole("tabpanel");
    expect(panel.querySelectorAll("[aria-hidden='true']").length).toBeGreaterThanOrEqual(7);
    expect(panel.textContent).toContain("nombre: vigila-netflix");
    expect(tokensOf(container, "comment")).toEqual(["# Agente propio"]);
    expect(tokensOf(container, "key")).toEqual(["nombre", "activo", "umbral", "disparador"]);
    expect(tokensOf(container, "keyword")).toEqual(["true"]);
  });

  it("switches files with clicks and arrow keys", () => {
    const { container } = render(
      <CodePanel
        files={[
          { name: "agente.yaml", language: "yaml", content: agentYaml },
          { name: "entrada.json", language: "json", content: traceJson },
        ]}
      />,
    );
    fireEvent.click(screen.getByRole("tab", { name: /entrada\.json/ }));
    expect(screen.getByRole("tab", { name: /entrada\.json/ })).toHaveAttribute("aria-selected", "true");
    expect(tokensOf(container, "key")).toEqual(['"monto"', '"duplicado"', '"comercio"', '"nota"']);
    expect(tokensOf(container, "number")).toEqual(["129.00"]);
    fireEvent.keyDown(screen.getByRole("tab", { name: /entrada\.json/ }), { key: "ArrowRight" });
    expect(screen.getByRole("tab", { name: /agente\.yaml/ })).toHaveAttribute("aria-selected", "true");
    expect(document.activeElement).toBe(screen.getByRole("tab", { name: /agente\.yaml/ }));
  });

  it("copies the active file and reports it", async () => {
    vi.useFakeTimers();
    const writeText = vi.fn().mockResolvedValue(undefined);
    Object.defineProperty(navigator, "clipboard", { value: { writeText }, configurable: true });
    render(<CodePanel files={[{ name: "entrada.json", language: "json", content: traceJson }]} />);
    await act(async () => {
      fireEvent.click(screen.getByRole("button", { name: "Copiar entrada.json" }));
    });
    expect(writeText).toHaveBeenCalledWith(traceJson);
    expect(screen.getByRole("status")).toHaveTextContent("Copiado");
    act(() => {
      vi.advanceTimersByTime(2100);
    });
    expect(screen.getByRole("status")).toHaveTextContent("");
  });

  it("reports when the clipboard fails", async () => {
    Object.defineProperty(navigator, "clipboard", {
      value: { writeText: vi.fn().mockRejectedValue(new Error("denied")) },
      configurable: true,
    });
    render(<CodePanel files={[{ name: "a.txt", language: "text", content: "hola" }]} />);
    await act(async () => {
      fireEvent.click(screen.getByRole("button", { name: "Copiar a.txt" }));
    });
    expect(screen.getByRole("status")).toHaveTextContent("No se pudo copiar");
  });

  it("shows empty and loading states", () => {
    const { rerender } = render(<CodePanel files={[]} />);
    expect(screen.getByText("No hay archivos para mostrar.")).toBeInTheDocument();
    rerender(<CodePanel files={[{ name: "a.json", language: "json", content: "{}" }]} loading />);
    expect(screen.getByText("Cargando código…")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /Copiar/ })).not.toBeInTheDocument();
  });

  it("can force the day theme", () => {
    render(<CodePanel theme="claro" files={[{ name: "a.txt", content: "x" }]} />);
    expect(screen.getByRole("region")).toHaveAttribute("data-theme", "claro");
  });
});

describe("DiffPanel", () => {
  const from = '{\n  "campos": ["cliente", "total"],\n  "moneda": "MXN"\n}';
  const to = '{\n  "campos": ["cliente", "descuento", "total"],\n  "moneda": "MXN",\n  "iva": 0.16\n}';

  it("renders a unified diff with stats, signs and highlighting", () => {
    const { container } = render(<DiffPanel name="cotizador.json" from={from} to={to} />);
    const region = screen.getByRole("region", { name: "Cambios en cotizador.json" });
    expect(within(region).getByLabelText("3 líneas añadidas, 2 eliminadas")).toBeInTheDocument();
    expect(container.querySelectorAll("[data-diff='add']")).toHaveLength(3);
    expect(container.querySelectorAll("[data-diff='del']")).toHaveLength(2);
    const added = container.querySelector("[data-diff='add']");
    expect(added?.textContent).toContain("+");
    expect(added?.textContent).toContain("Añadida:");
    expect(tokensOf(container, "number")).toContain("0.16");
    expect(screen.getByRole("button", { name: "Unificado" })).toHaveAttribute("aria-pressed", "true");
  });

  it("switches to side by side", () => {
    const { container } = render(<DiffPanel name="cotizador.json" from={from} to={to} />);
    fireEvent.click(screen.getByRole("button", { name: "Lado a lado" }));
    expect(screen.getByRole("button", { name: "Lado a lado" })).toHaveAttribute("aria-pressed", "true");
    expect(container.querySelector("pre")).toHaveAttribute("data-mode", "split");
    expect(container.querySelectorAll("[data-diff='empty']")).toHaveLength(1);
  });

  it("collapses unchanged context and expands it on demand", () => {
    const base = Array.from({ length: 30 }, (_, i) => `campo_${i + 1}: valor`).join("\n");
    const changed = base.replace("campo_15: valor", "campo_15: otro");
    const { container } = render(<DiffPanel name="spec.yaml" from={base} to={changed} context={3} />);
    expect(container.querySelectorAll("[data-diff='context']")).toHaveLength(6);
    fireEvent.click(screen.getByRole("button", { name: "Mostrar 11 líneas sin cambios" }));
    expect(container.querySelectorAll("[data-diff='context']")).toHaveLength(17);
    expect(screen.getByRole("button", { name: "Mostrar 12 líneas sin cambios" })).toBeInTheDocument();
  });

  it("copies the diff as unified text", async () => {
    const writeText = vi.fn().mockResolvedValue(undefined);
    Object.defineProperty(navigator, "clipboard", { value: { writeText }, configurable: true });
    render(<DiffPanel name="f.txt" from={"a\nb"} to={"a\nc"} />);
    await act(async () => {
      fireEvent.click(screen.getByRole("button", { name: "Copiar diff de f.txt" }));
    });
    expect(writeText).toHaveBeenCalledWith("--- a/f.txt\n+++ b/f.txt\n a\n-b\n+c\n");
  });

  it("says when there are no changes", () => {
    render(<DiffPanel name="f.txt" from="igual" to="igual" />);
    expect(screen.getByText("Sin cambios entre las dos versiones.")).toBeInTheDocument();
  });
});
