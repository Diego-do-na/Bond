/**
 * Pure helpers for the Crear agente wizard:
 * - 4 natural-language templates compatible with dry mode (`custom_agents.draft_dry`) and mock.
 * - Dependency-free YAML serializer & validator for `CustomAgentSpec`.
 * - Human-readable Mexican Spanish summary of trigger, condition, effect, and permissions.
 * - Proposal prefill reader (hash query `?draft=` / `?spec=` and `sessionStorage`).
 */
import type {
  AgentCondition,
  AgentPermission,
  Category,
  ConditionMetric,
  CustomAgentSpec,
  LeakKind,
  MoneyString,
  TriggerKind,
} from "../../../api/v2";
import { LEAK_KIND_LABELS } from "../../../components/ui";

export const AGENT_DRAFT_KEY = "bond.agentDraft";
export const HIGHLIGHT_AGENT_KEY = "bond.highlightAgent";

export interface AgentTemplate {
  id: string;
  title: string;
  subtitle: string;
  prompt: string;
  badge: string;
}

export const AGENT_TEMPLATES: readonly AgentTemplate[] = [
  {
    id: "watch-subs",
    title: "Vigila suscripciones",
    subtitle: "Detecta aumentos de precio en tus cargos recurrentes.",
    prompt: "Avísame si alguna de mis suscripciones sube de precio",
    badge: "Al subir estado",
  },
  {
    id: "weekly-summary",
    title: "Resumen semanal",
    subtitle: "Corte cada semana con tu gasto acumulado del mes.",
    prompt: "Mándame cada semana un resumen de lo que llevo gastado en el mes",
    badge: "Semanal",
  },
  {
    id: "category-alert",
    title: "Alerta por categoría",
    subtitle: "Te avisa cuando una categoría rebasa tu presupuesto.",
    prompt: "Avísame si gasto más de $4,000 en súper al mes",
    badge: "Presupuesto",
  },
  {
    id: "retention-negotiator",
    title: "Negociador de retención",
    subtitle: "Propone negociar retención cuando sube una suscripción.",
    prompt: "Propón negociar retención si alguna suscripción sube de precio",
    badge: "Proponer",
  },
];

const CATEGORIES: readonly Category[] = [
  "Comida",
  "Súper",
  "Transporte",
  "Servicios",
  "Suscripciones",
  "Entretenimiento",
  "Salud",
  "Compras",
  "Educación",
  "Comisiones",
  "Transferencias",
  "Ingresos",
  "Otros",
];

const LEAK_KINDS: readonly LeakKind[] = [
  "ghost_subscription",
  "price_increase",
  "duplicate_charge",
  "avoidable_fee",
  "free_trial_converted",
  "fx_fee",
  "overlapping_service",
];

const TRIGGERS: readonly TriggerKind[] = ["on_upload", "weekly", "on_leak"];
const METRICS: readonly ConditionMetric[] = [
  "category_spend",
  "merchant_spend",
  "new_leak_kind",
  "anomaly",
  "subscription_price",
];
const OPS = ["gt", "gte", "lt"] as const;
const WINDOWS = ["month", "quarter"] as const;
const EFFECTS = ["notify", "propose"] as const;
const PERMISSIONS: readonly AgentPermission[] = ["read", "propose"];

const MONEY_FMT = new Intl.NumberFormat("es-MX", {
  style: "currency",
  currency: "MXN",
  minimumFractionDigits: 2,
  maximumFractionDigits: 2,
});

function formatMoneyText(value: MoneyString): string {
  const n = Number(value);
  return Number.isFinite(n) ? MONEY_FMT.format(n) : `$${value}`;
}

function yamlScalar(value: string): string {
  if (
    value === "" ||
    /^[\s#\-?:,\[\]{}&*!|>'"%@`]/.test(value) ||
    /[:#]\s/.test(value) ||
    /^(true|false|null|~)$/i.test(value) ||
    /^-?\d+(\.\d+)?$/.test(value)
  ) {
    return JSON.stringify(value);
  }
  return value;
}

/** Serialize a `CustomAgentSpec` to clean YAML matching the backend format. */
export function serializeSpecToYaml(spec: CustomAgentSpec): string {
  const lines = [
    `name: ${yamlScalar(spec.name)}`,
    `goal: ${yamlScalar(spec.goal)}`,
    `trigger: ${spec.trigger}`,
    "condition:",
    `  metric: ${spec.condition.metric}`,
    `  target: ${spec.condition.target == null ? "null" : yamlScalar(spec.condition.target)}`,
    `  op: ${spec.condition.op}`,
    `  threshold: ${spec.condition.threshold == null ? "null" : JSON.stringify(spec.condition.threshold)}`,
    `  window: ${spec.condition.window}`,
    `effect: ${spec.effect}`,
    "permissions:",
    ...spec.permissions.map((p) => `  - ${p}`),
    "",
  ];
  return lines.join("\n");
}

function unquote(raw: string): string {
  const trimmed = raw.trim();
  if (trimmed.length >= 2) {
    if (trimmed.startsWith('"') && trimmed.endsWith('"')) {
      try {
        return JSON.parse(trimmed) as string;
      } catch {
        return trimmed.slice(1, -1);
      }
    }
    if (trimmed.startsWith("'") && trimmed.endsWith("'")) {
      return trimmed.slice(1, -1).replace(/''/g, "'");
    }
  }
  return trimmed;
}

function stripInlineComment(raw: string): string {
  let inSingle = false;
  let inDouble = false;
  for (let i = 0; i < raw.length; i += 1) {
    const ch = raw[i];
    if (ch === "'" && !inDouble) inSingle = !inSingle;
    else if (ch === '"' && !inSingle && raw[i - 1] !== "\\") inDouble = !inDouble;
    else if (ch === "#" && !inSingle && !inDouble && (i === 0 || /\s/.test(raw[i - 1]))) {
      return raw.slice(0, i).trimEnd();
    }
  }
  return raw.trimEnd();
}

function parseNullOrString(raw: string): string | null {
  const cleaned = stripInlineComment(raw).trim();
  if (cleaned === "" || cleaned === "null" || cleaned === "~") return null;
  return unquote(cleaned);
}

function parseMoney(raw: string | null): { value: MoneyString | null; valid: boolean } {
  if (raw === null) return { value: null, valid: true };
  const cleaned = raw.replace(/[$,\s]/g, "");
  if (!/^-?\d+(?:\.\d{1,2})?$/.test(cleaned)) return { value: null, valid: false };
  const num = Number(cleaned);
  if (!Number.isFinite(num)) return { value: null, valid: false };
  return { value: num.toFixed(2), valid: true };
}

export interface YamlValidationResult {
  spec: CustomAgentSpec | null;
  errors: string[];
}

/**
 * Parse a `CustomAgentSpec` YAML string and validate it against the frozen v2 contract.
 * Returns `{ spec, errors: [] }` on success, or `{ spec: null, errors }` with Spanish messages.
 */
export function parseAndValidateYaml(yamlText: string): YamlValidationResult {
  const errors: string[] = [];
  const top: Record<string, string> = {};
  const cond: Record<string, string> = {};
  const perms: string[] = [];

  let section: "root" | "condition" | "permissions" = "root";
  const lines = yamlText.replace(/\r\n/g, "\n").split("\n");

  for (let i = 0; i < lines.length; i += 1) {
    const line = lines[i];
    const trimmed = line.trim();
    if (!trimmed || trimmed.startsWith("#")) continue;

    const indent = line.length - line.trimStart().length;

    if (indent === 0) {
      section = "root";
      const colonIdx = trimmed.indexOf(":");
      if (colonIdx <= 0) {
        errors.push(`Línea ${i + 1}: falta ":" en "${trimmed}".`);
        continue;
      }
      const key = trimmed.slice(0, colonIdx).trim();
      const rest = stripInlineComment(trimmed.slice(colonIdx + 1)).trim();
      if (key === "condition") {
        section = "condition";
        if (rest) errors.push(`Línea ${i + 1}: "condition" debe tener sus campos indentados abajo.`);
      } else if (key === "permissions") {
        section = "permissions";
        if (rest.startsWith("[") && rest.endsWith("]")) {
          const inner = rest.slice(1, -1).trim();
          if (inner) {
            for (const part of inner.split(",")) {
              const item = unquote(part.trim());
              if (item) perms.push(item);
            }
          }
          section = "root";
        } else if (rest) {
          perms.push(unquote(rest));
        }
      } else {
        top[key] = rest;
      }
    } else if (section === "condition") {
      const colonIdx = trimmed.indexOf(":");
      if (colonIdx <= 0) {
        errors.push(`Línea ${i + 1}: campo inválido dentro de condition.`);
        continue;
      }
      const key = trimmed.slice(0, colonIdx).trim();
      const rest = stripInlineComment(trimmed.slice(colonIdx + 1)).trim();
      cond[key] = rest;
    } else if (section === "permissions") {
      if (trimmed.startsWith("-")) {
        const val = unquote(stripInlineComment(trimmed.slice(1)).trim());
        if (val) perms.push(val);
      } else {
        errors.push(`Línea ${i + 1}: cada permiso debe empezar con "-".`);
      }
    } else {
      errors.push(`Línea ${i + 1}: indentación inesperada.`);
    }
  }

  const name = parseNullOrString(top.name ?? "") ?? "";
  const goal = parseNullOrString(top.goal ?? "") ?? "";
  const trigger = parseNullOrString(top.trigger ?? "") ?? "";
  const effect = parseNullOrString(top.effect ?? "") ?? "";

  if (!name) errors.push("Falta el campo name.");
  else if (name.length > 60) errors.push("El nombre no puede superar 60 caracteres.");

  if (!goal) errors.push("Falta el campo goal.");
  else if (goal.length > 280) errors.push("El objetivo no puede superar 280 caracteres.");

  if (!TRIGGERS.includes(trigger as TriggerKind)) {
    errors.push(`Disparador no permitido: "${trigger || "(vacío)"}". Usa on_upload, weekly u on_leak.`);
  }

  const metric = parseNullOrString(cond.metric ?? "") ?? "";
  if (!METRICS.includes(metric as ConditionMetric)) {
    errors.push(
      `Métrica no permitida: "${metric || "(vacía)"}". Usa category_spend, merchant_spend, new_leak_kind, anomaly o subscription_price.`
    );
  }

  const op = parseNullOrString(cond.op ?? "") ?? "";
  if (!OPS.includes(op as AgentCondition["op"])) {
    errors.push(`Operador no permitido: "${op || "(vacío)"}". Usa gt, gte o lt.`);
  }

  const win = parseNullOrString(cond.window ?? "") ?? "";
  if (!WINDOWS.includes(win as AgentCondition["window"])) {
    errors.push(`Ventana no permitida: "${win || "(vacía)"}". Usa month o quarter.`);
  }

  const target = parseNullOrString(cond.target ?? "null");
  const rawThreshold = parseNullOrString(cond.threshold ?? "null");
  const parsedThreshold = parseMoney(rawThreshold);

  if (!parsedThreshold.valid) {
    errors.push(`Umbral inválido: "${rawThreshold}". Usa un número con hasta 2 decimales (ej. "4000.00").`);
  } else if (parsedThreshold.value !== null && Number(parsedThreshold.value) < 0) {
    errors.push("El monto límite no puede ser negativo.");
  }

  if (metric === "category_spend" && target !== null && !CATEGORIES.includes(target as Category)) {
    errors.push(`Categoría desconocida: "${target}". Usa una de: ${CATEGORIES.join(", ")}.`);
  }
  if (metric === "new_leak_kind" && target !== null && !LEAK_KINDS.includes(target as LeakKind)) {
    errors.push(`Tipo de fuga desconocido: "${target}".`);
  }
  if (metric === "merchant_spend" && !target?.trim()) {
    errors.push("Indica el comercio en condition.target.");
  }
  if ((metric === "category_spend" || metric === "merchant_spend") && parsedThreshold.value === null) {
    errors.push("Indica un monto límite en condition.threshold.");
  }

  if (!EFFECTS.includes(effect as CustomAgentSpec["effect"])) {
    errors.push(
      `Efecto no permitido: "${effect || "(vacío)"}". Los agentes propios solo pueden avisar (notify) o proponer (propose).`
    );
  }

  const uniquePerms = Array.from(new Set(perms));
  const invalidPerms = uniquePerms.filter((p) => !PERMISSIONS.includes(p as AgentPermission));
  if (invalidPerms.length > 0) {
    errors.push(
      `Permisos no permitidos: ${invalidPerms.join(", ")}. Solo se permiten read y propose.`
    );
  }
  if (!uniquePerms.includes("read")) {
    errors.push("El agente necesita el permiso read para leer tus movimientos.");
  }
  if (effect === "propose" && !uniquePerms.includes("propose")) {
    errors.push("Para usar effect: propose, añade propose en permissions.");
  }

  if (errors.length > 0) {
    return { spec: null, errors };
  }

  const spec: CustomAgentSpec = {
    name,
    goal,
    trigger: trigger as TriggerKind,
    condition: {
      metric: metric as ConditionMetric,
      target,
      op: op as AgentCondition["op"],
      threshold: parsedThreshold.value,
      window: win as AgentCondition["window"],
    },
    effect: effect as CustomAgentSpec["effect"],
    permissions: uniquePerms as AgentPermission[],
  };
  return { spec, errors: [] };
}

export interface HumanSpecSummary {
  triggerLabel: string;
  triggerDetail: string;
  conditionLabel: string;
  conditionDetail: string;
  effectLabel: string;
  effectDetail: string;
  permissionsBadges: string[];
  permissionsSummary: string;
}

const TRIGGER_TEXT: Record<TriggerKind, { label: string; detail: string }> = {
  on_upload: {
    label: "Al subir un estado de cuenta",
    detail: "Se evalúa automáticamente cada vez que terminas de cargar movimientos.",
  },
  weekly: {
    label: "Cada semana",
    detail: "Corre un corte semanal sobre el mes en curso.",
  },
  on_leak: {
    label: "Al detectar una fuga",
    detail: "Reacciona cuando el Auditor encuentra una fuga nueva.",
  },
};

const OP_TEXT: Record<AgentCondition["op"], string> = {
  gt: "pasa de",
  gte: "llega a",
  lt: "baja de",
};

const WINDOW_TEXT: Record<AgentCondition["window"], string> = {
  month: "al mes",
  quarter: "al trimestre",
};

/** Produce a plain Mexican Spanish summary of a validated `CustomAgentSpec`. */
export function describeSpecHuman(spec: CustomAgentSpec): HumanSpecSummary {
  const trigger = TRIGGER_TEXT[spec.trigger];
  const { metric, target, op, threshold, window: win } = spec.condition;
  const opText = OP_TEXT[op];
  const winText = WINDOW_TEXT[win];
  const amountText = threshold != null ? formatMoneyText(threshold) : null;

  let conditionLabel = "";
  let conditionDetail = "";

  switch (metric) {
    case "category_spend": {
      const scope = target ? `Gasto en ${target}` : "Gasto total";
      conditionLabel = amountText ? `${scope} ${opText} ${amountText} ${winText}` : `${scope} (${winText})`;
      conditionDetail = target
        ? `Suma los cargos clasificados en ${target} dentro de la ventana ${win === "quarter" ? "trimestral" : "mensual"}.`
        : "Suma todos tus cargos del periodo actual.";
      break;
    }
    case "merchant_spend": {
      const who = target ?? "un comercio";
      conditionLabel = amountText ? `Gasto en ${who} ${opText} ${amountText} ${winText}` : `Gasto en ${who}`;
      conditionDetail = `Suma los cargos donde el comercio coincida con «${who}» (${winText}).`;
      break;
    }
    case "subscription_price": {
      const who = target ? `la suscripción de ${target}` : "alguna suscripción";
      conditionLabel =
        amountText && Number(threshold) > 0
          ? `Aumento en ${who} ${opText} ${amountText}`
          : `Cualquier aumento de precio en ${who}`;
      conditionDetail = "Compara cargos recurrentes mes contra mes para detectar subidas de tarifa.";
      break;
    }
    case "new_leak_kind": {
      const kindLabel =
        target && target in LEAK_KIND_LABELS ? LEAK_KIND_LABELS[target as LeakKind] : "cualquier tipo";
      conditionLabel = `Fuga nueva (${kindLabel})`;
      conditionDetail = amountText
        ? `Se dispara si aparece una fuga de ${kindLabel.toLowerCase()} que ${opText} ${amountText}.`
        : `Se dispara en cuanto aparece al menos una fuga nueva de ${kindLabel.toLowerCase()}.`;
      break;
    }
    case "anomaly": {
      const where = target ? ` en ${target}` : "";
      conditionLabel =
        amountText && Number(threshold) > 0
          ? `Cargo fuera de lo normal${where} ${opText} ${amountText}`
          : `Cargo fuera de lo normal${where}`;
      conditionDetail = "Usa el detector local de anomalías (mediana/MAD) para identificar montos atípicos.";
      break;
    }
  }

  const effectLabel =
    spec.effect === "propose" ? "Crear propuesta para aprobar" : "Avisarte dentro de Bond";
  const effectDetail =
    spec.effect === "propose"
      ? "Publica una propuesta en «Bond notó» para que tú decidas si avanzas. Nunca actúa por su cuenta."
      : "Te muestra una alerta local cuando se cumple la condición. No envía correos ni cambia datos.";

  const permissionsBadges = spec.permissions.map((p) =>
    p === "read" ? "Solo lectura" : "Proponer acciones"
  );
  const permissionsSummary = spec.permissions.includes("propose")
    ? "Puede leer tus movimientos locales y redactar propuestas; nunca ejecuta ni envía nada."
    : "Solo puede leer tus movimientos locales; no puede proponer ni ejecutar acciones.";

  return {
    triggerLabel: trigger.label,
    triggerDetail: trigger.detail,
    conditionLabel,
    conditionDetail,
    effectLabel,
    effectDetail,
    permissionsBadges,
    permissionsSummary,
  };
}

export interface PrefillData {
  draftText: string | null;
  spec: CustomAgentSpec | null;
  fromProposal: boolean;
}

/**
 * Read optional prefilled draft text or spec from hash query (`?draft=...` or `?spec=...`)
 * or `sessionStorage["bond.agentDraft"]` (set by `BondNoto` / `HomeScreen`).
 */
export function readPrefillFromLocation(): PrefillData {
  if (typeof window === "undefined") {
    return { draftText: null, spec: null, fromProposal: false };
  }

  const hash = window.location.hash || "";
  const queryIdx = hash.indexOf("?");
  let draftText: string | null = null;
  let spec: CustomAgentSpec | null = null;

  if (queryIdx >= 0) {
    const params = new URLSearchParams(hash.slice(queryIdx + 1));
    const draftParam = params.get("draft")?.trim();
    if (draftParam) draftText = draftParam;

    const specParam = params.get("spec")?.trim();
    if (specParam) {
      try {
        const parsed = JSON.parse(specParam) as CustomAgentSpec;
        if (parsed && typeof parsed === "object" && typeof parsed.name === "string") {
          spec = parsed;
        }
      } catch {
        /* ignore malformed spec query */
      }
    }
  }

  try {
    const stored = window.sessionStorage.getItem(AGENT_DRAFT_KEY)?.trim();
    if (stored) {
      if (!draftText) draftText = stored;
      window.sessionStorage.removeItem(AGENT_DRAFT_KEY);
    }
  } catch {
    /* sessionStorage unavailable */
  }

  return {
    draftText,
    spec,
    fromProposal: Boolean(draftText || spec),
  };
}
