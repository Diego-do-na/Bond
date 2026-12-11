import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { createMockClient, MOCK_PRIVACY_COUNTS } from "../api";
import { createRunStore } from "../store/run";
import Privacy from "./Privacy";

describe("Privacy", () => {
  it("renders privacy counts and opens the redaction sample", async () => {
    const mock = createMockClient({ eventIntervalMs: 10 });
    const store = createRunStore(mock);
    store.setState({
      runId: "run-demo-001",
      step: "privacy",
      status: "redacting",
      privacyCounts: { ...MOCK_PRIVACY_COUNTS },
    });

    render(<Privacy store={store} />);

    expect(screen.getByRole("heading", { name: "Tachado" })).toBeInTheDocument();
    const cardsLabel = screen.getByText("tarjetas");
    expect(cardsLabel.previousElementSibling?.textContent).toBe(
      String(MOCK_PRIVACY_COUNTS.cards)
    );
    expect(screen.getByText("cuentas CLABE")).toBeInTheDocument();
    expect(screen.getByText("correos")).toBeInTheDocument();
    expect(screen.getByText("teléfonos")).toBeInTheDocument();
    expect(screen.getByText("nombres")).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: "Ver muestra" }));

    await waitFor(() => {
      expect(screen.getByLabelText("Muestra tachada")).toBeInTheDocument();
    });
    expect(screen.getAllByText("[CLABE]").length).toBeGreaterThan(0);
  });
});
