import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import forecast from "../../api/v2/fixtures/money_forecast.json";
import upcoming from "../../api/v2/fixtures/money_upcoming.json";
import summary from "../../api/v2/fixtures/money_summary.json";
import trend from "../../api/v2/fixtures/money_trend.json";
import {
  BarChart,
  Donut,
  LineChart,
  Sparkline,
  Timeline,
  UpcomingCalendar,
  fmtMoney,
  monthLabel,
} from "./index";

const n = (v: string | null) => (v === null ? null : Number(v));

describe("charts with v2 fixtures", () => {
  it("BarChart grouped and stacked from trend", () => {
    const cats = trend.points.map((p) => monthLabel(p.period));
    const series = [
      { name: "Ingresos", values: trend.points.map((p) => Number(p.income)) },
      { name: "Gastos", values: trend.points.map((p) => Number(p.expenses)) },
    ];
    const { container, rerender } = render(<BarChart title="Ingresos y gastos" categories={cats} series={series} />);
    expect(screen.getByRole("img", { name: "Ingresos y gastos" })).toBeInTheDocument();
    expect(container.querySelectorAll("svg rect:not([tabindex])").length).toBe(cats.length * 2);
    expect(container.querySelector("table")).not.toBeNull();
    rerender(<BarChart title="Ingresos y gastos" mode="stacked" categories={cats} series={series} />);
    expect(container.querySelectorAll("svg rect:not([tabindex])").length).toBe(cats.length * 2);
  });

  it("BarChart shows tooltip on focus and empty state", () => {
    const { container, rerender } = render(
      <BarChart title="t" categories={["ene"]} series={[{ name: "A", values: [1500] }]} />
    );
    fireEvent.focus(container.querySelector("rect[tabindex]") as Element);
    expect(screen.getAllByText(/\$1,500\.00/).length).toBeGreaterThan(0);
    rerender(<BarChart title="t" categories={[]} series={[]} />);
    expect(screen.getByText(/Aún no hay datos/)).toBeInTheDocument();
  });

  it("LineChart draws band and dotted forecast", () => {
    render(
      <LineChart
        title="Pronóstico de gasto"
        points={forecast.points.map((p) => ({
          label: monthLabel(p.period),
          actual: n(p.actual),
          forecast: n(p.forecast),
          low: n(p.low),
          high: n(p.high),
        }))}
      />
    );
    expect(screen.getByTestId("band")).toBeInTheDocument();
    expect(screen.getByTestId("forecast").getAttribute("stroke-dasharray")).toBeTruthy();
    expect(screen.getByText("Pronóstico con rango")).toBeInTheDocument();
  });

  it("Donut renders legend, center total and accessible table", () => {
    // La fixture está indexada por periodo ("month:2026-06", …): toma el primero.
    const first = Object.values(summary as unknown as Record<string, { by_category: { category: string; amount: string }[] }>)[0];
    const slices = first.by_category.map((c) => ({ label: c.category, value: Number(c.amount) }));
    render(<Donut title="Gasto por categoría" slices={slices} />);
    expect(screen.getByRole("img", { name: "Gasto por categoría" })).toBeInTheDocument();
    expect(screen.getAllByRole("button").length).toBe(slices.filter((s) => s.value > 0).length);
    const total = slices.reduce((s, x) => s + x.value, 0);
    expect(screen.getAllByText(fmtMoney(total)).length).toBeGreaterThan(0);
  });

  it("Donut handles a single slice and empty data", () => {
    const { container, rerender } = render(<Donut title="d" slices={[{ label: "A", value: 10 }]} />);
    expect(container.querySelectorAll("path").length).toBe(1);
    rerender(<Donut title="d" slices={[]} />);
    expect(screen.getByText(/Aún no hay datos/)).toBeInTheDocument();
  });

  it("Sparkline renders a path", () => {
    const { container } = render(<Sparkline values={trend.points.map((p) => Number(p.expenses))} />);
    expect(container.querySelector("path")?.getAttribute("d")).toMatch(/^M/);
    expect(screen.getByRole("img").getAttribute("aria-label")).toMatch(/Tendencia/);
  });

  it("UpcomingCalendar marks leak days and selects", () => {
    const charges = upcoming.items.map((i) => ({
      date: i.date,
      merchant: i.merchant,
      amount: Number(i.amount),
      leak: i.leak_id !== null,
    }));
    const picked: string[] = [];
    const { container } = render(
      <UpcomingCalendar charges={charges} onSelectDay={(d) => picked.push(d)} />
    );
    const first = charges[0].date;
    const month = first.slice(0, 7);
    const dayCharges = charges.filter((c) => c.date.startsWith(month));
    expect(container.querySelectorAll("button").length).toBe(new Set(dayCharges.map((c) => c.date)).size);
    fireEvent.click(container.querySelector("button") as Element);
    expect(picked.length).toBe(1);
    if (dayCharges.some((c) => c.leak)) {
      expect(screen.getAllByLabelText(/incluye fuga/).length).toBeGreaterThan(0);
    }
  });

  it("Timeline lists charges and empty state", () => {
    const { rerender } = render(
      <Timeline
        title="Cargos"
        items={[
          { date: "2026-09-03", label: "Streamly", amount: 199 },
          { date: "2026-10-03", label: "Streamly", amount: 199, leak: true },
        ]}
      />
    );
    expect(screen.getAllByRole("listitem").length).toBe(2);
    rerender(<Timeline title="Cargos" items={[]} />);
    expect(screen.getByText(/Aún no hay cargos/)).toBeInTheDocument();
  });
});
