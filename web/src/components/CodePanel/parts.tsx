/**
 * Internal building blocks shared by CodePanel and DiffPanel: the window bar
 * (three dots + title + actions), the copy button with its status, and the
 * highlighted text of a single line. Not exported from the module index.
 *
 * Example:
 *   <WindowBar title="agente.yaml" actions={<CopyButton getText={() => text} />} />
 *   <LineText text='  "monto": 129.00' language="json" />
 */

import { useCallback, useEffect, useRef, useState, type ReactNode } from "react";
import { tokenizeLine } from "./highlight";
import styles from "./CodePanel.module.css";

export function cx(...names: Array<string | false | null | undefined>): string {
  return names.filter(Boolean).join(" ");
}

export function WindowBar({ title, children }: { title: ReactNode; children?: ReactNode }) {
  return (
    <div className={styles.bar}>
      <span className={styles.dots} aria-hidden="true">
        <span className={cx(styles.dot, styles.dotRed)} />
        <span className={cx(styles.dot, styles.dotYellow)} />
        <span className={cx(styles.dot, styles.dotGreen)} />
      </span>
      <span className={styles.title}>{title}</span>
      {children ? <span className={styles.actions}>{children}</span> : null}
    </div>
  );
}

type CopyStatus = "idle" | "copied" | "error";

const COPY_LABELS: Record<CopyStatus, string> = {
  idle: "Copiar",
  copied: "Copiado",
  error: "No se pudo copiar",
};

async function writeClipboard(text: string): Promise<void> {
  if (typeof navigator !== "undefined" && navigator.clipboard?.writeText) {
    await navigator.clipboard.writeText(text);
    return;
  }
  throw new Error("clipboard unavailable");
}

export function CopyButton({ getText, label = "Copiar" }: { getText: () => string; label?: string }) {
  const [status, setStatus] = useState<CopyStatus>("idle");
  const timer = useRef<ReturnType<typeof setTimeout> | null>(null);

  useEffect(
    () => () => {
      if (timer.current) clearTimeout(timer.current);
    },
    [],
  );

  const onClick = useCallback(async () => {
    try {
      await writeClipboard(getText());
      setStatus("copied");
    } catch {
      setStatus("error");
    }
    if (timer.current) clearTimeout(timer.current);
    timer.current = setTimeout(() => setStatus("idle"), 2000);
  }, [getText]);

  return (
    <>
      <button
        type="button"
        className={cx(styles.action, status === "copied" && styles.actionOk, status === "error" && styles.actionError)}
        onClick={onClick}
        aria-label={status === "idle" ? label : COPY_LABELS[status]}
      >
        {COPY_LABELS[status]}
      </button>
      <span className={styles.srOnly} role="status" aria-live="polite">
        {status === "idle" ? "" : COPY_LABELS[status]}
      </span>
    </>
  );
}

export function LineText({ text, language }: { text: string; language?: string }) {
  const tokens = tokenizeLine(text, language);
  if (tokens.length === 0) return <>{"​"}</>;
  return (
    <>
      {tokens.map((tok, idx) =>
        tok.type === "plain" ? (
          tok.text
        ) : (
          <span key={idx} className={styles[`tok_${tok.type}`]} data-token={tok.type}>
            {tok.text}
          </span>
        ),
      )}
    </>
  );
}

export function toCssSize(value: number | string | undefined, fallback: string): string {
  if (value === undefined) return fallback;
  return typeof value === "number" ? `${value}px` : value;
}
