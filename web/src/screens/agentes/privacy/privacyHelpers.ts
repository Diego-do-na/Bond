/**
 * Pure helpers for the Privacy & Permissions tab:
 * - Read-only agent × permission matrix derivation
 * - Client-side Markdown privacy report generation & download
 * - Date, number, and label formatting in es-MX
 */
import type { AgentInfo, OutboundEntry, PrivacySummary } from "../../../api/v2";

export type PermissionAccess =
  | "allowed"
  | "confirm"
  | "redacted"
  | "blocked"
  | "local_only"
  | "denied";

export interface PermissionMatrixRow {
  agentId: string;
  agentName: string;
  builtin: boolean;
  readTransactions: PermissionAccess;
  readLeaks: PermissionAccess;
  proposeActions: PermissionAccess;
  sendWithConfirmation: PermissionAccess;
  cloudExit: PermissionAccess;
}

export const PERMISSION_LABELS: Record<PermissionAccess, string> = {
  allowed: "Sí",
  confirm: "Con confirmación",
  redacted: "Solo tachado",
  blocked: "Bloqueado",
  local_only: "Local (dry)",
  denied: "No",
};

export const REDACTION_LABELS: Record<keyof PrivacySummary["redacted"], string> = {
  names: "Nombres",
  clabes: "CLABEs",
  cards: "Tarjetas",
  emails: "Correos",
  phones: "Teléfonos",
  rfcs: "RFCs",
};

export const DELETED_TABLE_LABELS: Record<string, string> = {
  transactions: "Movimientos",
  leaks: "Fugas",
  conversations: "Conversaciones",
  conversation_turns: "Turnos de conversación",
  widgets: "Widgets fijados",
  proposals: "Propuestas",
  outbound_log: "Registros de salida",
  runs: "Corridas de análisis",
  custom_agents: "Agentes propios",
  apps: "Mini-apps",
};

export const AGENT_DISPLAY_NAMES: Record<string, string> = {
  coordinator: "Coordinador",
  auditor: "Auditor",
  negotiator: "Negociador",
  builder: "Constructor",
  consultor: "Consultor",
  mcp: "Servidor MCP",
};

export function formatAgentName(agentId: string, agents: readonly AgentInfo[]): string {
  const found = agents.find((a) => a.id === agentId);
  if (found) return found.name;
  return AGENT_DISPLAY_NAMES[agentId] ?? agentId;
}

export function formatDestination(dest: OutboundEntry["destination"]): string {
  return dest === "claude" ? "Claude (nube)" : "Cliente MCP (local)";
}

export function formatDateTime(iso: string | null): string {
  if (!iso) return "Sin registros";
  const parsed = new Date(iso);
  if (Number.isNaN(parsed.getTime())) return iso;
  return new Intl.DateTimeFormat("es-MX", {
    day: "2-digit",
    month: "short",
    year: "numeric",
    hour: "2-digit",
    minute: "2-digit",
  }).format(parsed);
}

export function formatInt(n: number): string {
  return new Intl.NumberFormat("es-MX").format(n);
}

/**
 * Derives the read-only agent × permission matrix from the current agents list
 * and privacy state (mode + airplane).
 */
export function buildPermissionMatrix(
  agents: readonly AgentInfo[],
  summary: Pick<PrivacySummary, "airplane" | "mode">
): PermissionMatrixRow[] {
  return agents.map((agent) => {
    const canReadTx: PermissionAccess = agent.permissions.includes("read")
      ? "allowed"
      : "denied";

    const canReadLeaks: PermissionAccess = agent.builtin
      ? "allowed"
      : agent.spec?.trigger === "on_leak" || agent.spec?.condition.metric === "new_leak_kind"
        ? "allowed"
        : "denied";

    const canPropose: PermissionAccess = agent.permissions.includes("propose")
      ? "allowed"
      : "denied";

    // Only the built-in Negotiator can send communications, and always with explicit user confirmation.
    const canSend: PermissionAccess =
      agent.builtin && agent.id === "negotiator" ? "confirm" : "denied";

    // Custom agents always run locally on deterministic rules; built-in agents obey airplane & mode.
    let cloudExit: PermissionAccess;
    if (!agent.builtin) {
      cloudExit = "denied";
    } else if (summary.airplane) {
      cloudExit = "blocked";
    } else if (summary.mode === "live") {
      cloudExit = "redacted";
    } else {
      cloudExit = "local_only";
    }

    return {
      agentId: agent.id,
      agentName: agent.name,
      builtin: agent.builtin,
      readTransactions: canReadTx,
      readLeaks: canReadLeaks,
      proposeActions: canPropose,
      sendWithConfirmation: canSend,
      cloudExit,
    };
  });
}

/**
 * Generates a client-side Markdown privacy report ready to be downloaded.
 */
export function buildPrivacyReportMarkdown(
  summary: PrivacySummary,
  outbound: readonly OutboundEntry[],
  agents: readonly AgentInfo[],
  generatedAt: Date = new Date()
): string {
  const isoDate = generatedAt.toISOString();
  const matrix = buildPermissionMatrix(agents, summary);

  const lines: string[] = [
    "# Reporte de privacidad de Bond",
    "",
    `- **Generado:** ${isoDate}`,
    `- **Modo de ejecución:** ${summary.mode === "live" ? "live (Claude solo con texto tachado)" : "dry (local determinista)"}`,
    `- **Modo avión:** ${summary.airplane ? "Activado (salida a la nube bloqueada)" : "Desactivado"}`,
    `- **Modelo local:** ${summary.local_model ? `${summary.local_model} (${summary.local_model_available ? "disponible" : "no disponible"})` : "No configurado"}`,
    `- **Datos personales que salieron de tu compu:** 0`,
    `- **Datos tachados en local:** ${formatInt(summary.redacted_total)}`,
    `- **Envíos registrados (todos tachados):** ${formatInt(summary.outbound_count)} (${formatInt(summary.outbound_chars)} caracteres)`,
    `- **Datos almacenados en tu compu:** ${formatInt(summary.stored_runs)} corridas · ${formatInt(summary.stored_transactions)} movimientos`,
    "",
    "## Desglose de datos tachados",
    "",
    "| Tipo | Cantidad |",
    "| --- | ---: |",
    ...(Object.keys(REDACTION_LABELS) as Array<keyof PrivacySummary["redacted"]>).map(
      (key) => `| ${REDACTION_LABELS[key]} | ${formatInt(summary.redacted[key])} |`
    ),
    "",
    "## Matriz de permisos (solo lectura)",
    "",
    "| Agente | Leer movimientos | Leer fugas | Proponer acciones | Enviar con confirmación | Salir a la nube |",
    "| --- | --- | --- | --- | --- | --- |",
    ...matrix.map(
      (row) =>
        `| ${row.agentName} | ${PERMISSION_LABELS[row.readTransactions]} | ${PERMISSION_LABELS[row.readLeaks]} | ${PERMISSION_LABELS[row.proposeActions]} | ${PERMISSION_LABELS[row.sendWithConfirmation]} | ${PERMISSION_LABELS[row.cloudExit]} |`
    ),
    "",
    "## Muestra de tachado (antes y después)",
    "",
  ];

  if (summary.sample.length === 0) {
    lines.push("Sin ejemplos de tachado registrados.");
  } else {
    summary.sample.slice(0, 3).forEach((s, idx) => {
      lines.push(`${idx + 1}. \`${s.before}\` → \`${s.after}\``);
    });
  }

  lines.push("", "## Monitor de salida", "");

  if (outbound.length === 0) {
    lines.push("Sin envíos registrados.");
  } else {
    lines.push("| Fecha | Agente | Destino | Caracteres | Tachado | Vista previa |");
    lines.push("| --- | --- | --- | ---: | --- | --- |");
    for (const entry of outbound) {
      const safePreview = entry.preview.replace(/\|/g, "\\|").replace(/\n/g, " ");
      lines.push(
        `| ${entry.ts} | ${formatAgentName(entry.agent, agents)} | ${formatDestination(entry.destination)} | ${formatInt(entry.chars)} | Sí | ${safePreview} |`
      );
    }
  }

  lines.push("");
  return lines.join("\n");
}

/**
 * Triggers a browser file download for a client-generated Markdown report.
 */
export function downloadMarkdownFile(filename: string, content: string): void {
  const blob = new Blob([content], { type: "text/markdown;charset=utf-8" });
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url;
  link.download = filename;
  link.style.display = "none";
  document.body.appendChild(link);
  link.click();
  document.body.removeChild(link);
  URL.revokeObjectURL(url);
}
