/**
 * ActivityTab — Filterable agent activity log (by agent and run), every event
 * paired with 3-level `<Explain />`, plus an interactive analysis replay bar
 * that plays events on `<TeamMap />` at 1× or 4× speed.
 */
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { useGSAP } from "@gsap/react";
import gsap from "gsap";
import {
  api,
  type ActivityEntry,
  type AgentId,
  type AgentInfo,
  type BondV2Client,
} from "../../../api/v2";
import { AgentPresence } from "../../../components/AgentPresence";
import { Explain } from "../../../components/Explain";
import {
  Badge,
  Button,
  Card,
  EmptyState,
  ErrorState,
  Skeleton,
  Toast,
} from "../../../components/ui";
import {
  activityToExplain,
  EVENT_TYPE_LABELS,
  formatEventTime,
} from "../team/explainHelpers";
import { TeamMap, type TeamMapEventSignal } from "../team/TeamMap";
import { ReplayBar, type ReplaySpeed } from "./ReplayBar";
import styles from "./ActivityTab.module.css";

export interface ActivityTabProps {
  /** Optional API client override for deterministic tests. */
  client?: BondV2Client;
}

const SPEED_MS: Record<ReplaySpeed, number> = {
  1: 1100,
  4: 275,
};

function eventKey(entry: ActivityEntry): string {
  return `${entry.ts}|${entry.agent}|${entry.type}|${entry.message}`;
}

function eventBadgeTone(
  type: ActivityEntry["type"]
): "savings" | "attention" | "danger" | "info" | "neutral" {
  if (type === "error") return "danger";
  if (type === "budget") return "attention";
  if (type === "decision" || type === "finished") return "savings";
  if (type === "tool_call" || type === "tool_result") return "info";
  return "neutral";
}

export function ActivityTab({ client = api }: ActivityTabProps) {
  const rootRef = useRef<HTMLDivElement>(null);
  const [agents, setAgents] = useState<AgentInfo[]>([]);
  const [entries, setEntries] = useState<ActivityEntry[]>([]);
  const [hoverEntry, setHoverEntry] = useState<ActivityEntry | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const [agentFilter, setAgentFilter] = useState<string>("all");
  const [runFilter, setRunFilter] = useState<string>("all");

  const [replayRunId, setReplayRunId] = useState<string>("all");
  const [replayIndex, setReplayIndex] = useState<number>(0);
  const [playing, setPlaying] = useState<boolean>(false);
  const [speed, setSpeed] = useState<ReplaySpeed>(1);
  const [toastMsg, setToastMsg] = useState<{ title: string; description?: string } | null>(
    null
  );

  const load = useCallback(async (showSuccess = false) => {
    setLoading(true);
    setError(null);
    try {
      const [agentsRes, activityRes] = await Promise.all([
        client.listAgents(),
        client.agentActivity(undefined, 200),
      ]);
      setAgents(agentsRes.items);
      setEntries(activityRes.items);

      // Pick the most recent run_id as default replay target
      const firstRun = activityRes.items.find((e) => e.run_id !== null)?.run_id;
      setReplayRunId((prev) => {
        if (prev !== "all" && activityRes.items.some((e) => e.run_id === prev)) {
          return prev;
        }
        return firstRun ?? "all";
      });
      setReplayIndex(0);
      setPlaying(false);

      if (showSuccess) {
        setToastMsg({
          title: "Bitácora actualizada",
          description: `Se cargaron ${activityRes.items.length} eventos.`,
        });
      }
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "No pudimos cargar la bitácora de actividad."
      );
    } finally {
      setLoading(false);
    }
  }, [client]);

  useEffect(() => {
    void load(false);
  }, [load]);

  const agentMap = useMemo(() => {
    const map = new Map<AgentId, AgentInfo>();
    for (const a of agents) map.set(a.id, a);
    return map;
  }, [agents]);

  const agentNames = useMemo(() => {
    const map = new Map<AgentId, string>();
    for (const a of agents) map.set(a.id, a.name);
    return map;
  }, [agents]);

  const runIds = useMemo(() => {
    const seen = new Set<string>();
    const list: string[] = [];
    for (const entry of entries) {
      if (entry.run_id && !seen.has(entry.run_id)) {
        seen.add(entry.run_id);
        list.push(entry.run_id);
      }
    }
    return list;
  }, [entries]);

  // Chronological (oldest -> newest) sequence for the selected replay run
  const replayEvents = useMemo(() => {
    const subset =
      replayRunId === "all"
        ? entries
        : entries.filter((e) => e.run_id === replayRunId);
    return [...subset].sort((a, b) => a.ts.localeCompare(b.ts));
  }, [entries, replayRunId]);

  // Advance replay timer
  useEffect(() => {
    if (!playing || replayEvents.length === 0) return;

    const timer = window.setInterval(() => {
      setReplayIndex((prev) => {
        if (prev >= replayEvents.length - 1) {
          setPlaying(false);
          setToastMsg({
            title: "Repetición completada",
            description: `${replayEvents.length} eventos reproducidos (${
              replayRunId === "all" ? "toda la actividad" : replayRunId
            }).`,
          });
          return prev;
        }
        return prev + 1;
      });
    }, SPEED_MS[speed]);

    return () => window.clearInterval(timer);
  }, [playing, speed, replayEvents.length, replayRunId]);

  const currentReplayEvent =
    replayEvents.length > 0
      ? replayEvents[Math.min(replayIndex, replayEvents.length - 1)]
      : null;

  const currentReplayKey = currentReplayEvent ? eventKey(currentReplayEvent) : null;

  const activeMapSignal: TeamMapEventSignal | null = useMemo(() => {
    if (hoverEntry) {
      return {
        agentId: hoverEntry.agent,
        type: hoverEntry.type,
        message: hoverEntry.message,
        key: `hover-${hoverEntry.ts}-${hoverEntry.agent}`,
      };
    }
    if (!currentReplayEvent) return null;
    return {
      agentId: currentReplayEvent.agent,
      type: currentReplayEvent.type,
      message: currentReplayEvent.message,
      key: `${replayIndex}-${currentReplayEvent.ts}`,
    };
  }, [currentReplayEvent, replayIndex, hoverEntry]);

  const visitedAgents = useMemo(() => {
    const set = new Set<AgentId>();
    const limit = Math.min(replayIndex, replayEvents.length - 1);
    for (let i = 0; i <= limit; i += 1) {
      if (replayEvents[i]) set.add(replayEvents[i].agent);
    }
    return set;
  }, [replayEvents, replayIndex]);

  const filteredEntries = useMemo(() => {
    return entries.filter((entry) => {
      if (agentFilter !== "all" && entry.agent !== agentFilter) return false;
      if (runFilter === "none" && entry.run_id !== null) return false;
      if (runFilter !== "all" && runFilter !== "none" && entry.run_id !== runFilter) {
        return false;
      }
      return true;
    });
  }, [entries, agentFilter, runFilter]);

  const runGroups = useMemo(() => {
    const groups: { id: string; items: ActivityEntry[] }[] = [];
    const index = new Map<string, number>();
    for (const e of filteredEntries) {
      const id = e.run_id ?? "_none";
      if (!index.has(id)) {
        index.set(id, groups.length);
        groups.push({ id, items: [] });
      }
      groups[index.get(id)!].items.push(e);
    }
    return groups;
  }, [filteredEntries]);


  const handleReplayRunChange = (nextRun: string) => {
    setPlaying(false);
    setReplayRunId(nextRun);
    setReplayIndex(0);
  };

  const handleSelectRunChip = (runId: string) => {
    setRunFilter(runId);
    handleReplayRunChange(runId);
  };

  const handleMapSelectAgent = (agentId: AgentId) => {
    setAgentFilter((prev) => (prev === agentId ? "all" : agentId));
  };

  const hasActiveFilters = agentFilter !== "all" || runFilter !== "all";

  useGSAP(
    () => {
      const root = rootRef.current;
      if (!root || typeof window === "undefined" || typeof window.matchMedia !== "function") return;

      const mm = gsap.matchMedia();
      mm.add("(prefers-reduced-motion: no-preference)", () => {
        const newEvents = root.querySelectorAll<HTMLElement>(
          '[data-activity-entry]:nth-child(-n + 12)'
        );
        if (newEvents.length === 0) return;

        gsap.fromTo(
          newEvents,
          { opacity: 0, y: 8 },
          {
            opacity: 1,
            y: 0,
            duration: 0.32,
            stagger: 0.045,
            ease: "power3.out",
            clearProps: "opacity,transform",
          }
        );
      });

      return () => mm.revert();
    },
    { scope: rootRef, dependencies: [filteredEntries] }
  );

  if (loading) {
    return (
      <div className={styles.loadingWrap} data-tab="actividad" data-state="loading">
        <div className={styles.loadingHeader}>
          <AgentPresence
            state="working"
            label="Coordinador"
            detail="Leyendo la bitácora y preparando la repetición…"
          />
        </div>
        <Skeleton variant="block" height={240} />
        <Skeleton variant="row" height={72} lines={4} />
      </div>
    );
  }

  if (error) {
    return (
      <div data-tab="actividad" data-state="error">
        <ErrorState
          title="No pudimos cargar la bitácora"
          message={error}
          onRetry={() => load(false)}
        />
      </div>
    );
  }

  if (entries.length === 0) {
    return (
      <div data-tab="actividad" data-state="empty">
        <EmptyState
          title="Aún no hay actividad registrada"
          description="Cuando subas un estado de cuenta o le preguntes al Consultor, aquí aparecerá cada paso y podrás repetir el análisis."
          action={
            <Button variant="primary" onClick={() => load(true)}>
              Volver a revisar
            </Button>
          }
        />
      </div>
    );
  }

  const replayRunLabel =
    replayRunId === "all" ? "Toda la actividad" : `Corrida ${replayRunId}`;

  return (
    <div ref={rootRef} className={styles.root} data-tab="actividad" data-state="ready">
      {toastMsg && (
        <Toast
          tone="savings"
          title={toastMsg.title}
          description={toastMsg.description}
          onClose={() => setToastMsg(null)}
        />
      )}

      <Card
        surface="glass"
        padding="md"
        title="Repetición de un análisis"
        subtitle="Observa cómo colaboraron los agentes paso a paso sobre el mapa del equipo."
        headerAction={
          <div className={styles.selectField}>
            <label htmlFor="replay-run-select" className={styles.selectLabel}>
              Corrida a repetir
            </label>
            <select
              id="replay-run-select"
              aria-label="Corrida a repetir"
              className={styles.select}
              value={replayRunId}
              onChange={(e) => handleReplayRunChange(e.target.value)}
            >
              {runIds.map((rid) => (
                <option key={rid} value={rid}>
                  {rid}
                </option>
              ))}
              <option value="all">Toda la actividad ({entries.length})</option>
            </select>
          </div>
        }
      >
        <div className={styles.replaySection}>
          <TeamMap
            agents={agents}
            activeEvent={activeMapSignal}
            activeAgentIds={visitedAgents}
            selectedAgentId={agentFilter === "all" ? null : agentFilter}
            onSelectAgent={handleMapSelectAgent}
            compact
            title="Mapa de repetición del análisis"
          />

          <ReplayBar
            events={replayEvents}
            agentNames={agentNames}
            runLabel={replayRunLabel}
            index={replayIndex}
            playing={playing}
            speed={speed}
            onIndexChange={setReplayIndex}
            onPlayingChange={setPlaying}
            onSpeedChange={setSpeed}
            onReset={() => {
              setPlaying(false);
              setReplayIndex(0);
            }}
          />
        </div>
      </Card>

      <section className={styles.activityLog} aria-labelledby="activity-log-heading">
        <div className={styles.sectionHeader}>
          <div>
            <h3 id="activity-log-heading" className={styles.sectionTitle}>
              Bitácora ({filteredEntries.length})
            </h3>
            <p className={styles.sectionSub}>
              Filtra por agente o corrida y abre cada evento para ver su explicación en 3 niveles.
            </p>
          </div>
        </div>

        <div className={styles.filtersBar}>
          <div className={styles.filterGroup}>
            <div className={styles.selectField}>
              <label htmlFor="filter-agent" className={styles.selectLabel}>
                Agente
              </label>
              <select
                id="filter-agent"
                aria-label="Filtrar por agente"
                className={styles.select}
                value={agentFilter}
                onChange={(e) => setAgentFilter(e.target.value)}
              >
                <option value="all">Todos los agentes</option>
                {agents.map((a) => (
                  <option key={a.id} value={a.id}>
                    {a.name}
                  </option>
                ))}
              </select>
            </div>

            <div className={styles.selectField}>
              <label htmlFor="filter-run" className={styles.selectLabel}>
                Corrida
              </label>
              <select
                id="filter-run"
                aria-label="Filtrar por corrida"
                className={styles.select}
                value={runFilter}
                onChange={(e) => setRunFilter(e.target.value)}
              >
                <option value="all">Todas las corridas</option>
                {runIds.map((rid) => (
                  <option key={rid} value={rid}>
                    {rid}
                  </option>
                ))}
                <option value="none">Sin corrida (consultas sueltas)</option>
              </select>
            </div>
          </div>

          <div className={styles.filterActions}>
            {hasActiveFilters && (
              <Button
                variant="ghost"
                size="sm"
                onClick={() => {
                  setAgentFilter("all");
                  setRunFilter("all");
                }}
              >
                Limpiar filtros
              </Button>
            )}
            <Button variant="secondary" size="sm" onClick={() => load(true)}>
              Actualizar
            </Button>
          </div>
        </div>

        {filteredEntries.length === 0 ? (
          <div className={styles.emptyFiltered}>
            <EmptyState
              title="Ningún evento coincide con los filtros"
              description="Prueba seleccionando otro agente o limpia los filtros para ver toda la bitácora."
              action={
                <Button
                  variant="secondary"
                  onClick={() => {
                    setAgentFilter("all");
                    setRunFilter("all");
                  }}
                >
                  Limpiar filtros
                </Button>
              }
            />
          </div>
        ) : (
          <div className={styles.runGroups}>
            {runGroups.map((group, gi) => {
              const first = group.items[group.items.length - 1];
              const last = group.items[0];
              const ms = Math.max(0, Date.parse(last.ts) - Date.parse(first.ts));
              const agentsInRun = Array.from(new Set(group.items.map((e) => agentMap.get(e.agent)?.name ?? e.agent)));
              const decision = group.items.find((e) => e.type === "decision");
              const hasError = group.items.some((e) => e.type === "error");
              return (
                <details key={group.id} className={styles.runGroup} open={gi === 0} data-error={hasError || undefined}>
                  <summary className={styles.runSummary}>
                    <span className={styles.runTitle}>{agentsInRun.join(" · ")}</span>
                    <span className={styles.runMeta}>
                      {group.items.length} {group.items.length === 1 ? "paso" : "pasos"} · {(ms / 1000).toFixed(1)} s
                    </span>
                    <span className={styles.runResult}>{(decision ?? last).message}</span>
                    <span className={styles.runId}>{group.id === "_none" ? "Sin corrida" : group.id}</span>
                  </summary>
                  <ul className={styles.logList}>
                    {group.items.map((entry, idx) => {
              const key = eventKey(entry);
              const isCurrentReplay = currentReplayKey === key;
              const agentInfo = agentMap.get(entry.agent);
              const agentName = agentInfo?.name ?? entry.agent;

              return (
                <li
                  key={`${key}-${idx}`}
                  className={`${styles.logItem} ${isCurrentReplay ? styles.logItemActive : ""}`}
                  data-activity-entry={entry.agent}
                  data-type={entry.type}
                  data-replay-active={isCurrentReplay ? "true" : "false"}
                  onMouseEnter={() => setHoverEntry(entry)}
                  onMouseLeave={() => setHoverEntry(null)}
                >
                  <div className={styles.logHeader}>
                    <div className={styles.logHeaderLeft}>
                      <time className={styles.logTime} dateTime={entry.ts}>
                        {formatEventTime(entry.ts)}
                      </time>
                      <span className={styles.logAgent}>{agentName}</span>
                      <Badge tone={eventBadgeTone(entry.type)}>
                        {EVENT_TYPE_LABELS[entry.type] ?? entry.type}
                      </Badge>
                    </div>

                    <div className={styles.logExplain}>
                      <Explain
                        compact
                        label="¿Qué pasó aquí?"
                        explain={activityToExplain(entry, agentInfo)}
                        traceTitle={`Traza · ${agentName}`}
                      />
                    </div>

                    {entry.run_id ? (
                      <button
                        type="button"
                        className={styles.runChip}
                        aria-pressed={runFilter === entry.run_id}
                        onClick={() => handleSelectRunChip(entry.run_id!)}
                        title={`Filtrar y repetir ${entry.run_id}`}
                      >
                        {entry.run_id}
                      </button>
                    ) : (
                      <span className={styles.runNone}>Sin corrida</span>
                    )}
                  </div>

                </li>
              );
                    })}
                  </ul>
                </details>
              );
            })}
          </div>
        )}
      </section>
    </div>
  );
}

export default ActivityTab;
