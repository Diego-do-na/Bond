/**
 * Small helpers shared by the Inicio screen: the global `bond:ask` event, local
 * preferences (widget order, hidden proposals) and the create-agent prefill.
 */
import { navigate } from "../../router";

/** Window event any part of the app (⌘K palette) fires to ask Bond from Inicio. */
export const ASK_EVENT = "bond:ask";

export interface AskEventDetail {
  question: string;
}

/** Fire `bond:ask`. Inicio listens and asks in the open conversation. */
export function askBond(question: string): void {
  window.dispatchEvent(new CustomEvent<AskEventDetail>(ASK_EVENT, { detail: { question } }));
}

/** Accepts `{question}` or a bare string as the event detail. */
export function questionFromEvent(event: Event): string | null {
  const detail = (event as CustomEvent<unknown>).detail;
  if (typeof detail === "string") return detail.trim() || null;
  if (detail && typeof detail === "object" && typeof (detail as AskEventDetail).question === "string") {
    return (detail as AskEventDetail).question.trim() || null;
  }
  return null;
}

// The listener lives at module level so a question fired right before Inicio mounts
// (⌘K navigates and emits in the same tick) is kept and asked on mount.
type AskListener = (question: string) => void;
const askListeners = new Set<AskListener>();
let pendingQuestion: string | null = null;

if (typeof window !== "undefined") {
  window.addEventListener(ASK_EVENT, (event) => {
    const question = questionFromEvent(event);
    if (!question) return;
    if (askListeners.size === 0) pendingQuestion = question;
    else askListeners.forEach((listener) => listener(question));
  });
}

/** Subscribe to `bond:ask`; delivers a question that arrived before anyone listened. */
export function onAskEvent(listener: AskListener): () => void {
  askListeners.add(listener);
  if (pendingQuestion) {
    const question = pendingQuestion;
    pendingQuestion = null;
    listener(question);
  }
  return () => {
    askListeners.delete(listener);
  };
}

/** sessionStorage key the Crear agente tab can read for its prefilled text. */
export const AGENT_DRAFT_KEY = "bond.agentDraft";

/** Go to #/agentes/crear with the draft text in the hash query and in sessionStorage. */
export function openAgentDraft(text: string): void {
  try {
    window.sessionStorage.setItem(AGENT_DRAFT_KEY, text);
  } catch {
    /* storage unavailable: the hash query still carries the text */
  }
  navigate(`#/agentes/crear?draft=${encodeURIComponent(text)}`);
}

export function readList(key: string): string[] {
  try {
    const raw = window.localStorage.getItem(key);
    const value: unknown = raw ? JSON.parse(raw) : [];
    return Array.isArray(value) ? value.filter((v): v is string => typeof v === "string") : [];
  } catch {
    return [];
  }
}

export function writeList(key: string, value: readonly string[]): void {
  try {
    window.localStorage.setItem(key, JSON.stringify(value));
  } catch {
    /* keep the in-memory value */
  }
}

export const WIDGET_ORDER_KEY = "bond.home.widgetOrder";
export const HIDDEN_PROPOSALS_KEY = "bond.home.hiddenProposals";
export const HISTORY_OPEN_KEY = "bond.home.history";

/** Sort items by a saved id order; unknown ids go last in their original order. */
export function applyOrder<T extends { id: string }>(items: readonly T[], order: readonly string[]): T[] {
  const rank = new Map(order.map((id, i) => [id, i]));
  return items
    .map((item, i) => ({ item, i }))
    .sort((a, b) => (rank.get(a.item.id) ?? order.length + a.i) - (rank.get(b.item.id) ?? order.length + b.i))
    .map(({ item }) => item);
}

export function errorMessage(err: unknown, fallback: string): string {
  return err instanceof Error && err.message ? err.message : fallback;
}

const DATE_FMT = new Intl.DateTimeFormat("es-MX", { day: "numeric", month: "short" });

/** "9 dic" from an ISO date or datetime; the raw text if it does not parse. */
export function shortDate(iso: string): string {
  const date = new Date(iso.length === 10 ? `${iso}T12:00:00` : iso);
  return Number.isNaN(date.getTime()) ? iso : DATE_FMT.format(date);
}
