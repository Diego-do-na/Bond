/**
 * CommandPalette (⌘K / Ctrl+K): keyboard-first navigation to sections and tabs,
 * quick actions ("Preguntar a Bond", "Crear agente", "Analizar con datos de ejemplo",
 * "Modo avión"), and search across leaks and apps by name.
 */
import { useGSAP } from "@gsap/react";
import gsap from "gsap";
import { useCallback, useEffect, useId, useMemo, useRef, useState, type KeyboardEvent as ReactKeyboardEvent } from "react";
import { api as defaultApi } from "../../api/v2";
import type { AirplaneState, AppCard, BondV2Client, LeakV2 } from "../../api/v2/types";
import { navigate } from "../../router";
import { askBond } from "../../screens/home/homeUtils";
import { AgentPresence } from "../AgentPresence";
import { Badge, Button, LEAK_KIND_LABELS, formatMoney } from "../ui";
import styles from "./CommandPalette.module.css";

export const COMMAND_PALETTE_EVENT = "bond:search";

export interface CommandPaletteProps {
  /** v2 API client used to search leaks, apps, and toggle airplane mode. */
  api?: BondV2Client;
  /** Controlled open state; omit to manage internally via `bond:search` / ⌘K. */
  open?: boolean;
  /** Called when the palette opens or closes. */
  onOpenChange?: (open: boolean) => void;
  /** Current airplane mode state from the shell. */
  airplane?: boolean;
  /** Called after airplane mode is toggled via the API. */
  onAirplaneChange?: (state: AirplaneState) => void;
  /** Called when the user selects "Analizar con datos de ejemplo". */
  onRunDemo?: () => void;
  /** Window custom event that toggles the palette (defaults to `"bond:search"`). */
  eventName?: string;
  /** Listen directly for ⌘K / Ctrl+K on document (set false when App already dispatches `bond:search`). */
  listenShortcut?: boolean;
}

type GroupId = "preguntar" | "acciones" | "navegacion" | "fugas" | "apps";

interface PaletteItem {
  id: string;
  group: GroupId;
  label: string;
  detail?: string;
  meta?: string;
  badge?: { text: string; tone: "neutral" | "savings" | "attention" | "danger" | "info" };
  keywords?: string;
  disabled?: boolean;
  run: () => void | Promise<void>;
}

const GROUP_LABELS: Record<GroupId, string> = {
  preguntar: "Consultor",
  acciones: "Acciones",
  navegacion: "Secciones y pestañas",
  fugas: "Fugas",
  apps: "Apps",
};

const GROUP_ORDER: readonly GroupId[] = ["preguntar", "acciones", "navegacion", "fugas", "apps"];

function normalize(text: string): string {
  return text
    .toLowerCase()
    .normalize("NFD")
    .replace(/[\u0300-\u036f]/g, "");
}

function errorText(err: unknown, fallback: string): string {
  return err instanceof Error && err.message ? err.message : fallback;
}

export function CommandPalette({
  api = defaultApi,
  open: controlledOpen,
  onOpenChange,
  airplane: controlledAirplane,
  onAirplaneChange,
  onRunDemo,
  eventName = COMMAND_PALETTE_EVENT,
  listenShortcut = true,
}: CommandPaletteProps) {
  const [internalOpen, setInternalOpen] = useState(false);
  const isControlled = controlledOpen !== undefined;
  const open = isControlled ? controlledOpen : internalOpen;

  const setOpen = useCallback(
    (next: boolean | ((prev: boolean) => boolean)) => {
      if (isControlled) {
        const resolved = typeof next === "function" ? next(controlledOpen) : next;
        onOpenChange?.(resolved);
      } else {
        setInternalOpen((prev) => {
          const resolved = typeof next === "function" ? next(prev) : next;
          onOpenChange?.(resolved);
          return resolved;
        });
      }
    },
    [controlledOpen, isControlled, onOpenChange]
  );

  const [query, setQuery] = useState("");
  const [activeIndex, setActiveIndex] = useState(0);
  const [leaks, setLeaks] = useState<LeakV2[]>([]);
  const [apps, setApps] = useState<AppCard[]>([]);
  const [localAirplane, setLocalAirplane] = useState<boolean>(controlledAirplane ?? false);
  const [loadState, setLoadState] = useState<"idle" | "loading" | "ready" | "error">("idle");
  const [loadError, setLoadError] = useState<string | null>(null);
  const [actionBusy, setActionBusy] = useState(false);
  const [notice, setNotice] = useState<{ tone: "success" | "error"; text: string } | null>(null);

  const inputRef = useRef<HTMLInputElement>(null);
  const dialogRef = useRef<HTMLDivElement>(null);
  const previousFocusRef = useRef<HTMLElement | null>(null);
  const optionRefs = useRef<Map<string, HTMLButtonElement>>(new Map());
  const listboxId = useId();

  const airplane = controlledAirplane ?? localAirplane;

  useEffect(() => {
    if (controlledAirplane !== undefined) {
      setLocalAirplane(controlledAirplane);
    }
  }, [controlledAirplane]);

  const close = useCallback(() => {
    setOpen(false);
  }, [setOpen]);

  // Listen to global `bond:search` event
  useEffect(() => {
    const onSearch = () => setOpen((prev) => !prev);
    window.addEventListener(eventName, onSearch);
    return () => window.removeEventListener(eventName, onSearch);
  }, [eventName, setOpen]);

  // Optional standalone ⌘K / Ctrl+K listener
  useEffect(() => {
    if (!listenShortcut) return;
    const onKey = (event: KeyboardEvent) => {
      if ((event.metaKey || event.ctrlKey) && event.key.toLowerCase() === "k") {
        event.preventDefault();
        setOpen((prev) => !prev);
      }
    };
    document.addEventListener("keydown", onKey);
    return () => document.removeEventListener("keydown", onKey);
  }, [listenShortcut, setOpen]);

  const loadData = useCallback(() => {
    let alive = true;
    setLoadState("loading");
    setLoadError(null);
    const leaksReq = api.listLeaks();
    const appsReq = api.listApps();
    const privacyReq = controlledAirplane === undefined ? api.privacySummary().catch(() => null) : Promise.resolve(null);

    Promise.all([leaksReq, appsReq, privacyReq])
      .then(([leaksRes, appsRes, privacyRes]) => {
        if (!alive) return;
        setLeaks(leaksRes.items);
        setApps(appsRes.items);
        if (privacyRes) setLocalAirplane(privacyRes.airplane);
        setLoadState("ready");
      })
      .catch((err) => {
        if (!alive) return;
        setLoadError(errorText(err, "No pude cargar tus fugas y apps."));
        setLoadState("error");
      });

    return () => {
      alive = false;
    };
  }, [api, controlledAirplane]);

  // On open: save focus, reset query, focus input, load searchable entities.
  // On close: restore focus to previous element.
  useEffect(() => {
    if (open) {
      previousFocusRef.current = document.activeElement instanceof HTMLElement ? document.activeElement : null;
      setQuery("");
      setActiveIndex(0);
      setNotice(null);
      const cleanup = loadData();
      const frame = requestAnimationFrame(() => inputRef.current?.focus());
      return () => {
        cleanup();
        cancelAnimationFrame(frame);
      };
    } else if (previousFocusRef.current) {
      const target = previousFocusRef.current;
      previousFocusRef.current = null;
      target.focus();
    }
  }, [open, loadData]);

  // Global Escape handler while open
  useEffect(() => {
    if (!open) return;
    const onKey = (event: KeyboardEvent) => {
      if (event.key === "Escape") {
        event.preventDefault();
        close();
      }
    };
    document.addEventListener("keydown", onKey);
    return () => document.removeEventListener("keydown", onKey);
  }, [open, close]);

  const toggleAirplane = useCallback(async () => {
    if (actionBusy) return;
    setActionBusy(true);
    setNotice(null);
    try {
      const next = await api.setAirplane(!airplane);
      setLocalAirplane(next.airplane);
      onAirplaneChange?.(next);
      setNotice({
        tone: "success",
        text: next.airplane ? "Modo avión activado (solo local)." : "Modo avión desactivado.",
      });
    } catch (err) {
      setNotice({
        tone: "error",
        text: errorText(err, "No pude cambiar el modo avión."),
      });
    } finally {
      setActionBusy(false);
    }
  }, [actionBusy, airplane, api, onAirplaneChange]);

  const trimmedQuery = query.trim();
  const normalizedQuery = normalize(trimmedQuery);

  const items = useMemo<PaletteItem[]>(() => {
    const all: PaletteItem[] = [];

    if (trimmedQuery.length > 0) {
      all.push({
        id: "ask-bond",
        group: "preguntar",
        label: `Preguntar a Bond: ${trimmedQuery}`,
        detail: "Abre Inicio y consulta con tus movimientos actuales",
        meta: "Inicio",
        run: () => {
          close();
          navigate({ section: "inicio" });
          askBond(trimmedQuery);
        },
      });
    }

    const actions: PaletteItem[] = [
      {
        id: "action-create-agent",
        group: "acciones",
        label: "Crear agente",
        detail: "Define un agente propio en lenguaje natural",
        meta: "#/agentes/crear",
        keywords: "nuevo agente vigia regla automatizar",
        run: () => {
          close();
          navigate({ section: "agentes", tab: "crear" });
        },
      },
      {
        id: "action-run-demo",
        group: "acciones",
        label: "Analizar con datos de ejemplo",
        detail: "Corre un análisis completo con estados de cuenta sintéticos",
        meta: "Demo",
        keywords: "demo muestra probar estados de cuenta",
        run: () => {
          close();
          if (onRunDemo) {
            onRunDemo();
          } else {
            navigate({ section: "inicio" });
          }
        },
      },
      {
        id: "action-airplane",
        group: "acciones",
        label: "Modo avión",
        detail: airplane ? "Activado · Haz clic para desactivar" : "Desactivado · Fuerza ejecución local (dry/Ollama)",
        badge: {
          text: airplane ? "Activo" : "Inactivo",
          tone: airplane ? "attention" : "neutral",
        },
        keywords: "avion offline local privacidad sin internet dry ollama",
        disabled: actionBusy,
        run: toggleAirplane,
      },
    ];

    const navItems: PaletteItem[] = [
      {
        id: "nav-inicio",
        group: "navegacion",
        label: "Inicio",
        detail: "Consultor, widgets fijados y Bond notó",
        meta: "#/inicio",
        keywords: "inicio consultor preguntar home",
        run: () => {
          close();
          navigate({ section: "inicio" });
        },
      },
      {
        id: "nav-fugas",
        group: "navegacion",
        label: "Fugas",
        detail: "Bandeja de fugas detectadas, ahorro y reclamos",
        meta: "#/fugas",
        keywords: "fugas ahorro suscripciones comisiones",
        run: () => {
          close();
          navigate({ section: "fugas" });
        },
      },
      {
        id: "nav-dinero",
        group: "navegacion",
        label: "Dinero",
        detail: "Ingresos, gastos, categorías, pronóstico y anomalías",
        meta: "#/dinero",
        keywords: "dinero gastos ingresos categorias pronostico",
        run: () => {
          close();
          navigate({ section: "dinero" });
        },
      },
      {
        id: "nav-dinero-resumen",
        group: "navegacion",
        label: "Dinero · Resumen",
        detail: "Balance, top comercios, próximos cargos y hábitos",
        meta: "#/dinero/resumen",
        keywords: "dinero resumen balance comercios habitos",
        run: () => {
          close();
          navigate({ section: "dinero", tab: "resumen" });
        },
      },
      {
        id: "nav-dinero-fuentes",
        group: "navegacion",
        label: "Dinero · Fuentes",
        detail: "Estados de cuenta cargados y carpeta vigilada",
        meta: "#/dinero/fuentes",
        keywords: "dinero fuentes estados de cuenta csv pdf carpeta vigilada",
        run: () => {
          close();
          navigate({ section: "dinero", tab: "fuentes" });
        },
      },
      {
        id: "nav-apps",
        group: "navegacion",
        label: "Apps",
        detail: "Mini-apps construidas por Bond y catálogo de plantillas",
        meta: "#/apps",
        keywords: "apps mini-apps cotizador inventario plantilla saas",
        run: () => {
          close();
          navigate({ section: "apps" });
        },
      },
      {
        id: "nav-agentes",
        group: "navegacion",
        label: "Agentes",
        detail: "Equipo de agentes, actividad y permisos",
        meta: "#/agentes",
        keywords: "agentes equipo coordinador auditor negociador constructor",
        run: () => {
          close();
          navigate({ section: "agentes" });
        },
      },
      {
        id: "nav-agentes-equipo",
        group: "navegacion",
        label: "Agentes · Equipo",
        detail: "Mapa de agentes, presupuesto de tokens y decisiones",
        meta: "#/agentes/equipo",
        keywords: "agentes equipo presupuesto tokens",
        run: () => {
          close();
          navigate({ section: "agentes", tab: "equipo" });
        },
      },
      {
        id: "nav-agentes-actividad",
        group: "navegacion",
        label: "Agentes · Actividad",
        detail: "Bitácora de herramientas y análisis ejecutados",
        meta: "#/agentes/actividad",
        keywords: "agentes actividad bitacora log",
        run: () => {
          close();
          navigate({ section: "agentes", tab: "actividad" });
        },
      },
      {
        id: "nav-agentes-permisos",
        group: "navegacion",
        label: "Agentes · Permisos y privacidad",
        detail: "Monitor de salida, tachado, modo avión y borrado de datos",
        meta: "#/agentes/permisos",
        keywords: "agentes permisos privacidad tachado salida borrar",
        run: () => {
          close();
          navigate({ section: "agentes", tab: "permisos" });
        },
      },
      {
        id: "nav-agentes-conectar",
        group: "navegacion",
        label: "Agentes · Conectar",
        detail: "Servidor MCP de solo lectura y configuración",
        meta: "#/agentes/conectar",
        keywords: "agentes conectar mcp claude desktop",
        run: () => {
          close();
          navigate({ section: "agentes", tab: "conectar" });
        },
      },
    ];

    const leakItems: PaletteItem[] = leaks.map((leak) => ({
      id: `leak-${leak.id}`,
      group: "fugas",
      label: leak.merchant,
      detail: `${LEAK_KIND_LABELS[leak.kind]} · ${formatMoney(leak.annual_amount)}/año`,
      meta: leak.id,
      keywords: `${leak.id} ${leak.merchant} ${LEAK_KIND_LABELS[leak.kind]} ${leak.summary}`,
      run: () => {
        close();
        navigate({ section: "fugas", id: leak.id });
      },
    }));

    const appItems: PaletteItem[] = apps.map((app) => ({
      id: `app-${app.id}`,
      group: "apps",
      label: app.name,
      detail: app.saas_replaced ? `Reemplaza ${app.saas_replaced}` : app.description,
      meta: `v${app.version}`,
      keywords: `${app.id} ${app.name} ${app.family} ${app.description} ${app.saas_replaced ?? ""}`,
      run: () => {
        close();
        navigate({ section: "apps", id: app.id });
      },
    }));

    const searchable = [...actions, ...navItems, ...leakItems, ...appItems];

    if (!normalizedQuery) {
      return [...all, ...searchable];
    }

    const filtered = searchable.filter((item) => {
      const haystack = normalize(`${item.label} ${item.detail ?? ""} ${item.meta ?? ""} ${item.keywords ?? ""}`);
      return haystack.includes(normalizedQuery);
    });

    return [...all, ...filtered];
  }, [trimmedQuery, normalizedQuery, airplane, actionBusy, toggleAirplane, leaks, apps, close, onRunDemo]);

  // Clamp activeIndex when items list shrinks
  useEffect(() => {
    setActiveIndex((prev) => {
      if (items.length === 0) return 0;
      return prev >= items.length ? 0 : prev;
    });
  }, [items.length]);

  const activeItem = items[activeIndex];

  useEffect(() => {
    if (!activeItem) return;
    const node = optionRefs.current.get(activeItem.id);
    node?.scrollIntoView?.({ block: "nearest" });
  }, [activeItem]);

  const executeItem = useCallback((item: PaletteItem | undefined) => {
    if (!item || item.disabled) return;
    void item.run();
  }, []);

  const handleInputKeyDown = (event: ReactKeyboardEvent<HTMLInputElement>) => {
    if (event.key === "ArrowDown") {
      event.preventDefault();
      if (items.length > 0) setActiveIndex((prev) => (prev + 1) % items.length);
    } else if (event.key === "ArrowUp") {
      event.preventDefault();
      if (items.length > 0) setActiveIndex((prev) => (prev - 1 + items.length) % items.length);
    } else if (event.key === "Home") {
      event.preventDefault();
      if (items.length > 0) setActiveIndex(0);
    } else if (event.key === "End") {
      event.preventDefault();
      if (items.length > 0) setActiveIndex(items.length - 1);
    } else if (event.key === "Enter") {
      event.preventDefault();
      executeItem(items[activeIndex]);
    }
  };

  // Open choreography: panel rises in, then rows cascade (50ms rhythm). Runs only when the
  // dialog is mounted, respects prefers-reduced-motion, and is skipped where matchMedia is absent (jsdom).
  useGSAP(
    () => {
      const root = dialogRef.current;
      if (!open || !root || typeof window === "undefined" || typeof window.matchMedia !== "function") return;
      const mm = gsap.matchMedia();
      mm.add("(prefers-reduced-motion: no-preference)", () => {
        gsap.fromTo(
          root,
          { opacity: 0, y: -6, scale: 0.985 },
          { opacity: 1, y: 0, scale: 1, duration: 0.16, ease: "power2.out", clearProps: "transform,opacity" }
        );
        const rows = root.querySelectorAll<HTMLElement>('[role="option"]');
        gsap.fromTo(
          rows,
          { opacity: 0, y: 4 },
          { opacity: 1, y: 0, duration: 0.16, stagger: 0.05, ease: "power2.out", delay: 0.04, clearProps: "transform,opacity" }
        );
      });
    },
    { scope: dialogRef, dependencies: [open] }
  );

  if (!open) return null;

  const grouped = GROUP_ORDER.map((group) => ({
    group,
    label: GROUP_LABELS[group],
    items: items.filter((item) => item.group === group),
  })).filter((section) => section.items.length > 0);

  const onlyAskFallback = trimmedQuery.length > 0 && items.length === 1 && items[0].id === "ask-bond";

  // Precompute flat index map for keyboard selection
  const indexById = new Map(items.map((item, idx) => [item.id, idx]));

  return (
    <div
      className={styles.backdrop}
      onMouseDown={(event) => {
        if (event.target === event.currentTarget) close();
      }}
    >
      <div
        ref={dialogRef}
        className={styles.dialog}
        role="dialog"
        aria-modal="true"
        aria-label="Paleta de comandos"
      >
        <div className={styles.searchBar}>
          <svg className={styles.searchIcon} viewBox="0 0 24 24" aria-hidden="true">
            <path d="M11 4a7 7 0 1 1 0 14 7 7 0 0 1 0-14zM21 21l-5-5" />
          </svg>
          <input
            ref={inputRef}
            type="text"
            className={styles.input}
            value={query}
            onChange={(event) => {
              setQuery(event.target.value);
              setActiveIndex(0);
            }}
            onKeyDown={handleInputKeyDown}
            placeholder="Ir a una sección, buscar fugas o apps, o preguntarle a Bond…"
            aria-label="Buscar comandos, fugas o apps"
            role="combobox"
            aria-expanded="true"
            aria-controls={listboxId}
            aria-activedescendant={activeItem ? `${listboxId}-${activeItem.id}` : undefined}
            aria-autocomplete="list"
          />
          <kbd className={styles.escKey}>Esc</kbd>
        </div>

        {loadState === "loading" && (
          <div className={styles.statusBar}>
            <AgentPresence state="working" size={16} label="Cargando fugas y apps…" />
          </div>
        )}

        {loadState === "error" && loadError && (
          <div className={styles.statusBar} data-tone="error" role="alert">
            <span>{loadError}</span>
            <Button type="button" size="sm" variant="secondary" onClick={loadData}>
              Reintentar
            </Button>
          </div>
        )}

        {notice && (
          <div className={styles.statusBar} data-tone={notice.tone} aria-live="polite">
            <span>{notice.text}</span>
          </div>
        )}

        <div id={listboxId} role="listbox" aria-label="Resultados de comandos" className={styles.list}>
          {grouped.map((section) => (
            <div key={section.group} className={styles.group} role="group" aria-label={section.label}>
              <div className={styles.groupTitle}>{section.label}</div>
              {section.items.map((item) => {
                const idx = indexById.get(item.id) ?? 0;
                const selected = idx === activeIndex;
                return (
                  <button
                    key={item.id}
                    id={`${listboxId}-${item.id}`}
                    ref={(node) => {
                      if (node) optionRefs.current.set(item.id, node);
                      else optionRefs.current.delete(item.id);
                    }}
                    type="button"
                    role="option"
                    aria-selected={selected}
                    aria-disabled={item.disabled || undefined}
                    className={styles.option}
                    onMouseEnter={() => setActiveIndex(idx)}
                    onClick={() => executeItem(item)}
                  >
                    <span className={styles.optionMain}>
                      <span className={styles.optionLabel}>{item.label}</span>
                      {item.detail && <span className={styles.optionDetail}>{item.detail}</span>}
                    </span>
                    <span className={styles.optionMeta}>
                      {item.badge && (
                        <Badge tone={item.badge.tone} size="sm">
                          {item.badge.text}
                        </Badge>
                      )}
                      {item.meta && <span>{item.meta}</span>}
                    </span>
                  </button>
                );
              })}
            </div>
          ))}

          {onlyAskFallback && (
            <p className={styles.emptyHint}>
              No encontramos coincidencias en secciones, fugas o apps. Presiona Enter para preguntarle a Bond.
            </p>
          )}
        </div>

        <div className={styles.footer}>
          <div className={styles.hints}>
            <span className={styles.hint}>
              <kbd>↑</kbd>
              <kbd>↓</kbd>
              <span>mover</span>
            </span>
            <span className={styles.hint}>
              <kbd>Enter</kbd>
              <span>elegir</span>
            </span>
            <span className={styles.hint}>
              <kbd>Esc</kbd>
              <span>cerrar</span>
            </span>
          </div>
          <span>{items.length === 1 ? "1 opción" : `${items.length} opciones`}</span>
        </div>
      </div>
    </div>
  );
}

export default CommandPalette;
