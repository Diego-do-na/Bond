/**
 * CodePanel: compact VS Code style window to show files (agent traces, specs,
 * YAML of custom agents). Window bar with three dots and a title, file tabs,
 * line numbers, minimal highlighting for json / yaml / text, copy button and
 * a max height with scroll. Follows the night/day theme of its ancestors, or
 * forces one with `theme`.
 *
 * Props:
 *   files        CodeFile[]  [{ name, language: "json" | "yaml" | "text", content }]
 *   title        string      window title (default: the active file name)
 *   initialFile  number|string  index or name of the tab opened first
 *   maxHeight    number|string  scroll height of the code area (default 420px)
 *   loading      boolean     shows a placeholder while the content arrives
 *   theme        "noche" | "claro"  forces a theme on the panel
 *   emptyLabel   string      text when there are no files
 *
 * Example:
 *   <CodePanel
 *     title="Traza del Auditor"
 *     files={[
 *       { name: "entrada.json", language: "json", content: '{\n  "monto": 129.00\n}' },
 *       { name: "agente.yaml", language: "yaml", content: "nombre: vigila-netflix\ndisparador: mensual\n" },
 *     ]}
 *   />
 */

import { useCallback, useId, useMemo, useRef, useState, type KeyboardEvent } from "react";
import { normalizeLanguage, splitLines, type CodeLanguage } from "./highlight";
import { CopyButton, LineText, WindowBar, cx, toCssSize } from "./parts";
import styles from "./CodePanel.module.css";

export interface CodeFile {
  name: string;
  language?: CodeLanguage | string;
  content: string;
}

export interface CodePanelProps {
  files: CodeFile[];
  title?: string;
  initialFile?: number | string;
  maxHeight?: number | string;
  loading?: boolean;
  theme?: "noche" | "claro";
  emptyLabel?: string;
  className?: string;
}

const LANGUAGE_LABELS: Record<CodeLanguage, string> = { json: "JSON", yaml: "YAML", text: "Texto" };

function initialIndex(files: CodeFile[], initial: number | string | undefined): number {
  if (typeof initial === "number") return Math.min(Math.max(initial, 0), Math.max(files.length - 1, 0));
  if (typeof initial === "string") {
    const idx = files.findIndex((f) => f.name === initial);
    return idx >= 0 ? idx : 0;
  }
  return 0;
}

export function CodePanel({
  files,
  title,
  initialFile,
  maxHeight,
  loading = false,
  theme,
  emptyLabel = "No hay archivos para mostrar.",
  className,
}: CodePanelProps) {
  const baseId = useId();
  const [active, setActive] = useState(() => initialIndex(files, initialFile));
  const tabRefs = useRef<Array<HTMLButtonElement | null>>([]);
  const index = Math.min(active, Math.max(files.length - 1, 0));
  const file = files[index];
  const language = normalizeLanguage(file?.language);
  const lines = useMemo(() => (file ? splitLines(file.content) : []), [file]);
  const getText = useCallback(() => file?.content ?? "", [file]);

  const focusTab = (next: number) => {
    setActive(next);
    tabRefs.current[next]?.focus();
  };

  const onTabKey = (event: KeyboardEvent<HTMLButtonElement>) => {
    const last = files.length - 1;
    const keys: Record<string, number> = {
      ArrowRight: index === last ? 0 : index + 1,
      ArrowLeft: index === 0 ? last : index - 1,
      Home: 0,
      End: last,
    };
    if (event.key in keys) {
      event.preventDefault();
      focusTab(keys[event.key]);
    }
  };

  const panelId = `${baseId}-panel`;
  const bodyStyle = { maxHeight: toCssSize(maxHeight, "420px") };
  const windowTitle = title ?? file?.name ?? "Código";

  return (
    <section
      className={cx(styles.window, className)}
      data-theme={theme}
      aria-label={title ? `Panel de código: ${title}` : "Panel de código"}
    >
      <WindowBar title={windowTitle}>
        {file && !loading ? <CopyButton getText={getText} label={`Copiar ${file.name}`} /> : null}
      </WindowBar>

      {files.length > 0 ? (
        <div className={styles.tabs} role="tablist" aria-label="Archivos">
          {files.map((f, idx) => (
            <button
              key={`${f.name}-${idx}`}
              ref={(el) => {
                tabRefs.current[idx] = el;
              }}
              type="button"
              role="tab"
              id={`${baseId}-tab-${idx}`}
              aria-selected={idx === index}
              aria-controls={panelId}
              tabIndex={idx === index ? 0 : -1}
              className={cx(styles.tab, idx === index && styles.tabActive)}
              onClick={() => setActive(idx)}
              onKeyDown={onTabKey}
            >
              <span className={styles.tabLang} aria-hidden="true">
                {LANGUAGE_LABELS[normalizeLanguage(f.language)]}
              </span>
              {f.name}
            </button>
          ))}
        </div>
      ) : null}

      <div
        className={styles.body}
        style={bodyStyle}
        id={panelId}
        role={files.length > 0 ? "tabpanel" : undefined}
        aria-labelledby={files.length > 0 ? `${baseId}-tab-${index}` : undefined}
        aria-busy={loading || undefined}
        tabIndex={0}
      >
        {loading ? (
          <div className={styles.loading}>
            <span className={styles.srOnly}>Cargando código…</span>
            {[72, 48, 64, 36, 56].map((w, idx) => (
              <span key={idx} className={styles.skeleton} style={{ width: `${w}%` }} aria-hidden="true" />
            ))}
          </div>
        ) : !file ? (
          <p className={styles.empty}>{emptyLabel}</p>
        ) : lines.length === 0 ? (
          <p className={styles.empty}>Archivo vacío.</p>
        ) : (
          <pre className={styles.pre} data-language={language}>
            <code>
              {lines.map((line, idx) => (
                <span key={idx} className={styles.line}>
                  <span className={styles.ln} aria-hidden="true">
                    {idx + 1}
                  </span>
                  <span className={styles.code}>
                    <LineText text={line} language={language} />
                  </span>
                  {"\n"}
                </span>
              ))}
            </code>
          </pre>
        )}
      </div>
    </section>
  );
}
