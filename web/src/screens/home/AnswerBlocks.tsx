/**
 * Paints an answer block by block: text, metric (KPI), chart (charts), table (Table),
 * leak (card + "Ver fuga") and suggestion (chips). Figures with `tx_refs` get `[N mov.]`.
 */
import { useRef, type CSSProperties, type ReactNode } from "react";
import { useGSAP } from "@gsap/react";
import gsap from "gsap";
import type {
  AnswerBlock,
  ChartBlock,
  LeakBlock,
  MetricBlock,
  SuggestionBlock,
  TableBlock,
} from "../../api/v2";
import { BarChart, Donut, LineChart, monthLabel } from "../../components/charts";
import { TraceLink } from "../../components/Explain";
import { Badge, Button, KPI, Table, formatMoney, type TableColumn } from "../../components/ui";
import styles from "./HomeScreen.module.css";

export interface AnswerBlocksProps {
  blocks: readonly AnswerBlock[];
  onSuggestion?: (block: SuggestionBlock) => void;
  onOpenLeak?: (leakId: string) => void;
  /** Compact rendering for pinned widgets (smaller charts, no suggestions). */
  compact?: boolean;
}

const LEAK_STATUS_LABELS: Record<LeakBlock["status"], string> = {
  detected: "Detectada",
  proposed: "Por aprobar",
  sent: "Enviada",
  resolved: "Resuelta",
  resolved_verified: "Ahorro verificado",
  ignored: "Ignorada",
};

const MONTH_RE = /^\d{4}-\d{2}$/;

function axisLabel(x: string): string {
  return MONTH_RE.test(x) ? monthLabel(x) : x;
}

function formatPct(value: number): string {
  const pct = Math.abs(value) <= 1 ? value * 100 : value;
  return `${pct.toLocaleString("es-MX", { maximumFractionDigits: 1 })} %`;
}

function formatValue(value: string | number | null | undefined, format: TableBlock["columns"][number]["format"]): string {
  if (value === null || value === undefined || value === "") return "—";
  switch (format) {
    case "money":
      return formatMoney(value);
    case "pct":
      return formatPct(Number(value));
    case "count":
      return Number(value).toLocaleString("es-MX");
    default:
      return String(value);
  }
}

function metricValue(block: MetricBlock): { value: string; format: "raw" | "money" } {
  if (block.unit === "MXN") return { value: block.value, format: "money" };
  if (block.unit === "pct") return { value: formatPct(Number(block.value)), format: "raw" };
  return { value: Number(block.value).toLocaleString("es-MX"), format: "raw" };
}

function metricDelta(block: MetricBlock): string | undefined {
  if (block.delta === null || block.delta === "") return undefined;
  if (block.unit === "MXN") return formatMoney(block.delta, { showSign: true });
  const n = Number(block.delta);
  const sign = n > 0 ? "+" : "";
  return block.unit === "pct" ? `${sign}${formatPct(n)}` : `${sign}${n.toLocaleString("es-MX")}`;
}

function withTrace(refs: readonly string[], node: ReactNode): JSX.Element {
  if (refs.length === 0) return <>{node}</>;
  return (
    <div className={styles.traced}>
      {node}
      <TraceLink txRefs={refs} />
    </div>
  );
}

function MetricView({ block, compact }: { block: MetricBlock; compact: boolean }) {
  const { value, format } = metricValue(block);
  return withTrace(
    block.tx_refs,
    <KPI
      label={block.label}
      value={value}
      format={format}
      delta={metricDelta(block)}
      deltaLabel={block.delta_label ?? undefined}
      surface="solid"
      compact={compact}
    />
  );
}

function ChartView({ block, compact }: { block: ChartBlock; compact: boolean }) {
  const height = compact ? 140 : 220;
  const labels = block.x.map(axisLabel);
  if (block.kind === "donut") {
    const data = block.series[0]?.data ?? [];
    return (
      <Donut
        title={block.title}
        size={compact ? 120 : 168}
        slices={labels.map((label, i) => ({ label, value: Number(data[i] ?? 0) }))}
        emptyText="Sin datos para graficar."
      />
    );
  }
  if (block.kind === "line") {
    const data = block.series[0]?.data ?? [];
    return (
      <LineChart
        title={block.title}
        height={height}
        points={labels.map((label, i) => ({ label, actual: data[i] ?? null }))}
        emptyText="Sin datos para graficar."
      />
    );
  }
  return (
    <BarChart
      title={block.title}
      height={height}
      categories={labels}
      series={block.series.map((s) => ({ name: s.name, values: s.data.map(Number) }))}
      emptyText="Sin datos para graficar."
    />
  );
}

type Row = TableBlock["rows"][number];

function TableView({ block, compact }: { block: TableBlock; compact: boolean }) {
  const columns = block.columns.map((col): TableColumn<Row> => {
    const numeric = col.format === "money" || col.format === "count" || col.format === "pct";
    return {
      key: col.key,
      label: col.label,
      align: numeric ? "right" : "left",
      mono: numeric || col.format === "date",
      sortable: !compact,
      sortValue: (row: Row) => {
        const v = row[col.key];
        return numeric ? Number(v ?? 0) : String(v ?? "");
      },
      render: (row: Row) => formatValue(row[col.key], col.format),
    };
  });
  const rows = compact ? block.rows.slice(0, 5) : block.rows;
  return withTrace(
    block.tx_refs,
    <div className={styles.tableBlock}>
      {block.title && <h4 className={styles.blockTitle}>{block.title}</h4>}
      <Table
        columns={columns}
        rows={rows}
        rowKey={(_row, i) => String(i)}
        caption={block.title ?? "Tabla de la respuesta"}
        maxHeight={compact ? undefined : "320px"}
        emptyMessage="Sin filas."
      />
    </div>
  );
}

function LeakView({ block, onOpenLeak }: { block: LeakBlock; onOpenLeak?: (id: string) => void }) {
  const cardRef = useRef<HTMLElement>(null);

  useGSAP(
    () => {
      const el = cardRef.current;
      if (!el || typeof window === "undefined" || typeof window.matchMedia !== "function") return;
      const mm = gsap.matchMedia();
      mm.add("(prefers-reduced-motion: no-preference)", () => {
        gsap.from(el, {
          opacity: 0,
          x: -10,
          duration: 0.42,
          ease: "power3.out",
          clearProps: "transform,opacity",
        });
      });
      return () => mm.revert();
    },
    { scope: cardRef }
  );

  return (
    <article ref={cardRef} className={styles.leakCard} aria-label={`Fuga ${block.leak_id}: ${block.merchant}`}>
      <div className={styles.leakHead}>
        <Badge kind={block.kind} />
        <code className={styles.mono} translate="no">
          {block.leak_id}
        </code>
      </div>
      <strong className={styles.leakMerchant}>{block.merchant}</strong>
      <dl className={styles.leakBreakdown}>
        <div>
          <dt>Al mes</dt>
          <dd>{formatMoney((Number(block.annual_amount) / 12).toFixed(2))}</dd>
        </div>
        <div>
          <dt>Al año</dt>
          <dd className={styles.leakAmount}>{formatMoney(block.annual_amount)}</dd>
        </div>
        <div>
          <dt>Estado</dt>
          <dd>{LEAK_STATUS_LABELS[block.status]}</dd>
        </div>
      </dl>
      <p className={styles.leakSummary}>{block.summary}</p>
      <Button variant="secondary" size="sm" onClick={() => onOpenLeak?.(block.leak_id)}>
        Ver fuga
      </Button>
    </article>
  );
}

export function AnswerBlocks({ blocks, onSuggestion, onOpenLeak, compact = false }: AnswerBlocksProps) {
  const suggestions = blocks.filter((b): b is SuggestionBlock => b.type === "suggestion");
  const content = blocks.filter((b) => b.type !== "suggestion");
  return (
    <div className={styles.blocks} data-compact={compact || undefined}>
      {content.map((block, i) => {
        const style = { "--i": i } as CSSProperties;
        let node: ReactNode = null;
        switch (block.type) {
          case "text":
            node = withTrace(block.tx_refs, <p className={styles.textBlock}>{block.text}</p>);
            break;
          case "metric":
            node = <MetricView block={block} compact={compact} />;
            break;
          case "chart":
            node = <ChartView block={block} compact={compact} />;
            break;
          case "table":
            node = <TableView block={block} compact={compact} />;
            break;
          case "leak":
            node = <LeakView block={block} onOpenLeak={onOpenLeak} />;
            break;
        }
        return (
          <div key={i} className={styles.block} data-block={block.type} style={style}>
            {node}
          </div>
        );
      })}
      {!compact && suggestions.length > 0 && (
        <div className={styles.chips} role="group" aria-label="Sugerencias">
          {suggestions.map((s, i) => (
            <button key={i} type="button" className={styles.chip} onClick={() => onSuggestion?.(s)}>
              {s.text}
            </button>
          ))}
        </div>
      )}
    </div>
  );
}
