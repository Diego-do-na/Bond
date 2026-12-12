/**
 * Pure domain metadata, tab mapping, calibration explanation, and KPI Explain
 * helpers for the Fugas screen.
 */
import type {
  Explain as ExplainData,
  LeakKind,
  LeakList,
  LeakStatus,
  LeakV2,
  Overview,
} from "../../api/v2";
import { formatMoney, type BadgeTone } from "../../components/ui";

export type FugasTabId = "pending" | "sent" | "resolved" | "ignored";

export interface FugasTabConfig {
  id: FugasTabId;
  label: string;
  statuses: readonly LeakStatus[];
  emptyTitle: string;
  emptyDescription: string;
}

export const FUGAS_TABS: readonly FugasTabConfig[] = [
  {
    id: "pending",
    label: "Por aprobar",
    statuses: ["detected", "proposed"],
    emptyTitle: "No hay fugas pendientes por aprobar",
    emptyDescription:
      "Todas las fugas abiertas ya fueron atendidas o filtradas. Revisa las otras pestañas para seguir su estado.",
  },
  {
    id: "sent",
    label: "Enviadas",
    statuses: ["sent"],
    emptyTitle: "Aún no hay gestiones enviadas",
    emptyDescription:
      "Cuando envíes un correo de baja o reclamo desde una fuga, aparecerá aquí mientras se confirma el cambio.",
  },
  {
    id: "resolved",
    label: "Resueltas",
    statuses: ["resolved", "resolved_verified"],
    emptyTitle: "Todavía no hay fugas resueltas",
    emptyDescription:
      "Marca una fuga como resuelta cuando el comercio confirme la baja; Bond la verificará en tu siguiente estado de cuenta.",
  },
  {
    id: "ignored",
    label: "Ignoradas",
    statuses: ["ignored"],
    emptyTitle: "No hay fugas ignoradas",
    emptyDescription:
      "Las fugas que decidas conservar o descartar aparecen aquí y puedes reactivarlas cuando quieras.",
  },
];

/** All 7 v2 leak kinds (4 v1 + 3 new v2 kinds). */
export const ALL_LEAK_KINDS: readonly LeakKind[] = [
  "ghost_subscription",
  "price_increase",
  "duplicate_charge",
  "avoidable_fee",
  "free_trial_converted",
  "fx_fee",
  "overlapping_service",
];

export const STATUS_LABELS: Record<LeakStatus, string> = {
  detected: "Detectada",
  proposed: "Por aprobar",
  sent: "Enviada",
  resolved: "Resuelta",
  resolved_verified: "Verificada",
  ignored: "Ignorada",
};

export const STATUS_TONES: Record<LeakStatus, BadgeTone> = {
  detected: "attention",
  proposed: "attention",
  sent: "info",
  resolved: "info",
  resolved_verified: "savings",
  ignored: "neutral",
};

export const EASE_LABELS: Record<1 | 2 | 3, string> = {
  1: "Fácil",
  2: "Media",
  3: "Compleja",
};

export const EASE_HINTS: Record<1 | 2 | 3, string> = {
  1: "Baja directa por correo o portal en pocos minutos.",
  2: "Requiere pasos en el portal del comercio o seguimiento por correo.",
  3: "Requiere negociación o aclaración con el banco.",
};

export function tabForStatus(status: LeakStatus): FugasTabId {
  if (status === "sent") return "sent";
  if (status === "resolved" || status === "resolved_verified") return "resolved";
  if (status === "ignored") return "ignored";
  return "pending";
}

export function tabStatuses(tab: FugasTabId): readonly LeakStatus[] {
  return FUGAS_TABS.find((t) => t.id === tab)?.statuses ?? ["detected", "proposed"];
}

export function tabCount(counts: LeakList["counts"], tab: FugasTabId): number {
  return tabStatuses(tab).reduce((sum, status) => sum + (counts[status] ?? 0), 0);
}

export function totalLeaksCount(counts: LeakList["counts"]): number {
  return Object.values(counts).reduce((sum, n) => sum + (n ?? 0), 0);
}

export function formatIsoDateShort(iso: string): string {
  const match = /^(\d{4})-(\d{2})-(\d{2})/.exec(iso);
  if (!match) return iso;
  const months = [
    "ene",
    "feb",
    "mar",
    "abr",
    "may",
    "jun",
    "jul",
    "ago",
    "sep",
    "oct",
    "nov",
    "dic",
  ];
  return `${Number(match[3])} ${months[Number(match[2]) - 1]} ${match[1]}`;
}

export interface CalibrationInfo {
  rawPct: number;
  calibratedPct: number;
  deltaPct: number;
  summary: string;
  detail: string;
}

export function buildCalibrationExplanation(leak: LeakV2): CalibrationInfo {
  const rawPct = Math.round(leak.confidence * 100);
  const calibratedPct = Math.round(leak.calibrated_confidence * 100);
  const deltaPct = calibratedPct - rawPct;

  const calStep = leak.explain.trace.find((s) => s.tool.includes("calibration"));
  let summary: string;
  if (deltaPct === 0) {
    summary = `La confianza calibrada coincide con la detección inicial (${calibratedPct}%).`;
  } else if (deltaPct > 0) {
    summary = `Subió de ${rawPct}% a ${calibratedPct}% (+${deltaPct} pts) porque tus decisiones previas confirman este patrón.`;
  } else {
    summary = `Se ajustó de ${rawPct}% a ${calibratedPct}% (${deltaPct} pts) según tus fugas resueltas e ignoradas en este rango.`;
  }

  const detail = calStep
    ? `Paso registrado (${calStep.tool}): ${calStep.output_summary}. Bond calibra cada probabilidad localmente con intervalos sobre tus decisiones pasadas.`
    : "Bond calibra la probabilidad del detector usando tus decisiones previas (resueltas vs. ignoradas) sin enviar datos fuera de tu compu.";

  return { rawPct, calibratedPct, deltaPct, summary, detail };
}

/**
 * Builds the 3-level Explain for the "Ahorro conseguido (verificado)" KPI.
 */
export function buildAchievedExplain(
  overview: Overview,
  leaks: readonly LeakV2[]
): ExplainData {
  const verified = leaks.filter((l) => l.status === "resolved_verified");
  const resolvedPending = leaks.filter((l) => l.status === "resolved");
  const achievedLabel = formatMoney(overview.achieved_annual, { currency: "MXN" });

  if (verified.length === 0) {
    return {
      short:
        resolvedPending.length > 0
          ? `Aún sin cargos verificados; ${resolvedPending.length} fuga(s) resuelta(s) esperan el siguiente estado de cuenta.`
          : "Aún no hay ahorro verificado con un estado de cuenta posterior.",
      detail:
        "El ahorro conseguido solo suma fugas en estado «Verificada», cuando un estado de cuenta posterior confirma que el cargo desapareció.",
      method: "Suma anual de fugas en estado resolved_verified.",
      trace: [
        {
          step: 1,
          tool: "product.verify_savings",
          input: { period: `${overview.period.kind}:${overview.period.ref}` },
          output_summary: `0 verificadas · ${resolvedPending.length} pendientes de verificar`,
          ms: 2,
        },
      ],
    };
  }

  const merchants = verified.map((l) => l.merchant).join(", ");
  return {
    short: `${achievedLabel} verificados en ${verified.length} ${verified.length === 1 ? "fuga" : "fugas"} (${merchants}).`,
    detail: `Bond confirmó en un estado de cuenta posterior que ${verified.length === 1 ? "el cargo dejó" : "los cargos dejaron"} de cobrarse (${merchants}).${
      resolvedPending.length > 0
        ? ` Además tienes ${resolvedPending.length} fuga(s) resuelta(s) en espera del próximo estado de cuenta.`
        : ""
    }`,
    method:
      "Suma anual de fugas en estado resolved_verified tras comprobar la ausencia del cargo en un periodo posterior.",
    trace: [
      {
        step: 1,
        tool: "workspace.leaks",
        input: { status: "resolved_verified" },
        output_summary: `${verified.length} fuga(s): ${verified.map((v) => v.id).join(", ")}`,
        ms: 3,
      },
      {
        step: 2,
        tool: "product.verify_savings",
        input: { period: `${overview.period.kind}:${overview.period.ref}` },
        output_summary: `total anual verificado ${overview.achieved_annual} MXN`,
        ms: 2,
      },
    ],
  };
}

/** Extracts an associated v1 `action_id` from `leak.explain.trace` when present. */
export function extractActionId(leak: LeakV2): string | null {
  const step = leak.explain.trace.find((s) => s.tool === "action");
  const raw = step?.input?.action_id;
  return typeof raw === "string" && raw.trim() ? raw.trim() : null;
}
