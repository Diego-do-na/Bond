/**
 * Readable preview of a `MiniAppSpec` for the Apps section.
 *
 * Displays:
 * - Mini-app name, version badge (`Versión N`), and description.
 * - Tables section: each table with its human label, field/seed counts, and fields
 *   rendered as compact chips (label, type tag, required indicator, reference or formula).
 * - Views section: each view with its title, kind badge (`Lista`, `Formulario`, `Detalle`),
 *   target table, and visible columns when defined.
 *
 * Exports:
 * - `SpecPreview`: Presentational component rendering a `MiniAppSpec`.
 * - `SpecPreviewProps`: Public prop interface.
 * - `FIELD_TYPE_LABELS`, `VIEW_KIND_LABELS`: es-MX display labels for field types and view kinds.
 */

import type { CSSProperties } from "react";
import type { Field, FieldType, MiniAppSpec, Table, View, ViewKind } from "../api/types";
import { Badge, Card, type BadgeTone } from "./ui";

export interface SpecPreviewProps {
  spec: MiniAppSpec;
  className?: string;
}

export const FIELD_TYPE_LABELS: Record<FieldType, string> = {
  text: "Texto",
  number: "Número",
  money: "Moneda",
  date: "Fecha",
  bool: "Sí/No",
  select: "Opciones",
  ref: "Relación",
  computed: "Fórmula",
};

export const VIEW_KIND_LABELS: Record<ViewKind, string> = {
  list: "Lista",
  form: "Formulario",
  detail: "Detalle",
};

const VIEW_KIND_TONES: Record<ViewKind, BadgeTone> = {
  list: "info",
  form: "savings",
  detail: "neutral",
};

const headerRowStyle: CSSProperties = {
  display: "flex",
  flexWrap: "wrap",
  alignItems: "center",
  justifyContent: "space-between",
  gap: "var(--bond-space-8)",
};

const nameStyle: CSSProperties = {
  fontSize: "var(--bond-text-lg)",
  fontWeight: 600,
  color: "var(--bond-text)",
  lineHeight: 1.25,
};

const descriptionStyle: CSSProperties = {
  fontSize: "var(--bond-text-base)",
  color: "var(--bond-text-secondary)",
  lineHeight: 1.5,
};

const sectionStyle: CSSProperties = {
  display: "flex",
  flexDirection: "column",
  gap: "var(--bond-space-8)",
  paddingTop: "var(--bond-space-16)",
  borderTop: "1px solid var(--bond-border)",
};

const sectionHeaderStyle: CSSProperties = {
  display: "flex",
  alignItems: "center",
  justifyContent: "space-between",
  gap: "var(--bond-space-8)",
};

const sectionTitleStyle: CSSProperties = {
  fontSize: "var(--bond-text-sm)",
  fontWeight: 600,
  color: "var(--bond-text-secondary)",
  textTransform: "uppercase",
  letterSpacing: "0.04em",
};

const tableListStyle: CSSProperties = {
  display: "flex",
  flexDirection: "column",
  gap: "var(--bond-space-16)",
};

const tableBoxStyle: CSSProperties = {
  display: "flex",
  flexDirection: "column",
  gap: "var(--bond-space-8)",
  padding: "var(--bond-space-16)",
  borderRadius: "var(--bond-radius-md)",
  backgroundColor: "var(--bond-surface-muted)",
  border: "1px solid var(--bond-border)",
  boxShadow: "var(--bond-edge-highlight)",
};

const tableHeaderStyle: CSSProperties = {
  display: "flex",
  flexWrap: "wrap",
  alignItems: "baseline",
  justifyContent: "space-between",
  gap: "var(--bond-space-8)",
};

const tableTitleStyle: CSSProperties = {
  fontSize: "var(--bond-text-base)",
  fontWeight: 600,
  color: "var(--bond-text)",
};

const tableMetaStyle: CSSProperties = {
  fontSize: "13px",
  fontVariantNumeric: "tabular-nums",
  color: "var(--bond-text-muted)",
};

const chipListStyle: CSSProperties = {
  display: "flex",
  flexWrap: "wrap",
  gap: "var(--bond-space-8)",
};

const chipStyle: CSSProperties = {
  display: "inline-flex",
  alignItems: "center",
  gap: "6px",
  padding: "4px 10px",
  borderRadius: "var(--bond-radius-pill)",
  backgroundColor: "var(--bond-surface)",
  border: "1px solid var(--bond-border-strong)",
  fontSize: "13px",
  lineHeight: 1.3,
  color: "var(--bond-text)",
};

const chipTypeStyle: CSSProperties = {
  fontSize: "11px",
  fontWeight: 600,
  color: "var(--bond-text-muted)",
  textTransform: "uppercase",
  letterSpacing: "0.02em",
};

const chipFormulaStyle: CSSProperties = {
  fontFamily: "var(--bond-font-mono)",
  fontSize: "11px",
  fontVariantNumeric: "tabular-nums",
  color: "var(--bond-primary-text)",
  backgroundColor: "var(--bond-primary-soft)",
  padding: "1px 6px",
  borderRadius: "var(--bond-radius-pill)",
};

const requiredMarkStyle: CSSProperties = {
  color: "var(--bond-danger)",
  fontWeight: 700,
  marginLeft: "2px",
};

const viewListStyle: CSSProperties = {
  display: "grid",
  gridTemplateColumns: "repeat(auto-fit, minmax(200px, 1fr))",
  gap: "var(--bond-space-8)",
};

const viewCardStyle: CSSProperties = {
  display: "flex",
  flexDirection: "column",
  gap: "var(--bond-space-4)",
  padding: "var(--bond-space-12)",
  borderRadius: "var(--bond-radius)",
  backgroundColor: "var(--bond-surface)",
  border: "1px solid var(--bond-border)",
};

const viewHeaderStyle: CSSProperties = {
  display: "flex",
  alignItems: "center",
  justifyContent: "space-between",
  gap: "var(--bond-space-8)",
};

const viewTitleStyle: CSSProperties = {
  fontSize: "var(--bond-text-sm)",
  fontWeight: 600,
  color: "var(--bond-text)",
};

const viewMetaStyle: CSSProperties = {
  fontSize: "12px",
  fontVariantNumeric: "tabular-nums",
  color: "var(--bond-text-muted)",
};

function FieldChip({ tableName, field }: { tableName: string; field: Field }) {
  return (
    <li
      style={chipStyle}
      data-testid={`field-chip-${tableName}-${field.name}`}
    >
      <span>
        {field.label}
        {field.required && (
          <span style={requiredMarkStyle} aria-label="obligatorio" title="Obligatorio">
            *
          </span>
        )}
      </span>
      <span style={chipTypeStyle}>{FIELD_TYPE_LABELS[field.type] ?? field.type}</span>
      {field.type === "computed" && field.formula && (
        <code style={chipFormulaStyle}>= {field.formula}</code>
      )}
      {field.type === "ref" && field.ref_table && (
        <span style={chipTypeStyle}>→ {field.ref_table}</span>
      )}
    </li>
  );
}

function TableSection({
  table,
  seedCount,
}: {
  table: Table;
  seedCount: number;
}) {
  const fieldCountText =
    table.fields.length === 1 ? "1 campo" : `${table.fields.length} campos`;
  const seedText =
    seedCount > 0
      ? ` · ${seedCount === 1 ? "1 registro inicial" : `${seedCount} registros iniciales`}`
      : "";

  return (
    <li style={tableBoxStyle} data-testid={`spec-table-${table.name}`}>
      <div style={tableHeaderStyle}>
        <h4 style={tableTitleStyle}>{table.label}</h4>
        <span style={tableMetaStyle}>
          {fieldCountText}
          {seedText}
        </span>
      </div>
      <ul style={chipListStyle} aria-label={`Campos de ${table.label}`}>
        {table.fields.map((field) => (
          <FieldChip key={field.name} tableName={table.name} field={field} />
        ))}
      </ul>
    </li>
  );
}

function ViewItem({
  view,
  tableLabels,
}: {
  view: View;
  tableLabels: Record<string, string>;
}) {
  const tableLabel = tableLabels[view.table] ?? view.table;
  const kindLabel = VIEW_KIND_LABELS[view.kind] ?? view.kind;

  return (
    <li style={viewCardStyle} data-testid={`spec-view-${view.name}`}>
      <div style={viewHeaderStyle}>
        <span style={viewTitleStyle}>{view.title}</span>
        <Badge tone={VIEW_KIND_TONES[view.kind] ?? "neutral"}>{kindLabel}</Badge>
      </div>
      <span style={viewMetaStyle}>Tabla: {tableLabel}</span>
      {view.columns && view.columns.length > 0 && (
        <span style={viewMetaStyle}>Columnas: {view.columns.join(", ")}</span>
      )}
    </li>
  );
}

export function SpecPreview({ spec, className }: SpecPreviewProps) {
  const tableLabels: Record<string, string> = {};
  for (const table of spec.tables) {
    tableLabels[table.name] = table.label;
  }

  return (
    <Card
      as="article"
      padding="lg"
      className={className}
      data-testid="spec-preview"
      aria-label={`Propuesta de mini-app ${spec.name}`}
    >
      <div style={headerRowStyle}>
        <h2 style={nameStyle}>{spec.name}</h2>
        <Badge tone="info" data-testid="spec-version-badge">
          Versión {spec.version}
        </Badge>
      </div>

      <p style={descriptionStyle}>{spec.description}</p>

      <div style={sectionStyle}>
        <div style={sectionHeaderStyle}>
          <h3 style={sectionTitleStyle}>Tablas ({spec.tables.length})</h3>
        </div>
        <ul style={tableListStyle} aria-label="Tablas de la mini-app">
          {spec.tables.map((table) => {
            const seedRows = spec.seed?.[table.name];
            const seedCount = Array.isArray(seedRows) ? seedRows.length : 0;
            return (
              <TableSection
                key={table.name}
                table={table}
                seedCount={seedCount}
              />
            );
          })}
        </ul>
      </div>

      {spec.views.length > 0 && (
        <div style={sectionStyle}>
          <div style={sectionHeaderStyle}>
            <h3 style={sectionTitleStyle}>Vistas ({spec.views.length})</h3>
          </div>
          <ul style={viewListStyle} aria-label="Vistas de la mini-app">
            {spec.views.map((view) => (
              <ViewItem
                key={view.name}
                view={view}
                tableLabels={tableLabels}
              />
            ))}
          </ul>
        </div>
      )}
    </Card>
  );
}
