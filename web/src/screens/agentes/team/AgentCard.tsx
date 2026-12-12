/**
 * AgentCard — Live card for a single Bond or custom agent.
 *
 * Shows presence, role, status, tools, permissions, metrics, last 3 decisions
 * (short + 3-level Explain), pause Toggle, and editable token budget Meter.
 */
import { useState, type FormEvent } from "react";
import type { AgentId, AgentInfo } from "../../../api/v2";
import { AgentPresence, type PresenceState } from "../../../components/AgentPresence";
import { Explain } from "../../../components/Explain";
import { Badge, Button, Card, Input, Meter, Money, Toggle } from "../../../components/ui";
import {
  decisionToExplain,
  formatEventTime,
  PERMISSION_LABELS,
  STATUS_LABELS,
} from "./explainHelpers";
import styles from "./AgentCard.module.css";

export interface AgentCardProps {
  agent: AgentInfo;
  selected?: boolean;
  highlighted?: boolean;
  onTogglePause: (agent: AgentInfo, paused: boolean) => Promise<void>;
  onSaveBudget: (agent: AgentInfo, budgetTokens: number) => Promise<void>;
  onSelect?: (agentId: AgentId) => void;
}

const MIN_BUDGET = 1000;
const MAX_BUDGET = 10_000_000;

function presenceForStatus(status: AgentInfo["status"]): PresenceState {
  if (status === "working") return "working";
  if (status === "paused") return "idle";
  return "done";
}

function statusTone(status: AgentInfo["status"]): "savings" | "info" | "neutral" {
  if (status === "working") return "savings";
  if (status === "paused") return "neutral";
  return "info";
}

function refHref(ref: string): string | null {
  if (ref.startsWith("LK-")) return `#/fugas/${encodeURIComponent(ref)}`;
  if (ref.startsWith("app-")) return `#/apps/${encodeURIComponent(ref)}`;
  if (ref.startsWith("cv-")) return `#/inicio/c/${encodeURIComponent(ref)}`;
  return null;
}

export function AgentCard({
  agent,
  selected = false,
  highlighted = false,
  onTogglePause,
  onSaveBudget,
  onSelect,
}: AgentCardProps) {
  const [togglingPause, setTogglingPause] = useState(false);
  const [editingBudget, setEditingBudget] = useState(false);
  const [budgetDraft, setBudgetDraft] = useState(String(agent.budget_tokens));
  const [budgetError, setBudgetError] = useState<string | null>(null);
  const [savingBudget, setSavingBudget] = useState(false);

  const isPaused = agent.status === "paused";
  const exhausted = agent.used_tokens >= agent.budget_tokens && agent.budget_tokens > 0;
  const decisions = agent.last_decisions.slice(0, 3);

  const handlePauseChange = async (paused: boolean) => {
    setTogglingPause(true);
    try {
      await onTogglePause(agent, paused);
    } finally {
      setTogglingPause(false);
    }
  };

  const openBudgetEditor = () => {
    setBudgetDraft(String(agent.budget_tokens));
    setBudgetError(null);
    setEditingBudget(true);
  };

  const handleBudgetSubmit = async (event: FormEvent) => {
    event.preventDefault();
    const parsed = Number(budgetDraft.replace(/[\s,]/g, ""));
    if (!Number.isInteger(parsed) || parsed < MIN_BUDGET || parsed > MAX_BUDGET) {
      setBudgetError(
        `Ingresa un entero entre ${MIN_BUDGET.toLocaleString("es-MX")} y ${MAX_BUDGET.toLocaleString("es-MX")} tokens.`
      );
      return;
    }
    setBudgetError(null);
    setSavingBudget(true);
    try {
      await onSaveBudget(agent, parsed);
      setEditingBudget(false);
    } catch (err) {
      setBudgetError(err instanceof Error ? err.message : "No se pudo guardar el presupuesto.");
    } finally {
      setSavingBudget(false);
    }
  };

  const cardClass = [
    styles.card,
    onSelect ? styles.cardInteractive : "",
    selected ? styles.cardSelected : "",
    highlighted ? styles.cardHighlighted : "",
  ]
    .filter(Boolean)
    .join(" ");

  return (
    <Card
      as="article"
      surface="glass"
      padding="md"
      className={cardClass}
      data-agent-card={agent.id}
      onClick={() => onSelect?.(agent.id)}
    >
      <div className={styles.header}>
        <div className={styles.identity}>
          <AgentPresence
            state={presenceForStatus(agent.status)}
            label={agent.name}
            detail={agent.builtin ? "Agente de Bond" : "Agente propio"}
            size={24}
          />
          <p className={styles.role}>{agent.role}</p>
        </div>
        <div className={styles.badges}>
          <Badge tone={statusTone(agent.status)} dot>
            {STATUS_LABELS[agent.status]}
          </Badge>
          {!agent.builtin && <Badge tone="info">Propio</Badge>}
        </div>
      </div>

      <div className={styles.metrics} aria-label={`Métricas de ${agent.name}`}>
        <div className={styles.metricItem}>
          <span className={styles.metricLabel}>Decisiones</span>
          <span className={styles.metricValue}>{agent.metrics.decisions}</span>
        </div>
        <div className={styles.metricItem}>
          <span className={styles.metricLabel}>Fugas</span>
          <span className={styles.metricValue}>{agent.metrics.leaks_found}</span>
        </div>
        <div className={styles.metricItem}>
          <span className={styles.metricLabel}>Detectado</span>
          <span className={styles.metricValue}>
            <Money amount={agent.metrics.money_detected} size="sm" />
          </span>
        </div>
      </div>

      <div className={styles.metaRow}>
        <div className={styles.metaBlock}>
          <span className={styles.sectionLabel}>Permisos</span>
          <div className={styles.chipList}>
            {agent.permissions.map((perm) => (
              <Badge key={perm} tone={perm === "propose" ? "attention" : "neutral"}>
                {PERMISSION_LABELS[perm] ?? perm}
              </Badge>
            ))}
          </div>
        </div>

        <div className={styles.metaBlock}>
          <span className={styles.sectionLabel}>Herramientas ({agent.tools.length})</span>
          <div className={styles.chipList}>
            {agent.tools.map((tool) => (
              <span key={tool} className={styles.toolChip} translate="no">
                {tool}
              </span>
            ))}
          </div>
        </div>
      </div>

      <div className={styles.decisions}>
        <span className={styles.sectionLabel}>Últimas decisiones ({decisions.length})</span>
        {decisions.length === 0 ? (
          <p className={styles.emptyDecisions}>Sin decisiones registradas todavía.</p>
        ) : (
          <ul className={styles.decisionList}>
            {decisions.map((decision, index) => {
              const href = decision.ref ? refHref(decision.ref) : null;
              return (
                <li
                  key={`${agent.id}-dec-${decision.ts}-${index}`}
                  className={styles.decisionItem}
                  onClick={(e) => e.stopPropagation()}
                >
                  <div className={styles.decisionMeta}>
                    <time dateTime={decision.ts}>{formatEventTime(decision.ts)}</time>
                    {decision.ref &&
                      (href ? (
                        <a href={href} className={styles.refLink} translate="no">
                          {decision.ref}
                        </a>
                      ) : (
                        <span className={styles.refBadge} translate="no">
                          {decision.ref}
                        </span>
                      ))}
                  </div>
                  <Explain
                    compact
                    label="Decisión"
                    explain={decisionToExplain(agent, decision)}
                    traceTitle={`Traza · ${agent.name}`}
                  />
                </li>
              );
            })}
          </ul>
        )}
      </div>

      <div className={styles.controls} onClick={(e) => e.stopPropagation()}>
        <Toggle
          label={`Pausar ${agent.name}`}
          description={
            isPaused
              ? "El agente está pausado y no participará en nuevos análisis."
              : "Activo para análisis locales y propuestas."
          }
          checked={isPaused}
          disabled={togglingPause}
          onChange={handlePauseChange}
        />

        <div className={styles.budgetBlock}>
          <Meter
            label={`Presupuesto de tokens · ${agent.name}`}
            value={agent.used_tokens}
            max={agent.budget_tokens}
            unit="tokens"
            caption={
              exhausted
                ? "Presupuesto agotado: el agente opera en modo dry hasta el siguiente mes."
                : "Al agotarse el presupuesto mensual, el agente pasa automáticamente a modo dry."
            }
          />

          {!editingBudget ? (
            <div className={styles.budgetActions}>
              <Button variant="ghost" size="sm" onClick={openBudgetEditor}>
                Editar presupuesto
              </Button>
            </div>
          ) : (
            <form className={styles.budgetForm} onSubmit={handleBudgetSubmit}>
              <div className={styles.budgetFormRow}>
                <div className={styles.budgetInputWrap}>
                  <Input
                    label={`Nuevo límite para ${agent.name}`}
                    name={`budget-${agent.id}`}
                    type="number"
                    inputMode="numeric"
                    autoComplete="off"
                    min={MIN_BUDGET}
                    max={MAX_BUDGET}
                    step={1000}
                    mono
                    suffix="tokens"
                    value={budgetDraft}
                    onChange={(e) => setBudgetDraft(e.target.value)}
                    error={budgetError ?? undefined}
                  />
                </div>
                <Button type="submit" variant="primary" size="sm" loading={savingBudget}>
                  Guardar
                </Button>
                <Button
                  type="button"
                  variant="ghost"
                  size="sm"
                  disabled={savingBudget}
                  onClick={() => setEditingBudget(false)}
                >
                  Cancelar
                </Button>
              </div>
            </form>
          )}
        </div>
      </div>
    </Card>
  );
}

export default AgentCard;
