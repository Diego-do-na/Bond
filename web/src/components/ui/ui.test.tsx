import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import {
  Badge,
  Button,
  Card,
  Money,
  Progress,
  StepIndicator,
  formatMoney,
} from "./index";

describe("Button", () => {
  it("renders variants and handles clicks", () => {
    const onClick = vi.fn();
    const { rerender } = render(
      <Button variant="primary" onClick={onClick}>
        Enviar baja
      </Button>
    );

    const btn = screen.getByRole("button", { name: "Enviar baja" });
    expect(btn).toBeEnabled();
    fireEvent.click(btn);
    expect(onClick).toHaveBeenCalledTimes(1);

    rerender(<Button variant="secondary">Ver muestra</Button>);
    expect(screen.getByRole("button", { name: "Ver muestra" })).toBeInTheDocument();

    rerender(<Button variant="danger">Eliminar</Button>);
    expect(screen.getByRole("button", { name: "Eliminar" })).toBeInTheDocument();
  });

  it("disables button and marks aria-busy when loading", () => {
    const onClick = vi.fn();
    render(
      <Button loading loadingLabel="Enviando…" onClick={onClick}>
        Enviar
      </Button>
    );

    const btn = screen.getByRole("button", { name: "Enviando…" });
    expect(btn).toBeDisabled();
    expect(btn).toHaveAttribute("aria-busy", "true");
    fireEvent.click(btn);
    expect(onClick).not.toHaveBeenCalled();
  });
});

describe("Card", () => {
  it("renders title, subtitle, headerAction, body, and footer", () => {
    render(
      <Card
        title="Spotify"
        subtitle="Aumento detectado"
        headerAction={<Badge kind="price_increase" />}
        footer={<span>Confirmar acción</span>}
      >
        <p>Subió de $115.00 a $129.00</p>
      </Card>
    );

    expect(screen.getByRole("heading", { name: "Spotify" })).toBeInTheDocument();
    expect(screen.getByText("Aumento detectado")).toBeInTheDocument();
    expect(screen.getByText("Aumento de precio")).toBeInTheDocument();
    expect(screen.getByText("Subió de $115.00 a $129.00")).toBeInTheDocument();
    expect(screen.getByText("Confirmar acción")).toBeInTheDocument();
  });
});

describe("Badge", () => {
  it("renders default es-MX labels for all LeakKind values", () => {
    render(
      <div>
        <Badge kind="ghost_subscription" />
        <Badge kind="price_increase" />
        <Badge kind="duplicate_charge" />
        <Badge kind="avoidable_fee" />
      </div>
    );

    expect(screen.getByText("Suscripción fantasma")).toBeInTheDocument();
    expect(screen.getByText("Aumento de precio")).toBeInTheDocument();
    expect(screen.getByText("Cargo duplicado")).toBeInTheDocument();
    expect(screen.getByText("Comisión evitable")).toBeInTheDocument();
  });

  it("renders custom children with tone", () => {
    render(<Badge tone="savings">Enviado</Badge>);
    expect(screen.getByText("Enviado")).toBeInTheDocument();
  });
});

describe("Progress", () => {
  it("renders determinate progress with clamped value and percentage", () => {
    render(<Progress value={65} label="Procesando" showValue />);
    const bar = screen.getByRole("progressbar", { name: "Procesando" });
    expect(bar).toHaveAttribute("aria-valuemin", "0");
    expect(bar).toHaveAttribute("aria-valuemax", "100");
    expect(bar).toHaveAttribute("aria-valuenow", "65");
    expect(screen.getByText("65%")).toBeInTheDocument();
  });

  it("renders indeterminate progress without aria-valuenow", () => {
    render(<Progress label="Analizando" />);
    const bar = screen.getByRole("progressbar", { name: "Analizando" });
    expect(bar).not.toHaveAttribute("aria-valuenow");
  });
});

describe("Money", () => {
  it("formats MXN amounts with Intl es-MX and optional sign", () => {
    expect(formatMoney(1234.5)).toBe("$1,234.50");
    expect(formatMoney("219.00", { showSign: true })).toBe("+$219.00");
    expect(formatMoney(-45.5)).toBe("-$45.50");
    expect(formatMoney(0, { showSign: true })).toBe("$0.00");
  });

  it("renders formatted amount with suffix", () => {
    render(<Money amount="1500.00" suffix="/año" />);
    expect(screen.getByText("$1,500.00")).toBeInTheDocument();
    expect(screen.getByText("/año")).toBeInTheDocument();
  });
});

describe("StepIndicator", () => {
  it("renders all 7 Bond steps and marks current step", () => {
    render(<StepIndicator currentStep="report" />);

    expect(screen.getByRole("navigation", { name: "Progreso de pasos" })).toBeInTheDocument();
    expect(screen.getByText("Paso 4 de 7")).toBeInTheDocument();

    const items = screen.getAllByRole("listitem");
    expect(items).toHaveLength(7);
    expect(items[3]).toHaveAttribute("aria-current", "step");
    expect(items[0]).not.toHaveAttribute("aria-current");
  });

  it("allows clicking completed steps when onStepClick is provided", () => {
    const onStepClick = vi.fn();
    render(<StepIndicator currentStep={4} onStepClick={onStepClick} />);

    fireEvent.click(screen.getByRole("button", { name: /Tachado/ }));
    expect(onStepClick).toHaveBeenCalledWith(2, "privacy");
  });
});
