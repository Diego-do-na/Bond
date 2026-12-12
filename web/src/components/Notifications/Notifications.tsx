/**
 * Notifications bell and popover panel:
 * - Lists proactive agent proposals with accept and dismiss actions.
 * - Optional browser Notification API activation, requested strictly on user click
 *   and wrapped in try/catch for unsupported or restricted environments.
 */
import { useCallback, useEffect, useRef, useState } from "react";
import { useGSAP } from "@gsap/react";
import gsap from "gsap";
import { api as defaultApi } from "../../api/v2";
import type { BondV2Client, Proposal, ProposalKind } from "../../api/v2/types";
import { navigate } from "../../router";
import { openAgentDraft, shortDate } from "../../screens/home/homeUtils";
import { AgentPresence } from "../AgentPresence";
import { Badge, Button, ErrorState, type BadgeTone } from "../ui";
import styles from "./Notifications.module.css";

export const BROWSER_NOTIFICATIONS_KEY = "bond.notifications.browser";

export interface NotificationsProps {
  /** v2 API client used to list, accept, and dismiss proposals. */
  api?: BondV2Client;
  /** Controlled open state (optional). */
  open?: boolean;
  /** Called when the panel opens or closes. */
  onOpenChange?: (open: boolean) => void;
  /** Optional callback when the open proposal count changes. */
  onCountChange?: (count: number) => void;
}

const KIND_META: Record<ProposalKind, { label: string; tone: BadgeTone }> = {
  upcoming_charge: { label: "Cargo próximo", tone: "attention" },
  anomaly: { label: "Anomalía", tone: "danger" },
  new_leak: { label: "Fuga nueva", tone: "attention" },
  create_agent: { label: "¿Creo un agente?", tone: "info" },
  budget: { label: "Presupuesto", tone: "neutral" },
};

type BrowserPermission = NotificationPermission | "unsupported";

type LoadState =
  | { status: "loading" }
  | { status: "error"; message: string }
  | { status: "ready"; items: Proposal[] };

function readBrowserPermission(): BrowserPermission {
  try {
    if (typeof window === "undefined" || typeof window.Notification === "undefined") {
      return "unsupported";
    }
    return window.Notification.permission;
  } catch {
    return "unsupported";
  }
}

function readBrowserPref(): boolean {
  try {
    return window.localStorage.getItem(BROWSER_NOTIFICATIONS_KEY) === "on";
  } catch {
    return false;
  }
}

function writeBrowserPref(enabled: boolean): void {
  try {
    window.localStorage.setItem(BROWSER_NOTIFICATIONS_KEY, enabled ? "on" : "off");
  } catch {
    /* storage unavailable */
  }
}

function errorText(err: unknown, fallback: string): string {
  return err instanceof Error && err.message ? err.message : fallback;
}

function routeFor(proposal: Proposal, result: Record<string, unknown>): string | null {
  if (typeof result.route === "string") return result.route;
  if (typeof proposal.payload.route === "string") return proposal.payload.route;
  if (typeof proposal.payload.leak_id === "string") {
    return `#/fugas/${encodeURIComponent(proposal.payload.leak_id)}`;
  }
  return null;
}

export function Notifications({
  api = defaultApi,
  open: controlledOpen,
  onOpenChange,
  onCountChange,
}: NotificationsProps) {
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

  const [load, setLoad] = useState<LoadState>({ status: "loading" });
  const [busyId, setBusyId] = useState<string | null>(null);
  const [notice, setNotice] = useState<{ tone: "success" | "error"; text: string } | null>(null);
  const [permission, setPermission] = useState<BrowserPermission>(readBrowserPermission);
  const [browserEnabled, setBrowserEnabled] = useState<boolean>(() => {
    const perm = readBrowserPermission();
    return perm === "granted" && readBrowserPref();
  });

  const bellRef = useRef<HTMLButtonElement>(null);
  const panelRef = useRef<HTMLDivElement>(null);

  useGSAP(
    () => {
      const panel = panelRef.current;
      if (!open || !panel || typeof window === "undefined" || typeof window.matchMedia !== "function") return;

      const mm = gsap.matchMedia();
      mm.add("(prefers-reduced-motion: no-preference)", () => {
        gsap.timeline({ defaults: { ease: "power3.out" } })
          .fromTo(
            panel,
            { opacity: 0, y: -8, scale: 0.98 },
            { opacity: 1, y: 0, scale: 1, duration: 0.32, clearProps: "transform,opacity" }
          )
          .from(
            panel.querySelectorAll("[data-proposal-reveal]"),
            { opacity: 0, y: 6, duration: 0.24, stagger: 0.04, clearProps: "transform,opacity" },
            "-=0.18"
          );
      });

      return () => mm.revert();
    },
    { scope: panelRef, dependencies: [open, load.status] }
  );

  const fetchProposals = useCallback(() => {
    let alive = true;
    setLoad({ status: "loading" });
    Promise.resolve()
      .then(() => api.listProposals())
      .then((res) => {
        if (!alive) return;
        const items = res?.items ?? [];
        setLoad({ status: "ready", items });
        onCountChange?.(items.length);
      })
      .catch((err) => {
        if (!alive) return;
        setLoad({ status: "error", message: errorText(err, "No pude cargar las propuestas.") });
        onCountChange?.(0);
      });
    return () => {
      alive = false;
    };
  }, [api, onCountChange]);

  useEffect(() => fetchProposals(), [fetchProposals]);

  // Close on outside click or Escape
  useEffect(() => {
    if (!open) return;
    const onOutside = (event: MouseEvent) => {
      if ((event.target as Element | null)?.closest("[data-bell]")) return;
      setOpen(false);
    };
    const onKey = (event: KeyboardEvent) => {
      if (event.key === "Escape") {
        event.preventDefault();
        setOpen(false);
        bellRef.current?.focus();
      }
    };
    document.addEventListener("mousedown", onOutside);
    document.addEventListener("keydown", onKey);
    return () => {
      document.removeEventListener("mousedown", onOutside);
      document.removeEventListener("keydown", onKey);
    };
  }, [open, setOpen]);

  const removeItem = useCallback(
    (id: string) => {
      setLoad((prev) => {
        if (prev.status !== "ready") return prev;
        const items = prev.items.filter((item) => item.id !== id);
        onCountChange?.(items.length);
        return { status: "ready", items };
      });
    },
    [onCountChange]
  );

  const accept = async (proposal: Proposal) => {
    if (busyId !== null) return;
    setBusyId(proposal.id);
    setNotice(null);
    try {
      const res = await api.acceptProposal(proposal.id);
      removeItem(proposal.id);
      const draft = proposal.payload.draft_text;
      if (proposal.kind === "create_agent" && typeof draft === "string") {
        setOpen(false);
        openAgentDraft(draft);
      } else {
        const route = routeFor(proposal, res.result);
        if (route) {
          setOpen(false);
          navigate(route);
        } else {
          setNotice({ tone: "success", text: "Propuesta aceptada." });
        }
      }
    } catch (err) {
      setNotice({ tone: "error", text: errorText(err, "No pude aceptar la propuesta.") });
    } finally {
      setBusyId(null);
    }
  };

  const dismiss = async (proposal: Proposal) => {
    if (busyId !== null) return;
    setBusyId(proposal.id);
    setNotice(null);
    try {
      await api.dismissProposal(proposal.id);
      removeItem(proposal.id);
      setNotice({ tone: "success", text: "Propuesta descartada." });
    } catch (err) {
      setNotice({ tone: "error", text: errorText(err, "No pude descartar la propuesta.") });
    } finally {
      setBusyId(null);
    }
  };

  const enableBrowserNotifications = async () => {
    setNotice(null);
    try {
      if (typeof window === "undefined" || typeof window.Notification === "undefined") {
        setPermission("unsupported");
        return;
      }
      const result = await window.Notification.requestPermission();
      setPermission(result);
      if (result === "granted") {
        writeBrowserPref(true);
        setBrowserEnabled(true);
        setNotice({ tone: "success", text: "Notificaciones del navegador activadas." });
        try {
          new window.Notification("Bond", {
            body: "Te avisaremos cuando tus agentes tengan nuevas propuestas.",
          });
        } catch {
          /* Notification constructor may be restricted in some contexts */
        }
      } else if (result === "denied") {
        writeBrowserPref(false);
        setBrowserEnabled(false);
        setNotice({ tone: "error", text: "Permiso denegado en el navegador." });
      }
    } catch {
      setNotice({ tone: "error", text: "No pudimos activar las notificaciones del navegador." });
    }
  };

  const toggleBrowserPref = () => {
    const next = !browserEnabled;
    writeBrowserPref(next);
    setBrowserEnabled(next);
    setNotice({
      tone: "success",
      text: next ? "Notificaciones del navegador activadas." : "Notificaciones del navegador pausadas.",
    });
  };

  const proposals = load.status === "ready" ? load.items : [];
  const count = proposals.length;

  return (
    <div className={styles.wrap} data-bell>
      <button
        ref={bellRef}
        type="button"
        className={styles.bell}
        aria-label={`Propuestas de los agentes: ${count}`}
        aria-haspopup="true"
        aria-expanded={open}
        onClick={() => {
          setNotice(null);
          setOpen((value) => !value);
        }}
      >
        <svg className={styles.icon} viewBox="0 0 24 24" aria-hidden="true">
          <path d="M6 9a6 6 0 1 1 12 0c0 5 2 7 2 7H4s2-2 2-7M10 20a2 2 0 0 0 4 0" />
        </svg>
        {count > 0 && <span className={styles.count}>{count}</span>}
      </button>

      {open && (
        <div
          ref={panelRef}
          className={styles.panel}
          role="menu"
          aria-label="Propuestas de los agentes"
        >
          <div className={styles.header}>
            <div className={styles.titleRow}>
              <span className={styles.title}>Esperan tu aprobación</span>
              {count > 0 && <span className={styles.badgeCount}>{count}</span>}
            </div>
            <Button type="button" size="sm" variant="ghost" onClick={fetchProposals} disabled={load.status === "loading"}>
              Actualizar
            </Button>
          </div>

          {notice && (
            <div className={styles.notice} data-tone={notice.tone} aria-live="polite">
              {notice.text}
            </div>
          )}

          <div className={styles.body}>
            {load.status === "loading" && (
              <div className={styles.stateBox}>
                <AgentPresence state="working" size={20} label="Coordinador" detail="Revisando propuestas…" />
              </div>
            )}

            {load.status === "error" && (
              <div className={styles.stateBox}>
                <ErrorState compact message={load.message} onRetry={fetchProposals} />
              </div>
            )}

            {load.status === "ready" && proposals.length === 0 && (
              <div className={styles.empty}>
                <p className={styles.emptyTitle}>Todo al día</p>
                <p className={styles.emptyText}>
                  No hay propuestas pendientes. Cuando tus agentes detecten un cargo próximo, una anomalía o una fuga
                  nueva, aparecerá aquí.
                </p>
              </div>
            )}

            {load.status === "ready" && proposals.length > 0 && (
              <ul className={styles.list}>
                {proposals.map((proposal) => {
                  const meta = KIND_META[proposal.kind];
                  return (
                    <li key={proposal.id} role="menuitem" className={styles.item} data-proposal-reveal>
                      <div className={styles.itemMeta}>
                        <Badge tone={meta.tone} size="sm" dot>
                          {meta.label}
                        </Badge>
                        <span className={styles.itemDate}>{shortDate(proposal.created_at)}</span>
                      </div>
                      <p className={styles.itemTitle}>{proposal.title}</p>
                      <p className={styles.itemBody}>{proposal.body}</p>
                      <div className={styles.itemActions}>
                        <Button
                          type="button"
                          size="sm"
                          variant="primary"
                          loading={busyId === proposal.id}
                          disabled={busyId !== null}
                          onClick={() => accept(proposal)}
                        >
                          {proposal.cta || "Aceptar"}
                        </Button>
                        <Button
                          type="button"
                          size="sm"
                          variant="ghost"
                          disabled={busyId !== null}
                          onClick={() => dismiss(proposal)}
                          aria-label={`Descartar: ${proposal.title}`}
                        >
                          Descartar
                        </Button>
                      </div>
                    </li>
                  );
                })}
              </ul>
            )}
          </div>

          <div className={styles.footer}>
            <div className={styles.browserRow}>
              <div className={styles.browserLabel}>
                <span className={styles.browserTitle}>Notificaciones del navegador</span>
                {permission === "unsupported" && (
                  <span className={styles.browserHint}>Tu navegador no admite notificaciones.</span>
                )}
                {permission === "denied" && (
                  <span className={styles.browserHint}>
                    Bloqueadas en el navegador. Actívalas en la configuración del sitio.
                  </span>
                )}
                {permission === "default" && (
                  <span className={styles.browserHint}>Recibe avisos locales cuando haya nuevas propuestas.</span>
                )}
                {permission === "granted" && (
                  <span className={styles.browserHint}>
                    {browserEnabled ? "Avisos locales activos." : "Permiso concedido · avisos pausados."}
                  </span>
                )}
              </div>

              {permission === "default" && (
                <Button type="button" size="sm" variant="secondary" onClick={enableBrowserNotifications}>
                  Activar
                </Button>
              )}

              {permission === "granted" && (
                <Button type="button" size="sm" variant="secondary" onClick={toggleBrowserPref}>
                  {browserEnabled ? "Pausar" : "Activar"}
                </Button>
              )}
            </div>
          </div>
        </div>
      )}
    </div>
  );
}

export default Notifications;
