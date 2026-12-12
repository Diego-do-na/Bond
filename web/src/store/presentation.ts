/**
 * Presentation mode store (`usePresentationStore`) and deterministic demo script.
 *
 * Drives the one-click video-paced walkthrough of Bond v2:
 *  1. Inicio con widgets
 *  2. "Bond notó"
 *  3. Pregunta: "¿Cuánto gasté en suscripciones este trimestre?"
 *  4. Pregunta encadenada: "¿y el trimestre pasado?"
 *  5. Fijar widget en Inicio
 *  6. Fugas con Sports World abierta
 *  7. Apps: editar cotizador con diff
 *  8. Agentes: mapa en vivo
 *  9. Crear agente desde una propuesta
 * 10. Privacidad con 0 datos personales
 *
 * Data flows strictly through `BondV2Client` (`web/src/api/v2`).
 */
import { create, type StoreApi, type UseBoundStore } from "zustand";
import type { BondV2Client, WidgetQuery } from "../api/v2/types";
import { navigate as defaultNavigate } from "../router";
import { askBond as defaultAskBond, openAgentDraft as defaultOpenAgentDraft } from "../screens/home/homeUtils";
import { usePeriodStore } from "./period";

export type PresentationStatus =
  | "idle"
  | "checking"
  | "unavailable"
  | "resetting"
  | "playing"
  | "paused"
  | "finished"
  | "error";

export type PresentationStepId =
  | "inicio-widgets"
  | "bond-noto"
  | "ask-subscriptions"
  | "ask-chained"
  | "pin-widget"
  | "fugas-sports-world"
  | "apps-cotizador-diff"
  | "agentes-mapa"
  | "crear-agente-propuesta"
  | "privacidad-cero-datos";

export interface PresentationStepContext {
  api: BondV2Client;
  navigate: (hash: string) => void;
  askBond: (question: string) => void;
  openAgentDraft: (text: string) => void;
}

export interface PresentationStep {
  id: PresentationStepId;
  title: string;
  caption: string;
  route: string;
  durationMs: number;
  voiceover: string;
  run: (ctx: PresentationStepContext) => Promise<void> | void;
}

export const SUBSCRIPTIONS_QUESTION = "¿Cuánto gasté en suscripciones este trimestre?";
export const CHAINED_QUESTION = "¿y el trimestre pasado?";
export const PROPOSAL_AGENT_DRAFT = "Avísame si gasto más de 2500 en transporte al mes";
export const SPORTS_WORLD_LEAK_ID = "LK-001";
export const COTIZADOR_APP_ID = "app-cotizador";

const FALLBACK_PIN_QUERY: WidgetQuery = {
  intent: "spend_total",
  slots: {
    metric: "spend",
    category: "Suscripciones",
    merchant: null,
    period: { kind: "quarter", ref: "2026-Q3" },
  },
};

function prefersReducedMotion(): boolean {
  return (
    typeof window !== "undefined" &&
    typeof window.matchMedia === "function" &&
    window.matchMedia("(prefers-reduced-motion: reduce)").matches
  );
}

function scrollIntoViewIfPresent(selector: string): void {
  if (typeof document === "undefined") return;
  const el = document.querySelector(selector);
  if (!el || typeof el.scrollIntoView !== "function") return;
  el.scrollIntoView({
    block: "center",
    behavior: prefersReducedMotion() ? "auto" : "smooth",
  });
}

function clickPinButtonIfPresent(): boolean {
  if (typeof document === "undefined") return false;
  const buttons = Array.from(document.querySelectorAll("button"));
  const pinButtons = buttons.filter(
    (btn) => !btn.disabled && btn.textContent?.trim() === "Fijar en Inicio"
  );
  const target = pinButtons[pinButtons.length - 1];
  if (!target) return false;
  target.click();
  return true;
}

export const PRESENTATION_SCRIPT: readonly PresentationStep[] = [
  {
    id: "inicio-widgets",
    title: "Inicio con widgets vivos",
    caption: "Tus métricas clave recalculadas directo desde tus estados de cuenta.",
    route: "#/inicio",
    durationMs: 5000,
    voiceover:
      "Bond vive en tu compu. En Inicio tienes tus widgets vivos con el gasto real del trimestre, sin hojas de cálculo.",
    run: ({ navigate }) => {
      navigate("#/inicio");
    },
  },
  {
    id: "bond-noto",
    title: "Bond notó",
    caption: "Propuestas proactivas de cargos próximos, anomalías y fugas nuevas.",
    route: "#/inicio",
    durationMs: 5000,
    voiceover:
      "Sin que preguntes, Bond detecta cargos que vienen mañana, recibos fuera de rango y pruebas gratis convertidas.",
    run: ({ navigate }) => {
      navigate("#/inicio");
      scrollIntoViewIfPresent("#home-noto-title");
    },
  },
  {
    id: "ask-subscriptions",
    title: "Pregunta al Consultor",
    caption: `«${SUBSCRIPTIONS_QUESTION}»`,
    route: "#/inicio",
    durationMs: 6500,
    voiceover:
      "También puedes preguntarle directo: cuánto gastaste en suscripciones este trimestre. Responde con cifras, gráfica y traza.",
    run: ({ navigate, askBond }) => {
      navigate("#/inicio");
      askBond(SUBSCRIPTIONS_QUESTION);
    },
  },
  {
    id: "ask-chained",
    title: "Pregunta encadenada",
    caption: `«${CHAINED_QUESTION}» — hereda categoría e intención.`,
    route: "#/inicio",
    durationMs: 6500,
    voiceover:
      "Si preguntas «¿y el trimestre pasado?», el Consultor reutiliza el contexto y compara contra el periodo anterior.",
    run: ({ askBond }) => {
      askBond(CHAINED_QUESTION);
    },
  },
  {
    id: "pin-widget",
    title: "Fijar en Inicio",
    caption: "Convierte cualquier respuesta estructurada en un widget vivo.",
    route: "#/inicio",
    durationMs: 4500,
    voiceover:
      "Con un clic fijas esa consulta como widget vivo en Inicio para que se actualice cada mes automáticamente.",
    run: async ({ api }) => {
      const clicked = clickPinButtonIfPresent();
      if (!clicked) {
        await api.createWidget({
          title: "Suscripciones · trimestre pasado",
          query: FALLBACK_PIN_QUERY,
        });
      }
    },
  },
  {
    id: "fugas-sports-world",
    title: "Fugas · Sports World",
    caption: "Evidencia cronológica, confianza calibrada, correo de baja y reclamo formal.",
    route: `#/fugas/${SPORTS_WORLD_LEAK_ID}`,
    durationMs: 6000,
    voiceover:
      "En Fugas ves cada cargo con línea de tiempo, cómo se calculó y el correo listo para cancelar. Nada se envía sin tu confirmación.",
    run: ({ navigate }) => {
      navigate(`#/fugas/${SPORTS_WORLD_LEAK_ID}`);
    },
  },
  {
    id: "apps-cotizador-diff",
    title: "Apps · Cotizador con diff",
    caption: "Reemplaza software caro con una mini-app editable en lenguaje natural.",
    route: `#/apps/${COTIZADOR_APP_ID}`,
    durationMs: 6500,
    voiceover:
      "En lugar de pagar Alegra cada mes, Bond construye un cotizador propio. Puedes editarlo en español y revisar el diff antes de aplicar.",
    run: ({ navigate }) => {
      navigate(`#/apps/${COTIZADOR_APP_ID}`);
    },
  },
  {
    id: "agentes-mapa",
    title: "Agentes · Mapa en vivo",
    caption: "Coordinador, Auditor, Negociador, Constructor y Consultor con presupuesto controlado.",
    route: "#/agentes/equipo",
    durationMs: 6000,
    voiceover:
      "Detrás hay un equipo de agentes con roles claros, medidor de presupuesto y pausa en un clic.",
    run: ({ navigate }) => {
      navigate("#/agentes/equipo");
    },
  },
  {
    id: "crear-agente-propuesta",
    title: "Crear agente desde propuesta",
    caption: "Lenguaje natural → spec YAML validada → prueba contra tu historial.",
    route: `#/agentes/crear?draft=${encodeURIComponent(PROPOSAL_AGENT_DRAFT)}`,
    durationMs: 6500,
    voiceover:
      "Desde una propuesta creas tu propio agente: ves su YAML, lo pruebas contra tu historial y solo puede leer o proponer.",
    run: ({ openAgentDraft }) => {
      openAgentDraft(PROPOSAL_AGENT_DRAFT);
    },
  },
  {
    id: "privacidad-cero-datos",
    title: "Privacidad · 0 datos personales",
    caption: "Todo se tacha en tu compu antes de salir. Monitor de salida y modo avión.",
    route: "#/agentes/permisos",
    durationMs: 6000,
    voiceover:
      "En Privacidad compruebas que cero datos personales salen sin tachar, con monitor de salida y modo avión local.",
    run: ({ navigate }) => {
      navigate("#/agentes/permisos");
    },
  },
];

export interface PresentationState {
  status: PresentationStatus;
  available: boolean | null;
  stepIndex: number;
  steps: readonly PresentationStep[];
  error: string | null;
  lastResetSeeded: Record<string, number> | null;
  stepRunCount: number;

  checkAvailability: (api: BondV2Client) => Promise<boolean>;
  start: (api: BondV2Client, overrides?: Partial<PresentationStepContext>) => Promise<boolean>;
  pause: () => void;
  resume: () => void;
  togglePause: () => void;
  next: (api: BondV2Client, overrides?: Partial<PresentationStepContext>) => Promise<void>;
  prev: (api: BondV2Client, overrides?: Partial<PresentationStepContext>) => Promise<void>;
  goTo: (
    index: number,
    api: BondV2Client,
    overrides?: Partial<PresentationStepContext>
  ) => Promise<void>;
  exit: () => void;
  resetStore: () => void;
}

function makeContext(
  api: BondV2Client,
  overrides?: Partial<PresentationStepContext>
): PresentationStepContext {
  return {
    api,
    navigate: overrides?.navigate ?? defaultNavigate,
    askBond: overrides?.askBond ?? defaultAskBond,
    openAgentDraft: overrides?.openAgentDraft ?? defaultOpenAgentDraft,
  };
}

function errorText(err: unknown, fallback: string): string {
  return err instanceof Error && err.message ? err.message : fallback;
}

export function createPresentationStore(
  steps: readonly PresentationStep[] = PRESENTATION_SCRIPT
): UseBoundStore<StoreApi<PresentationState>> {
  return create<PresentationState>((set, get) => {
    async function runStepAt(
      index: number,
      api: BondV2Client,
      overrides?: Partial<PresentationStepContext>
    ): Promise<void> {
      const clamped = Math.max(0, Math.min(index, steps.length - 1));
      const step = steps[clamped];
      if (!step) return;
      set((state) => ({
        stepIndex: clamped,
        error: null,
        stepRunCount: state.stepRunCount + 1,
      }));
      try {
        await step.run(makeContext(api, overrides));
      } catch (err) {
        set({
          status: "error",
          error: errorText(err, `No pude ejecutar el paso «${step.title}».`),
        });
      }
    }

    return {
      status: "idle",
      available: null,
      stepIndex: 0,
      steps,
      error: null,
      lastResetSeeded: null,
      stepRunCount: 0,

      checkAvailability: async (api) => {
        set({ status: "checking" });
        try {
          // Read-only probe: resetting here would wipe the demo on every page load.
          const result = await api.demoStatus();
          const ok = result?.enabled === true;
          set({
            available: ok,
            status: ok ? "idle" : "unavailable",
          });
          return ok;
        } catch {
          set({ available: false, status: "unavailable" });
          return false;
        }
      },

      start: async (api, overrides) => {
        set({ status: "resetting", error: null, stepIndex: 0 });
        try {
          const result = await api.demoReset();
          if (result?.status !== "ok") {
            set({
              status: "error",
              error: "El modo demo no respondió correctamente al reiniciar.",
            });
            return false;
          }
          usePeriodStore.getState().setPeriod({ kind: "quarter", ref: "2026-Q4" });
          set({
            available: true,
            status: "playing",
            lastResetSeeded: result.seeded,
            error: null,
          });
          await runStepAt(0, api, overrides);
          return get().status !== "error";
        } catch (err) {
          set({
            status: "error",
            error: errorText(err, "No pude reiniciar los datos de demo."),
          });
          return false;
        }
      },

      pause: () => {
        if (get().status === "playing") {
          set({ status: "paused" });
        }
      },

      resume: () => {
        if (get().status === "paused") {
          set({ status: "playing" });
        }
      },

      togglePause: () => {
        const current = get().status;
        if (current === "playing") set({ status: "paused" });
        else if (current === "paused") set({ status: "playing" });
      },

      next: async (api, overrides) => {
        const { stepIndex, steps: list } = get();
        if (stepIndex + 1 >= list.length) {
          set({ status: "finished", error: null });
          return;
        }
        await runStepAt(stepIndex + 1, api, overrides);
      },

      prev: async (api, overrides) => {
        const { stepIndex, status } = get();
        const target = status === "finished" ? get().steps.length - 1 : Math.max(0, stepIndex - 1);
        if (status === "finished") {
          set({ status: "paused" });
        }
        await runStepAt(target, api, overrides);
      },

      goTo: async (index, api, overrides) => {
        if (get().status === "finished" || get().status === "error") {
          set({ status: "paused" });
        }
        await runStepAt(index, api, overrides);
      },

      exit: () => {
        set((state) => ({
          status: state.available === false ? "unavailable" : "idle",
          stepIndex: 0,
          error: null,
        }));
      },

      resetStore: () => {
        set({
          status: "idle",
          available: null,
          stepIndex: 0,
          error: null,
          lastResetSeeded: null,
          stepRunCount: 0,
        });
      },
    };
  });
}

export const usePresentationStore = createPresentationStore();
