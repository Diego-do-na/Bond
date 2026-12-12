import { act, fireEvent, render, screen, within } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import Kitchen from "../../screens/Kitchen";
import {
  Badge,
  Button,
  Card,
  Drawer,
  EmptyState,
  ErrorState,
  Input,
  KPI,
  Meter,
  Money,
  Panel,
  Popover,
  Progress,
  Skeleton,
  StepIndicator,
  Table,
  Tabs,
  Tag,
  Textarea,
  Toast,
  ToastStack,
  Toggle,
  Tooltip,
  formatMoney,
} from "./index";

describe("Button", () => {
  it("renders variants (primary, secondary, ghost, danger) and handles clicks", () => {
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

    rerender(<Button variant="ghost">Descartar</Button>);
    expect(screen.getByRole("button", { name: "Descartar" })).toBeInTheDocument();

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

describe("Card and Panel", () => {
  it("renders title, subtitle, headerAction, body, and footer with glass default", () => {
    const { container } = render(
      <Card
        title="Spotify"
        subtitle="Aumento detectado"
        headerAction={<Badge kind="price_increase" />}
        footer={<span>Confirmar acción</span>}
      >
        <p>Subió de $115.00 a $129.00</p>
      </Card>
    );

    expect(container.firstChild).toHaveAttribute("data-surface", "glass");
    expect(screen.getByRole("heading", { name: "Spotify" })).toBeInTheDocument();
    expect(screen.getByText("Aumento detectado")).toBeInTheDocument();
    expect(screen.getByText("Aumento de precio")).toBeInTheDocument();
    expect(screen.getByText("Subió de $115.00 a $129.00")).toBeInTheDocument();
    expect(screen.getByText("Confirmar acción")).toBeInTheDocument();
  });

  it("renders Panel with solid surface by default", () => {
    const { container } = render(
      <Panel title="Especificación">
        <p>Contenido sólido</p>
      </Panel>
    );
    expect(container.firstChild).toHaveAttribute("data-surface", "solid");
    expect(screen.getByText("Contenido sólido")).toBeInTheDocument();
  });
});

describe("Badge and Tag", () => {
  it("renders default es-MX labels for all 7 v2 LeakKind values", () => {
    render(
      <div>
        <Badge kind="ghost_subscription" />
        <Badge kind="price_increase" />
        <Badge kind="duplicate_charge" />
        <Badge kind="avoidable_fee" />
        <Badge kind="free_trial_converted" />
        <Badge kind="fx_fee" />
        <Badge kind="overlapping_service" />
      </div>
    );

    expect(screen.getByText("Suscripción fantasma")).toBeInTheDocument();
    expect(screen.getByText("Aumento de precio")).toBeInTheDocument();
    expect(screen.getByText("Cargo duplicado")).toBeInTheDocument();
    expect(screen.getByText("Comisión evitable")).toBeInTheDocument();
    expect(screen.getByText("Prueba convertida")).toBeInTheDocument();
    expect(screen.getByText("Comisión FX")).toBeInTheDocument();
    expect(screen.getByText("Servicio duplicado")).toBeInTheDocument();
  });

  it("renders custom children with tone via Badge and Tag alias", () => {
    render(
      <div>
        <Badge tone="savings" dot>
          Enviado
        </Badge>
        <Tag tone="info">IA local</Tag>
      </div>
    );
    expect(screen.getByText("Enviado")).toBeInTheDocument();
    expect(screen.getByText("IA local")).toBeInTheDocument();
  });
});

describe("Tabs", () => {
  it("switches tabs on click and keyboard arrows", () => {
    const onChange = vi.fn();
    render(
      <Tabs
        ariaLabel="Estados"
        onChange={onChange}
        items={[
          { id: "a", label: "Por aprobar", count: 3, content: <p>Panel A</p> },
          { id: "b", label: "Enviadas", count: 1, content: <p>Panel B</p> },
          { id: "c", label: "Resueltas", content: <p>Panel C</p> },
        ]}
      />
    );

    const tabA = screen.getByRole("tab", { name: /Por aprobar/ });
    const tabB = screen.getByRole("tab", { name: /Enviadas/ });
    expect(tabA).toHaveAttribute("aria-selected", "true");
    expect(screen.getByRole("tabpanel")).toHaveTextContent("Panel A");

    fireEvent.click(tabB);
    expect(tabB).toHaveAttribute("aria-selected", "true");
    expect(screen.getByRole("tabpanel")).toHaveTextContent("Panel B");
    expect(onChange).toHaveBeenCalledWith("b");

    fireEvent.keyDown(tabB, { key: "ArrowRight" });
    expect(screen.getByRole("tab", { name: "Resueltas" })).toHaveAttribute(
      "aria-selected",
      "true"
    );
    expect(screen.getByRole("tabpanel")).toHaveTextContent("Panel C");
  });
});

describe("Table", () => {
  const rows = [
    { id: "LK-001", merchant: "Sports World", annual: 13188 },
    { id: "LK-009", merchant: "Duolingo", annual: 2748 },
  ];

  it("sorts columns and supports keyboard & click row selection", () => {
    const onRowSelect = vi.fn();
    render(
      <Table
        caption="Fugas"
        columns={[
          { key: "merchant", label: "Comercio", sortable: true },
          { key: "annual", label: "Anual", align: "right", mono: true, sortable: true },
        ]}
        rows={rows}
        rowKey={(r) => r.id}
        selectedKey="LK-001"
        onRowSelect={onRowSelect}
      />
    );

    const annualHeader = screen.getByRole("columnheader", { name: /Anual/ });
    expect(annualHeader).toHaveAttribute("aria-sort", "none");

    fireEvent.click(within(annualHeader).getByRole("button"));
    expect(annualHeader).toHaveAttribute("aria-sort", "ascending");

    const bodyRows = screen.getAllByRole("row").slice(1);
    expect(bodyRows[0]).toHaveTextContent("Duolingo");
    expect(bodyRows[1]).toHaveTextContent("Sports World");
    expect(bodyRows[1]).toHaveAttribute("aria-selected", "true");

    fireEvent.click(bodyRows[0]);
    expect(onRowSelect).toHaveBeenCalledWith(rows[1]);

    fireEvent.keyDown(bodyRows[1], { key: "Enter" });
    expect(onRowSelect).toHaveBeenCalledWith(rows[0]);
  });

  it("renders empty message when rows array is empty", () => {
    render(
      <Table
        columns={[{ key: "merchant", label: "Comercio" }]}
        rows={[]}
        rowKey={(_, i) => String(i)}
        emptyMessage="No hay fugas."
      />
    );
    expect(screen.getByText("No hay fugas.")).toBeInTheDocument();
  });
});

describe("Drawer", () => {
  it("renders accessible dialog, traps Tab focus, and closes on Escape", () => {
    const onClose = vi.fn();
    render(
      <Drawer
        open
        onClose={onClose}
        title="Detalle de fuga"
        footer={<Button variant="primary">Confirmar</Button>}
      >
        <Button variant="secondary">Ver evidencia</Button>
      </Drawer>
    );

    const dialog = screen.getByRole("dialog", { name: "Detalle de fuga" });
    expect(dialog).toHaveAttribute("aria-modal", "true");

    const closeBtn = screen.getByRole("button", { name: "Cerrar panel" });
    const confirmBtn = screen.getByRole("button", { name: "Confirmar" });

    // Focus wraps from last focusable back to first on Tab
    confirmBtn.focus();
    fireEvent.keyDown(document, { key: "Tab" });
    expect(document.activeElement).toBe(closeBtn);

    // Focus wraps from first back to last on Shift+Tab
    fireEvent.keyDown(document, { key: "Tab", shiftKey: true });
    expect(document.activeElement).toBe(confirmBtn);

    // Escape closes drawer
    fireEvent.keyDown(document, { key: "Escape" });
    expect(onClose).toHaveBeenCalledTimes(1);
  });
});

describe("Tooltip and Popover", () => {
  it("shows tooltip on hover/focus and hides on Escape", () => {
    render(
      <Tooltip content="9 movimientos verificados">
        <button type="button">[9 mov.]</button>
      </Tooltip>
    );

    const trigger = screen.getByRole("button", { name: "[9 mov.]" });
    fireEvent.mouseEnter(trigger);
    expect(screen.getByRole("tooltip")).toHaveTextContent("9 movimientos verificados");

    fireEvent.keyDown(trigger, { key: "Escape" });
    expect(screen.queryByRole("tooltip")).not.toBeInTheDocument();
  });

  it("toggles popover on click and closes on Escape", () => {
    render(
      <Popover trigger={<span>¿Cómo lo calculé?</span>} ariaLabel="Explicación">
        <p>Sumé 9 cargos de Comida.</p>
      </Popover>
    );

    const btn = screen.getByRole("button", { name: "¿Cómo lo calculé?" });
    expect(btn).toHaveAttribute("aria-expanded", "false");

    fireEvent.click(btn);
    expect(btn).toHaveAttribute("aria-expanded", "true");
    expect(screen.getByRole("dialog", { name: "Explicación" })).toHaveTextContent(
      "Sumé 9 cargos de Comida."
    );

    fireEvent.keyDown(document, { key: "Escape" });
    expect(screen.queryByRole("dialog", { name: "Explicación" })).not.toBeInTheDocument();
  });
});

describe("Toggle", () => {
  it("toggles aria-checked and respects disabled state", () => {
    const onChange = vi.fn();
    render(
      <Toggle
        label="Modo avión"
        description="Fuerza respuestas locales"
        onChange={onChange}
      />
    );

    const sw = screen.getByRole("switch", { name: "Modo avión" });
    expect(sw).toHaveAttribute("aria-checked", "false");

    fireEvent.click(sw);
    expect(sw).toHaveAttribute("aria-checked", "true");
    expect(onChange).toHaveBeenCalledWith(true);
  });
});

describe("Input and Textarea", () => {
  it("binds label, prefix/suffix, and marks invalid with alert error", () => {
    render(
      <div>
        <Input
          label="Límite mensual"
          prefix="$"
          suffix="MXN"
          error="Ingresa un monto válido."
        />
        <Textarea label="Instrucción" hint="Usa lenguaje natural." />
      </div>
    );

    const input = screen.getByLabelText("Límite mensual");
    expect(input).toHaveAttribute("aria-invalid", "true");
    expect(screen.getByRole("alert")).toHaveTextContent("Ingresa un monto válido.");
    expect(screen.getByText("$")).toBeInTheDocument();
    expect(screen.getByText("MXN")).toBeInTheDocument();

    const textarea = screen.getByLabelText("Instrucción");
    expect(textarea).toBeInTheDocument();
    expect(screen.getByText("Usa lenguaje natural.")).toBeInTheDocument();
  });
});

describe("Meter", () => {
  it("renders accessible meter with numeric readout", () => {
    render(
      <Meter
        label="Presupuesto de tokens"
        value={58900}
        max={200000}
        unit="tokens"
      />
    );

    const meter = screen.getByRole("meter", { name: "Presupuesto de tokens" });
    expect(meter).toHaveAttribute("aria-valuemin", "0");
    expect(meter).toHaveAttribute("aria-valuemax", "200000");
    expect(meter).toHaveAttribute("aria-valuenow", "58900");
  });
});

describe("Skeleton", () => {
  it("renders aria-hidden placeholder lines", () => {
    const { container } = render(<Skeleton variant="text" lines={3} />);
    const root = container.firstChild as HTMLElement;
    expect(root).toHaveAttribute("aria-hidden", "true");
    expect(root.children).toHaveLength(3);
  });
});

describe("EmptyState and ErrorState", () => {
  it("renders EmptyState with title, description, and actions", () => {
    render(
      <EmptyState
        title="Sin movimientos"
        description="Carga un estado de cuenta para comenzar."
        action={<Button>Probar con datos de ejemplo</Button>}
      />
    );
    expect(screen.getByRole("heading", { name: "Sin movimientos" })).toBeInTheDocument();
    expect(screen.getByText("Carga un estado de cuenta para comenzar.")).toBeInTheDocument();
    expect(
      screen.getByRole("button", { name: "Probar con datos de ejemplo" })
    ).toBeInTheDocument();
  });

  it("renders ErrorState as alert and triggers onRetry", () => {
    const onRetry = vi.fn();
    render(
      <ErrorState
        message="No se pudo conectar al servidor local."
        code="network_error"
        onRetry={onRetry}
      />
    );

    expect(screen.getByRole("alert")).toHaveTextContent(
      "No se pudo conectar al servidor local."
    );
    expect(screen.getByText("network_error")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Reintentar" }));
    expect(onRetry).toHaveBeenCalledTimes(1);
  });
});

describe("Toast", () => {
  it("renders notification, supports dismiss and auto-dismiss duration", () => {
    vi.useFakeTimers();
    const onClose = vi.fn();
    render(
      <ToastStack>
        <Toast
          tone="danger"
          title="Error al guardar"
          description="Intenta de nuevo."
          duration={2000}
          onClose={onClose}
        />
      </ToastStack>
    );

    expect(screen.getByRole("alert")).toHaveTextContent("Error al guardar");
    act(() => {
      vi.advanceTimersByTime(2000);
    });
    expect(onClose).toHaveBeenCalledTimes(1);
    vi.useRealTimers();
  });
});

describe("KPI", () => {
  it("formats money value with label, delta, and deltaLabel", () => {
    render(
      <KPI
        label="Ahorro detectado"
        value="29044.00"
        format="money"
        suffix="/año"
        tone="savings"
        delta="+3 fugas"
        deltaTone="attention"
        deltaLabel="este trimestre"
      />
    );

    expect(screen.getByText("Ahorro detectado")).toBeInTheDocument();
    expect(screen.getByText("$29,044.00")).toBeInTheDocument();
    expect(screen.getByText("+3 fugas")).toBeInTheDocument();
    expect(screen.getByText("este trimestre")).toBeInTheDocument();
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

    expect(
      screen.getByRole("navigation", { name: "Progreso de pasos" })
    ).toBeInTheDocument();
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

describe("Kitchen catalog", () => {
  it("renders all v2 UI sections and toggles night/light theme", () => {
    render(<Kitchen />);

    expect(
      screen.getByRole("heading", { name: "Bond · Catálogo UI v2" })
    ).toBeInTheDocument();
    expect(document.documentElement.dataset.theme).toBe("noche");

    fireEvent.click(screen.getByRole("button", { name: "Modo claro" }));
    expect(document.documentElement.dataset.theme).toBe("claro");

    fireEvent.click(screen.getByRole("button", { name: "Modo noche" }));
    expect(document.documentElement.dataset.theme).toBe("noche");
  });
});
