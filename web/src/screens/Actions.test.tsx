import {
  fireEvent,
  render,
  screen,
  waitFor,
  within,
} from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { createMockActions, createMockClient } from "../api";
import { createRunStore } from "../store/run";
import Actions from "./Actions";

describe("Actions screen", () => {
  afterEach(() => {
    vi.useRealTimers();
  });

  it("confirms an email action and updates the sent summary", async () => {
    const client = createMockClient();
    const store = createRunStore(client);
    store.setState({
      report: {
        run_id: "run-demo",
        leaks: [
          {
            id: "leak-sportsworld",
            kind: "ghost_subscription",
            merchant: "Sports World",
            monthly_amount: "1099.00",
            annual_amount: "13188.00",
            confidence: 0.9,
            evidence: [],
            summary: "Suscripción de gimnasio.",
            details: {},
          },
        ],
        period_start: "2026-05-01",
        period_end: "2026-10-31",
        total_monthly: "1099.00",
        total_annual: "13188.00",
        transactions_count: 6,
      },
      actions: createMockActions(),
    });

    render(<Actions store={store} />);
    fireEvent.click(screen.getAllByRole("button", { name: "Enviar baja" })[0]);

    await waitFor(() => {
      expect(screen.getByText(/Enviado a bajas@sportsworld\.example\.mx/)).toBeInTheDocument();
    });
    expect(
      within(screen.getByLabelText("Resumen de acciones")).getAllByText("1")
    ).toHaveLength(1);
  });

  it("requires the last four digits when the email has missing fields", async () => {
    const actions = createMockActions();
    actions[0] = {
      ...actions[0],
      payload: {
        ...actions[0].payload,
        missing_fields: ["last4"],
      },
    };
    const client = createMockClient();
    const confirmSpy = vi.spyOn(client, "confirmAction");
    const store = createRunStore(client);
    store.setState({ actions });
    render(<Actions store={store} />);

    const sendButton = screen.getAllByRole("button", { name: "Enviar baja" })[0];
    expect(sendButton).toBeDisabled();
    fireEvent.change(screen.getByRole("textbox", { name: /últimos 4 dígitos/i }), {
      target: { value: "12a4" },
    });
    expect(sendButton).toBeDisabled();
    fireEvent.change(screen.getByRole("textbox", { name: /últimos 4 dígitos/i }), {
      target: { value: "1234" },
    });
    expect(sendButton).toBeEnabled();

    fireEvent.click(sendButton);
    await waitFor(() => {
      expect(store.getState().actions[0].status).toBe("sent");
    });
    expect(confirmSpy).toHaveBeenCalledWith("act-sportsworld", {
      last4: "1234",
    });
  });
});
