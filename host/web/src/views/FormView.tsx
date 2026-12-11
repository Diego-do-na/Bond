/**
 * FormView: generic create/edit form for a `form` view of a mini-app spec.
 *
 * Props
 * - `appId`: mini-app id used for every API call.
 * - `spec`: live `MiniAppSpec`; `view`: the `form` view to render (`view.table` is the parent table).
 * - `rowId?`: when given, edit mode: loads that row and its child rows; otherwise create mode.
 * - `onSaved?(row)`: called after a successful save with the parent row as the server returns it
 *   (re-read after the children are saved, so its computed fields are final).
 * - `onCancel?()`: shows a "Cancelar" button when given.
 *
 * Behaviour
 * - Inputs per field type: text, number, money (2 decimals), date, bool (checkbox), select,
 *   ref (`RefPicker`, loads the referred table). `required` and type errors are shown in Spanish.
 * - Fields: `view.columns` (or every field), plus any required field the columns left out.
 * - Child tables: every other table with a `ref` field pointing to `view.table` gets a `SubForm`
 *   (rows can be added and removed). Saving creates/updates the parent first, then creates,
 *   updates or deletes the children with the parent id in their link field. Ids are remembered,
 *   so retrying after a partial failure does not duplicate rows.
 * - `computed` fields are shown read-only and recalculated on every keystroke with
 *   `evaluateFormula`, a copy of the server grammar in `bond.replace.formulas`
 *   (+ - * /, parentheses, field names, `round(x, n)` half up, `sum(child.field)`), using exact
 *   rational arithmetic; division by zero gives 0, as on the server.
 * - Choosing a ref in a child row fills the child's first empty `money` field when the referred
 *   table has exactly one `money` field (e.g. a product's price into the line's unit price).
 *
 * Limitations
 * - Edit mode reads the parent and children through the list endpoint (first 100 rows only);
 *   there is no single-row read in `api.ts`.
 * - Only one level of children; grandchildren are not edited.
 * - Validation errors from the server are shown as one message (`error.message`).
 */
import { useEffect, useMemo, useRef, useState, type FormEvent } from "react";
import {
  createRow,
  deleteRow,
  updateRow,
  type FieldConfig,
  type MiniAppSpec,
  type Row,
  type TableConfig,
  type ViewConfig,
} from "../api";
import RefPicker, { loadRows } from "../components/RefPicker";
import SubForm, { type DraftRow } from "../components/SubForm";
import styles from "./FormView.module.css";

// ---------------------------------------------------------------------------------------
// Exact arithmetic for formulas (rational numbers on BigInt).

type Q = { n: bigint; d: bigint };

const ZERO: Q = { n: 0n, d: 1n };
const DECIMAL = /^[+-]?(?:\d+(?:\.\d*)?|\.\d+)$/;

function gcd(a: bigint, b: bigint): bigint {
  let x = a < 0n ? -a : a;
  let y = b < 0n ? -b : b;
  while (y) [x, y] = [y, x % y];
  return x || 1n;
}

function q(n: bigint, d: bigint): Q {
  if (d === 0n) return ZERO;
  if (d < 0n) [n, d] = [-n, -d];
  const g = gcd(n, d);
  return { n: n / g, d: d / g };
}

function parseDecimal(text: string): Q | null {
  const clean = text.trim().replace(/,/g, "");
  if (!DECIMAL.test(clean)) return null;
  const negative = clean.startsWith("-");
  const unsigned = clean.replace(/^[+-]/, "");
  const [whole, fraction = ""] = unsigned.split(".");
  const n = BigInt(`${whole || "0"}${fraction}`);
  return q(negative ? -n : n, 10n ** BigInt(fraction.length));
}

/** Round half away from zero (Python's ROUND_HALF_UP) to `places` decimals. */
function roundQ(value: Q, places: number): Q {
  const scale = 10n ** BigInt(places);
  const scaled = value.n * scale;
  const abs = scaled < 0n ? -scaled : scaled;
  const rounded = (2n * abs + value.d) / (2n * value.d);
  return q(scaled < 0n ? -rounded : rounded, scale);
}

/** Fixed-point string with `places` decimals, e.g. "1624.00". */
export function toFixedString(value: Q, places = 2): string {
  const r = roundQ(value, places);
  const scale = 10n ** BigInt(places);
  const units = (r.n * scale) / r.d;
  const negative = units < 0n;
  const digits = (negative ? -units : units).toString().padStart(places + 1, "0");
  const whole = digits.slice(0, digits.length - places);
  const fraction = digits.slice(digits.length - places);
  return `${negative ? "-" : ""}${whole}${places ? `.${fraction}` : ""}`;
}

/** "1624.5" -> "1,624.50" (es-MX grouping). */
export function groupThousands(fixed: string): string {
  const [whole, fraction] = fixed.split(".");
  const sign = whole.startsWith("-") ? "-" : "";
  const grouped = whole.replace("-", "").replace(/\B(?=(\d{3})+(?!\d))/g, ",");
  return `${sign}${grouped}${fraction !== undefined ? `.${fraction}` : ""}`;
}

// ---------------------------------------------------------------------------------------
// Formula parser and evaluator (mirror of bond.replace.formulas).

type Node =
  | { kind: "num"; value: Q }
  | { kind: "ref"; name: string }
  | { kind: "sum"; table: string; field: string }
  | { kind: "neg"; operand: Node }
  | { kind: "round"; operand: Node; places: number }
  | { kind: "bin"; op: string; left: Node; right: Node };

class FormulaError extends Error {}

const TOKEN = /\s*(?:([0-9]+(?:\.[0-9]*)?|\.[0-9]+)|([A-Za-z_À-ɏ][\wÀ-ɏ]*)|([-+*/(),.]))/y;

type Token = { kind: "number" | "ident" | "op"; text: string };

function tokenize(expr: string): Token[] {
  const tokens: Token[] = [];
  const text = expr.trimEnd();
  TOKEN.lastIndex = 0;
  while (TOKEN.lastIndex < text.length) {
    const match = TOKEN.exec(text);
    if (!match) throw new FormulaError("unexpected character");
    if (match[1] !== undefined) tokens.push({ kind: "number", text: match[1] });
    else if (match[2] !== undefined) tokens.push({ kind: "ident", text: match[2] });
    else tokens.push({ kind: "op", text: match[3] });
  }
  return tokens;
}

const parsedCache = new Map<string, Node>();

export function parseFormula(expr: string): Node {
  const cached = parsedCache.get(expr);
  if (cached) return cached;
  if (expr.length > 500) throw new FormulaError("formula too long");
  const tokens = tokenize(expr);
  let index = 0;
  let depth = 0;
  const peek = () => tokens[index]?.text;
  const take = (kind?: Token["kind"]) => {
    const token = tokens[index++];
    if (!token || (kind && token.kind !== kind)) throw new FormulaError("unexpected token");
    return token;
  };
  const expect = (symbol: string) => {
    if (take().text !== symbol) throw new FormulaError(`expected ${symbol}`);
  };

  const expression = (): Node => {
    let node = term();
    while (peek() === "+" || peek() === "-") node = { kind: "bin", op: take().text, left: node, right: term() };
    return node;
  };
  const term = (): Node => {
    let node = factor();
    while (peek() === "*" || peek() === "/") node = { kind: "bin", op: take().text, left: node, right: factor() };
    return node;
  };
  const factor = (): Node => {
    if (++depth > 50) throw new FormulaError("too deep");
    let node: Node;
    if (peek() === "+" || peek() === "-") {
      const sign = take().text;
      const operand = factor();
      node = sign === "-" ? { kind: "neg", operand } : operand;
    } else {
      node = primary();
    }
    depth -= 1;
    return node;
  };
  const primary = (): Node => {
    if (peek() === "(") {
      take();
      const node = expression();
      expect(")");
      return node;
    }
    const token = take();
    if (token.kind === "number") return { kind: "num", value: parseDecimal(token.text) ?? ZERO };
    if (token.kind !== "ident") throw new FormulaError("unexpected token");
    if (peek() !== "(") return { kind: "ref", name: token.text };
    take();
    if (token.text === "round") {
      const operand = expression();
      expect(",");
      const places = take("number").text;
      if (places.includes(".") || Number(places) > 10) throw new FormulaError("bad round places");
      expect(")");
      return { kind: "round", operand, places: Number(places) };
    }
    if (token.text === "sum") {
      const table = take("ident").text;
      expect(".");
      const field = take("ident").text;
      expect(")");
      return { kind: "sum", table, field };
    }
    throw new FormulaError("unknown function");
  };

  const node = expression();
  if (index < tokens.length) throw new FormulaError("trailing tokens");
  parsedCache.set(expr, node);
  return node;
}

type FormulaRow = Record<string, unknown>;

function lookup(row: FormulaRow, name: string): Q {
  if (!(name in row)) throw new FormulaError(`unknown field ${name}`);
  const value = row[name];
  if (value === null || value === undefined || value === "") return ZERO;
  if (typeof value === "boolean") throw new FormulaError("not a number");
  const parsed = parseDecimal(String(value));
  if (!parsed) throw new FormulaError("not a number");
  return parsed;
}

function evaluateNode(node: Node, row: FormulaRow, children: Record<string, FormulaRow[]>): Q {
  switch (node.kind) {
    case "num":
      return node.value;
    case "ref":
      return lookup(row, node.name);
    case "sum": {
      const rows = children[node.table];
      if (!rows) throw new FormulaError(`unknown child table ${node.table}`);
      return rows.reduce<Q>((total, child) => {
        const value = lookup(child, node.field);
        return q(total.n * value.d + value.n * total.d, total.d * value.d);
      }, ZERO);
    }
    case "neg": {
      const value = evaluateNode(node.operand, row, children);
      return { n: -value.n, d: value.d };
    }
    case "round":
      return roundQ(evaluateNode(node.operand, row, children), node.places);
    case "bin": {
      const a = evaluateNode(node.left, row, children);
      const b = evaluateNode(node.right, row, children);
      if (node.op === "+") return q(a.n * b.d + b.n * a.d, a.d * b.d);
      if (node.op === "-") return q(a.n * b.d - b.n * a.d, a.d * b.d);
      if (node.op === "*") return q(a.n * b.n, a.d * b.d);
      return b.n === 0n ? ZERO : q(a.n * b.d, a.d * b.n);
    }
  }
}

/**
 * Evaluate `formula` against `row` (field name -> value) and `children` (child table -> rows,
 * with their computed fields already filled in). Returns the result with 2 decimals
 * ("1624.00"), or `null` when it cannot be evaluated (bad syntax, missing or non-numeric field).
 */
export function evaluateFormula(
  formula: string,
  row: FormulaRow,
  children: Record<string, FormulaRow[]> = {},
): string | null {
  try {
    return toFixedString(evaluateNode(parseFormula(formula), row, children));
  } catch (error) {
    if (error instanceof FormulaError) return null;
    throw error;
  }
}

/**
 * Fill the computed fields of one row, in dependency order (a computed field may use another).
 * Returns the row with computed values as 2-decimal strings (or null when not computable).
 */
export function computeRow(
  table: TableConfig,
  values: FormulaRow,
  children: Record<string, FormulaRow[]> = {},
): FormulaRow {
  const row: FormulaRow = { ...values };
  const pending = table.fields.filter((field) => field.type === "computed");
  for (const field of pending) delete row[field.name];
  let remaining = pending;
  while (remaining.length > 0) {
    const next = remaining.filter((field) => {
      const result = evaluateFormula(field.formula ?? "", row, children);
      if (result === null) return true;
      row[field.name] = result;
      return false;
    });
    if (next.length === remaining.length) break;
    remaining = next;
  }
  for (const field of remaining) row[field.name] = null;
  return row;
}

// ---------------------------------------------------------------------------------------
// Field values, validation and serialization.

type Values = Record<string, string | boolean>;

const DATE = /^\d{4}-\d{2}-\d{2}$/;

function isValidDate(text: string): boolean {
  if (!DATE.test(text)) return false;
  const parsed = new Date(`${text}T00:00:00Z`);
  return !Number.isNaN(parsed.getTime()) && parsed.toISOString().slice(0, 10) === text;
}

function emptyValues(fields: FieldConfig[]): Values {
  const values: Values = {};
  for (const field of fields) {
    if (field.type === "computed") continue;
    values[field.name] = field.type === "bool" ? false : "";
  }
  return values;
}

function valuesFromRow(fields: FieldConfig[], row: Row): Values {
  const values = emptyValues(fields);
  for (const field of fields) {
    if (field.type === "computed") continue;
    const raw = row[field.name];
    if (field.type === "bool") values[field.name] = raw === true || raw === 1 || raw === "true";
    else values[field.name] = raw === null || raw === undefined ? "" : String(raw);
  }
  return values;
}

/** Spanish error message for one field value, or null when it is valid. */
export function validateField(field: FieldConfig, value: string | boolean): string | null {
  if (field.type === "computed") return null;
  if (field.type === "bool") return null;
  const text = String(value).trim();
  if (text === "") return field.required ? "Este campo es obligatorio." : null;
  switch (field.type) {
    case "number":
      return parseDecimal(text) ? null : "Escribe un número válido.";
    case "money": {
      const parsed = parseDecimal(text);
      if (!parsed) return "Escribe un monto válido, por ejemplo 1250.50.";
      const fraction = text.replace(/,/g, "").split(".")[1] ?? "";
      return fraction.length > 2 ? "Usa como máximo 2 decimales." : null;
    }
    case "date":
      return isValidDate(text) ? null : "Escribe una fecha válida (AAAA-MM-DD).";
    case "select":
      return field.options && !field.options.includes(text) ? "Elige una opción de la lista." : null;
    case "ref":
      return null;
    default:
      return null;
  }
}

function validateAll(fields: FieldConfig[], values: Values): Record<string, string> {
  const errors: Record<string, string> = {};
  for (const field of fields) {
    const message = validateField(field, values[field.name] ?? "");
    if (message) errors[field.name] = message;
  }
  return errors;
}

function serialize(fields: FieldConfig[], values: Values): Record<string, unknown> {
  const body: Record<string, unknown> = {};
  for (const field of fields) {
    if (field.type === "computed") continue;
    const value = values[field.name];
    if (field.type === "bool") {
      body[field.name] = Boolean(value);
      continue;
    }
    const text = String(value ?? "").trim();
    if (text === "") {
      body[field.name] = null;
    } else if (field.type === "money") {
      body[field.name] = toFixedString(parseDecimal(text) ?? ZERO);
    } else if (field.type === "number") {
      body[field.name] = text.replace(/,/g, "");
    } else if (field.type === "ref") {
      body[field.name] = /^\d+$/.test(text) ? Number(text) : text;
    } else {
      body[field.name] = text;
    }
  }
  return body;
}

/** Whether a computed field's value is an amount of money (to show it with "$"). */
function isMoneyField(spec: MiniAppSpec, table: TableConfig, field: FieldConfig, seen = new Set<string>()): boolean {
  if (field.type === "money") return true;
  if (field.type !== "computed" || !field.formula) return false;
  const key = `${table.name}.${field.name}`;
  if (seen.has(key)) return false;
  seen.add(key);
  let names: Array<[TableConfig | undefined, string]>;
  try {
    names = collectRefs(parseFormula(field.formula)).map(([tableName, name]): [TableConfig | undefined, string] => [
      tableName ? spec.tables.find((candidate) => candidate.name === tableName) : table,
      name,
    ]);
  } catch {
    return false;
  }
  return names.some(([owner, name]) => {
    const target = owner?.fields.find((candidate) => candidate.name === name);
    return owner && target ? isMoneyField(spec, owner, target, seen) : false;
  });
}

function collectRefs(node: Node): Array<[string | null, string]> {
  switch (node.kind) {
    case "ref":
      return [[null, node.name]];
    case "sum":
      return [[node.table, node.field]];
    case "neg":
    case "round":
      return collectRefs(node.operand);
    case "bin":
      return [...collectRefs(node.left), ...collectRefs(node.right)];
    default:
      return [];
  }
}

function display(value: unknown, money: boolean): string {
  if (value === null || value === undefined) return "—";
  const grouped = groupThousands(String(value));
  return money ? `$${grouped}`.replace("$-", "-$") : grouped;
}

// ---------------------------------------------------------------------------------------
// Component.

type ChildConfig = { table: TableConfig; linkField: string };

type FormViewProps = {
  appId: string;
  spec: MiniAppSpec;
  view: ViewConfig;
  rowId?: string | number;
  onSaved?: (row: Row) => void;
  onCancel?: () => void;
};

let keyCounter = 0;
const nextKey = () => `r${++keyCounter}`;

export default function FormView({ appId, spec, view, rowId, onSaved, onCancel }: FormViewProps) {
  const table = spec.tables.find((candidate) => candidate.name === view.table);
  const formFields = useMemo<FieldConfig[]>(() => {
    if (!table) return [];
    const columns = view.columns ?? table.fields.map((field) => field.name);
    const chosen = table.fields.filter(
      (field) => field.type !== "computed" && (columns.includes(field.name) || field.required),
    );
    return chosen.sort((a, b) => {
      const ia = columns.indexOf(a.name);
      const ib = columns.indexOf(b.name);
      return (ia < 0 ? Infinity : ia) - (ib < 0 ? Infinity : ib);
    });
  }, [table, view.columns]);
  const computedFields = useMemo(() => table?.fields.filter((field) => field.type === "computed") ?? [], [table]);
  const childConfigs = useMemo<ChildConfig[]>(() => {
    if (!table) return [];
    return spec.tables.flatMap((candidate) => {
      if (candidate.name === table.name) return [];
      const link = candidate.fields.find((field) => field.type === "ref" && field.ref_table === table.name);
      return link ? [{ table: candidate, linkField: link.name }] : [];
    });
  }, [spec.tables, table]);

  const [savedId, setSavedId] = useState<string | number | undefined>(rowId);
  const [values, setValues] = useState<Values>(() => emptyValues(table?.fields ?? []));
  const [children, setChildren] = useState<Record<string, DraftRow[]>>(() =>
    Object.fromEntries(childConfigs.map((child) => [child.table.name, []])),
  );
  const removedChildren = useRef<Record<string, Array<string | number>>>({});
  const [errors, setErrors] = useState<Record<string, string>>({});
  const [childErrors, setChildErrors] = useState<Record<string, Record<string, Record<string, string>>>>({});
  const [loading, setLoading] = useState(rowId !== undefined);
  const [saving, setSaving] = useState(false);
  const [status, setStatus] = useState<{ kind: "error" | "ok"; message: string } | null>(null);

  // Edit mode: load the parent row and its children.
  useEffect(() => {
    if (rowId === undefined || !table) return;
    let active = true;
    setLoading(true);
    setSavedId(rowId);
    Promise.all([
      loadRows(appId, table.name),
      ...childConfigs.map((child) => loadRows(appId, child.table.name)),
    ])
      .then(([parentRows, ...childRows]) => {
        if (!active) return;
        const row = parentRows.find((candidate) => String(candidate.id) === String(rowId));
        if (!row) {
          setStatus({ kind: "error", message: "No encontramos este registro. Puede que se haya eliminado." });
          return;
        }
        setValues(valuesFromRow(table.fields, row));
        setChildren(
          Object.fromEntries(
            childConfigs.map((child, index) => [
              child.table.name,
              childRows[index]
                .filter((candidate) => String(candidate[child.linkField]) === String(rowId))
                .map((candidate) => ({
                  key: nextKey(),
                  id: candidate.id,
                  values: valuesFromRow(child.table.fields, candidate),
                })),
            ]),
          ),
        );
      })
      .catch((reason: unknown) => {
        if (active) setStatus({ kind: "error", message: errorMessage(reason) });
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
    };
  }, [appId, rowId, table, childConfigs]);

  // Live computed values.
  const computedChildren = useMemo(() => {
    const result: Record<string, Record<string, FormulaRow>> = {};
    for (const child of childConfigs) {
      result[child.table.name] = {};
      for (const row of children[child.table.name] ?? []) {
        result[child.table.name][row.key] = computeRow(child.table, row.values);
      }
    }
    return result;
  }, [children, childConfigs]);
  const computedParent = useMemo<FormulaRow>(() => {
    if (!table) return {};
    const childRows = Object.fromEntries(
      childConfigs.map((child) => [child.table.name, Object.values(computedChildren[child.table.name] ?? {})]),
    );
    return computeRow(table, values, childRows);
  }, [table, values, childConfigs, computedChildren]);

  if (!table) {
    return (
      <section className={styles.form} role="alert">
        <p>Esta vista apunta a una tabla que no existe en la mini-app.</p>
      </section>
    );
  }

  const setField = (name: string, value: string | boolean) => {
    setValues((current) => ({ ...current, [name]: value }));
    setErrors((current) => (current[name] ? omit(current, name) : current));
  };

  const renderInput = (
    field: FieldConfig,
    value: string | boolean,
    onChange: (value: string | boolean, refRow?: Row | null) => void,
    inputId: string,
    error: string | undefined,
    label: string,
  ) => {
    const common = {
      id: inputId,
      "aria-label": label,
      "aria-invalid": error ? true : undefined,
      "aria-describedby": error ? `${inputId}-error` : undefined,
      required: field.required ?? false,
      className: styles.input,
    };
    switch (field.type) {
      case "bool":
        return (
          <input
            {...common}
            className={styles.checkbox}
            type="checkbox"
            checked={Boolean(value)}
            onChange={(event) => onChange(event.target.checked)}
          />
        );
      case "select":
        return (
          <select {...common} value={String(value)} onChange={(event) => onChange(event.target.value)}>
            <option value="">Elige una opción</option>
            {(field.options ?? []).map((option) => (
              <option key={option} value={option}>
                {option}
              </option>
            ))}
          </select>
        );
      case "ref":
        return field.ref_table ? (
          <RefPicker
            appId={appId}
            spec={spec}
            refTable={field.ref_table}
            value={String(value)}
            onChange={(next, row) => onChange(next, row)}
            id={inputId}
            label={label}
            required={field.required ?? false}
            invalid={Boolean(error)}
            describedBy={common["aria-describedby"]}
            className={styles.input}
          />
        ) : null;
      case "date":
        return <input {...common} type="date" value={String(value)} onChange={(event) => onChange(event.target.value)} />;
      case "number":
      case "money":
        return (
          <input
            {...common}
            type="text"
            inputMode="decimal"
            placeholder={field.type === "money" ? "0.00" : "0"}
            value={String(value)}
            onChange={(event) => onChange(event.target.value)}
            onBlur={() => {
              const parsed = field.type === "money" ? parseDecimal(String(value)) : null;
              if (parsed && !validateField(field, value)) onChange(toFixedString(parsed));
            }}
          />
        );
      default:
        return <input {...common} type="text" value={String(value)} onChange={(event) => onChange(event.target.value)} />;
    }
  };

  const updateChildren = (childTable: string, rows: DraftRow[]) => {
    const previous = children[childTable] ?? [];
    const kept = new Set(rows.map((row) => row.key));
    const removed = previous.filter((row) => !kept.has(row.key) && row.id !== undefined).map((row) => row.id!);
    if (removed.length) {
      removedChildren.current[childTable] = [...(removedChildren.current[childTable] ?? []), ...removed];
    }
    setChildren((current) => ({ ...current, [childTable]: rows }));
  };

  const setChildField = (child: ChildConfig, key: string, field: FieldConfig, value: string | boolean, refRow?: Row | null) => {
    setChildren((current) => ({
      ...current,
      [child.table.name]: (current[child.table.name] ?? []).map((row) => {
        if (row.key !== key) return row;
        const next = { ...row.values, [field.name]: value };
        if (field.type === "ref" && refRow && field.ref_table) {
          const refMoney = spec.tables
            .find((candidate) => candidate.name === field.ref_table)
            ?.fields.filter((candidate) => candidate.type === "money");
          const emptyMoney = child.table.fields.find(
            (candidate) => candidate.type === "money" && String(next[candidate.name] ?? "").trim() === "",
          );
          if (refMoney?.length === 1 && emptyMoney) {
            const price = refRow[refMoney[0].name];
            if (price !== null && price !== undefined) next[emptyMoney.name] = String(price);
          }
        }
        return { ...row, values: next };
      }),
    }));
    setChildErrors((current) => {
      const tableErrors = current[child.table.name]?.[key];
      if (!tableErrors?.[field.name]) return current;
      return { ...current, [child.table.name]: { ...current[child.table.name], [key]: omit(tableErrors, field.name) } };
    });
  };

  const onSubmit = async (event: FormEvent) => {
    event.preventDefault();
    if (saving) return;
    setStatus(null);

    const parentErrors = validateAll(formFields, values);
    const nextChildErrors: Record<string, Record<string, Record<string, string>>> = {};
    let childInvalid = false;
    for (const child of childConfigs) {
      const editable = child.table.fields.filter((field) => field.name !== child.linkField);
      nextChildErrors[child.table.name] = {};
      for (const row of children[child.table.name] ?? []) {
        const rowErrors = validateAll(editable, row.values);
        if (Object.keys(rowErrors).length) {
          nextChildErrors[child.table.name][row.key] = rowErrors;
          childInvalid = true;
        }
      }
    }
    setErrors(parentErrors);
    setChildErrors(nextChildErrors);
    if (Object.keys(parentErrors).length || childInvalid) {
      setStatus({ kind: "error", message: "Revisa los campos marcados antes de guardar." });
      return;
    }

    setSaving(true);
    let parentId = savedId;
    try {
      const body = serialize(formFields, values);
      const saved = parentId === undefined
        ? await createRow(appId, table.name, body)
        : await updateRow(appId, table.name, parentId, body);
      parentId = saved.id;
      setSavedId(parentId);

      for (const child of childConfigs) {
        for (const id of removedChildren.current[child.table.name] ?? []) {
          await deleteRow(appId, child.table.name, id);
          removedChildren.current[child.table.name] = removedChildren.current[child.table.name].filter(
            (candidate) => candidate !== id,
          );
        }
        for (const row of children[child.table.name] ?? []) {
          const editable = child.table.fields.filter((field) => field.name !== child.linkField);
          const childBody = { ...serialize(editable, row.values), [child.linkField]: parentId };
          if (row.id === undefined) {
            const created = await createRow(appId, child.table.name, childBody);
            setChildren((current) => ({
              ...current,
              [child.table.name]: (current[child.table.name] ?? []).map((candidate) =>
                candidate.key === row.key ? { ...candidate, id: created.id } : candidate,
              ),
            }));
          } else {
            await updateRow(appId, child.table.name, row.id, childBody);
          }
        }
      }

      let finalRow: Row = saved;
      if (childConfigs.length) {
        try {
          const rows = await loadRows(appId, table.name);
          finalRow = rows.find((candidate) => String(candidate.id) === String(parentId)) ?? saved;
        } catch {
          // The save succeeded; a failed refresh only means the callback gets the earlier copy.
        }
      }
      setStatus({ kind: "ok", message: "Guardado." });
      onSaved?.(finalRow);
    } catch (reason) {
      const prefix = parentId !== undefined && savedId === undefined
        ? "Se guardó el registro principal, pero falta guardar el resto. "
        : "";
      setStatus({ kind: "error", message: `${prefix}${errorMessage(reason)}` });
    } finally {
      setSaving(false);
    }
  };

  if (loading) {
    return (
      <section className={styles.form} aria-busy="true">
        <p>Cargando el registro…</p>
      </section>
    );
  }

  return (
    <form className={styles.form} onSubmit={onSubmit} noValidate aria-label={view.title}>
      {formFields.map((field) => {
        const inputId = `${table.name}-${field.name}`;
        const error = errors[field.name];
        return (
          <div key={field.name} className={field.type === "bool" ? styles.checkField : styles.field}>
            <label className={styles.label} htmlFor={inputId}>
              {field.label}
              {field.required ? <span aria-hidden="true"> *</span> : null}
            </label>
            {renderInput(field, values[field.name] ?? "", (value) => setField(field.name, value), inputId, error, field.label)}
            {error ? (
              <span className={styles.error} id={`${inputId}-error`}>
                {error}
              </span>
            ) : null}
          </div>
        );
      })}

      {childConfigs.map((child) => (
        <SubForm
          key={child.table.name}
          table={child.table}
          linkField={child.linkField}
          rows={children[child.table.name] ?? []}
          onChange={(rows) => updateChildren(child.table.name, rows)}
          newRow={() => ({ key: nextKey(), values: emptyValues(child.table.fields) })}
          errors={childErrors[child.table.name] ?? {}}
          computedValues={(row) => {
            const computed: FormulaRow = computedChildren[child.table.name]?.[row.key] ?? {};
            return Object.fromEntries(
              child.table.fields
                .filter((field) => field.type === "computed")
                .map((field) => [field.name, display(computed[field.name], isMoneyField(spec, child.table, field))]),
            );
          }}
          renderField={(field, row, index) => {
            const inputId = `${child.table.name}-${row.key}-${field.name}`;
            const error = childErrors[child.table.name]?.[row.key]?.[field.name];
            const label = `${field.label} ${index + 1}`;
            return (
              <>
                <label className={styles.label} htmlFor={inputId}>
                  {field.label}
                  {field.required ? <span aria-hidden="true"> *</span> : null}
                </label>
                {renderInput(
                  field,
                  row.values[field.name] ?? "",
                  (value, refRow) => setChildField(child, row.key, field, value, refRow),
                  inputId,
                  error,
                  label,
                )}
              </>
            );
          }}
        />
      ))}

      {computedFields.length ? (
        <dl className={styles.totals} aria-label="Campos calculados">
          {computedFields.map((field) => (
            <div key={field.name} className={styles.totalRow}>
              <dt>{field.label}</dt>
              <dd>
                <output aria-label={field.label}>
                  {display(computedParent[field.name], isMoneyField(spec, table, field))}
                </output>
              </dd>
            </div>
          ))}
        </dl>
      ) : null}

      {status ? (
        <p className={status.kind === "error" ? styles.formError : styles.formOk} role={status.kind === "error" ? "alert" : "status"}>
          {status.message}
        </p>
      ) : null}

      <div className={styles.actions}>
        {onCancel ? (
          <button type="button" className={styles.secondary} onClick={onCancel} disabled={saving}>
            Cancelar
          </button>
        ) : null}
        <button type="submit" className={styles.primary} disabled={saving}>
          {saving ? "Guardando…" : "Guardar"}
        </button>
      </div>
    </form>
  );
}

function omit<T>(record: Record<string, T>, key: string): Record<string, T> {
  const copy = { ...record };
  delete copy[key];
  return copy;
}

function errorMessage(reason: unknown): string {
  return reason instanceof Error && reason.message ? reason.message : "Ocurrió un error inesperado. Inténtalo de nuevo.";
}
