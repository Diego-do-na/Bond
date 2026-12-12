/**
 * CreateTab — 4-step single-view wizard to create a custom Bond agent:
 * 1) Natural-language goal with 4 templates and proposal prefill support.
 * 2) Generated YAML spec in `CodePanel` (editable with live validation) + human summary.
 * 3) Backtest against transaction history ("Probar contra mi historial") with `BarChart`.
 * 4) Explicit activation ("solo puede leer y proponer") -> navigates to Equipo highlighting the new agent.
 */
import { useCallback, useEffect, useMemo, useRef, useState, type FormEvent } from "react";
import { useGSAP } from "@gsap/react";
import gsap from "gsap";
import {
  api,
  type AgentDraft,
  type AgentInfo,
  type BacktestResult,
  type BondV2Client,
  type CustomAgentSpec,
} from "../../../api/v2";
import { AgentPresence } from "../../../components/AgentPresence";
import { BarChart } from "../../../components/charts";
import { CodePanel } from "../../../components/CodePanel";
import { Explain } from "../../../components/Explain";
import {
  Badge,
  Button,
  Card,
  EmptyState,
  ErrorState,
  Money,
  Panel,
  Textarea,
  Toast,
} from "../../../components/ui";
import { navigate } from "../../../router";
import styles from "./CreateTab.module.css";
import {
  AGENT_TEMPLATES,
  HIGHLIGHT_AGENT_KEY,
  describeSpecHuman,
  parseAndValidateYaml,
  readPrefillFromLocation,
  serializeSpecToYaml,
} from "./specYaml";

export interface CreateTabProps {
  /** Optional API client override for deterministic tests. */
  client?: BondV2Client;
  /** Optional prefilled natural-language goal (e.g. from a proposal). */
  initialDraft?: string;
  /** Optional prefilled spec (e.g. from a proposal). */
  initialSpec?: CustomAgentSpec;
}

function errorMessage(err: unknown, fallback: string): string {
  return err instanceof Error && err.message ? err.message : fallback;
}

const WIZARD_STEPS = [
  { id: 1, title: "Objetivo", sub: "Lenguaje natural o plantilla" },
  { id: 2, title: "Spec YAML", sub: "Código editable y resumen" },
  { id: 3, title: "Historial", sub: "Prueba contra tus datos" },
  { id: 4, title: "Activar", sub: "Confirmación explícita" },
] as const;

export function CreateTab({ client = api, initialDraft, initialSpec }: CreateTabProps) {
  const specRevealRef = useRef<HTMLDivElement>(null);
  const prefillRef = useRef<ReturnType<typeof readPrefillFromLocation> | null>(null);
  if (prefillRef.current === null) {
    prefillRef.current =
      initialDraft || initialSpec
        ? { draftText: initialDraft ?? null, spec: initialSpec ?? null, fromProposal: true }
        : readPrefillFromLocation();
  }
  const prefill = prefillRef.current;

  const [goalText, setGoalText] = useState<string>(
    () => prefill.spec?.goal ?? prefill.draftText ?? ""
  );
  const [selectedTemplateId, setSelectedTemplateId] = useState<string | null>(null);
  const [fromProposal, setFromProposal] = useState<boolean>(prefill.fromProposal);

  // Step 2: draft & editable YAML state
  const [draftLoading, setDraftLoading] = useState<boolean>(false);
  const [draftError, setDraftError] = useState<string | null>(null);
  const [draft, setDraft] = useState<AgentDraft | null>(() => {
    if (!prefill.spec) return null;
    return {
      spec: prefill.spec,
      yaml: serializeSpecToYaml(prefill.spec),
      explain: {
        short: `Spec prellenada desde una propuesta para «${prefill.spec.name}».`,
        detail: "Puedes revisar o editar el YAML, probarlo contra tu historial y activarlo cuando quieras.",
        method: "Spec declarativa prellenada desde una propuesta de Bond.",
        trace: [],
      },
      warnings: [],
    };
  });
  const [yamlText, setYamlText] = useState<string>(() =>
    prefill.spec ? serializeSpecToYaml(prefill.spec) : ""
  );
  const [editingYaml, setEditingYaml] = useState<boolean>(false);

  // Step 3: backtest state
  const [backtestLoading, setBacktestLoading] = useState<boolean>(false);
  const [backtestError, setBacktestError] = useState<string | null>(null);
  const [backtest, setBacktest] = useState<BacktestResult | null>(null);

  // Step 4: activation state
  const [confirmedPermissions, setConfirmedPermissions] = useState<boolean>(false);
  const [activateLoading, setActivateLoading] = useState<boolean>(false);
  const [activateError, setActivateError] = useState<string | null>(null);
  const [createdAgent, setCreatedAgent] = useState<AgentInfo | null>(null);

  // Live YAML validation
  const validation = useMemo(() => {
    if (!yamlText.trim()) return { spec: null as CustomAgentSpec | null, errors: [] as string[] };
    return parseAndValidateYaml(yamlText);
  }, [yamlText]);

  const activeSpec = validation.spec;
  const yamlErrors = validation.errors;
  const hasSpec = Boolean(draft || yamlText.trim());
  const yamlDirty = Boolean(draft && yamlText !== draft.yaml);

  const humanSummary = useMemo(
    () => (activeSpec ? describeSpecHuman(activeSpec) : null),
    [activeSpec]
  );

  // Run draft generation via v2 API
  const runDraft = useCallback(
    async (text: string) => {
      const cleaned = text.trim();
      if (!cleaned) return;
      setDraftLoading(true);
      setDraftError(null);
      setBacktest(null);
      setBacktestError(null);
      setActivateError(null);
      setCreatedAgent(null);
      try {
        const result = await client.draftAgent(cleaned);
        setDraft(result);
        setYamlText(result.yaml || serializeSpecToYaml(result.spec));
        setEditingYaml(false);
      } catch (err) {
        setDraftError(
          errorMessage(err, "No pudimos generar la spec a partir de esa descripción.")
        );
      } finally {
        setDraftLoading(false);
      }
    },
    [client]
  );

  // Auto-generate draft when arriving with a proposal draft text
  const autoDraftedRef = useRef(false);
  useEffect(() => {
    if (autoDraftedRef.current) return;
    if (prefill.draftText && !prefill.spec) {
      autoDraftedRef.current = true;
      void runDraft(prefill.draftText);
    }
  }, [prefill.draftText, prefill.spec, runDraft]);

  const handleGoalSubmit = (event: FormEvent) => {
    event.preventDefault();
    void runDraft(goalText);
  };

  const handleTemplateSelect = (templateId: string, prompt: string) => {
    setSelectedTemplateId(templateId);
    setFromProposal(false);
    setGoalText(prompt);
    void runDraft(prompt);
  };

  const handleYamlChange = (nextYaml: string) => {
    setYamlText(nextYaml);
    setBacktest(null);
    setBacktestError(null);
    setActivateError(null);
  };

  const handleRestoreYaml = () => {
    if (!draft) return;
    setYamlText(draft.yaml || serializeSpecToYaml(draft.spec));
    setBacktest(null);
    setBacktestError(null);
  };

  const handleReset = () => {
    setGoalText("");
    setSelectedTemplateId(null);
    setFromProposal(false);
    setDraft(null);
    setDraftError(null);
    setYamlText("");
    setEditingYaml(false);
    setBacktest(null);
    setBacktestError(null);
    setConfirmedPermissions(false);
    setActivateError(null);
    setCreatedAgent(null);
  };

  const runBacktest = useCallback(async () => {
    if (!activeSpec) return;
    setBacktestLoading(true);
    setBacktestError(null);
    try {
      const result = await client.backtestAgent("draft", activeSpec);
      setBacktest(result);
    } catch (err) {
      setBacktestError(
        errorMessage(err, "No pudimos probar este agente contra tu historial.")
      );
    } finally {
      setBacktestLoading(false);
    }
  }, [activeSpec, client]);

  const runActivate = useCallback(async () => {
    if (!activeSpec || !confirmedPermissions) return;
    setActivateLoading(true);
    setActivateError(null);
    try {
      const created = await client.createAgent(activeSpec);
      setCreatedAgent(created);
      try {
        window.sessionStorage.setItem(HIGHLIGHT_AGENT_KEY, created.id);
      } catch {
        /* storage unavailable; hash query still carries highlight */
      }
      navigate(`#/agentes/equipo?highlight=${encodeURIComponent(created.id)}`);
    } catch (err) {
      setActivateError(errorMessage(err, "No pudimos activar el agente."));
    } finally {
      setActivateLoading(false);
    }
  }, [activeSpec, confirmedPermissions, client]);

  // Compute current active step (1..4)
  const currentStep = useMemo(() => {
    if (createdAgent) return 4;
    if (backtest) return 4;
    if (activeSpec) return 3;
    if (hasSpec || draftLoading) return 2;
    return 1;
  }, [createdAgent, backtest, activeSpec, hasSpec, draftLoading]);

  // BarChart data for Step 3
  const chartData = useMemo(() => {
    if (!backtest || backtest.hits.length === 0) return null;
    const categories = backtest.hits.map((h) => h.period);
    const firedValues = backtest.hits.map((h) => (h.would_fire ? Number(h.value) : 0));
    const quietValues = backtest.hits.map((h) => (h.would_fire ? 0 : Number(h.value)));
    return {
      categories,
      series: [
        { name: "Habría disparado", values: firedValues, color: "var(--bond-attention)" },
        { name: "Sin disparo", values: quietValues, color: "var(--bond-savings)" },
      ],
    };
  }, [backtest]);

  const rootState = createdAgent
    ? "success"
    : draftLoading || backtestLoading || activateLoading
      ? "loading"
      : draftError || backtestError || activateError
        ? "error"
        : activeSpec
          ? "ready"
          : "empty";

  useGSAP(
    () => {
      const root = specRevealRef.current;
      if (
        !root ||
        !draft ||
        typeof window === "undefined" ||
        typeof window.matchMedia !== "function"
      ) {
        return;
      }

      const media = gsap.matchMedia();
      media.add("(prefers-reduced-motion: no-preference)", () => {
        const preview = root.querySelector<HTMLElement>("[data-spec-reveal]");
        if (!preview) return;
        gsap.fromTo(
          preview,
          { autoAlpha: 0, y: 12 },
          {
            autoAlpha: 1,
            y: 0,
            duration: 0.48,
            ease: "power3.out",
            clearProps: "opacity,visibility,transform",
          }
        );
      });

      return () => media.revert();
    },
    { scope: specRevealRef, dependencies: [draft], revertOnUpdate: true }
  );

  return (
    <div className={styles.root} data-tab="crear" data-state={rootState}>
      <header className={styles.intro}>
        <p className={styles.eyebrow}>
          <span className={styles.eyebrowDot} aria-hidden="true" />
          AGENTES · CONSTRUCTOR
        </p>
        <h2 className={styles.title}>Crea un agente a tu medida</h2>
        <p className={styles.introLead}>
          Describe qué quieres vigilar. Revisa la regla, pruébala con tu historial y decide cuándo
          activarla.
        </p>
      </header>

      {/* 4-step progress strip */}
      <ol className={styles.stepper} aria-label="Pasos para crear un agente">
        {WIZARD_STEPS.map((step) => {
          const isDone =
            (step.id === 1 && Boolean(activeSpec)) ||
            (step.id === 2 && Boolean(activeSpec) && currentStep > 2) ||
            (step.id === 3 && Boolean(backtest)) ||
            (step.id === 4 && Boolean(createdAgent));
          const isCurrent = step.id === currentStep && !createdAgent;
          const itemClass = [
            styles.stepItem,
            isCurrent ? styles.stepCurrent : "",
            isDone && !isCurrent ? styles.stepDone : "",
          ]
            .filter(Boolean)
            .join(" ");
          return (
            <li
              key={step.id}
              className={itemClass}
              aria-current={isCurrent ? "step" : undefined}
            >
              <span className={styles.stepNum} aria-hidden="true">
                {isDone ? "✓" : step.id}
              </span>
              <span className={styles.stepText}>
                <span className={styles.stepTitle}>{step.title}</span>
                <span className={styles.stepSub}>{step.sub}</span>
              </span>
            </li>
          );
        })}
      </ol>

      {createdAgent && (
        <div className={styles.successBanner} data-testid="create-success">
          <Toast
            tone="savings"
            title={`Agente «${createdAgent.name}» activado`}
            description="Ya forma parte de tu equipo local con permisos de solo lectura/propuesta."
            action={
              <Button
                variant="secondary"
                size="sm"
                onClick={() =>
                  navigate(`#/agentes/equipo?highlight=${encodeURIComponent(createdAgent.id)}`)
                }
              >
                Ver en Equipo
              </Button>
            }
          />
        </div>
      )}

      {/* STEP 1: Natural-language goal + 4 templates */}
      <Card surface="glass" padding="md">
        <div className={styles.sectionCard}>
          <div className={styles.stepHeader}>
            <div className={styles.stepHeadingGroup}>
              <span className={styles.stepIndex}>1</span>
              <h3 className={styles.stepHeading}>Describe qué quieres vigilar</h3>
              {fromProposal && <Badge tone="info">Prellenado desde una propuesta</Badge>}
            </div>
            <Badge tone="neutral">Solo lectura o proponer</Badge>
          </div>

          <p className={styles.stepLead}>
            Empieza con una idea o escribe la regla en tus propias palabras. La spec se mantiene
            declarativa y puedes revisarla antes de activarla.
          </p>

          <div className={styles.templateGrid} role="group" aria-label="Plantillas rápidas">
            {AGENT_TEMPLATES.map((tpl) => {
              const active = selectedTemplateId === tpl.id;
              return (
                <button
                  key={tpl.id}
                  type="button"
                  className={`${styles.templateBtn} ${active ? styles.templateBtnActive : ""}`}
                  aria-pressed={active}
                  onClick={() => handleTemplateSelect(tpl.id, tpl.prompt)}
                >
                  <span className={styles.templateTop}>
                    <span className={styles.templateTitle}>{tpl.title}</span>
                    <Badge tone={active ? "savings" : "neutral"} size="sm">
                      {tpl.badge}
                    </Badge>
                  </span>
                  <span className={styles.templateSub}>{tpl.subtitle}</span>
                </button>
              );
            })}
          </div>

          <form className={styles.goalForm} onSubmit={handleGoalSubmit}>
            <Textarea
              label="Objetivo del agente"
              name="goal"
              autoComplete="off"
              placeholder="Ej. Avísame si gasto más de $4,000 en súper al mes…"
              hint="Puedes mencionar una categoría, comercio, monto límite o ventana (al mes / al trimestre)."
              rows={3}
              value={goalText}
              onChange={(e) => {
                setGoalText(e.target.value);
                setSelectedTemplateId(null);
              }}
            />

            <div className={styles.actionRow}>
              <div className={styles.actionButtons}>
                <Button
                  type="submit"
                  variant="primary"
                  disabled={!goalText.trim() || draftLoading}
                  loading={draftLoading}
                  loadingLabel="Generando spec…"
                >
                  Generar spec
                </Button>
                {(goalText || hasSpec) && (
                  <Button type="button" variant="ghost" onClick={handleReset}>
                    Empezar de cero
                  </Button>
                )}
              </div>
              <span className={styles.stepSub}>
                En modo local/dry funciona sin claves ni red.
              </span>
            </div>
          </form>

          {draftLoading && (
            <div className={styles.presenceBox}>
              <AgentPresence
                state="working"
                label="Constructor"
                detail="Traduciendo tu objetivo a una spec YAML declarativa…"
              />
            </div>
          )}

          {draftError && !draftLoading && (
            <ErrorState
              title="No pudimos generar la spec"
              message={draftError}
              onRetry={() => void runDraft(goalText)}
              retryLabel="Intentar de nuevo"
            />
          )}
        </div>
      </Card>

      {/* STEP 2: YAML in CodePanel (editable + validated) & human summary */}
      <Card surface="glass" padding="md">
        <div className={styles.sectionCard} ref={specRevealRef}>
          <div className={styles.stepHeader}>
            <div className={styles.stepHeadingGroup}>
              <span className={styles.stepIndex}>2</span>
              <h3 className={styles.stepHeading}>Spec YAML y resumen humano</h3>
            </div>
            {hasSpec && (
              <div className={styles.codeStatus}>
                {yamlErrors.length === 0 && activeSpec ? (
                  <Badge tone="savings" dot>
                    Spec válida
                  </Badge>
                ) : (
                  <Badge tone="danger" dot>
                    {yamlErrors.length}{" "}
                    {yamlErrors.length === 1 ? "error de validación" : "errores de validación"}
                  </Badge>
                )}
              </div>
            )}
          </div>

          {!hasSpec && !draftLoading ? (
            <EmptyState
              title="Aquí aparecerá la spec de tu agente"
              description="Elige una de las 4 plantillas arriba o describe tu regla y pulsa «Generar spec» para ver el YAML editable y su traducción en español claro."
            />
          ) : (
            <div className={styles.specGrid} data-spec-reveal>
              <div className={styles.codeColumn}>
                <div className={styles.codeToolbar}>
                  <div className={styles.actionButtons}>
                    <Button
                      type="button"
                      variant={editingYaml ? "secondary" : "ghost"}
                      size="sm"
                      onClick={() => setEditingYaml((v) => !v)}
                    >
                      {editingYaml ? "Ver resaltado" : "Editar YAML"}
                    </Button>
                    {yamlDirty && (
                      <Button
                        type="button"
                        variant="ghost"
                        size="sm"
                        onClick={handleRestoreYaml}
                      >
                        Restaurar YAML
                      </Button>
                    )}
                  </div>
                  <span className={styles.stepSub}>
                    {editingYaml
                      ? "Cada cambio se valida al instante."
                      : "Usa «Editar YAML» para ajustar disparador, umbral o permisos."}
                  </span>
                </div>

                {editingYaml ? (
                  <div className={styles.yamlEditorWrap}>
                    <label htmlFor="agent-yaml-editor" className={styles.summaryTerm}>
                      Editor YAML (agente.yaml)
                    </label>
                    <textarea
                      id="agent-yaml-editor"
                      className={`${styles.yamlEditor} ${
                        yamlErrors.length > 0 ? styles.yamlEditorInvalid : ""
                      }`}
                      value={yamlText}
                      onChange={(e) => handleYamlChange(e.target.value)}
                      spellCheck={false}
                      aria-invalid={yamlErrors.length > 0 || undefined}
                    />
                  </div>
                ) : (
                  <CodePanel
                    title="agente.yaml"
                    loading={draftLoading}
                    files={[
                      {
                        name: "agente.yaml",
                        language: "yaml",
                        content: yamlText,
                      },
                    ]}
                    maxHeight={320}
                  />
                )}

                {yamlErrors.length > 0 && (
                  <div className={styles.validationBox} role="alert">
                    <p className={styles.validationTitle}>
                      Corrige la spec antes de probar o activar:
                    </p>
                    <ul className={styles.validationList}>
                      {yamlErrors.map((err, idx) => (
                        <li key={idx}>{err}</li>
                      ))}
                    </ul>
                  </div>
                )}

                {draft && draft.warnings.length > 0 && (
                  <div className={styles.warningBox}>
                    <p className={styles.validationTitle}>Notas sobre la spec:</p>
                    <ul className={styles.validationList}>
                      {draft.warnings.map((w, idx) => (
                        <li key={idx}>{w}</li>
                      ))}
                    </ul>
                  </div>
                )}
              </div>

              <div className={styles.summaryColumn}>
                {activeSpec && humanSummary ? (
                  <Panel padding="md" title={activeSpec.name} subtitle={activeSpec.goal}>
                    <dl className={styles.summaryList}>
                      <div className={styles.summaryItem}>
                        <dt className={styles.summaryTerm}>Disparador</dt>
                        <dd className={styles.summaryDef}>
                          <span className={styles.summaryPrimary}>{humanSummary.triggerLabel}</span>
                          <span className={styles.summaryDetail}>{humanSummary.triggerDetail}</span>
                        </dd>
                      </div>

                      <div className={styles.summaryItem}>
                        <dt className={styles.summaryTerm}>Condición</dt>
                        <dd className={styles.summaryDef}>
                          <span className={styles.summaryPrimary}>
                            {humanSummary.conditionLabel}
                          </span>
                          <span className={styles.summaryDetail}>
                            {humanSummary.conditionDetail}
                          </span>
                        </dd>
                      </div>

                      <div className={styles.summaryItem}>
                        <dt className={styles.summaryTerm}>Efecto</dt>
                        <dd className={styles.summaryDef}>
                          <span className={styles.summaryPrimary}>{humanSummary.effectLabel}</span>
                          <span className={styles.summaryDetail}>{humanSummary.effectDetail}</span>
                        </dd>
                      </div>

                      <div className={styles.summaryItem}>
                        <dt className={styles.summaryTerm}>Permisos</dt>
                        <dd className={styles.summaryDef}>
                          <div className={styles.badgeRow}>
                            {humanSummary.permissionsBadges.map((label) => (
                              <Badge key={label} tone="savings" size="sm">
                                {label}
                              </Badge>
                            ))}
                          </div>
                          <span className={styles.summaryDetail}>
                            {humanSummary.permissionsSummary}
                          </span>
                        </dd>
                      </div>
                    </dl>
                  </Panel>
                ) : (
                  <Panel padding="md" title="Resumen humano">
                    <p className={styles.stepLead}>
                      Cuando el YAML sea válido, verás aquí el resumen claro del disparador,
                      condición, efecto y permisos.
                    </p>
                  </Panel>
                )}

                {draft?.explain && (
                  <Explain
                    explain={draft.explain}
                    label="¿Cómo lo entendí?"
                    traceTitle="Traza del Constructor"
                    compact
                  />
                )}
              </div>
            </div>
          )}
        </div>
      </Card>

      {/* STEP 3: Backtest against history */}
      <Card surface="glass" padding="md">
        <div className={styles.sectionCard}>
          <div className={styles.stepHeader}>
            <div className={styles.stepHeadingGroup}>
              <span className={styles.stepIndex}>3</span>
              <h3 className={styles.stepHeading}>Probar contra mi historial</h3>
            </div>
            <Button
              type="button"
              variant="secondary"
              size="sm"
              disabled={!activeSpec || backtestLoading}
              loading={backtestLoading}
              loadingLabel="Probando historial…"
              onClick={() => void runBacktest()}
            >
              Probar contra mi historial
            </Button>
          </div>

          <p className={styles.stepLead}>
            Simula esta regla sobre tus estados de cuenta ya cargados para ver en qué periodos
            habría disparado antes de activarla.
          </p>

          {backtestLoading && (
            <div className={styles.presenceBox}>
              <AgentPresence
                state="working"
                label="Auditor"
                detail="Evaluando la condición contra tus periodos históricos…"
              />
            </div>
          )}

          {backtestError && !backtestLoading && (
            <ErrorState
              title="No pudimos correr la prueba histórica"
              message={backtestError}
              onRetry={() => void runBacktest()}
              retryLabel="Reintentar prueba"
            />
          )}

          {!backtest && !backtestLoading && !backtestError && (
            <EmptyState
              title={
                activeSpec
                  ? "Listo para probar con tus movimientos"
                  : "Genera una spec válida primero"
              }
              description={
                activeSpec
                  ? "Pulsa «Probar contra mi historial» para ver una gráfica por periodo con los disparos que habría generado."
                  : "En cuanto tengas una spec válida en el paso 2, podrás simularla sobre tu historial."
              }
            />
          )}

          {backtest && !backtestLoading && backtest.hits.length === 0 && (
            <EmptyState
              title="Aún no hay periodos en tu historial"
              description="Carga al menos un estado de cuenta en Dinero → Fuentes para simular cuándo habría disparado este agente."
            />
          )}

          {backtest && !backtestLoading && backtest.hits.length > 0 && chartData && (
            <>
              <div className={styles.backtestSummary}>
                <div className={styles.backtestStat}>
                  <span className={styles.summaryTerm}>Disparos en el historial</span>
                  <span className={styles.backtestCount}>
                    {backtest.fired_count}{" "}
                    {backtest.fired_count === 1 ? "vez" : "veces"} en {backtest.hits.length}{" "}
                    {backtest.hits.length === 1 ? "periodo" : "periodos"}
                  </span>
                </div>
                <div className={styles.badgeRow}>
                  {activeSpec?.condition.threshold != null && (
                    <Badge tone="neutral">
                      Umbral: <Money amount={activeSpec.condition.threshold} />
                    </Badge>
                  )}
                  <Badge tone={backtest.fired_count > 0 ? "attention" : "savings"} dot>
                    {backtest.fired_count > 0
                      ? `Habría disparado ${backtest.fired_count} ${
                          backtest.fired_count === 1 ? "periodo" : "periodos"
                        }`
                      : "Sin disparos en este historial"}
                  </Badge>
                </div>
              </div>

              <div className={styles.chartWrap}>
                <BarChart
                  title="Prueba histórica por periodo"
                  categories={chartData.categories}
                  series={chartData.series}
                  mode="stacked"
                  height={220}
                />
              </div>

              <div className={styles.periodGrid} aria-label="Detalle por periodo">
                {backtest.hits.map((hit) => (
                  <div
                    key={hit.period}
                    className={`${styles.periodCell} ${
                      hit.would_fire ? styles.periodCellFired : ""
                    }`}
                  >
                    <div className={styles.periodHead}>
                      <span className={styles.periodLabel}>{hit.period}</span>
                      <span
                        className={`${styles.periodDot} ${
                          hit.would_fire ? styles.periodDotFired : ""
                        }`}
                        aria-hidden="true"
                      />
                    </div>
                    <span className={styles.periodAmount}>
                      <Money amount={hit.value} />
                    </span>
                    <span className={styles.periodStatus}>
                      {hit.would_fire ? "Habría disparado" : "Sin disparo"}
                    </span>
                  </div>
                ))}
              </div>
            </>
          )}
        </div>
      </Card>

      {/* STEP 4: Explicit confirmation & activate */}
      <Card surface="glass" padding="md">
        <div className={styles.sectionCard}>
          <div className={styles.stepHeader}>
            <div className={styles.stepHeadingGroup}>
              <span className={styles.stepIndex}>4</span>
              <h3 className={styles.stepHeading}>Activar en tu equipo</h3>
            </div>
            <Badge tone="savings">Nunca ejecuta acciones</Badge>
          </div>

          <label
            className={`${styles.confirmBox} ${
              confirmedPermissions ? styles.confirmBoxChecked : ""
            }`}
          >
            <input
              type="checkbox"
              className={styles.confirmCheckbox}
              checked={confirmedPermissions}
              onChange={(e) => setConfirmedPermissions(e.target.checked)}
              disabled={!activeSpec || activateLoading}
            />
            <span className={styles.confirmText}>
              <span>
                Confirmo que este agente <strong>solo puede leer y proponer</strong>.
              </span>
              <span className={styles.confirmHint}>
                Podrás pausarlo o eliminarlo en cualquier momento desde Agentes → Equipo. Nunca
                enviará correos ni modificará tus cuentas sin tu aprobación.
              </span>
            </span>
          </label>

          {activateLoading && (
            <div className={styles.presenceBox}>
              <AgentPresence
                state="working"
                label="Coordinador"
                detail="Activando el agente y sumándolo a tu equipo local…"
              />
            </div>
          )}

          {activateError && !activateLoading && (
            <ErrorState
              title="No pudimos activar el agente"
              message={activateError}
              onRetry={() => void runActivate()}
              retryLabel="Reintentar activación"
            />
          )}

          <div className={styles.actionRow}>
            <div className={styles.actionButtons}>
              <Button
                type="button"
                variant="primary"
                disabled={!activeSpec || !confirmedPermissions || activateLoading}
                loading={activateLoading}
                loadingLabel="Activando…"
                onClick={() => void runActivate()}
              >
                Activar agente
              </Button>
              <Button
                type="button"
                variant="ghost"
                onClick={() => navigate({ section: "agentes", tab: "equipo" })}
              >
                Volver a Equipo
              </Button>
            </div>
            {!activeSpec ? (
              <span className={styles.stepSub}>Necesitas una spec válida en el paso 2.</span>
            ) : !confirmedPermissions ? (
              <span className={styles.stepSub}>
                Marca la casilla de confirmación para activar.
              </span>
            ) : (
              <span className={styles.stepSub}>
                Al activar irás a Equipo con el nuevo agente resaltado.
              </span>
            )}
          </div>
        </div>
      </Card>
    </div>
  );
}

export default CreateTab;
