import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { createV2MockClient } from "../../api/v2/mock";
import { BROWSER_NOTIFICATIONS_KEY, Notifications } from "./Notifications";

const originalNotification = window.Notification;

beforeEach(() => {
  window.localStorage.clear();
  window.location.hash = "";
});

afterEach(() => {
  Object.defineProperty(window, "Notification", {
    configurable: true,
    writable: true,
    value: originalNotification,
  });
});

describe("Notifications", () => {
  it("loads proposals, shows the count badge, opens the menu, and closes on Escape or outside click", async () => {
    const api = createV2MockClient({ latencyMs: 0 });
    render(
      <div>
        <button type="button">Afuera</button>
        <Notifications api={api} />
      </div>
    );

    const bell = await screen.findByRole("button", { name: /Propuestas de los agentes: [1-9]/ });
    fireEvent.click(bell);

    const menu = screen.getByRole("menu", { name: "Propuestas de los agentes" });
    expect(menu).toBeInTheDocument();
    expect(within(menu).getAllByRole("menuitem").length).toBeGreaterThan(0);

    fireEvent.keyDown(document, { key: "Escape" });
    expect(screen.queryByRole("menu")).not.toBeInTheDocument();
    expect(document.activeElement).toBe(bell);

    fireEvent.click(bell);
    expect(screen.getByRole("menu")).toBeInTheDocument();
    fireEvent.mouseDown(screen.getByRole("button", { name: "Afuera" }));
    expect(screen.queryByRole("menu")).not.toBeInTheDocument();
  });

  it("accepts and dismisses proposals via v2 API", async () => {
    const api = createV2MockClient({ latencyMs: 0 });
    const acceptSpy = vi.spyOn(api, "acceptProposal");
    const dismissSpy = vi.spyOn(api, "dismissProposal");

    render(<Notifications api={api} />);

    const bell = await screen.findByRole("button", { name: /Propuestas de los agentes: [1-9]/ });
    fireEvent.click(bell);

    const menu = screen.getByRole("menu");
    const initialCount = within(menu).getAllByRole("menuitem").length;

    // Dismiss first proposal
    const firstDismiss = within(menu).getAllByRole("button", { name: /Descartar/ })[0];
    fireEvent.click(firstDismiss);

    await waitFor(() => expect(dismissSpy).toHaveBeenCalledTimes(1));
    expect(screen.getByText("Propuesta descartada.")).toBeInTheDocument();
    expect(within(screen.getByRole("menu")).getAllByRole("menuitem").length).toBe(initialCount - 1);

    // Accept next proposal
    const nextItem = within(screen.getByRole("menu")).getAllByRole("menuitem")[0];
    const acceptBtn = within(nextItem).getAllByRole("button")[0];
    fireEvent.click(acceptBtn);

    await waitFor(() => expect(acceptSpy).toHaveBeenCalledTimes(1));
  });

  it("shows empty state when there are no proposals and error state with retry on failure", async () => {
    const base = createV2MockClient({ latencyMs: 0 });
    let mode: "error" | "empty" = "error";
    const api = {
      ...base,
      listProposals: vi.fn(() =>
        mode === "error" ? Promise.reject(new Error("falló la red")) : Promise.resolve({ items: [] })
      ),
    };

    render(<Notifications api={api} />);

    const bell = screen.getByRole("button", { name: /Propuestas de los agentes: 0/ });
    fireEvent.click(bell);

    expect(await screen.findByText("falló la red")).toBeInTheDocument();

    mode = "empty";
    fireEvent.click(screen.getByRole("button", { name: "Reintentar" }));
    expect(await screen.findByText("Todo al día")).toBeInTheDocument();
    expect(screen.getByText(/No hay propuestas pendientes/)).toBeInTheDocument();
  });

  it("requests browser Notification permission only on explicit user click and handles granted/denied/errors", async () => {
    const api = createV2MockClient({ latencyMs: 0 });
    const requestPermission = vi.fn(async () => "granted" as NotificationPermission);
    const ctor = vi.fn();

    class MockNotification {
      static permission: NotificationPermission = "default";
      static requestPermission = requestPermission;
      constructor(title: string, opts?: NotificationOptions) {
        ctor(title, opts);
      }
    }

    Object.defineProperty(window, "Notification", {
      configurable: true,
      writable: true,
      value: MockNotification,
    });

    render(<Notifications api={api} />);
    const bell = await screen.findByRole("button", { name: /Propuestas de los agentes: [1-9]/ });
    fireEvent.click(bell);

    // Never requested automatically
    expect(requestPermission).not.toHaveBeenCalled();

    fireEvent.click(screen.getByRole("button", { name: "Activar" }));
    await waitFor(() => expect(requestPermission).toHaveBeenCalledTimes(1));
    expect(screen.getByText("Notificaciones del navegador activadas.")).toBeInTheDocument();
    expect(window.localStorage.getItem(BROWSER_NOTIFICATIONS_KEY)).toBe("on");
    expect(ctor).toHaveBeenCalledWith("Bond", expect.any(Object));

    // User can pause local preference
    fireEvent.click(screen.getByRole("button", { name: "Pausar" }));
    expect(window.localStorage.getItem(BROWSER_NOTIFICATIONS_KEY)).toBe("off");
    expect(screen.getByText("Notificaciones del navegador pausadas.")).toBeInTheDocument();
  });

  it("handles unsupported Notification API and thrown permission errors gracefully", async () => {
    const api = createV2MockClient({ latencyMs: 0 });

    Object.defineProperty(window, "Notification", {
      configurable: true,
      writable: true,
      value: undefined,
    });

    const { unmount } = render(<Notifications api={api} />);
    const bell = await screen.findByRole("button", { name: /Propuestas de los agentes: [1-9]/ });
    fireEvent.click(bell);
    expect(screen.getByText("Tu navegador no admite notificaciones.")).toBeInTheDocument();
    unmount();

    // Now test requestPermission throwing
    class ThrowingNotification {
      static permission: NotificationPermission = "default";
      static requestPermission = vi.fn(() => Promise.reject(new Error("blocked")));
    }

    Object.defineProperty(window, "Notification", {
      configurable: true,
      writable: true,
      value: ThrowingNotification,
    });

    render(<Notifications api={api} />);
    const bell2 = await screen.findByRole("button", { name: /Propuestas de los agentes: [1-9]/ });
    fireEvent.click(bell2);
    fireEvent.click(screen.getByRole("button", { name: "Activar" }));
    expect(await screen.findByText("No pudimos activar las notificaciones del navegador.")).toBeInTheDocument();
  });
});
