/**
 * The conversation: each turn shows the question, the Consultor's live steps (SSE),
 * the answer in blocks, "¿Cómo lo calculé?" and "Fijar en Inicio" when the answer is pinnable.
 */
import { useEffect, useRef } from "react";
import type { Answer, AskStep, SuggestionBlock } from "../../api/v2";
import { AgentSteps, Explain } from "../../components/Explain";
import { Button } from "../../components/ui";
import { AnswerBlocks } from "./AnswerBlocks";
import styles from "./HomeScreen.module.css";

export type PinState = "idle" | "saving" | "pinned" | "error";

export interface TurnView {
  key: string;
  question: string;
  steps: AskStep[];
  status: "streaming" | "done" | "error";
  answer: Answer | null;
  error: string | null;
  pin: PinState;
}

export interface ConversationViewProps {
  turns: readonly TurnView[];
  onSuggestion: (block: SuggestionBlock, turn: TurnView) => void;
  onOpenLeak: (leakId: string) => void;
  onPin: (turn: TurnView) => void;
  onRetry: (turn: TurnView) => void;
}

const PIN_LABEL: Record<PinState, string> = {
  idle: "Fijar en Inicio",
  saving: "Fijando…",
  pinned: "Fijado en Inicio",
  error: "Reintentar fijar",
};

export function ConversationView({ turns, onSuggestion, onOpenLeak, onPin, onRetry }: ConversationViewProps) {
  const end = useRef<HTMLDivElement>(null);
  const last = turns[turns.length - 1];

  // Keep the newest turn in view while it streams.
  useEffect(() => {
    end.current?.scrollIntoView?.({ block: "end", behavior: "smooth" });
  }, [turns.length, last?.status, last?.steps.length]);

  return (
    <div className={styles.thread} aria-label="Conversación" role="log" aria-live="polite">
      {turns.map((turn) => (
        <article key={turn.key} className={styles.turn} data-status={turn.status} aria-label={`Pregunta: ${turn.question}`}>
          <p className={styles.question}>{turn.question}</p>

          {turn.status === "streaming" && !turn.answer && (
            <div className={styles.thinking}>
              <span className={styles.thinkingDots} aria-hidden="true">
                <i />
                <i />
                <i />
              </span>
              <span>Pensando…</span>
            </div>
          )}

          {turn.status === "error" && (
            <AgentSteps
              steps={turn.steps}
              live={false}
              agentLabel="Consultor"
              error={turn.error}
              onRetry={() => onRetry(turn)}
              emptyLabel="Leyendo tu pregunta…"
              collapsible
            />
          )}


          {turn.answer && (
            <div className={styles.answer}>
              <AnswerBlocks
                blocks={turn.answer.blocks.filter((b) => b.type !== "suggestion")}
                onSuggestion={(block) => onSuggestion(block, turn)}
                onOpenLeak={onOpenLeak}
              />
              {turn.answer.blocks.some((b) => b.type !== "text" && b.type !== "suggestion") && (
                <Explain explain={turn.answer.explain} compact />
              )}
              {turn.answer.pinnable && (
                <div className={styles.turnActions}>
                  <Button
                    variant={turn.pin === "pinned" ? "ghost" : "secondary"}
                    size="sm"
                    loading={turn.pin === "saving"}
                    disabled={turn.pin === "pinned"}
                    onClick={() => onPin(turn)}
                  >
                    {PIN_LABEL[turn.pin]}
                  </Button>
                  {turn.pin === "pinned" && <span className={styles.success}>Listo: lo verás vivo en Inicio.</span>}
                  {turn.pin === "error" && <span className={styles.errorText}>No se pudo fijar.</span>}
                </div>
              )}
            </div>
          )}
        </article>
      ))}
      <div ref={end} />
    </div>
  );
}
