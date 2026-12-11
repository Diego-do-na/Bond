/**
 * Bond app shell: a sidebar with the five sections (Inicio, Acciones, Dinero, Apps, Agentes),
 * a top bar (period, agent proposals, local AI status) and the screen of the current run step.
 * Sections map onto the run store's steps; the store keeps driving the live flow.
 */
import { useEffect, useMemo, useRef, useState } from "react";
import { Actions } from "./screens/Actions";
import { AgentsLive } from "./screens/AgentsLive";
import { MiniApp } from "./screens/MiniApp";
import Privacy from "./screens/Privacy";
import { Report } from "./screens/Report";
import { Summary } from "./screens/Summary";
import { Upload } from "./screens/Upload";
import { AgentPresence } from "./components/AgentPresence";
import { BondMark } from "./components/BondMark";
import { ErrorScreen } from "./components/ErrorScreen";
import { apiClient, type HealthResponse } from "./api";
import { useRunStore, type RunStore } from "./store/run";
import type { StepId } from "./theme";
import type { StoreApi, UseBoundStore } from "zustand";
import styles from "./App.module.css";

export interface AppProps {
  store?: UseBoundStore<StoreApi<RunStore>>;
  /** Health check for the "IA local" indicator; defaults to the API client. */
  health?: () => Promise<HealthResponse>;
}

export type SectionId = "inicio" | "acciones" | "dinero" | "apps" | "agentes";

const SECTIONS: ReadonlyArray<{
  id: SectionId;
  label: string;
  steps: readonly StepId[];
  icon: string;
}> = [
  { id: "inicio", label: "Inicio", steps: ["upload", "summary"], icon: "M3 11l9-7 9 7v9a1 1 0 0 1-1 1h-5v-6H9v6H4a1 1 0 0 1-1-1z" },
  { id: "acciones", label: "Acciones", steps: ["actions"], icon: "M9 6h11M9 12h11M9 18h11M4 6l1 1 2-2M4 12l1 1 2-2M4 18l1 1 2-2" },
  { id: "dinero", label: "Dinero", steps: ["report"], icon: "M4 20h16M7 16v-6M12 16V5M17 16v-9" },
  { id: "apps", label: "Apps", steps: ["miniapp"], icon: "M4 4h7v7H4zM13 4h7v7h-7zM4 13h7v7H4zM13 13h7v7h-7z" },
  { id: "agentes", label: "Agentes", steps: ["privacy", "agents"], icon: "M12 3a4 4 0 1 1 0 8 4 4 0 0 1 0-8zM4 21c1-4 4-6 8-6s7 2 8 6" },
];

const PERIODS = [
  ["mes", "Mes"],
  ["trimestre", "Trimestre"],
  ["año", "Año"],
] as const;

function Icon({ d }: { d: string }) {
  return (
    <svg className={styles.icon} viewBox="0 0 24 24" aria-hidden="true">
      <path d={d} />
    </svg>
  );
}

function readPref(key: string, fallback: string): string {
  try {
    return window.localStorage.getItem(key) ?? fallback;
  } catch {
    return fallback;
  }
}

function writePref(key: string, value: string) {
  try {
    window.localStorage.setItem(key, value);
  } catch {
    /* storage unavailable: keep the in-memory value */
  }
}

export default function App({ store = useRunStore, health = () => apiClient.health() }: AppProps) {
  const step = store((state) => state.step);
  const status = store((state) => state.status);
  const errors = store((state) => state.errors);
  const actions = store((state) => state.actions);
  const reset = store((state) => state.reset);
  const goToStep = store((state) => state.goToStep);

  const [theme, setTheme] = useState(() => readPref("bond.theme", "claro"));
  const [collapsed, setCollapsed] = useState(
    () =>
      readPref("bond.sidebar", "") === "collapsed" ||
      (typeof window.matchMedia === "function" &&
        window.matchMedia("(max-width: 900px)").matches)
  );
  const [period, setPeriod] = useState<string>("trimestre");
  const [bellOpen, setBellOpen] = useState(false);
  const [localAi, setLocalAi] = useState<boolean | null>(null);
  const bellRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    document.documentElement.dataset.theme = theme;
    writePref("bond.theme", theme);
  }, [theme]);

  useEffect(() => {
    writePref("bond.sidebar", collapsed ? "collapsed" : "open");
  }, [collapsed]);

  useEffect(() => {
    let alive = true;
    health()
      .then((res) => alive && setLocalAi(Boolean(res.ollama)))
      .catch(() => alive && setLocalAi(false));
    return () => {
      alive = false;
    };
    // The health check runs once per mount.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  useEffect(() => {
    if (!bellOpen) return;
    const close = (event: MouseEvent | KeyboardEvent) => {
      if (event instanceof KeyboardEvent && event.key !== "Escape") return;
      if (event instanceof MouseEvent && bellRef.current?.contains(event.target as Node)) return;
      setBellOpen(false);
    };
    document.addEventListener("mousedown", close);
    document.addEventListener("keydown", close);
    return () => {
      document.removeEventListener("mousedown", close);
      document.removeEventListener("keydown", close);
    };
  }, [bellOpen]);

  const proposed = useMemo(
    () => actions.filter((action) => action.status === "proposed"),
    [actions]
  );
  const activeSection =
    SECTIONS.find((section) => section.steps.includes(step))?.id ?? "inicio";

  const openSection = (id: SectionId) => {
    if (id === "inicio") goToStep(status === "completed" ? "summary" : "upload");
    else if (id === "agentes") goToStep(status === "redacting" ? "privacy" : "agents");
    else goToStep(SECTIONS.find((section) => section.id === id)!.steps[0]);
  };

  let content;
  if (status === "error") {
    content = <ErrorScreen errors={errors} onRetry={reset} />;
  } else if (status === "uploading") {
    content = (
      <main className={styles.loading}>
        <AgentPresence
          state="working"
          size={56}
          label="Preparando el análisis…"
          detail="Estamos preparando tus estados de cuenta de forma segura."
        />
      </main>
    );
  } else {
    switch (step) {
      case "upload":
        content = <Upload useStore={store} />;
        break;
      case "privacy":
        content = <Privacy store={store} />;
        break;
      case "agents":
        content = <AgentsLive store={store} />;
        break;
      case "report":
        content = <Report useStore={store} />;
        break;
      case "actions":
        content = <Actions store={store} />;
        break;
      case "miniapp":
        content = <MiniApp useStore={store} />;
        break;
      case "summary":
        content = <Summary useStore={store} />;
        break;
    }
  }

  const night = theme === "noche";

  return (
    <div className={styles.shell} data-collapsed={collapsed || undefined}>
      <div className={styles.blobA} aria-hidden="true" />
      <div className={styles.blobB} aria-hidden="true" />

      <aside className={styles.side}>
        <div className={styles.sideTop}>
          <h1 className={styles.brand} aria-label="Bond">
            <BondMark size={collapsed ? 22 : 26} wordmark={!collapsed} accent="var(--bond-on-dark-2)" />
          </h1>
          <button
            type="button"
            className={styles.iconBtn}
            onClick={() => setCollapsed((value) => !value)}
            aria-label={collapsed ? "Expandir barra" : "Colapsar barra"}
            aria-expanded={!collapsed}
            title={collapsed ? "Expandir barra" : "Colapsar barra"}
          >
            <Icon d="M4 5h16v14H4zM9 5v14" />
          </button>
        </div>

        <nav className={styles.nav} aria-label="Secciones">
          {SECTIONS.map((section) => (
            <button
              key={section.id}
              type="button"
              className={styles.navItem}
              aria-current={activeSection === section.id ? "page" : undefined}
              title={section.label}
              onClick={() => openSection(section.id)}
            >
              <Icon d={section.icon} />
              <span className={styles.label}>{section.label}</span>
              {section.id === "acciones" && proposed.length > 0 && (
                <span className={styles.badge} aria-label={`${proposed.length} por aprobar`}>
                  {proposed.length}
                </span>
              )}
            </button>
          ))}
        </nav>

        <div className={styles.foot}>
          <button
            type="button"
            className={styles.footBtn}
            onClick={() => setTheme(night ? "claro" : "noche")}
            title={night ? "Modo día" : "Modo noche"}
          >
            <Icon
              d={
                night
                  ? "M12 8a4 4 0 1 0 0 8 4 4 0 0 0 0-8zM12 2v2M12 20v2M4.9 4.9l1.4 1.4M17.7 17.7l1.4 1.4M2 12h2M20 12h2M4.9 19.1l1.4-1.4M17.7 6.3l1.4-1.4"
                  : "M20 14.5A8 8 0 0 1 9.5 4 8 8 0 1 0 20 14.5Z"
              }
            />
            <span className={styles.label}>{night ? "Modo día" : "Modo noche"}</span>
          </button>
        </div>
      </aside>

      <div className={styles.main}>
        <div className={styles.top}>
          <div className={styles.seg} role="group" aria-label="Periodo">
            {PERIODS.map(([id, label]) => (
              <button
                key={id}
                type="button"
                aria-pressed={period === id}
                onClick={() => setPeriod(id)}
              >
                {label}
              </button>
            ))}
          </div>
          <span className={styles.grow} />
          <span className={styles.chip} data-on={localAi === true || undefined}>
            <i className={styles.led} aria-hidden="true" />
            {localAi === null
              ? "Revisando IA local…"
              : localAi
                ? "IA local activa"
                : "IA local no disponible"}
          </span>
          <div className={styles.bellWrap} ref={bellRef}>
            <button
              type="button"
              className={styles.bell}
              aria-label={`Propuestas de los agentes: ${proposed.length}`}
              aria-haspopup="true"
              aria-expanded={bellOpen}
              onClick={() => setBellOpen((value) => !value)}
            >
              <Icon d="M6 9a6 6 0 1 1 12 0c0 5 2 7 2 7H4s2-2 2-7M10 20a2 2 0 0 0 4 0" />
              {proposed.length > 0 && <span className={styles.count}>{proposed.length}</span>}
            </button>
            {bellOpen && (
              <div className={styles.pop} role="menu" aria-label="Propuestas de los agentes">
                <p className={styles.popHead}>Esperan tu aprobación</p>
                {proposed.length === 0 ? (
                  <p className={styles.popEmpty}>No hay propuestas pendientes.</p>
                ) : (
                  proposed.map((action) => (
                    <button
                      key={action.id}
                      type="button"
                      role="menuitem"
                      className={styles.popItem}
                      onClick={() => {
                        setBellOpen(false);
                        goToStep("actions");
                      }}
                    >
                      <AgentPresence state="waiting" size={18} />
                      <span>{action.rationale}</span>
                    </button>
                  ))
                )}
              </div>
            )}
          </div>
        </div>

        <div className={styles.content}>{content}</div>

        <footer className={styles.footer}>
          Tus datos se tachan en tu compu antes de salir a internet. Nada se envía sin tu confirmación.
        </footer>
      </div>
    </div>
  );
}
