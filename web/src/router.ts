/**
 * Hash router for the v2 shell. Routes:
 *   #/inicio · #/inicio/c/:conversationId · #/fugas · #/fugas/:id · #/dinero · #/dinero/:tab
 *   #/apps · #/apps/:id · #/agentes · #/agentes/:tab
 * Unknown hashes fall back to #/inicio.
 */
import { useSyncExternalStore } from "react";

export type SectionId = "inicio" | "historial" | "fugas" | "dinero" | "apps" | "agentes";

export const SECTION_IDS: readonly SectionId[] = ["inicio", "historial", "fugas", "dinero", "apps", "agentes"];

export const AGENT_TABS = ["equipo", "actividad", "crear", "permisos", "conectar"] as const;
export type AgentTab = (typeof AGENT_TABS)[number];

export const DINERO_TABS = ["resumen", "fuentes"] as const;
export type DineroTab = (typeof DINERO_TABS)[number];

export interface Route {
  section: SectionId;
  /** `:id` of a leak or app, when present. */
  id: string | null;
  /** `:tab` of Dinero or Agentes. */
  tab: string | null;
  /** `:conversationId` of Inicio. */
  conversationId: string | null;
}

const DEFAULT_ROUTE: Route = { section: "inicio", id: null, tab: null, conversationId: null };

function decode(part: string | undefined): string | null {
  if (!part) return null;
  try {
    return decodeURIComponent(part);
  } catch {
    return part;
  }
}

function knownTab(part: string | undefined, tabs: readonly string[]): string | null {
  const tab = decode(part);
  return tab && tabs.includes(tab) ? tab : null;
}

export function parseHash(hash: string): Route {
  const parts = hash.replace(/^#\/?/, "").split("?")[0].split("/").filter(Boolean);
  const section = parts[0] as SectionId | undefined;
  if (!section || !SECTION_IDS.includes(section)) return DEFAULT_ROUTE;
  const route: Route = { section, id: null, tab: null, conversationId: null };
  if (section === "inicio") {
    if (parts[1] === "c") route.conversationId = decode(parts[2]);
  } else if (section === "fugas" || section === "apps") {
    route.id = decode(parts[1]);
  } else if (section === "historial") {
    // sin parámetros
  } else if (section === "dinero") {
    route.tab = knownTab(parts[1], DINERO_TABS);
  } else {
    route.tab = knownTab(parts[1], AGENT_TABS);
  }
  return route;
}

export function buildHash(route: Partial<Route> & { section: SectionId }): string {
  const enc = encodeURIComponent;
  const { section } = route;
  if (section === "inicio") {
    return route.conversationId ? `#/inicio/c/${enc(route.conversationId)}` : "#/inicio";
  }
  if (section === "historial") return "#/historial";
  if (section === "fugas" || section === "apps") {
    return route.id ? `#/${section}/${enc(route.id)}` : `#/${section}`;
  }
  return route.tab ? `#/${section}/${enc(route.tab)}` : `#/${section}`;
}

export function navigate(target: string | (Partial<Route> & { section: SectionId })): void {
  const hash = typeof target === "string" ? target : buildHash(target);
  if (window.location.hash !== hash) window.location.hash = hash;
}

function subscribe(listener: () => void): () => void {
  window.addEventListener("hashchange", listener);
  return () => window.removeEventListener("hashchange", listener);
}

const snapshot = () => window.location.hash;

/** Current route; re-renders on `hashchange`. */
export function useRoute(): Route {
  const hash = useSyncExternalStore(subscribe, snapshot, () => "");
  return parseHash(hash);
}
