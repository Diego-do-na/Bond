/**
 * Leak card component for Bond's Report screen (`web/src/screens/Report.tsx`).
 *
 * Displays a single detected money leak with:
 * - Kind `Badge` (`ghost_subscription`, `price_increase`, `duplicate_charge`, `avoidable_fee`),
 * - Merchant title, monthly and annual `Money` amounts,
 * - Confidence score rendered as a `Progress` bar,
 * - Single-sentence es-MX `summary`,
 * - Optional double-counting note when `leak.details.superseded_by` is set,
 * - Expandable "Ver evidencia" section showing each supporting transaction's date,
 *   redacted description, and amount.
 *
 * Exports:
 * - `LeakCard`: Presentational card for a `Leak`.
 * - `EvidenceTransaction`, `LeakCardProps`: Public prop types.
 * - `formatIsoDateEsMx`: Formats `YYYY-MM-DD` dates in short es-MX format.
 */

import { useId, useState, type CSSProperties } from "react";
import type { Leak, MoneyString } from "../api/types";
import { LEAK_KIND_META } from "../theme";
import { Badge, Button, Card, Money, Progress, type ProgressTone } from "./ui";

export interface EvidenceTransaction {
  id: string;
  /** ISO date `YYYY-MM-DD`. */
  date: string;
  /** Already-redacted description. */
  description: string;
  /** Positive = charge, negative = credit. */
  amount: MoneyString | number;
  currency?: string;
}

export interface LeakCardProps {
  leak: Leak;
  /** Optional lookup map of transaction ID -> redacted transaction details. */
  transactionsById?: Record<string, EvidenceTransaction>;
  /** Optional reference to the superseding leak when `details.superseded_by` is set. */
  supersededBy?: Leak | null;
  /** Start with the evidence list expanded (defaults to `false`). */
  defaultExpanded?: boolean;
  className?: string;
}

const SHORT_MONTHS_ES_MX = [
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
] as const;

/** Formats an ISO `YYYY-MM-DD` date into compact es-MX form (e.g. `20 oct 2026`). */
export function formatIsoDateEsMx(isoDate: string): string {
  const match = /^(\d{4})-(\d{2})-(\d{2})/.exec(isoDate.trim());
  if (!match) return isoDate;
  const year = Number(match[1]);
  const monthIdx = Number(match[2]) - 1;
  const day = Number(match[3]);
  if (monthIdx < 0 || monthIdx > 11 || day < 1 || day > 31) {
    return isoDate;
  }
  return `${day} ${SHORT_MONTHS_ES_MX[monthIdx]} ${year}`;
}

function getConfidenceTone(confidence: number): ProgressTone {
  if (confidence >= 0.8) return "savings";
  if (confidence >= 0.6) return "attention";
  return "danger";
}

function extractInlineEvidence(
  details: Record<string, unknown>
): Record<string, EvidenceTransaction> {
  const raw = details.evidence_transactions ?? details.transactions;
  const map: Record<string, EvidenceTransaction> = {};
  if (!Array.isArray(raw)) return map;

  for (const item of raw) {
    if (typeof item !== "object" || item === null) continue;
    const rec = item as Record<string, unknown>;
    if (typeof rec.id !== "string") continue;
    const date = typeof rec.date === "string" ? rec.date : "";
    const description =
      typeof rec.description === "string" ? rec.description : "";
    const amount =
      typeof rec.amount === "string" || typeof rec.amount === "number"
        ? rec.amount
        : "0.00";
    const currency = typeof rec.currency === "string" ? rec.currency : "MXN";
    map[rec.id] = { id: rec.id, date, description, amount, currency };
  }
  return map;
}

function resolveEvidenceRows(
  leak: Leak,
  transactionsById?: Record<string, EvidenceTransaction>
): EvidenceTransaction[] {
  const inlineMap = extractInlineEvidence(leak.details ?? {});
  const fallbackDate =
    typeof leak.details?.date === "string"
      ? leak.details.date
      : typeof leak.details?.since === "string"
        ? leak.details.since
        : "";
  const fallbackAmount: MoneyString =
    leak.kind === "price_increase" && typeof leak.details?.new_price === "string"
      ? leak.details.new_price
      : leak.monthly_amount;

  return leak.evidence.map((txId) => {
    const found = transactionsById?.[txId] ?? inlineMap[txId];
    if (found) return found;
    return {
      id: txId,
      date: fallbackDate || "—",
      description: `Movimiento ${txId} · ${leak.merchant}`,
      amount: fallbackAmount,
      currency: "MXN",
    };
  });
}

const topRowStyle: CSSProperties = {
  display: "flex",
  flexWrap: "wrap",
  alignItems: "flex-start",
  justifyContent: "space-between",
  gap: "var(--bond-space-16)",
};

const identityStyle: CSSProperties = {
  display: "flex",
  flexDirection: "column",
  alignItems: "flex-start",
  gap: "var(--bond-space-8)",
  minWidth: 0,
  flex: "1 1 200px",
};

const merchantStyle: CSSProperties = {
  fontSize: "var(--bond-text-lg)",
  lineHeight: 1.25,
  fontWeight: 700,
  color: "var(--bond-text)",
  wordBreak: "break-word",
};

const amountsStyle: CSSProperties = {
  display: "flex",
  flexDirection: "column",
  alignItems: "flex-end",
  gap: "var(--bond-space-4)",
  flexShrink: 0,
};

const summaryStyle: CSSProperties = {
  fontSize: "var(--bond-text-base)",
  color: "var(--bond-text-secondary)",
  lineHeight: 1.5,
};

const confidenceWrapStyle: CSSProperties = {
  maxWidth: "280px",
};

const supersededNoteStyle: CSSProperties = {
  padding: "var(--bond-space-8) var(--bond-space-16)",
  borderRadius: "var(--bond-radius-sm)",
  backgroundColor: "var(--bond-surface-muted)",
  border: "1px solid var(--bond-border)",
  color: "var(--bond-text-secondary)",
  fontSize: "var(--bond-text-sm)",
  lineHeight: 1.4,
};

const evidenceFooterStyle: CSSProperties = {
  display: "flex",
  flexDirection: "column",
  gap: "var(--bond-space-16)",
};

const evidenceToggleRowStyle: CSSProperties = {
  display: "flex",
  alignItems: "center",
  justifyContent: "space-between",
  flexWrap: "wrap",
  gap: "var(--bond-space-8)",
};

const evidenceCountStyle: CSSProperties = {
  fontSize: "var(--bond-text-sm)",
  color: "var(--bond-text-muted)",
};

const evidenceListStyle: CSSProperties = {
  display: "flex",
  flexDirection: "column",
  gap: "var(--bond-space-8)",
  paddingTop: "var(--bond-space-8)",
  borderTop: "1px solid var(--bond-border)",
};

const evidenceRowStyle: CSSProperties = {
  display: "grid",
  gridTemplateColumns: "auto minmax(0, 1fr) auto",
  alignItems: "baseline",
  gap: "var(--bond-space-8) var(--bond-space-16)",
  padding: "var(--bond-space-8) var(--bond-space-16)",
  borderRadius: "var(--bond-radius-sm)",
  backgroundColor: "var(--bond-surface-muted)",
  border: "1px solid var(--bond-border)",
  fontSize: "var(--bond-text-sm)",
};

const evidenceDateStyle: CSSProperties = {
  color: "var(--bond-text-muted)",
  fontVariantNumeric: "tabular-nums",
  whiteSpace: "nowrap",
};

const evidenceDescStyle: CSSProperties = {
  fontFamily: "var(--bond-font-mono)",
  fontSize: "13px",
  color: "var(--bond-text)",
  overflowWrap: "anywhere",
};

const evidenceEmptyStyle: CSSProperties = {
  fontSize: "var(--bond-text-sm)",
  color: "var(--bond-text-muted)",
};

export function LeakCard({
  leak,
  transactionsById,
  supersededBy,
  defaultExpanded = false,
  className,
}: LeakCardProps) {
  const [expanded, setExpanded] = useState(defaultExpanded);
  const evidencePanelId = useId();

  const supersededById =
    typeof leak.details?.superseded_by === "string" &&
    leak.details.superseded_by.trim().length > 0
      ? leak.details.superseded_by.trim()
      : null;

  const isSuperseded = supersededById !== null;
  const confidencePct = Math.round(
    Math.min(1, Math.max(0, leak.confidence)) * 100
  );
  const evidenceRows = resolveEvidenceRows(leak, transactionsById);
  const evidenceCount = leak.evidence.length;

  const supersededNoteText = (() => {
    if (!isSuperseded) return null;
    if (supersededBy) {
      const kindLabel = LEAK_KIND_META[supersededBy.kind].label;
      return `Incluida en ${kindLabel} de ${supersededBy.merchant}: no se suma dos veces al total.`;
    }
    return "Incluida en otra fuga del mismo comercio: no se suma dos veces al total.";
  })();

  return (
    <Card
      as="article"
      padding="md"
      className={className}
      data-testid={`leak-card-${leak.id}`}
      data-leak-kind={leak.kind}
      aria-label={`Fuga detectada en ${leak.merchant}`}
    >
      <div style={topRowStyle}>
        <div style={identityStyle}>
          <Badge kind={leak.kind} />
          <h3 style={merchantStyle}>{leak.merchant}</h3>
        </div>

        <div style={amountsStyle}>
          <Money
            amount={leak.monthly_amount}
            suffix="/mes"
            size="lg"
            tone={isSuperseded ? "muted" : "savings"}
          />
          <Money
            amount={leak.annual_amount}
            suffix="/año"
            size="sm"
            tone="muted"
          />
        </div>
      </div>

      <p style={summaryStyle}>{leak.summary}</p>

      <div style={confidenceWrapStyle}>
        <Progress
          value={confidencePct}
          max={100}
          label="Confianza"
          showValue
          size="sm"
          tone={getConfidenceTone(leak.confidence)}
        />
      </div>

      {supersededNoteText && (
        <div style={supersededNoteStyle} role="note">
          {supersededNoteText}
        </div>
      )}

      <div style={evidenceFooterStyle}>
        <div style={evidenceToggleRowStyle}>
          <span style={evidenceCountStyle}>
            {evidenceCount === 1
              ? "1 movimiento de evidencia"
              : `${evidenceCount} movimientos de evidencia`}
          </span>
          <Button
            type="button"
            variant="secondary"
            size="sm"
            aria-expanded={expanded}
            aria-controls={evidencePanelId}
            onClick={() => setExpanded((prev) => !prev)}
          >
            {expanded ? "Ocultar evidencia" : "Ver evidencia"}
          </Button>
        </div>

        {expanded && (
          <div id={evidencePanelId} style={evidenceListStyle}>
            {evidenceRows.length === 0 ? (
              <p style={evidenceEmptyStyle}>
                No hay movimientos de evidencia registrados para esta fuga.
              </p>
            ) : (
              <ul
                aria-label={`Evidencia de ${leak.merchant}`}
                style={{
                  display: "flex",
                  flexDirection: "column",
                  gap: "var(--bond-space-8)",
                }}
              >
                {evidenceRows.map((tx) => (
                  <li key={tx.id} style={evidenceRowStyle}>
                    <span style={evidenceDateStyle}>
                      {tx.date === "—" ? "—" : formatIsoDateEsMx(tx.date)}
                    </span>
                    <span style={evidenceDescStyle}>{tx.description}</span>
                    <Money
                      amount={tx.amount}
                      currency={tx.currency ?? "MXN"}
                      size="sm"
                    />
                  </li>
                ))}
              </ul>
            )}
          </div>
        )}
      </div>
    </Card>
  );
}
