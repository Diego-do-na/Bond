/**
 * DiffPanel: shows what changed between two versions of a file (a mini-app
 * spec edited in natural language, an agent YAML) in the same window style as
 * CodePanel. Computes a line diff with an LCS, in unified or side-by-side
 * mode: "+" lines in green, "−" lines in red, and long runs of unchanged
 * context folded behind a "Mostrar N líneas sin cambios" button. The copy
 * button copies the diff as unified-diff text.
 *
 * Props:
 *   name       string   file name shown in the bar and in the copied diff
 *   from, to   string   old and new content
 *   language   "json" | "yaml" | "text"  highlighting (default: guessed from the extension)
 *   mode       "unified" | "split"  initial mode (default "unified"); the user can switch it
 *   context    number   unchanged lines kept around each change (default 3)
 *   maxHeight  number|string  scroll height (default 420px)
 *   theme      "noche" | "claro"  forces a theme on the panel
 *
 * Example:
 *   <DiffPanel
 *     name="cotizador.json"
 *     from={'{\n  "campos": ["cliente", "total"]\n}'}
 *     to={'{\n  "campos": ["cliente", "descuento", "total"]\n}'}
 *     mode="split"
 *   />
 */

import { Fragment, useCallback, useMemo, useState } from "react";
import { normalizeLanguage, type CodeLanguage } from "./highlight";
import { diffLines, diffStats, groupDiff, toSideBySide, toUnifiedText, type DiffLine } from "./diff";
import { CopyButton, LineText, WindowBar, cx, toCssSize } from "./parts";
import styles from "./CodePanel.module.css";

export type DiffMode = "unified" | "split";

export interface DiffPanelProps {
  name: string;
  from: string;
  to: string;
  language?: CodeLanguage | string;
  mode?: DiffMode;
  context?: number;
  maxHeight?: number | string;
  theme?: "noche" | "claro";
  className?: string;
}

const SIGN: Record<DiffLine["type"], string> = { add: "+", del: "−", context: " " };
const SR_PREFIX: Record<DiffLine["type"], string> = { add: "Añadida: ", del: "Eliminada: ", context: "" };

function languageFromName(name: string): CodeLanguage {
  const ext = name.split(".").pop() ?? "";
  return normalizeLanguage(ext);
}

function lineClass(type: DiffLine["type"]): string {
  return cx(styles.dline, type === "add" && styles.add, type === "del" && styles.del);
}

function DiffText({ line, language }: { line: DiffLine; language: CodeLanguage }) {
  return (
    <>
      <span className={styles.sign} aria-hidden="true">
        {SIGN[line.type]}
      </span>
      <span className={styles.code}>
        {SR_PREFIX[line.type] ? <span className={styles.srOnly}>{SR_PREFIX[line.type]}</span> : null}
        <LineText text={line.text} language={language} />
      </span>
    </>
  );
}

function plural(n: number): string {
  return n === 1 ? "1 línea sin cambios" : `${n} líneas sin cambios`;
}

export function DiffPanel({
  name,
  from,
  to,
  language,
  mode: initialMode = "unified",
  context = 3,
  maxHeight,
  theme,
  className,
}: DiffPanelProps) {
  const [mode, setMode] = useState<DiffMode>(initialMode);
  const [expanded, setExpanded] = useState<Set<number>>(() => new Set());
  const lang = language ? normalizeLanguage(language) : languageFromName(name);

  const lines = useMemo(() => diffLines(from, to), [from, to]);
  const segments = useMemo(() => groupDiff(lines, context), [lines, context]);
  const stats = useMemo(() => diffStats(lines), [lines]);
  const getText = useCallback(() => toUnifiedText(name, lines), [name, lines]);
  const unchanged = stats.added === 0 && stats.removed === 0;

  const expand = (idx: number) => setExpanded((prev) => new Set(prev).add(idx));

  const renderUnified = (rows: DiffLine[]) =>
    rows.map((line, idx) => (
      <span key={idx} className={lineClass(line.type)} data-diff={line.type}>
        <span className={styles.ln} aria-hidden="true">
          {line.oldNo ?? ""}
        </span>
        <span className={styles.ln} aria-hidden="true">
          {line.newNo ?? ""}
        </span>
        <DiffText line={line} language={lang} />
        {"\n"}
      </span>
    ));

  const renderSplit = (rows: DiffLine[]) =>
    toSideBySide(rows).map((row, idx) => (
      <span key={idx} className={styles.splitRow}>
        {[row.left, row.right].map((cell, side) => (
          <span
            key={side}
            className={cell ? lineClass(cell.type) : cx(styles.dline, styles.filler)}
            data-diff={cell?.type ?? "empty"}
          >
            <span className={styles.ln} aria-hidden="true">
              {cell ? (side === 0 ? cell.oldNo : cell.newNo) ?? "" : ""}
            </span>
            {cell ? <DiffText line={cell} language={lang} /> : <span className={styles.code}>{"​"}</span>}
          </span>
        ))}
        {"\n"}
      </span>
    ));

  return (
    <section
      className={cx(styles.window, className)}
      data-theme={theme}
      aria-label={`Cambios en ${name}`}
    >
      <WindowBar title={name}>
        <span className={styles.stats} aria-label={`${stats.added} líneas añadidas, ${stats.removed} eliminadas`}>
          <span className={styles.statAdd}>+{stats.added}</span>
          <span className={styles.statDel}>{"−"}{stats.removed}</span>
        </span>
        <span className={styles.segmented} role="group" aria-label="Vista del diff">
          <button
            type="button"
            className={cx(styles.action, mode === "unified" && styles.actionOn)}
            aria-pressed={mode === "unified"}
            onClick={() => setMode("unified")}
          >
            Unificado
          </button>
          <button
            type="button"
            className={cx(styles.action, mode === "split" && styles.actionOn)}
            aria-pressed={mode === "split"}
            onClick={() => setMode("split")}
          >
            Lado a lado
          </button>
        </span>
        <CopyButton getText={getText} label={`Copiar diff de ${name}`} />
      </WindowBar>

      <div className={styles.body} style={{ maxHeight: toCssSize(maxHeight, "420px") }} tabIndex={0}>
        {unchanged ? (
          <p className={styles.empty}>Sin cambios entre las dos versiones.</p>
        ) : (
          <pre className={cx(styles.pre, mode === "split" && styles.preSplit)} data-language={lang} data-mode={mode}>
            <code>
              {segments.map((segment, idx) => {
                if (segment.kind === "gap" && !expanded.has(idx)) {
                  return (
                    <span key={idx} className={styles.gapRow}>
                      <button type="button" className={styles.gap} onClick={() => expand(idx)}>
                        Mostrar {plural(segment.lines.length)}
                      </button>
                    </span>
                  );
                }
                return (
                  <Fragment key={idx}>
                    {mode === "unified" ? renderUnified(segment.lines) : renderSplit(segment.lines)}
                  </Fragment>
                );
              })}
            </code>
          </pre>
        )}
      </div>
    </section>
  );
}
