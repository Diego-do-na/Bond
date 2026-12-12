import { createElement } from "react";
import { act, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { BondApiError, createV2MockClient } from "../../api/v2";
import { AGENT_DRAFT_KEY } from "../../screens/home/homeUtils";
import { usePeriodStore } from "../../store/period";
import {
  CHAINED_QUESTION,
  COTIZADOR_APP_ID,
  PRESENTATION_SCRIPT,
  PROPOSAL_AGENT_DRAFT,
  SPORTS_WORLD_LEAK_ID,
  SUBSCRIPTIONS_QUESTION,
  createPresentationStore,
} from "../../store/presentation";
import { PresentationControls } from "./PresentationControls";

beforeEach(() => {
  window.location.hash = "";
  window.sessionStorage.clear();
  usePeriodStore.getState().setPeriod({ kind: "month", ref: "2026-11" });
});

afterEach(() => {
  vi.useRealTimers();
});

describe("presentation store & script (mock)", () => {
  it("reports available when /v2/demo/reset responds and unavailable when disabled", async () => {
    const store = createPresentationStore();
    const okApi = createV2MockClient({ latencyMs: 0, stepIntervalMs: 0 });
    expect(await store.getState().checkAvailability(okApi)).toBe(true);
    expect(store.getState().available).toBe(true);
    expect(store.getState().status).toBe("idle");

    const disabledStore = createPresentationStore();
    const disabledApi = {
      ...createV2MockClient({ latencyMs: 0, stepIntervalMs: 0 }),
      demoReset: () =>
        Promise.reject(new BondApiError("El modo demo está apagado.", 403, "demo_disabled")),
    };
    expect(await disabledStore.getState().checkAvailability(disabledApi)).toBe(false);
    expect(disabledStore.getState().available).toBe(false);
    expect(disabledStore.getState().status).toBe("unavailable");
  });

  it("walks through all 10 steps of the script against the v2 mock client", async () => {
    const api = createV2MockClient({ latencyMs: 0, stepIntervalMs: 0 });
    const store = createPresentationStore();
    const demoResetSpy = vi.spyOn(api, "demoReset");

    const visitedHashes: string[] = [];
    const askedQuestions: string[] = [];
    const draftedAgents: string[] = [];

    const overrides = {
      navigate: (hash: string) => {
        visitedHashes.push(hash);
        window.location.hash = hash;
      },
      askBond: (question: string) => {
        askedQuestions.push(question);
      },
      openAgentDraft: (text: string) => {
        draftedAgents.push(text);
        window.sessionStorage.setItem(AGENT_DRAFT_KEY, text);
        const hash = `#/agentes/crear?draft=${encodeURIComponent(text)}`;
        visitedHashes.push(hash);
        window.location.hash = hash;
      },
    };

    const widgetsBefore = (await api.listWidgets()).items.length;

    // Step 1: Inicio con widgets
    const started = await store.getState().start(api, overrides);
    expect(started).toBe(true);
    expect(demoResetSpy).toHaveBeenCalledTimes(1);
    expect(store.getState().status).toBe("playing");
    expect(store.getState().stepIndex).toBe(0);
    expect(store.getState().steps[0].id).toBe("inicio-widgets");
    expect(window.location.hash).toBe("#/inicio");
    expect(usePeriodStore.getState().kind).toBe("quarter");

    // Step 2: Bond notó
    await store.getState().next(api, overrides);
    expect(store.getState().stepIndex).toBe(1);
    expect(store.getState().steps[1].id).toBe("bond-noto");
    expect(window.location.hash).toBe("#/inicio");

    // Step 3: Pregunta suscripciones este trimestre
    await store.getState().next(api, overrides);
    expect(store.getState().stepIndex).toBe(2);
    expect(store.getState().steps[2].id).toBe("ask-subscriptions");
    expect(askedQuestions).toEqual([SUBSCRIPTIONS_QUESTION]);

    // Step 4: Pregunta encadenada "¿y el trimestre pasado?"
    await store.getState().next(api, overrides);
    expect(store.getState().stepIndex).toBe(3);
    expect(store.getState().steps[3].id).toBe("ask-chained");
    expect(askedQuestions).toEqual([SUBSCRIPTIONS_QUESTION, CHAINED_QUESTION]);

    // Step 5: Fijar widget (creates widget via v2 API when button is not mounted)
    await store.getState().next(api, overrides);
    expect(store.getState().stepIndex).toBe(4);
    expect(store.getState().steps[4].id).toBe("pin-widget");
    const widgetsAfter = (await api.listWidgets()).items.length;
    expect(widgetsAfter).toBe(widgetsBefore + 1);

    // Step 6: Fugas con Sports World abierta
    await store.getState().next(api, overrides);
    expect(store.getState().stepIndex).toBe(5);
    expect(store.getState().steps[5].id).toBe("fugas-sports-world");
    expect(window.location.hash).toBe(`#/fugas/${SPORTS_WORLD_LEAK_ID}`);

    // Step 7: Apps editar cotizador con diff
    await store.getState().next(api, overrides);
    expect(store.getState().stepIndex).toBe(6);
    expect(store.getState().steps[6].id).toBe("apps-cotizador-diff");
    expect(window.location.hash).toBe(`#/apps/${COTIZADOR_APP_ID}`);

    // Step 8: Agentes mapa en vivo
    await store.getState().next(api, overrides);
    expect(store.getState().stepIndex).toBe(7);
    expect(store.getState().steps[7].id).toBe("agentes-mapa");
    expect(window.location.hash).toBe("#/agentes/equipo");

    // Step 9: Crear agente desde una propuesta
    await store.getState().next(api, overrides);
    expect(store.getState().stepIndex).toBe(8);
    expect(store.getState().steps[8].id).toBe("crear-agente-propuesta");
    expect(draftedAgents).toEqual([PROPOSAL_AGENT_DRAFT]);
    expect(window.sessionStorage.getItem(AGENT_DRAFT_KEY)).toBe(PROPOSAL_AGENT_DRAFT);
    expect(window.location.hash).toContain("#/agentes/crear?draft=");

    // Step 10: Privacidad con 0 datos personales
    await store.getState().next(api, overrides);
    expect(store.getState().stepIndex).toBe(9);
    expect(store.getState().steps[9].id).toBe("privacidad-cero-datos");
    expect(window.location.hash).toBe("#/agentes/permisos");

    // Advancing past the last step marks finished
    await store.getState().next(api, overrides);
    expect(store.getState().status).toBe("finished");

    // Total beats match script
    expect(PRESENTATION_SCRIPT).toHaveLength(10);
    expect(visitedHashes.length).toBeGreaterThanOrEqual(8);
  });

  it("handles pause, resume, prev, goTo, exit, and demoReset errors", async () => {
    const api = createV2MockClient({ latencyMs: 0, stepIntervalMs: 0 });
    const store = createPresentationStore();

    await store.getState().start(api);
    store.getState().pause();
    expect(store.getState().status).toBe("paused");

    store.getState().resume();
    expect(store.getState().status).toBe("playing");

    store.getState().togglePause();
    expect(store.getState().status).toBe("paused");

    await store.getState().goTo(5, api);
    expect(store.getState().stepIndex).toBe(5);
    await store.getState().prev(api);
    expect(store.getState().stepIndex).toBe(4);

    store.getState().exit();
    expect(store.getState().status).toBe("idle");
    expect(store.getState().stepIndex).toBe(0);

    // Error state on demoReset failure
    const failingApi = {
      ...api,
      demoReset: () => Promise.reject(new Error("Sin conexión al reiniciar demo")),
    };
    const ok = await store.getState().start(failingApi);
    expect(ok).toBe(false);
    expect(store.getState().status).toBe("error");
    expect(store.getState().error).toContain("Sin conexión");
  });
});

describe("PresentationControls UI & shortcuts", () => {
  it("hides the button when /v2/demo/reset is disabled", async () => {
    const store = createPresentationStore();
    const disabledApi = {
      ...createV2MockClient({ latencyMs: 0, stepIntervalMs: 0 }),
      demoReset: () =>
        Promise.reject(new BondApiError("El modo demo está apagado.", 403, "demo_disabled")),
    };
    const { container } = render(
      createElement(PresentationControls, { api: disabledApi, store, autoAdvance: false })
    );

    await waitFor(() => expect(store.getState().available).toBe(false));
    expect(container).toBeEmptyDOMElement();
  });

  it("starts presentation on click and responds to Space, ArrowRight, ArrowLeft and Escape", async () => {
    const api = createV2MockClient({ latencyMs: 0, stepIntervalMs: 0 });
    const store = createPresentationStore();

    render(createElement(PresentationControls, { api, store, autoAdvance: false }));

    const startBtn = await screen.findByRole("button", { name: "Iniciar modo presentación" });
    fireEvent.click(startBtn);

    const dock = await screen.findByRole("region", { name: "Controles de presentación" });
    expect(dock).toBeInTheDocument();
    expect(screen.getByText("01 / 10")).toBeInTheDocument();
    expect(screen.getByText("En curso")).toBeInTheDocument();

    // Space pauses
    fireEvent.keyDown(window, { key: " ", code: "Space" });
    expect(screen.getByText("En pausa")).toBeInTheDocument();

    // Space resumes
    fireEvent.keyDown(window, { key: " ", code: "Space" });
    expect(screen.getByText("En curso")).toBeInTheDocument();

    // ArrowRight advances
    await act(async () => {
      fireEvent.keyDown(window, { key: "ArrowRight" });
    });
    expect(screen.getByText("02 / 10")).toBeInTheDocument();

    // ArrowLeft goes back
    await act(async () => {
      fireEvent.keyDown(window, { key: "ArrowLeft" });
    });
    expect(screen.getByText("01 / 10")).toBeInTheDocument();

    // Escape exits
    fireEvent.keyDown(window, { key: "Escape" });
    expect(screen.queryByRole("region", { name: "Controles de presentación" })).not.toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Iniciar modo presentación" })).toBeInTheDocument();
  });

  it("ignores Space and ArrowRight while focused inside an input", async () => {
    const api = createV2MockClient({ latencyMs: 0, stepIntervalMs: 0 });
    const store = createPresentationStore();

    render(
      createElement(
        "div",
        null,
        createElement("input", { "aria-label": "Pregunta libre" }),
        createElement(PresentationControls, { api, store, available: true, autoAdvance: false })
      )
    );

    fireEvent.click(screen.getByRole("button", { name: "Iniciar modo presentación" }));
    await screen.findByRole("region", { name: "Controles de presentación" });

    const input = screen.getByLabelText("Pregunta libre");
    input.focus();
    fireEvent.keyDown(input, { key: " ", code: "Space" });
    fireEvent.keyDown(input, { key: "ArrowRight" });

    expect(store.getState().status).toBe("playing");
    expect(store.getState().stepIndex).toBe(0);
  });

  it("auto-advances when playing and stops advancing when paused", async () => {
    vi.useFakeTimers();
    const api = createV2MockClient({ latencyMs: 0, stepIntervalMs: 0 });
    const store = createPresentationStore();

    render(createElement(PresentationControls, { api, store, available: true, autoAdvance: true }));

    await act(async () => {
      fireEvent.click(screen.getByRole("button", { name: "Iniciar modo presentación" }));
    });
    expect(store.getState().stepIndex).toBe(0);

    await act(async () => {
      await vi.advanceTimersByTimeAsync(PRESENTATION_SCRIPT[0].durationMs + 50);
    });
    expect(store.getState().stepIndex).toBe(1);

    // Pause and verify timer does not advance further
    fireEvent.keyDown(window, { key: " ", code: "Space" });
    expect(store.getState().status).toBe("paused");

    await act(async () => {
      await vi.advanceTimersByTimeAsync(20000);
    });
    expect(store.getState().stepIndex).toBe(1);
  });

  it("shows an error alert with retry when demoReset fails", async () => {
    const baseApi = createV2MockClient({ latencyMs: 0, stepIntervalMs: 0 });
    let shouldFail = true;
    const flakyApi = {
      ...baseApi,
      demoReset: () =>
        shouldFail
          ? Promise.reject(new Error("Fallo temporal al reiniciar"))
          : baseApi.demoReset(),
    };
    const store = createPresentationStore();

    render(
      createElement(PresentationControls, {
        api: flakyApi,
        store,
        available: true,
        autoAdvance: false,
      })
    );

    fireEvent.click(screen.getByRole("button", { name: "Iniciar modo presentación" }));
    const alert = await screen.findByRole("alert");
    expect(alert).toHaveTextContent("Fallo temporal al reiniciar");

    shouldFail = false;
    fireEvent.click(screen.getByRole("button", { name: "Reintentar" }));
    await waitFor(() => expect(store.getState().status).toBe("playing"));
    expect(screen.getByText("01 / 10")).toBeInTheDocument();
  });
});
