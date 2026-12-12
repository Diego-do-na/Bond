/**
 * Bond v2 shell: a narrow sidebar (Inicio · Fugas · Dinero · Apps · Agentes), a top bar (global period,
 * proposals bell, local AI / airplane indicator, presentation slot) and the screen of the current hash route.
 * The run store still launches analyses; the old 7-step flow is no longer the navigation.
 */
import { useEffect, useState, type ReactNode } from "react";
import { AgentPresence } from "./components/AgentPresence";
import { BondMark } from "./components/BondMark";
import { Button } from "./components/ui";
import { api as defaultApi } from "./api/v2";
import type { BondV2Client, PeriodKind, PrivacySummary, Proposal } from "./api/v2/types";
import { buildHash, navigate, useRoute, type SectionId } from "./router";
import { shortPeriodLabel, usePeriod, usePeriodStore } from "./store/period";
import { useRunStore, type RunStore } from "./store/run";
import AgentesScreen from "./screens/agentes";
import AppsScreen from "./screens/apps/AppsScreen";
import DineroScreen from "./screens/dinero/DineroScreen";
import FugasScreen from "./screens/fugas/FugasScreen";
import HomeScreen from "./screens/home/HomeScreen";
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
  { id: "fugas", label: "Fugas", icon: "M12 3s6 6.5 6 11a6 6 0 0 1-12 0c0-4.5 6-11 6-11z" },
  { id: "dinero", label: "Dinero", icon: "M4 20h16M7 16v-6M12 16V5M17 16v-9" },
  { id: "apps", label: "Apps", icon: "M4 4h7v7H4zM13 4h7v7h-7zM4 13h7v7H4zM13 13h7v7h-7z" },
  { id: "agentes", label: "Agentes", icon: "M12 3a4 4 0 1 1 0 8 4 4 0 0 1 0-8zM4 21c1-4 4-6 8-6s7 2 8 6" },
];

const SCREENS: Record<SectionId, () => ReactNode> = {
  inicio: () => <HomeScreen />,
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
function attempt<T>(call: () => Promise<T>): Promise<T | null> {
  return Promise.resolve()
    .then(call)
    .catch(() => null);
}

export default function App({ store = useRunStore, v2 = defaultApi, presentationSlot }: AppProps) {
  const status = store((state) => state.status);
  const errors = store((state) => state.errors);
  const reset = store((state) => state.reset);

  const route = useRoute();
  const period = usePeriod();
  const setKind = usePeriodStore((state) => state.setKind);
  const shift = usePeriodStore((state) => state.shift);

  const [theme, setTheme] = useState(() => readPref("bond.theme", "noche"));
  const [collapsed, setCollapsed] = useState(
    () => readPref("bond.sidebar", "") === "collapsed" || isNarrow()
  );
  const [bellOpen, setBellOpen] = useState(false);
  const [privacy, setPrivacy] = useState<PrivacySummary | null | undefined>(undefined);
  const [proposals, setProposals] = useState<Proposal[]>([]);
  const [leaksOpen, setLeaksOpen] = useState<number | null>(null);

  useEffect(() => {
    document.documentElement.dataset.theme = theme;
    writePref("bond.theme", theme);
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
    attempt(() => v2.privacySummary()).then((res) => alive && setPrivacy(res));
    attempt(() => v2.listProposals()).then((res) => alive && setProposals(res?.items ?? []));
    return () => {
      alive = false;
    };
  }, [v2]);

  useEffect(() => {
    let alive = true;
    attempt(() => v2.overview(period)).then((res) => alive && setLeaksOpen(res?.leaks_open ?? null));
    return () => {
      alive = false;
    };
  }, [v2, period.kind, period.ref]); // eslint-disable-line react-hooks/exhaustive-deps

  // ⌘K / Ctrl+K opens the search palette (handled by another task).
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

  useEffect(() => {
    if (!bellOpen) return;
    const close = (event: Event) => {
      if (event instanceof KeyboardEvent && event.key !== "Escape") return;
      if (event instanceof MouseEvent && (event.target as Element | null)?.closest("[data-bell]")) return;
      setBellOpen(false);
    };
    document.addEventListener("mousedown", close);
    document.addEventListener("keydown", close);
    return () => {
      document.removeEventListener("mousedown", close);
      document.removeEventListener("keydown", close);
    };
  }, [bellOpen]);

  const night = theme === "noche";
  const airplane = privacy?.airplane === true;
  const localAi = privacy?.local_model_available === true;
  const redactedLabel = privacy
    ? `Esta compu: local · ${privacy.mode} · ${privacy.redacted_total} tachados`
    : "Esta compu: local";
  const running = status === "uploading" || status === "redacting" || status === "running";

  const openSearch = () => window.dispatchEvent(new CustomEvent(SEARCH_EVENT));

  return (
    <div className={styles.shell} data-collapsed={collapsed || undefined}>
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
          <p className={styles.status} title={redactedLabel}>
            <i className={styles.led} data-on aria-hidden="true" />
            <span className={styles.label}>{redactedLabel}</span>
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
          <span className={styles.grow} />
          <div className={styles.presentation} data-slot="presentation">
            {presentationSlot}
          </div>
          <span className={styles.chip} data-on={airplane || localAi || undefined} data-airplane={airplane || undefined}>
            <i className={styles.led} data-on={airplane || localAi || undefined} aria-hidden="true" />
            {airplane
              ? "Modo avión"
              : privacy === undefined
                ? "Revisando IA local…"
                : localAi
                  ? "IA local activa"
                  : "IA local no disponible"}
          </span>
          <div className={styles.bellWrap} data-bell>
            <button
              type="button"
              className={styles.bell}
              aria-label={`Propuestas de los agentes: ${proposals.length}`}
              aria-haspopup="true"
              aria-expanded={bellOpen}
              onClick={() => setBellOpen((value) => !value)}
            >
              <Icon d="M6 9a6 6 0 1 1 12 0c0 5 2 7 2 7H4s2-2 2-7M10 20a2 2 0 0 0 4 0" />
              {proposals.length > 0 && <span className={styles.count}>{proposals.length}</span>}
            </button>
            {bellOpen && (
              <div className={styles.pop} role="menu" aria-label="Propuestas de los agentes">
                <p className={styles.popHead}>Esperan tu aprobación</p>
                {proposals.length === 0 ? (
                  <p className={styles.popEmpty}>No hay propuestas pendientes.</p>
                ) : (
                  proposals.map((proposal) => (
                    <button
                      key={proposal.id}
                      type="button"
                      role="menuitem"
                      className={styles.popItem}
                      onClick={() => {
                        setBellOpen(false);
                        navigate({ section: "inicio" });
                      }}
                    >
                      <AgentPresence state="waiting" size={18} />
                      <span>{proposal.title}</span>
                    </button>
                  ))
                )}
              </div>
            )}
          </div>
        </header>

        {status === "error" && (
          <div className={styles.runBanner} role="alert" data-tone="error">
            <span>{errors[errors.length - 1]?.message ?? "No pudimos completar el análisis."}</span>
            <Button type="button" variant="secondary" onClick={reset}>
              Reintentar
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
    </div>
  );
}
