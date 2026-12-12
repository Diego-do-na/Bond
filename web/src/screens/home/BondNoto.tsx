/**
 * "Bond notó": proactive proposals under the question box.
 * - Accept: POST accept and open `result.route` (create_agent opens #/agentes/crear prefilled).
 * - Descartar: hides it on this device.
 * - No vuelvas a sugerir: POST dismiss, which suppresses its key on the backend.
 */
import { useCallback, useEffect, useState } from "react";
import type { BondV2Client, Proposal, ProposalKind } from "../../api/v2";
import { AgentPresence } from "../../components/AgentPresence";
import { Badge, Button, ErrorState, type BadgeTone } from "../../components/ui";
import { navigate } from "../../router";
import { HIDDEN_PROPOSALS_KEY, errorMessage, openAgentDraft, readList, writeList } from "./homeUtils";
import styles from "./HomeScreen.module.css";

const KIND: Record<ProposalKind, { label: string; tone: BadgeTone }> = {
  upcoming_charge: { label: "Cargo próximo", tone: "attention" },
  anomaly: { label: "Anomalía", tone: "danger" },
  new_leak: { label: "Fuga nueva", tone: "attention" },
  create_agent: { label: "¿Creo un agente?", tone: "info" },
  budget: { label: "Presupuesto", tone: "neutral" },
};

type Load = { state: "loading" } | { state: "error"; message: string } | { state: "ready"; items: Proposal[] };

export interface BondNotoProps {
  api: BondV2Client;
}

function routeFor(proposal: Proposal, result: Record<string, unknown>): string | null {
  if (typeof result.route === "string") return result.route;
  if (typeof proposal.payload.route === "string") return proposal.payload.route;
  if (typeof proposal.payload.leak_id === "string") return `#/fugas/${encodeURIComponent(proposal.payload.leak_id)}`;
  return null;
}

export function BondNoto({ api }: BondNotoProps) {
  const [load, setLoad] = useState<Load>({ state: "loading" });
  const [hidden, setHidden] = useState<string[]>(() => readList(HIDDEN_PROPOSALS_KEY));
  const [busy, setBusy] = useState<string | null>(null);
  const [notice, setNotice] = useState<{ tone: "ok" | "error"; text: string } | null>(null);

  useEffect(() => {
    if (!notice) return;
    const t = window.setTimeout(() => setNotice(null), 3500);
    return () => window.clearTimeout(t);
  }, [notice]);

  const fetchAll = useCallback(() => {
    setLoad({ state: "loading" });
    api
      .listProposals()
      .then((res) => setLoad({ state: "ready", items: res.items }))
      .catch((err) => setLoad({ state: "error", message: errorMessage(err, "No pude revisar las propuestas.") }));
  }, [api]);

  useEffect(fetchAll, [fetchAll]);

  const remove = (id: string) =>
    setLoad((prev) => (prev.state === "ready" ? { state: "ready", items: prev.items.filter((p) => p.id !== id) } : prev));

  const accept = async (proposal: Proposal) => {
    setBusy(proposal.id);
    setNotice(null);
    try {
      const res = await api.acceptProposal(proposal.id);
      remove(proposal.id);
      const draft = proposal.payload.draft_text;
      if (proposal.kind === "create_agent" && typeof draft === "string") {
        openAgentDraft(draft);
      } else {
        const route = routeFor(proposal, res.result);
        if (route) navigate(route);
        else setNotice({ tone: "ok", text: "Listo, lo tomé en cuenta." });
      }
    } catch (err) {
      setNotice({ tone: "error", text: errorMessage(err, "No pude aceptar la propuesta.") });
    } finally {
      setBusy(null);
    }
  };

  const hide = (proposal: Proposal) => {
    const next = [...hidden, proposal.id];
    setHidden(next);
    writeList(HIDDEN_PROPOSALS_KEY, next);
    setNotice({ tone: "ok", text: "La quité de aquí. Puedes verla en la campana." });
  };

  const suppress = async (proposal: Proposal) => {
    setBusy(proposal.id);
    setNotice(null);
    try {
      await api.dismissProposal(proposal.id, true);
      remove(proposal.id);
      setNotice({ tone: "ok", text: "Entendido: no volveré a sugerir eso." });
    } catch (err) {
      setNotice({ tone: "error", text: errorMessage(err, "No pude guardar tu preferencia.") });
    } finally {
      setBusy(null);
    }
  };

  const visible = load.state === "ready" ? load.items.filter((p) => !hidden.includes(p.id)) : [];

  return (
    <section className={styles.noto} aria-labelledby="home-noto-title">
      <header className={styles.sectionHead}>
        <span className={styles.sectionIndex} aria-hidden="true">
          02
        </span>
        <h3 id="home-noto-title" className={styles.sectionTitle}>
          Bond notó
        </h3>
        {load.state === "ready" && visible.length > 0 && <span className={styles.count}>{visible.length}</span>}
        <span className={styles.sectionRule} aria-hidden="true" />
      </header>

      {load.state === "loading" && (
        <div className={styles.inlineState}>
          <AgentPresence state="working" label="Coordinador" detail="Revisando qué vale la pena contarte…" size={22} />
        </div>
      )}

      {load.state === "error" && <ErrorState compact message={load.message} onRetry={fetchAll} />}

      {load.state === "ready" && visible.length === 0 && (
        <p className={styles.emptyLine}>Por ahora nada nuevo. Cuando Bond note un cargo próximo, una anomalía o una fuga, aparece aquí.</p>
      )}

      {visible.length > 0 && (
        <ul className={styles.notoList}>
          {visible.map((p) => (
            <li key={p.id} className={styles.notoCard} data-kind={p.kind}>
              <Badge tone={KIND[p.kind].tone} size="sm" dot>
                {KIND[p.kind].label}
              </Badge>
              <h4 className={styles.notoTitle} title={p.body}>{p.title}</h4>
              <div className={styles.notoActions}>
                <Button size="sm" loading={busy === p.id} disabled={busy !== null} onClick={() => accept(p)}>
                  {p.cta}
                </Button>
                <Button size="sm" variant="ghost" disabled={busy !== null} onClick={() => hide(p)}>
                  Descartar
                </Button>
                <details className={styles.notoMore}>
                  <summary aria-label={`Más opciones: ${p.title}`} title="Más opciones">
                    ⋯
                  </summary>
                  <button
                    type="button"
                    disabled={busy !== null}
                    onClick={() => suppress(p)}
                    aria-label={`No vuelvas a sugerir: ${p.title}`}
                  >
                    No vuelvas a sugerir esto
                  </button>
                </details>
              </div>
            </li>
          ))}
        </ul>
      )}

      <p className={styles.toast} data-tone={notice?.tone} data-show={notice ? "" : undefined} aria-live="polite">
        {notice?.text ?? ""}
      </p>
    </section>
  );
}
