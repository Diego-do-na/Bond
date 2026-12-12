/**
 * Domain metadata, honest comparison fallbacks, unified-diff reconstruction,
 * synthetic `MiniAppSpec` builders (for `SpecPreview`), and natural-language
 * edit diff proposals for the Apps screen (`web/src/screens/apps/`).
 */

import type { MiniAppSpec } from "../../api/types";
import type { AppCard, AppFamily, AppTemplate, Compare, SpecDiffText } from "../../api/v2/types";

export const APP_FAMILY_LABELS: Record<AppFamily, string> = {
  cotizador: "Cotizador",
  inventario: "Inventario",
  agenda: "Agenda de citas",
  gastos_compartidos: "Gastos compartidos",
  suscripciones: "Suscripciones",
  presupuesto: "Presupuesto",
};

/**
 * Honest SaaS vs local mini-app comparison fallbacks (mirrors `src/bond/replace/compare.py`).
 * Used only when `v2.compareApp(family)` is unavailable (e.g. partial mock fixtures).
 */
export const FALLBACK_COMPARES: Record<AppFamily, Compare> = {
  cotizador: {
    saas: "Alegra",
    saas_annual: "5388.00",
    app_annual: "0.00",
    covers: [
      "Catálogo de clientes y conceptos",
      "IVA (16 %) y descuentos calculados",
      "Folio, vigencia y exportación a PDF",
    ],
    missing: [
      "Facturación electrónica y timbrado (CFDI)",
      "Conciliación bancaria automática",
      "Soporte telefónico o multiusuario en la nube",
    ],
  },
  inventario: {
    saas: "Sortly",
    saas_annual: "3588.00",
    app_annual: "0.00",
    covers: [
      "Catálogo de productos con SKU, costo y stock mínimo",
      "Registro de entradas y salidas con existencia calculada",
      "Valor total del inventario al momento",
    ],
    missing: [
      "Escaneo de códigos de barras desde app móvil nativa",
      "Sincronización con tiendas en línea (Shopify, Mercado Libre)",
      "Múltiples almacenes con permisos por usuario",
    ],
  },
  agenda: {
    saas: "Calendly",
    saas_annual: "2880.00",
    app_annual: "0.00",
    covers: [
      "Directorio de clientes y catálogo de servicios",
      "Registro y estado de citas (pendiente, confirmada, cancelada)",
      "Control de recordatorios y notas por cita",
    ],
    missing: [
      "Página pública de reservas en línea",
      "Sincronización bidireccional con Google Calendar u Outlook",
      "Envío automático de recordatorios por WhatsApp o SMS",
    ],
  },
  gastos_compartidos: {
    saas: "Splitwise",
    saas_annual: "1080.00",
    app_annual: "0.00",
    covers: [
      "Registro de gastos compartidos con monto y quién pagó",
      "Cálculo automático de saldo por participante",
      "Control de gastos liquidados y pendientes",
    ],
    missing: [
      "App móvil sincronizada en tiempo real entre varios teléfonos",
      "Conversión automática multimoneda en viajes",
      "Escaneo OCR de tickets con reparto por renglón",
    ],
  },
  suscripciones: {
    saas: "Rocket Money",
    saas_annual: "1440.00",
    app_annual: "0.00",
    covers: [
      "Lista centralizada de servicios, costo y renovación",
      "Quién usa cada servicio y si el plan es compartido",
      "Total mensual y anual por persona",
    ],
    missing: [
      "Cancelación automática gestionada por terceros",
      "Conexión directa con bancos o alertas push en celular",
    ],
  },
  presupuesto: {
    saas: "YNAB",
    saas_annual: "1980.00",
    app_annual: "0.00",
    covers: [
      "Topes mensuales por categoría de gasto",
      "Gasto real alimentado desde tus estados de cuenta en Bond",
      "Saldo disponible calculado automáticamente",
    ],
    missing: [
      "Sincronización bancaria automática en vivo",
      "App móvil nativa para registrar efectivo al instante",
    ],
  },
};

export const EDIT_SUGGESTIONS: readonly string[] = [
  "Agrega campo de notas al registro",
  "Agrega porcentaje de descuento por cliente",
  "Agrega campo de estado (pendiente, listo)",
];

/**
 * Parses a unified diff string (`SpecDiffText.unified`) into `from` and `to`
 * texts suitable for `<DiffPanel name from to language="yaml" />`.
 */
export function parseUnifiedDiff(unified: string): { from: string; to: string } {
  const fromLines: string[] = [];
  const toLines: string[] = [];

  for (const rawLine of unified.replace(/\r\n?/g, "\n").split("\n")) {
    if (rawLine.startsWith("--- ") || rawLine.startsWith("+++ ")) {
      continue;
    }
    if (rawLine.startsWith("@@")) {
      const section = rawLine.replace(/^@@\s*/, "").replace(/\s*@@$/, "").trim();
      const header = `# ${section}`;
      fromLines.push(header);
      toLines.push(header);
      continue;
    }
    if (rawLine.startsWith("-")) {
      fromLines.push(rawLine.slice(1));
    } else if (rawLine.startsWith("+")) {
      toLines.push(rawLine.slice(1));
    } else if (rawLine.startsWith(" ")) {
      const text = rawLine.slice(1);
      fromLines.push(text);
      toLines.push(text);
    } else if (rawLine.length > 0) {
      fromLines.push(rawLine);
      toLines.push(rawLine);
    }
  }

  return {
    from: fromLines.join("\n"),
    to: toLines.join("\n"),
  };
}

/**
 * Builds a clean YAML snippet for an app's base spec so natural-language
 * edit proposals can render a realistic `v_n -> v_n+1` diff in `DiffPanel`
 * before the user clicks Aplicar or Descartar.
 */
export function buildBaseSpecYaml(app: AppCard, template?: AppTemplate): string {
  const fields = template?.fields_preview ?? ["nombre", "fecha", "monto", "estado"];
  const fieldLines = fields.map((f) => `    - name: ${slugify(f)}\n      label: ${capitalize(f)}\n      type: ${inferFieldType(f)}`);
  return [
    `id: ${app.id}`,
    `name: ${app.name}`,
    `family: ${app.family}`,
    `version: ${app.version}`,
    `tables:`,
    `  registros:`,
    `    label: ${app.name}`,
    `    fields:`,
    ...fieldLines,
  ].join("\n");
}

export interface ProposedEditDiff {
  instruction: string;
  fromVersion: number;
  toVersion: number;
  fromYaml: string;
  toYaml: string;
  unified: string;
  summary: string;
}

/**
 * Generates a deterministic `v_n -> v_n+1` spec diff preview from a natural-language
 * instruction. Shown in `DiffPanel` before the user confirms with Aplicar.
 */
export function buildProposedEditDiff(
  app: AppCard,
  instruction: string,
  template?: AppTemplate
): ProposedEditDiff {
  const trimmed = instruction.trim();
  const nextVersion = app.version + 1;
  const baseYaml = buildBaseSpecYaml(app, template);
  const { fieldName, fieldLabel, fieldType, extraLine } = interpretInstruction(trimmed);

  const addedBlock = [
    `    - name: ${fieldName}`,
    `      label: ${fieldLabel}`,
    `      type: ${fieldType}`,
    ...(extraLine ? [`      ${extraLine}`] : []),
  ];

  const toYaml = baseYaml
    .replace(`version: ${app.version}`, `version: ${nextVersion}`)
    .concat("\n", addedBlock.join("\n"));

  const unified = [
    `--- ${app.family} v${app.version}`,
    `+++ ${app.family} v${nextVersion}`,
    `@@ spec @@`,
    `-version: ${app.version}`,
    `+version: ${nextVersion}`,
    `@@ tables.registros.fields @@`,
    ...addedBlock.map((line) => `+${line}`),
    "",
  ].join("\n");

  return {
    instruction: trimmed,
    fromVersion: app.version,
    toVersion: nextVersion,
    fromYaml: baseYaml,
    toYaml,
    unified,
    summary: trimmed.length > 72 ? `${trimmed.slice(0, 69)}…` : trimmed,
  };
}

/**
 * Synthesizes a `MiniAppSpec` from an `AppCard` + optional `AppTemplate` so
 * `SpecPreview` can render a structured visual preview for drafts (or when the
 * user toggles the structure view on a published app).
 */
export function buildSpecForPreview(
  app: AppCard,
  template?: AppTemplate,
  extraFields: Array<{ name: string; label: string; type: MiniAppSpec["tables"][number]["fields"][number]["type"] }> = []
): MiniAppSpec {
  const previewFields = template?.fields_preview ?? ["nombre", "fecha", "monto", "estado"];
  const baseFields = previewFields.map((raw, idx) => ({
    name: slugify(raw),
    label: capitalize(raw),
    type: inferFieldType(raw),
    required: idx < 2,
    options: null,
    ref_table: null,
    formula: null,
  }));

  const seen = new Set(baseFields.map((f) => f.name));
  const mergedFields = [
    ...baseFields,
    ...extraFields
      .filter((f) => !seen.has(f.name))
      .map((f) => ({
        name: f.name,
        label: f.label,
        type: f.type,
        required: false,
        options: null,
        ref_table: null,
        formula: null,
      })),
  ];

  const tableName = slugify(app.family);

  return {
    id: app.id,
    name: app.name,
    description: app.description,
    version: app.version,
    tables: [
      {
        name: tableName,
        label: APP_FAMILY_LABELS[app.family] ?? app.name,
        fields: mergedFields,
      },
    ],
    views: [
      {
        name: "lista",
        title: `Lista de ${app.name.toLowerCase()}`,
        table: tableName,
        kind: "list",
        columns: mergedFields.slice(0, 4).map((f) => f.name),
      },
      {
        name: "nuevo",
        title: "Nuevo registro",
        table: tableName,
        kind: "form",
        columns: null,
      },
    ],
    seed: {},
  };
}

/**
 * Composes a combined unified diff when comparing non-adjacent versions (e.g. v1 -> v3)
 * from step-by-step diffs (`1->2`, `2->3`) if the backend/mock only stores adjacent diffs.
 */
export function combineStepDiffs(
  from: number,
  to: number,
  stepDiffs: SpecDiffText[]
): SpecDiffText | null {
  if (from >= to) return null;
  const direct = stepDiffs.find((d) => d.from === from && d.to === to);
  if (direct) return direct;

  const chunks: string[] = [];
  let cursor = from;
  while (cursor < to) {
    const next = stepDiffs.find((d) => d.from === cursor && d.to <= to);
    if (!next) return null;
    chunks.push(next.unified.trimEnd());
    cursor = next.to;
  }

  return {
    from,
    to,
    unified: `${chunks.join("\n")}\n`,
  };
}

export function formatShortDate(iso: string): string {
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) return iso.slice(0, 10);
  return new Intl.DateTimeFormat("es-MX", {
    day: "2-digit",
    month: "short",
    year: "numeric",
  }).format(date);
}

export function formatDateTime(iso: string): string {
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) return iso;
  return new Intl.DateTimeFormat("es-MX", {
    day: "2-digit",
    month: "short",
    hour: "2-digit",
    minute: "2-digit",
  }).format(date);
}

function slugify(value: string): string {
  return value
    .toLowerCase()
    .normalize("NFD")
    .replace(/[\u0300-\u036f]/g, "")
    .replace(/[^a-z0-9]+/g, "_")
    .replace(/^_|_$/g, "") || "campo";
}

function capitalize(value: string): string {
  if (!value) return value;
  return value.charAt(0).toUpperCase() + value.slice(1);
}

function inferFieldType(
  raw: string
): MiniAppSpec["tables"][number]["fields"][number]["type"] {
  const key = slugify(raw);
  if (/(precio|costo|monto|iva|total|tope|gastado|disponible|saldo)/.test(key)) return "money";
  if (/(fecha|renovacion|vigencia)/.test(key)) return "date";
  if (/(cantidad|existencia|minimo|descuento)/.test(key)) return "number";
  if (/(compartido|activo)/.test(key)) return "bool";
  if (/(estado|categoria)/.test(key)) return "select";
  return "text";
}

function interpretInstruction(instruction: string): {
  fieldName: string;
  fieldLabel: string;
  fieldType: MiniAppSpec["tables"][number]["fields"][number]["type"];
  extraLine?: string;
} {
  const norm = instruction
    .toLowerCase()
    .normalize("NFD")
    .replace(/[\u0300-\u036f]/g, "");

  if (norm.includes("descuento")) {
    return {
      fieldName: "descuento",
      fieldLabel: "Descuento (%)",
      fieldType: "number",
      extraLine: "default: 0",
    };
  }
  if (norm.includes("nota") || norm.includes("comentario")) {
    return {
      fieldName: "notas",
      fieldLabel: "Notas",
      fieldType: "text",
    };
  }
  if (norm.includes("estado") || norm.includes("estatus") || norm.includes("aprobacion")) {
    return {
      fieldName: "estado_aprobacion",
      fieldLabel: "Estado",
      fieldType: "select",
      extraLine: "options: [pendiente, aprobado, cerrado]",
    };
  }
  if (norm.includes("fecha") || norm.includes("vigencia") || norm.includes("vencimiento")) {
    return {
      fieldName: "fecha_limite",
      fieldLabel: "Fecha límite",
      fieldType: "date",
    };
  }
  if (norm.includes("precio") || norm.includes("costo") || norm.includes("monto") || norm.includes("presupuesto")) {
    return {
      fieldName: "monto_extra",
      fieldLabel: "Monto adicional",
      fieldType: "money",
    };
  }

  // Extract a clean field name from the last meaningful word
  const words = norm
    .replace(/[^a-z0-9\s]/g, " ")
    .split(/\s+/)
    .filter((w) => w.length > 2 && !["agrega", "agregar", "campo", "columna", "para", "con", "una", "uno", "del", "las", "los"].includes(w));
  const token = words[words.length - 1] ?? "campo_nuevo";
  return {
    fieldName: slugify(token),
    fieldLabel: capitalize(token),
    fieldType: "text",
  };
}
