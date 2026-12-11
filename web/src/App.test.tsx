import { act, fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { createRunStore } from "./store/run";
import App from "./App";

describe("App", () => {
  it("renders the upload step inside the shared Bond shell", () => {
    const store = createRunStore();
    render(<App store={store} />);

    expect(screen.getByRole("heading", { name: "Bond" })).toBeInTheDocument();
    expect(
      screen.getByRole("heading", { name: "Sube tus estados de cuenta" })
    ).toBeInTheDocument();
    expect(screen.getByRole("navigation", { name: "Progreso de pasos" })).toBeInTheDocument();
    expect(
      screen.getByText("Tus datos se tachan en tu compu antes de salir a internet.")
    ).toBeInTheDocument();
  });

  it("shows a global run error and returns to upload when retry is selected", () => {
    const store = createRunStore();
    store.setState({
      status: "error",
      errors: [
        {
          code: "run_failed",
          message: "El análisis no pudo terminar.",
        },
      ],
    });

    render(<App store={store} />);

    expect(screen.getByRole("alert")).toHaveTextContent(
      "El análisis no pudo terminar."
    );
    fireEvent.click(screen.getByRole("button", { name: "Reintentar" }));

    expect(store.getState().step).toBe("upload");
    expect(store.getState().status).toBe("idle");
    expect(
      screen.getByRole("heading", { name: "Sube tus estados de cuenta" })
    ).toBeInTheDocument();
  });

  it("renders each screen selected by the run store step", () => {
    const store = createRunStore();
    const steps = [
      ["upload", "Sube tus estados de cuenta"],
      ["privacy", "Tachado"],
      ["agents", "Agentes trabajando"],
      ["report", "Reporte de fugas"],
      ["actions", "Acciones"],
      ["miniapp", "Tu mini-app propia"],
      ["summary", "Resumen"],
    ] as const;
    const { rerender } = render(<App store={store} />);

    for (const [step, heading] of steps) {
      act(() => {
        store.setState({ step });
        rerender(<App store={store} />);
      });
      expect(screen.getByRole("heading", { name: heading })).toBeInTheDocument();
    }
  });

  it("shows a global loading state while the run is being created", () => {
    const store = createRunStore();
    store.setState({ status: "uploading" });

    render(<App store={store} />);

    expect(screen.getByRole("status")).toHaveTextContent(
      "Preparando el análisis"
    );
  });

  it("shows the summary and starts a fresh run from its primary action", () => {
    const store = createRunStore();
    store.setState({ step: "summary", status: "completed" });

    render(<App store={store} />);

    expect(screen.getByRole("heading", { name: "Resumen" })).toBeInTheDocument();
    expect(
      screen.getByRole("button", { name: "Analizar otros estados" })
    ).toBeInTheDocument();
    fireEvent.click(
      screen.getByRole("button", { name: "Analizar otros estados" })
    );

    expect(store.getState().step).toBe("upload");
    expect(
      screen.getByRole("heading", { name: "Sube tus estados de cuenta" })
    ).toBeInTheDocument();
  });
});
