/**
 * Inicio — the Consultor, Gemini style.
 * - Greeting + question box + 4 suggested chips.
 * - Asking switches to the conversation: live SSE steps, answer in blocks, Explain, TraceLink,
 *   chained questions in the same conversation (#/inicio/c/:id) and "Fijar en Inicio".
 * - Without a conversation: "Bond notó" proposals and the grid of pinned live widgets.
 * - Collapsible history column. First time (no statements): drop files or sample data,
 *   narrated with the v1 run store. Listens to the global `bond:ask` event (⌘K).
 */
import { useCallback, useEffect, useRef, useState } from "react";
import { useGSAP } from "@gsap/react";
import gsap from "gsap";
import type { StoreApi, UseBoundStore } from "zustand";
import {
  api as defaultApi,
  type BondV2Client,
  type ConversationSummary,
  type SuggestionBlock,
  type Widget,
} from "../../api/v2";
import { AgentPresence } from "../../components/AgentPresence";
import { Button, ErrorState } from "../../components/ui";
import { navigate, useRoute } from "../../router";
import { usePeriod } from "../../store/period";
import { useRunStore, type RunStore } from "../../store/run";
import { AgentConstellation } from "./AgentConstellation";
import { AskBox, type AskBoxHandle } from "./AskBox";
import { BondNoto } from "./BondNoto";
import { ConversationView, type TurnView } from "./ConversationView";
import { FirstRun } from "./FirstRun";
import { HistoryColumn } from "./HistoryColumn";
import { PinnedWidgets } from "./PinnedWidgets";
import {
  HISTORY_OPEN_KEY,
  WIDGET_ORDER_KEY,
  applyOrder,
  errorMessage,
  onAskEvent,
  openAgentDraft,
  readList,
  writeList,
} from "./homeUtils";
import styles from "./HomeScreen.module.css";

export { ASK_EVENT, askBond } from "./homeUtils";

export const SUGGESTED_QUESTIONS: readonly string[] = [
  "¿Cuánto gasté en comida este trimestre?",
  "¿Qué fugas tengo abiertas?",
  "¿Qué cargos vienen este mes?",
  "¿En qué comercios gasto más?",
];

export interface HomeScreenProps {
  api?: BondV2Client;
  store?: UseBoundStore<StoreApi<RunStore>>;
}

type ConvLoad = { state: "idle" } | { state: "loading" } | { state: "error"; message: string };

let turnSeq = 0;
const nextKey = () => `turn-${++turnSeq}`;

function readHistoryOpen(): boolean {
  try {
    const saved = window.localStorage.getItem(HISTORY_OPEN_KEY);
    if (saved) return saved === "open";
  } catch {
    /* ignore */
  }
  return typeof window.matchMedia !== "function" || !window.matchMedia("(max-width: 1199px)").matches;
}

function isAbort(err: unknown): boolean {
  return err instanceof Error && err.name === "AbortError";
}

export function HomeScreen({ api = defaultApi, store = useRunStore }: HomeScreenProps = {}) {
  const route = useRoute();
  const routeConversation = route.conversationId;
  const period = usePeriod();

  // --- conversation -----------------------------------------------------------------
  const [turns, setTurns] = useState<TurnView[]>([]);
  const [conversationId, setConversationId] = useState<string | null>(null);
  const [convLoad, setConvLoad] = useState<ConvLoad>({ state: "idle" });
  const convRef = useRef<string | null>(null);
  const abortRef = useRef<AbortController | null>(null);
  const busyRef = useRef(false);
  const askBox = useRef<AskBoxHandle>(null);
  const heroRef = useRef<HTMLDivElement>(null);

  // --- side data ----------------------------------------------------------------------
  const [history, setHistory] = useState<ConversationSummary[] | null>(null);
  const [historyError, setHistoryError] = useState<string | null>(null);
  const [historyOpen, setHistoryOpen] = useState(readHistoryOpen);
  const [widgets, setWidgets] = useState<Widget[] | null>(null);
  const [widgetsError, setWidgetsError] = useState<string | null>(null);
  const [order, setOrder] = useState<string[]>(() => readList(WIDGET_ORDER_KEY));
  const [hasData, setHasData] = useState<boolean | null>(null);
  const [sourcesError, setSourcesError] = useState<string | null>(null);
  const runStatus = store((s) => s.status);
  const [firstRunActive, setFirstRunActive] = useState(false);

  const updateTurn = useCallback((key: string, patch: Partial<TurnView> | ((t: TurnView) => Partial<TurnView>)) => {
    setTurns((prev) =>
      prev.map((t) => (t.key === key ? { ...t, ...(typeof patch === "function" ? patch(t) : patch) } : t))
    );
  }, []);

  const loadHistory = useCallback(() => {
    setHistoryError(null);
    api
      .listConversations()
      .then((res) => setHistory(res.items))
      .catch((err) => setHistoryError(errorMessage(err, "No pude cargar el historial.")));
  }, [api]);

  const loadWidgets = useCallback(() => {
    setWidgetsError(null);
    setWidgets(null);
    api
      .listWidgets()
      .then((res) => setWidgets(res.items))
      .catch((err) => setWidgetsError(errorMessage(err, "No pude cargar tus widgets.")));
  }, [api]);

  const loadSources = useCallback(() => {
    setHasData(null);
    setSourcesError(null);
    api
      .moneySources()
      .then((res) => setHasData(res.items.length > 0))
      .catch((err) => {
        setHasData(true);
        setSourcesError(errorMessage(err, "No pude revisar tus estados de cuenta."));
      });
  }, [api]);

  useEffect(() => {
    loadHistory();
    loadWidgets();
    loadSources();
  }, [loadHistory, loadWidgets, loadSources]);

  useEffect(() => {
    if (runStatus === "uploading" || runStatus === "redacting" || runStatus === "running") setFirstRunActive(true);
  }, [runStatus]);

  const cancelAsk = useCallback(() => {
    abortRef.current?.abort();
    abortRef.current = null;
    busyRef.current = false;
  }, []);

  useEffect(() => cancelAsk, [cancelAsk]);

  // --- asking -------------------------------------------------------------------------
  const ask = useCallback(
    (question: string) => {
      const text = question.trim();
      // One question at a time: a second one would race the first for the conversation id.
      if (!text || busyRef.current) return;
      busyRef.current = true;
      const key = nextKey();
      setTurns((prev) => [
        ...prev,
        { key, question: text, steps: [], status: "streaming", answer: null, error: null, pin: "idle" },
      ]);
      const controller = new AbortController();
      abortRef.current = controller;
      api
        .ask(
          { question: text, conversation_id: convRef.current, period },
          {
            signal: controller.signal,
            onStep: (step) => updateTurn(key, (t) => ({ steps: [...t.steps, step] })),
          }
        )
        .then((answer) => {
          if (controller.signal.aborted) return;
          updateTurn(key, { answer, status: "done" });
          if (convRef.current !== answer.conversation_id) {
            convRef.current = answer.conversation_id;
            setConversationId(answer.conversation_id);
            navigate({ section: "inicio", conversationId: answer.conversation_id });
          }
          loadHistory();
        })
        .catch((err) => {
          if (isAbort(err) || controller.signal.aborted) return;
          updateTurn(key, { status: "error", error: errorMessage(err, "No pude responder esa pregunta.") });
        })
        .finally(() => {
          if (abortRef.current === controller) busyRef.current = false;
        });
    },
    [api, loadHistory, period, updateTurn]
  );

  const askRef = useRef(ask);
  askRef.current = ask;
  useEffect(() => onAskEvent((question) => askRef.current(question)), []);

  const streaming = turns.some((t) => t.status === "streaming");

  const retry = (turn: TurnView) => {
    setTurns((prev) => prev.filter((t) => t.key !== turn.key));
    ask(turn.question);
  };

  const pin = async (turn: TurnView) => {
    const query = turn.answer?.pinnable;
    if (!query || turn.pin === "saving" || turn.pin === "pinned") return;
    updateTurn(turn.key, { pin: "saving" });
    try {
      const widget = await api.createWidget({ title: turn.question.slice(0, 80), query });
      setWidgets((prev) => (prev ? [...prev, widget] : prev));
      updateTurn(turn.key, { pin: "pinned" });
    } catch {
      updateTurn(turn.key, { pin: "error" });
    }
  };

  const onSuggestion = (block: SuggestionBlock, turn: TurnView) => {
    const value = block.value ?? block.text;
    if (block.action === "ask") ask(value);
    else if (block.action === "open") navigate(value);
    else if (block.action === "create_agent") openAgentDraft(value);
    else if (block.action === "pin") void pin(turn);
  };

  const openLeak = (leakId: string) => navigate({ section: "fugas", id: leakId });

  // --- route ↔ conversation -----------------------------------------------------------
  const loadConversation = useCallback(
    (id: string) => {
      setConvLoad({ state: "loading" });
      api
        .getConversation(id)
        .then((conversation) => {
          if (convRef.current !== id) return;
          setTurns(
            conversation.turns.map((t) => ({
              key: nextKey(),
              question: t.question,
              steps: [],
              status: "done",
              answer: t.answer,
              error: null,
              pin: "idle",
            }))
          );
          setConvLoad({ state: "idle" });
        })
        .catch((err) => {
          if (convRef.current !== id) return;
          setConvLoad({ state: "error", message: errorMessage(err, "No pude abrir esa conversación.") });
        });
    },
    [api]
  );

  useEffect(() => {
    if (routeConversation === convRef.current) return;
    cancelAsk();
    convRef.current = routeConversation;
    setConversationId(routeConversation);
    setTurns([]);
    if (routeConversation) loadConversation(routeConversation);
    else setConvLoad({ state: "idle" });
  }, [routeConversation, loadConversation, cancelAsk]);

  const newConversation = () => {
    cancelAsk();
    convRef.current = null;
    setConversationId(null);
    setTurns([]);
    setConvLoad({ state: "idle" });
    navigate({ section: "inicio" });
  };

  // --- widgets ------------------------------------------------------------------------
  const orderedWidgets = widgets ? applyOrder(widgets, order) : null;

  const moveWidget = (widget: Widget, delta: -1 | 1) => {
    if (!orderedWidgets) return;
    const ids = orderedWidgets.map((w) => w.id);
    const from = ids.indexOf(widget.id);
    const to = from + delta;
    if (from < 0 || to < 0 || to >= ids.length) return;
    [ids[from], ids[to]] = [ids[to], ids[from]];
    setOrder(ids);
    writeList(WIDGET_ORDER_KEY, ids);
  };

  const removeWidget = async (widget: Widget) => {
    await api.deleteWidget(widget.id);
    setWidgets((prev) => (prev ? prev.filter((w) => w.id !== widget.id) : prev));
  };

  const toggleHistory = () =>
    setHistoryOpen((open) => {
      try {
        window.localStorage.setItem(HISTORY_OPEN_KEY, open ? "closed" : "open");
      } catch {
        /* ignore */
      }
      return !open;
    });

  const finishFirstRun = () => {
    setFirstRunActive(false);
    store.getState().reset();
    loadSources();
    loadWidgets();
    loadHistory();
  };

  // --- render ---------------------------------------------------------------------------
  const inConversation = conversationId !== null || turns.length > 0;
  const firstTime = hasData === false || firstRunActive;

  useGSAP(
    () => {
      const root = heroRef.current;
      if (!root || inConversation || typeof window === "undefined" || typeof window.matchMedia !== "function") return;
      const mm = gsap.matchMedia();
      mm.add("(prefers-reduced-motion: no-preference)", () => {
        const tl = gsap.timeline({ defaults: { ease: "power3.out" } });
        tl.from(root.querySelectorAll("[data-hero-reveal]"), {
          opacity: 0,
          y: 12,
          duration: 0.42,
          stagger: 0.06,
          clearProps: "transform,opacity",
        }).from(
          root.querySelectorAll("[data-hero-chip]"),
          {
            opacity: 0,
            y: 8,
            duration: 0.32,
            stagger: 0.045,
            clearProps: "transform,opacity",
          },
          "-=0.22"
        );
      });
      return () => mm.revert();
    },
    { scope: heroRef, dependencies: [inConversation] }
  );

  return (
    <section className={styles.screen} aria-labelledby="home-title" data-screen="inicio">
      <h2 id="home-title" className={styles.srOnly}>
        Inicio
      </h2>

      <div className={styles.main}>
        {inConversation ? (
          <div className={styles.conversation}>
            <header className={styles.convHead}>
              <AgentPresence
                state={streaming ? "working" : "idle"}
                label="Consultor"
                detail={streaming ? "Respondiendo…" : "Pregúntame lo que quieras de tu dinero"}
                size={22}
              />
              <Button size="sm" variant="ghost" onClick={newConversation}>
                Nueva conversación
              </Button>
            </header>

            {convLoad.state === "loading" && (
              <div className={styles.inlineState}>
                <AgentPresence state="working" label="Consultor" detail="Abriendo la conversación…" />
              </div>
            )}
            {convLoad.state === "error" && (
              <ErrorState
                message={convLoad.message}
                onRetry={() => conversationId && loadConversation(conversationId)}
              />
            )}

            <ConversationView
              turns={turns}
              onSuggestion={onSuggestion}
              onOpenLeak={openLeak}
              onPin={(turn) => void pin(turn)}
              onRetry={retry}
            />

            <div className={styles.dock}>
              <AskBox
                ref={askBox}
                onAsk={ask}
                busy={streaming}
                placeholder="Sigue preguntando: «¿y el trimestre pasado?»"
              />
            </div>
          </div>
        ) : (
          <div className={styles.home}>
            <div ref={heroRef} className={styles.hero}>
              <div className={styles.heroEyebrow} data-hero-reveal>
                <span className={styles.sectionIndex} aria-hidden="true">
                  01
                </span>
                <span className={styles.eyebrowText} translate="no">
                  CONSULTOR BOND · INTELIGENCIA FINANCIERA
                </span>
              </div>
              <p className={styles.greeting} aria-hidden="true" data-hero-reveal>
                Hola
              </p>
              <p className={styles.lead} data-hero-reveal>
                ¿Qué quieres saber de tu dinero?
              </p>
              <div className={styles.heroConstellationWrap} data-hero-reveal>
                <AgentConstellation active={streaming || firstRunActive} />
              </div>
              <div className={styles.heroAskWrap} data-hero-reveal>
                <AskBox ref={askBox} onAsk={ask} busy={streaming} hero />
              </div>
              <div className={styles.chips} role="group" aria-label="Preguntas sugeridas">
                {SUGGESTED_QUESTIONS.map((q) => (
                  <button key={q} type="button" className={styles.chip} data-hero-chip onClick={() => ask(q)}>
                    <span className={styles.chipArrow} aria-hidden="true">
                      →
                    </span>
                    <span>{q}</span>
                  </button>
                ))}
              </div>
            </div>

            {firstTime ? (
              <FirstRun store={store} onDone={finishFirstRun} />
            ) : hasData === null ? (
              <div className={styles.inlineState} aria-busy="true">
                {/* Decorativo: el estado del análisis ya lo anuncia el role="status" del shell. */}
                <span aria-hidden="true">
                  <AgentPresence state="working" label="Coordinador" detail="Revisando tus datos…" />
                </span>
              </div>
            ) : (
              <>
                {sourcesError && (
                  <div className={styles.inlineState}>
                    <ErrorState
                      message={sourcesError}
                      onRetry={loadSources}
                      retryLabel="Reintentar revisión de datos"
                    />
                  </div>
                )}
                <BondNoto api={api} />
                <PinnedWidgets
                  api={api}
                  widgets={orderedWidgets}
                  error={widgetsError}
                  onRetry={loadWidgets}
                  onRemove={removeWidget}
                  onMove={moveWidget}
                  onSuggest={ask}
                />
              </>
            )}
          </div>
        )}
      </div>

      <HistoryColumn
        items={history}
        error={historyError}
        activeId={conversationId}
        open={historyOpen}
        onToggle={toggleHistory}
        onRetry={loadHistory}
        onNew={newConversation}
      />
    </section>
  );
}

export default HomeScreen;
