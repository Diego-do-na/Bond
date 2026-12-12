/**
 * Bond v2 shell: a narrow sidebar (Inicio · Fugas · Dinero · Apps · Agentes), a top bar (global period,
 * proposals bell, local AI / airplane indicator, presentation slot) and the screen of the current hash route.
 * The run store still launches analyses; the old 7-step flow is no longer the navigation.
 */
import { useEffect, useState, type ReactNode } from "react";
import { AgentPresence } from "./components/AgentPresence";
import { BondMark } from "./components/BondMark";
import { CommandPalette } from "./components/CommandPalette";
import { Notifications } from "./components/Notifications";
import { PresentationControls } from "./components/PresentationControls";
import { Button } from "./components/ui";
import { WaveField } from "./components/WaveField";
import { api as defaultApi, BondApiError } from "./api/v2";
import type { AirplaneState, BondV2Client, PeriodKind, PrivacySummary } from "./api/v2/types";
import { buildHash, navigate, useRoute, type SectionId } from "./router";
import { shortPeriodLabel, usePeriod, usePeriodStore } from "./store/period";
import { useRunStore, type RunStore } from "./store/run";
import AgentesScreen from "./screens/agentes";
import AppsScreen from "./screens/apps/AppsScreen";
import DineroScreen from "./screens/dinero/DineroScreen";
import FugasScreen from "./screens/fugas/FugasScreen";
import HomeScreen from "./screens/home/HomeScreen";
import HistorialScreen from "./screens/historial/HistorialScreen";
import type { StoreApi, UseBoundStore } from "zustand";
import styles from "./App.module.css";

export type { SectionId } from "./router";

export interface AppProps {
  store?: UseBoundStore<StoreApi<RunStore>>;
  /** v2 client for the shell's own data (leak counter, proposals, privacy status). */
  v2?: BondV2Client;
  /** Slot in the top bar for presentation-mode controls (another task fills it). */
  presentationSlot?: ReactNode;
}

/** Event fired by the Buscar button and ⌘K / Ctrl+K. Another task listens and opens the palette. */
export const SEARCH_EVENT = "bond:search";

const SECTIONS: ReadonlyArray<{ id: SectionId; label: string; icon: string }> = [
  { id: "inicio", label: "Inicio", icon: "M3 11l9-7 9 7v9a1 1 0 0 1-1 1h-5v-6H9v6H4a1 1 0 0 1-1-1z" },
  { id: "historial", label: "Historial", icon: "M12 7v5l3 2M3 12a9 9 0 1 0 3-6.7M3 4v4h4" },
  { id: "fugas", label: "Fugas", icon: "M12 3s6 6.5 6 11a6 6 0 0 1-12 0c0-4.5 6-11 6-11z" },
  { id: "dinero", label: "Dinero", icon: "M4 20h16M7 16v-6M12 16V5M17 16v-9" },
  { id: "apps", label: "Apps", icon: "M4 4h7v7H4zM13 4h7v7h-7zM4 13h7v7H4zM13 13h7v7h-7z" },
  { id: "agentes", label: "Agentes", icon: "M12 3a4 4 0 1 1 0 8 4 4 0 0 1 0-8zM4 21c1-4 4-6 8-6s7 2 8 6" },
];

const SCREENS: Record<SectionId, () => ReactNode> = {
  inicio: () => <HomeScreen />,
  historial: () => <HistorialScreen />,
  fugas: () => <FugasScreen />,
  dinero: () => <DineroScreen />,
  apps: () => <AppsScreen />,
  agentes: () => <AgentesScreen />,
};

const PERIOD_KINDS: ReadonlyArray<readonly [PeriodKind, string]> = [
  ["month", "Mes"],
  ["quarter", "Trimestre"],
  ["year", "Año"],
];

const COLLAPSE_QUERY = "(max-width: 1023px)";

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

function isNarrow(): boolean {
  return typeof window.matchMedia === "function" && window.matchMedia(COLLAPSE_QUERY).matches;
}

/** Run a client call; never throws synchronously and never rejects. */
export default function App({ store = useRunStore, v2 = defaultApi, presentationSlot }: AppProps) {
  const status = store((state) => state.status);
  const errors = store((state) => state.errors);
  const reset = store((state) => state.reset);
  const startRun = store((state) => state.startRun);

  const route = useRoute();
  const showPeriod = route.section === "fugas" || route.section === "dinero";
  const period = usePeriod();
  const setKind = usePeriodStore((state) => state.setKind);
  const shift = usePeriodStore((state) => state.shift);

  const [theme, setTheme] = useState(() => readPref("bond.theme.v3", "noche"));
  const [collapsed, setCollapsed] = useState(
    () => readPref("bond.sidebar", "") === "collapsed" || isNarrow()
  );
  const [privacy, setPrivacy] = useState<PrivacySummary | null | undefined>(undefined);
  const [privacyError, setPrivacyError] = useState(false);
  const [privacyRetry, setPrivacyRetry] = useState(0);
  const [airplaneOverride, setAirplaneOverride] = useState<boolean | null>(null);
  const [leaksOpen, setLeaksOpen] = useState<number | null>(null);
  const [overviewError, setOverviewError] = useState(false);
  const [overviewRetry, setOverviewRetry] = useState(0);

  useEffect(() => {
    document.documentElement.dataset.theme = theme;
    writePref("bond.theme.v3", theme);
  }, [theme]);

  useEffect(() => {
    writePref("bond.sidebar", collapsed ? "collapsed" : "open");
  }, [collapsed]);

  // Collapse automatically when the window drops under 1024 px.
  useEffect(() => {
    if (typeof window.matchMedia !== "function") return;
    const query = window.matchMedia(COLLAPSE_QUERY);
    const onChange = (event: MediaQueryListEvent) => {
      if (event.matches) setCollapsed(true);
    };
    query.addEventListener?.("change", onChange);
    return () => query.removeEventListener?.("change", onChange);
  }, []);

  useEffect(() => {
    let alive = true;
    setAirplaneOverride(null);
    setPrivacy(undefined);
    setPrivacyError(false);
    v2
      .privacySummary()
      .then((res) => alive && setPrivacy(res))
      .catch(() => {
        if (!alive) return;
        setPrivacy(null);
        setPrivacyError(true);
      });
    return () => {
      alive = false;
    };
  }, [v2, privacyRetry]);

  useEffect(() => {
    let alive = true;
    setOverviewError(false);
    v2
      .overview(period)
      .then((res) => alive && setLeaksOpen(res.leaks_open))
      .catch((err: unknown) => {
        if (!alive) return;
        if (err instanceof BondApiError && err.code === "no_data") {
          setLeaksOpen(0);
          return;
        }
        setOverviewError(true);
      });
    return () => {
      alive = false;
    };
  }, [v2, period.kind, period.ref, overviewRetry]); // eslint-disable-line react-hooks/exhaustive-deps

  // ⌘K / Ctrl+K opens the search palette.
  useEffect(() => {
    const onKey = (event: KeyboardEvent) => {
      if ((event.metaKey || event.ctrlKey) && event.key.toLowerCase() === "k") {
        event.preventDefault();
        window.dispatchEvent(new CustomEvent(SEARCH_EVENT));
      }
    };
    document.addEventListener("keydown", onKey);
    return () => document.removeEventListener("keydown", onKey);
  }, []);

  const night = theme === "noche";
  const airplane = airplaneOverride ?? privacy?.airplane === true;
  const localAi = privacy?.local_model_available === true;
  const redactedLabel = privacy
    ? `Esta compu: local · ${privacy.mode} · ${privacy.redacted_total} tachados`
    : "Esta compu: local";
  const running = status === "uploading" || status === "redacting" || status === "running";

  const openSearch = () => window.dispatchEvent(new CustomEvent(SEARCH_EVENT));

  const handleAirplaneChange = (next: AirplaneState) => {
    setAirplaneOverride(next.airplane);
    setPrivacy((prev) => (prev ? { ...prev, airplane: next.airplane, mode: next.mode } : prev));
  };

  const handleRunDemo = () => {
    navigate({ section: "inicio" });
    void startRun("demo");
  };

  return (
    <div className={styles.shell} data-collapsed={collapsed || undefined}>
      <WaveField />
      <aside className={styles.side}>
        <div className={styles.sideTop}>
          <h1 className={styles.brand} aria-label="Bond">
            <BondMark size={collapsed ? 22 : 24} wordmark={!collapsed} accent="var(--bond-side-text-2)" />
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
            <a
              key={section.id}
              className={styles.navItem}
              href={buildHash({ section: section.id })}
              aria-current={route.section === section.id ? "page" : undefined}
              title={section.label}
            >
              <Icon d={section.icon} />
              <span className={styles.label}>{section.label}</span>
              {section.id === "fugas" && leaksOpen !== null && leaksOpen > 0 && (
                <span className={styles.badge} aria-label={`${leaksOpen} fugas abiertas`}>
                  {leaksOpen}
                </span>
              )}
            </a>
          ))}
        </nav>

        <div className={styles.foot}>
          <button
            type="button"
            className={`${styles.footBtn} ${styles.addData}`}
            onClick={() => navigate({ section: "dinero", tab: "fuentes" })}
            title="Subir estados de cuenta (.csv o .pdf)"
          >
            <Icon d="M12 4v12M6 10l6-6 6 6M4 20h16" />
            <span className={styles.label}>Agregar estados de cuenta</span>
          </button>
          <p className={styles.status} title={redactedLabel}>
            <i className={styles.led} data-on={airplane || localAi || undefined} aria-hidden="true" />
            <span className={styles.label}>
              {airplane
                ? "Modo avión"
                : privacyError
                  ? "Estado local no disponible"
                  : privacy === undefined
                    ? "Revisando IA local…"
                    : localAi
                      ? "IA local activa"
                      : "IA local no disponible"}
            </span>
          </p>
          <button type="button" className={styles.footBtn} onClick={openSearch} title="Buscar (⌘K)">
            <Icon d="M11 4a7 7 0 1 1 0 14 7 7 0 0 1 0-14zM21 21l-5-5" />
            <span className={styles.label}>Buscar</span>
            <kbd className={styles.label}>⌘K</kbd>
          </button>
          <button
            type="button"
            className={styles.footBtn}
            onClick={() => setTheme(night ? "claro" : "noche")}
            title={night ? "Modo claro" : "Modo noche"}
          >
            <Icon
              d={
                night
                  ? "M12 8a4 4 0 1 0 0 8 4 4 0 0 0 0-8zM12 2v2M12 20v2M4.9 4.9l1.4 1.4M17.7 17.7l1.4 1.4M2 12h2M20 12h2M4.9 19.1l1.4-1.4M17.7 6.3l1.4-1.4"
                  : "M20 14.5A8 8 0 0 1 9.5 4 8 8 0 1 0 20 14.5Z"
              }
            />
            <span className={styles.label}>{night ? "Modo claro" : "Modo noche"}</span>
          </button>
        </div>
      </aside>

      <div className={styles.main}>
        <header className={styles.top}>
          {showPeriod && (<>
          <div className={styles.seg} role="group" aria-label="Periodo">
            {PERIOD_KINDS.map(([kind, label]) => (
              <button key={kind} type="button" aria-pressed={period.kind === kind} onClick={() => setKind(kind)}>
                {label}
              </button>
            ))}
          </div>
          <div className={styles.stepper} role="group" aria-label="Navegar periodo">
            <button type="button" className={styles.arrow} onClick={() => shift(-1)} aria-label="Periodo anterior">
              <Icon d="M15 5l-7 7 7 7" />
            </button>
            <span className={styles.periodLabel} aria-live="polite">
              {shortPeriodLabel(period)}
            </span>
            <button type="button" className={styles.arrow} onClick={() => shift(1)} aria-label="Periodo siguiente">
              <Icon d="M9 5l7 7-7 7" />
            </button>
          </div>
          </>)}
          <span className={styles.grow} />
          <div className={styles.presentation} data-slot="presentation">
            {presentationSlot ?? <PresentationControls api={v2} />}
          </div>
          <Notifications api={v2} />
        </header>

        {status === "error" && (
          <div className={styles.runBanner} role="alert" data-tone="error">
            <span>{errors[errors.length - 1]?.message ?? "No pudimos completar el análisis."}</span>
            <Button type="button" variant="secondary" onClick={reset}>
              Reintentar
            </Button>
          </div>
        )}
        {privacyError && (
          <div className={styles.runBanner} role="alert">
            <span>No pude revisar el estado de privacidad local.</span>
            <Button type="button" variant="secondary" onClick={() => setPrivacyRetry((value) => value + 1)}>
              Reintentar estado local
            </Button>
          </div>
        )}
        {overviewError && (
          <div className={styles.runBanner} role="alert">
            <span>No pude actualizar el contador de fugas.</span>
            <Button type="button" variant="secondary" onClick={() => setOverviewRetry((value) => value + 1)}>
              Reintentar resumen
            </Button>
          </div>
        )}
        {running && (
          <div className={styles.runBanner}>
            <AgentPresence
              state="working"
              size={24}
              label="Analizando tus estados de cuenta…"
              detail="Todo se tacha en tu compu antes de salir a internet."
            />
          </div>
        )}

        <main className={styles.content} id="contenido">
          {SCREENS[route.section]()}
        </main>

        <footer className={styles.footer}>
          Tus datos se tachan en tu compu antes de salir a internet. Nada se envía sin tu confirmación.
        </footer>
      </div>

      <CommandPalette
        api={v2}
        airplane={airplane}
        onAirplaneChange={handleAirplaneChange}
        onRunDemo={handleRunDemo}
        eventName={SEARCH_EVENT}
        listenShortcut={false}
      />
    </div>
  );
}
