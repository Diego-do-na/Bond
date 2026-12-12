/**
 * Question box: Enter sends, Shift+Enter adds a line, grows with the text (up to a cap).
 */
import { forwardRef, useImperativeHandle, useLayoutEffect, useRef, useState, type KeyboardEvent } from "react";
import { Button } from "../../components/ui";
import styles from "./HomeScreen.module.css";

export interface AskBoxProps {
  onAsk: (question: string) => void;
  busy?: boolean;
  placeholder?: string;
  /** Larger box for the greeting view. */
  hero?: boolean;
}

export interface AskBoxHandle {
  focus(): void;
}

const MAX_HEIGHT = 200;

export const AskBox = forwardRef<AskBoxHandle, AskBoxProps>(function AskBox(
  { onAsk, busy = false, placeholder = "Pregúntale a Bond sobre tu dinero…", hero = false },
  ref
) {
  const [value, setValue] = useState("");
  const area = useRef<HTMLTextAreaElement>(null);

  useImperativeHandle(ref, () => ({ focus: () => area.current?.focus() }), []);

  useLayoutEffect(() => {
    const el = area.current;
    if (!el) return;
    el.style.height = "auto";
    el.style.height = `${Math.min(el.scrollHeight, MAX_HEIGHT)}px`;
  }, [value]);

  const send = () => {
    const question = value.trim();
    if (!question || busy) return;
    onAsk(question);
    setValue("");
  };

  const onKeyDown = (event: KeyboardEvent<HTMLTextAreaElement>) => {
    if (event.key !== "Enter" || event.shiftKey || event.nativeEvent.isComposing) return;
    event.preventDefault();
    send();
  };

  return (
    <form
      className={styles.askBox}
      data-hero={hero || undefined}
      onSubmit={(event) => {
        event.preventDefault();
        send();
      }}
    >
      <label className={styles.srOnly} htmlFor={hero ? "home-ask-hero" : "home-ask"}>
        Pregunta para Bond
      </label>
      <textarea
        id={hero ? "home-ask-hero" : "home-ask"}
        name="question"
        autoComplete="off"
        ref={area}
        className={styles.askInput}
        rows={1}
        value={value}
        placeholder={placeholder}
        maxLength={500}
        onChange={(event) => setValue(event.target.value)}
        onKeyDown={onKeyDown}
        aria-describedby="home-ask-hint"
      />
      <div className={styles.askFoot}>
        <span id="home-ask-hint" className={styles.askHint}>
          Enter para enviar · Shift + Enter para otra línea
        </span>
        <Button type="submit" size="sm" disabled={!value.trim() || busy} loading={busy} loadingLabel="Pensando…">
          Preguntar
        </Button>
      </div>
    </form>
  );
});
