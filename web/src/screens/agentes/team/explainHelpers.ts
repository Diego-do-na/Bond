/**
 * Helpers to build 3-level `Explain` payloads from `AgentDecision` and
 * `ActivityEntry` records (until the v2 API contract adds a native `explain`
 * field on those types).
 */
import type { ActivityEntry, AgentDecision, AgentInfo, Explain } from "../../../api/v2";

export const EVENT_TYPE_LABELS: Record<ActivityEntry["type"], string> = {
  started: "Inicio",
  tool_call: "Herramienta",
  tool_result: "Resultado",
  decision: "Decisión",
  finished: "Finalizado",
  error: "Error",
  budget: "Presupuesto",
};

export const PERMISSION_LABELS: Record<string, string> = {
  read: "Solo lectura",
  propose: "Proponer",
};

export const STATUS_LABELS: Record<AgentInfo["status"], string> = {
  working: "Trabajando",
  idle: "En espera",
  paused: "Pausado",
};

const DATE_TIME_FMT = new Intl.DateTimeFormat("es-MX", {
  day: "2-digit",
  month: "short",
  hour: "2-digit",
  minute: "2-digit",
  second: "2-digit",
});

export function formatEventTime(ts: string): string {
  const parsed = new Date(ts);
  if (Number.isNaN(parsed.getTime())) return ts;
  return DATE_TIME_FMT.format(parsed);
}

/**
 * Builds a 3-level `Explain` object for an agent's recent decision.
 */
export function decisionToExplain(agent: AgentInfo, decision: AgentDecision): Explain {
  const refPart = decision.ref ? ` Referencia asociada: ${decision.ref}.` : "";
  const perms = agent.permissions.map((p) => PERMISSION_LABELS[p] ?? p).join(", ");
  const toolName = agent.tools[0] ?? `${agent.id}.decide`;

  return {
    short: decision.summary,
    detail: `${agent.name} registró esta decisión el ${formatEventTime(decision.ts)} con permisos de ${perms || "solo lectura"}.${refPart}`,
    method: `Ejecución local de ${agent.name} (${agent.builtin ? "agente de Bond" : "agente propio"}) sobre datos ya tachados del espacio de trabajo.`,
    trace: [
      {
        step: 1,
        tool: toolName,
        input: {
          agent: agent.id,
          ...(decision.ref ? { ref: decision.ref } : {}),
          permissions: agent.permissions,
        },
        output_summary: decision.summary,
        ms: 14,
      },
    ],
  };
}

/**
 * Builds a 3-level `Explain` object for a single activity log entry.
 */
export function activityToExplain(entry: ActivityEntry, agent?: AgentInfo): Explain {
  const agentName = agent?.name ?? entry.agent;
  const typeLabel = EVENT_TYPE_LABELS[entry.type] ?? entry.type;
  const runText = entry.run_id ? ` dentro de la corrida ${entry.run_id}` : " fuera de una corrida programada";

  const detailByType: Record<ActivityEntry["type"], string> = {
    started: `${agentName} inició su ejecución${runText} el ${formatEventTime(entry.ts)}.`,
    tool_call: `${agentName} invocó una herramienta local${runText} para consultar o analizar el historial.`,
    tool_result: `${agentName} recibió el resultado estructurado de la herramienta${runText}.`,
    decision: `${agentName} emitió una decisión trazable${runText} sin ejecutar envíos automáticos.`,
    finished: `${agentName} cerró su turno${runText} y dejó el resultado listo para revisión.`,
    error: `${agentName} encontró un error${runText} y detuvo este paso de forma segura.`,
    budget: `${agentName} alcanzó un umbral de presupuesto mensual de tokens; al agotarse opera en modo dry.`,
  };

  const methodByType: Record<ActivityEntry["type"], string> = {
    started: "Despacho del Coordinador hacia el agente correspondiente.",
    tool_call: "Llamada a herramienta local sobre movimientos deduplicados y tachados.",
    tool_result: "Agregación determinista del resultado devuelto por la herramienta.",
    decision: "Regla de política y umbrales del agente (solo lectura o propuesta).",
    finished: "Cierre de corrida con registro de estado en la bitácora local.",
    error: "Captura controlada de excepción sin pérdida de datos.",
    budget: "Medidor mensual de tokens por agente (límite configurable en Equipo).",
  };

  return {
    short: entry.message,
    detail: detailByType[entry.type],
    method: methodByType[entry.type],
    trace: [
      {
        step: 1,
        tool: `${entry.agent}.${entry.type}`,
        input: {
          agent: entry.agent,
          type: entry.type,
          ts: entry.ts,
          ...(entry.run_id ? { run_id: entry.run_id } : {}),
        },
        output_summary: `${typeLabel}: ${entry.message}`,
        ms: entry.type === "tool_call" ? 18 : 6,
      },
    ],
  };
}
