/**
 * Display helpers shared by the list and detail views (es-MX).
 *
 * - `formatMoney("1624.5")` -> "$1,624.50" (Intl es-MX, MXN, 2 decimals; strings are formatted
 *   exactly, without going through a float when the engine supports string input).
 * - `formatNumber("1234.5")` -> "1,234.5".
 * - `formatDate("2026-12-05")` -> "05/12/2026" (no time zone shift: the ISO text is split).
 * - `formatBool(true)` -> "✓", anything falsy -> "—".
 * - `formatValue(spec, table, field, value, refLabels?)` picks the right one per field type;
 *   `ref` fields show `refLabels[ref_table][id]` (else `#id`).
 * - `isMoneyField(spec, table, field)`: money fields and computed fields built from money.
 */
import type { FieldConfig, MiniAppSpec, TableConfig } from "./api";

export const EMPTY = "—";

const moneyFormat = new Intl.NumberFormat("es-MX", {
  style: "currency",
  currency: "MXN",
  minimumFractionDigits: 2,
  maximumFractionDigits: 2,
});

const numberFormat = new Intl.NumberFormat("es-MX", { maximumFractionDigits: 20 });

const DECIMAL = /^[+-]?(?:\d+(?:\.\d*)?|\.\d+)$/;

function isBlank(value: unknown): boolean {
  return value === null || value === undefined || (typeof value === "string" && value.trim() === "");
}

/** Intl formatting of a decimal string or number; strings stay exact (no float rounding). */
function formatDecimal(format: Intl.NumberFormat, value: unknown): string | null {
  if (typeof value === "number") return Number.isFinite(value) ? format.format(value) : null;
  const text = String(value).trim().replace(/,/g, "");
  if (!DECIMAL.test(text)) return null;
  // Intl accepts decimal strings (exact) on current engines; the cast keeps older lib typings happy.
  return format.format(text as unknown as number);
}

export function formatMoney(value: unknown): string {
  if (isBlank(value)) return EMPTY;
  return formatDecimal(moneyFormat, value) ?? String(value);
}

export function formatNumber(value: unknown): string {
  if (isBlank(value)) return EMPTY;
  return formatDecimal(numberFormat, value) ?? String(value);
}

export function formatDate(value: unknown): string {
  if (isBlank(value)) return EMPTY;
  const match = String(value).match(/^(\d{4})-(\d{2})-(\d{2})/);
  return match ? `${match[3]}/${match[2]}/${match[1]}` : String(value);
}

export function formatBool(value: unknown): string {
  return value === true || value === 1 || value === "true" ? "✓" : EMPTY;
}

/** id -> label for each referred table, e.g. `{ clientes: { "2": "Estudio Nopal" } }`. */
export type RefLabels = Record<string, Record<string, string>>;

export function formatValue(
  spec: MiniAppSpec,
  table: TableConfig,
  field: FieldConfig,
  value: unknown,
  refLabels: RefLabels = {},
): string {
  if (field.type === "bool") return formatBool(value);
  if (isBlank(value)) return EMPTY;
  switch (field.type) {
    case "money":
      return formatMoney(value);
    case "number":
      return formatNumber(value);
    case "date":
      return formatDate(value);
    case "ref":
      return (field.ref_table && refLabels[field.ref_table]?.[String(value)]) || `#${String(value)}`;
    case "computed":
      return isMoneyField(spec, table, field) ? formatMoney(value) : formatNumber(value);
    default:
      return typeof value === "object" ? JSON.stringify(value) : String(value);
  }
}

const SUM = /sum\(\s*([\wÀ-ɏ]+)\s*\.\s*([\wÀ-ɏ]+)\s*\)/g;
const IDENT = /[A-Za-z_À-ɏ][\wÀ-ɏ]*/g;

/** Money fields, and computed fields whose formula uses a money field (directly or not). */
export function isMoneyField(
  spec: MiniAppSpec,
  table: TableConfig,
  field: FieldConfig,
  seen: Set<string> = new Set(),
): boolean {
  if (field.type === "money") return true;
  if (field.type !== "computed" || !field.formula) return false;
  const key = `${table.name}.${field.name}`;
  if (seen.has(key)) return false;
  seen.add(key);

  const refs: Array<[TableConfig | undefined, string]> = [];
  const rest = field.formula.replace(SUM, (_match, child: string, name: string) => {
    refs.push([spec.tables.find((candidate) => candidate.name === child), name]);
    return " ";
  });
  for (const name of rest.match(IDENT) ?? []) {
    if (name !== "round") refs.push([table, name]);
  }
  return refs.some(([owner, name]) => {
    const target = owner?.fields.find((candidate) => candidate.name === name);
    return owner && target ? isMoneyField(spec, owner, target, seen) : false;
  });
}

/** Fields shown by a view: `view.columns` in order (unknown names skipped), else every field. */
export function viewFields(table: TableConfig, columns: string[] | null): FieldConfig[] {
  if (!columns) return table.fields;
  return columns.flatMap((name) => table.fields.find((field) => field.name === name) ?? []);
}

/** Tables with a `ref` field pointing to `table`, with that link field. */
export function childTables(spec: MiniAppSpec, table: string): Array<{ table: TableConfig; linkField: string }> {
  return spec.tables.flatMap((candidate) => {
    if (candidate.name === table) return [];
    const link = candidate.fields.find((field) => field.type === "ref" && field.ref_table === table);
    return link ? [{ table: candidate, linkField: link.name }] : [];
  });
}
