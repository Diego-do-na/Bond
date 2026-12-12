/**
 * AppDetailView — Detail screen for `#/apps/:id`.
 *
 * Includes:
 * - Embedded live app (`<iframe>`) for published apps + toggleable `SpecPreview`
 *   (and `SpecPreview` directly for drafts, with a "Publicar" action).
 * - "Edítala con lenguaje natural" form: generates a `v_n -> v_n+1` spec diff
 *   rendered in `DiffPanel`, with explicit "Aplicar" and "Descartar" controls.
 * - Version history list with arbitrary `Desde` / `Hasta` version comparison
 *   rendered in `DiffPanel`.
 */

import { useGSAP } from "@gsap/react";
import gsap from "gsap";
import { useCallback, useEffect, useMemo, useRef, useState, type FormEvent } from "react";
import type {
  AppCard,
  AppTemplate,
  AppVersion,
  BondV2Client,
  Compare,
  SpecDiffText,
} from "../../api/v2/types";
import { AgentPresence } from "../../components/AgentPresence";
import { DiffPanel } from "../../components/CodePanel";
import { SpecPreview } from "../../components/SpecPreview";
import { Badge, Button, Card, ErrorState, Money, Skeleton, Textarea } from "../../components/ui";
import {
  APP_FAMILY_LABELS,
  buildProposedEditDiff,
  buildSpecForPreview,
  combineStepDiffs,
  EDIT_SUGGESTIONS,
  FALLBACK_COMPARES,
  formatDateTime,
  parseUnifiedDiff,
  type ProposedEditDiff,
} from "./appMeta";
import { revealIn } from "./appsMotion";
import styles from "./AppsScreen.module.css";

export interface AppDetailViewProps {
  app: AppCard;
  template?: AppTemplate;
  compare?: Compare;
  v2: BondV2Client;
  autoFocusEdit?: boolean;
  publishing?: boolean;
  localVersions?: AppVersion[];
  localDiffs?: SpecDiffText[];
  onBack: () => void;
  onPublish: (app: AppCard) => void;
  onApplyEdit: (app: AppCard, proposal: ProposedEditDiff) => Promise<void>;
  onDiscardEdit: () => void;
  onCopyUrl?: (url: string) => void;
}

const EMPTY_VERSIONS: AppVersion[] = [];
const EMPTY_DIFFS: SpecDiffText[] = [];

export function AppDetailView({
  app,
  template,
  compare,
  v2,
  autoFocusEdit = false,
  publishing = false,
  localVersions = EMPTY_VERSIONS,
  localDiffs = EMPTY_DIFFS,
  onBack,
  onPublish,
  onApplyEdit,
  onDiscardEdit,
  onCopyUrl,
}: AppDetailViewProps) {
  const isPublished = Boolean(app.url);
  const [previewMode, setPreviewMode] = useState<"live" | "spec">(isPublished ? "live" : "spec");
  const [iframeKey, setIframeKey] = useState(0);
  const [copied, setCopied] = useState(false);

  // Natural-language editing state
  const [instruction, setInstruction] = useState("");
  const [proposing, setProposing] = useState(false);
  const [proposal, setProposal] = useState<ProposedEditDiff | null>(null);
  const [applying, setApplying] = useState(false);
  const [applyError, setApplyError] = useState<string | null>(null);
  const [appliedVersion, setAppliedVersion] = useState<number | null>(null);
  const editInputRef = useRef<HTMLTextAreaElement | null>(null);

  // Versions & version-to-version diff state
  const [remoteVersions, setRemoteVersions] = useState<AppVersion[]>([]);
  const [versionsLoading, setVersionsLoading] = useState(true);
  const [versionsError, setVersionsError] = useState<string | null>(null);
  const [versionsNonce, setVersionsNonce] = useState(0);

  const [fromVer, setFromVer] = useState<number>(Math.max(1, app.version - 1));
  const [toVer, setToVer] = useState<number>(app.version);
  const [activeDiff, setActiveDiff] = useState<SpecDiffText | null>(null);
  const [diffLoading, setDiffLoading] = useState(false);
  const [diffError, setDiffError] = useState<string | null>(null);
  const [cachedStepDiffs, setCachedStepDiffs] = useState<SpecDiffText[]>([]);

  const rootRef = useRef<HTMLElement | null>(null);

  useGSAP(() => revealIn(rootRef.current, "[data-reveal]"), {
    scope: rootRef,
    dependencies: [app.id],
    revertOnUpdate: true,
  });

  // Proposed diff: lavender→cyan sweep, then header and diff rise in
  useGSAP(
    () => {
      const root = rootRef.current;
      if (!root || !proposal || typeof window.matchMedia !== "function") return;
      const mm = gsap.matchMedia();
      mm.add("(prefers-reduced-motion: no-preference)", () => {
        const box = root.querySelector("[data-proposal]");
        if (!box) return;
        gsap
          .timeline({ defaults: { ease: "power3.out" } })
          .from(box.querySelector("[data-sweep]"), { scaleX: 0, duration: 0.7 })
          .from(
            box.querySelectorAll(":scope > :not([data-sweep])"),
            { opacity: 0, y: 12, duration: 0.42, stagger: 0.08, clearProps: "opacity,transform" },
            0.08
          );
      });
      return () => mm.revert();
    },
    { scope: rootRef, dependencies: [proposal], revertOnUpdate: true }
  );

  // Applied change: the confirmation banner settles in once…
  useGSAP(
    () => {
      if (appliedVersion === null) return;
      return revealIn(rootRef.current, "[data-applied]");
    },
    { scope: rootRef, dependencies: [appliedVersion], revertOnUpdate: true }
  );

  // …and the new version entry follows when the history finishes reloading
  useGSAP(
    () => {
      if (appliedVersion === null || versionsLoading) return;
      return revealIn(rootRef.current, "[data-current]");
    },
    { scope: rootRef, dependencies: [appliedVersion, versionsLoading], revertOnUpdate: true }
  );

  // Reset preview mode when switching between published/draft apps
  useEffect(() => {
    setPreviewMode(app.url ? "live" : "spec");
  }, [app.id, app.url]);

  // Focus natural-language edit box if user clicked "Editar" from the gallery
  useEffect(() => {
    if (autoFocusEdit && editInputRef.current) {
      editInputRef.current.focus();
    }
  }, [autoFocusEdit, app.id]);

  // Load version list from API v2
  useEffect(() => {
    let alive = true;
    setVersionsLoading(true);
    setVersionsError(null);

    v2.appVersions(app.id)
      .then((res) => {
        if (!alive) return;
        setRemoteVersions(res.items);
        setVersionsLoading(false);
      })
      .catch((err) => {
        if (!alive) return;
        // If newly created locally or unavailable, gracefully synthesize v1
        setVersionsError(
          err instanceof Error ? err.message : "No pudimos cargar el historial de versiones."
        );
        setVersionsLoading(false);
      });

    return () => {
      alive = false;
    };
  }, [v2, app.id, versionsNonce]);

  // Merge remote versions + locally applied edits (deduplicated by version)
  const versions = useMemo<AppVersion[]>(() => {
    const byVer = new Map<number, AppVersion>();
    for (const v of remoteVersions) byVer.set(v.version, v);
    for (const v of localVersions) byVer.set(v.version, v);
    if (byVer.size === 0) {
      byVer.set(app.version, {
        version: app.version,
        created_at: app.updated_at,
        summary: "Versión actual",
        author: "builder",
      });
    }
    return Array.from(byVer.values()).sort((a, b) => a.version - b.version);
  }, [remoteVersions, localVersions, app.version, app.updated_at]);

  // Keep default diff range pointing to the latest two versions when versions grow
  useEffect(() => {
    if (versions.length >= 2) {
      const latest = versions[versions.length - 1].version;
      const prev = versions[versions.length - 2].version;
      setFromVer(prev);
      setToVer(latest);
    } else if (versions.length === 1) {
      setFromVer(versions[0].version);
      setToVer(versions[0].version);
    }
  }, [versions.length, app.id]); // eslint-disable-line react-hooks/exhaustive-deps

  // Load diff for selected (fromVer -> toVer)
  useEffect(() => {
    if (versions.length < 2 || fromVer === toVer) {
      setActiveDiff(null);
      setDiffError(null);
      setDiffLoading(false);
      return;
    }

    const low = Math.min(fromVer, toVer);
    const high = Math.max(fromVer, toVer);
    const knownDiffs = [...cachedStepDiffs, ...localDiffs];
    const localMatch = combineStepDiffs(low, high, knownDiffs);

    let alive = true;
    setDiffLoading(true);
    setDiffError(null);

    v2.appDiff(app.id, low, high)
      .then((diff) => {
        if (!alive) return;
        setActiveDiff(diff);
        setCachedStepDiffs((prev) =>
          prev.some((d) => d.from === diff.from && d.to === diff.to) ? prev : [...prev, diff]
        );
        setDiffLoading(false);
      })
      .catch(async () => {
        if (!alive) return;
        if (localMatch) {
          setActiveDiff(localMatch);
          setDiffLoading(false);
          return;
        }
        // Try fetching adjacent step diffs from API v2 and composing them (e.g. v1 -> v3)
        const steps: SpecDiffText[] = [...knownDiffs];
        const sortedVers = versions.map((v) => v.version).filter((v) => v >= low && v <= high);
        for (let i = 0; i < sortedVers.length - 1; i++) {
          const a = sortedVers[i];
          const b = sortedVers[i + 1];
          if (steps.some((d) => d.from === a && d.to === b)) continue;
          try {
            const step = await v2.appDiff(app.id, a, b);
            steps.push(step);
          } catch {
            // ignore missing step
          }
        }
        if (!alive) return;
        if (steps.length > knownDiffs.length) {
          setCachedStepDiffs((prev) => {
            const next = [...prev];
            for (const s of steps) {
              if (!next.some((d) => d.from === s.from && d.to === s.to)) next.push(s);
            }
            return next;
          });
        }
        const composed = combineStepDiffs(low, high, steps);
        if (composed) {
          setActiveDiff(composed);
          setDiffError(null);
        } else {
          setActiveDiff(null);
          setDiffError(`No encontramos un diff entre v${low} y v${high}.`);
        }
        setDiffLoading(false);
      });

    return () => {
      alive = false;
    };
  }, [v2, app.id, fromVer, toVer, versions, localDiffs]); // eslint-disable-line react-hooks/exhaustive-deps

  const spec = useMemo(() => buildSpecForPreview(app, template), [app, template]);
  const activeCompare = compare ?? FALLBACK_COMPARES[app.family];

  const handleCopyUrl = useCallback(async () => {
    if (!app.url) return;
    try {
      if (navigator.clipboard?.writeText) {
        await navigator.clipboard.writeText(app.url);
      }
      setCopied(true);
      onCopyUrl?.(app.url);
      window.setTimeout(() => setCopied(false), 2000);
    } catch {
      // Clipboard unavailable in restricted context
    }
  }, [app.url, onCopyUrl]);

  const handleProposeEdit = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    const trimmed = instruction.trim();
    if (!trimmed || proposing || applying) return;

    setApplyError(null);
    setAppliedVersion(null);
    setProposing(true);
    const nextProposal = buildProposedEditDiff(app, trimmed, template);
    setProposal(nextProposal);
    setProposing(false);
  };

  const handleApplyProposal = async () => {
    if (!proposal || applying) return;
    setApplying(true);
    setApplyError(null);
    try {
      await onApplyEdit(app, proposal);
      setAppliedVersion(proposal.toVersion);
      setProposal(null);
      setInstruction("");
      setVersionsNonce((n) => n + 1);
    } catch (err) {
      setApplyError(
        err instanceof Error ? err.message : "No pudimos aplicar el cambio a la app."
      );
    } finally {
      setApplying(false);
    }
  };

  const handleDiscardProposal = () => {
    setProposal(null);
    setApplyError(null);
    onDiscardEdit();
  };

  const parsedVersionDiff = useMemo(
    () => (activeDiff ? parseUnifiedDiff(activeDiff.unified) : null),
    [activeDiff]
  );

  return (
    <section
      ref={rootRef}
      className={styles.detailScreen}
      aria-labelledby="app-detail-title"
      data-screen="app-detail"
      data-app-id={app.id}
    >
      <header className={styles.detailHeader} data-reveal>
        <div className={styles.detailHeaderLeft}>
          <Button type="button" variant="ghost" size="sm" onClick={onBack}>
            ← Todas las apps
          </Button>
          <div className={styles.detailTitleRow}>
            <h2 id="app-detail-title" className={styles.title}>
              {app.name}
            </h2>
            <Badge tone={isPublished ? "savings" : "attention"} dot>
              {isPublished ? "Publicada" : "Borrador"}
            </Badge>
            <Badge tone="neutral">v{app.version}</Badge>
            <Badge tone="info">{APP_FAMILY_LABELS[app.family] ?? app.family}</Badge>
          </div>
          <p className={styles.subtitle}>{app.description}</p>
        </div>

        <div className={styles.detailHeaderActions}>
          {!isPublished ? (
            <Button
              type="button"
              variant="primary"
              size="sm"
              loading={publishing}
              loadingLabel="Publicando…"
              onClick={() => onPublish(app)}
            >
              Publicar
            </Button>
          ) : (
            app.url && (
              <a
                href={app.url}
                target="_blank"
                rel="noopener noreferrer"
                className={styles.externalLinkBtn}
              >
                Abrir en pestaña ↗
              </a>
            )
          )}
        </div>
      </header>

      <div className={styles.detailLayout}>
        {/* Left column: Embedded app / SpecPreview + Natural-language editor */}
        <div className={styles.detailMainCol} data-reveal>
          <Card
            surface="glass"
            padding="none"
            className={styles.embedCard}
            aria-label="App embebida"
          >
            <div className={styles.embedBar}>
              <div className={styles.embedBarLeft}>
                <span className={styles.embedUrl} translate="no" title={app.url ?? "Borrador sin publicar"}>
                  {app.url ?? "Borrador local · publica para obtener enlace"}
                </span>
              </div>
              <div className={styles.embedBarControls}>
                {isPublished && (
                  <div className={styles.segmented} role="group" aria-label="Modo de vista">
                    <button
                      type="button"
                      className={styles.segBtn}
                      aria-pressed={previewMode === "live"}
                      onClick={() => setPreviewMode("live")}
                    >
                      App en vivo
                    </button>
                    <button
                      type="button"
                      className={styles.segBtn}
                      aria-pressed={previewMode === "spec"}
                      onClick={() => setPreviewMode("spec")}
                    >
                      Estructura
                    </button>
                  </div>
                )}
                {isPublished && app.url && (
                  <>
                    <Button
                      type="button"
                      variant="ghost"
                      size="sm"
                      onClick={() => setIframeKey((k) => k + 1)}
                    >
                      Recargar
                    </Button>
                    <Button
                      type="button"
                      variant="secondary"
                      size="sm"
                      onClick={() => void handleCopyUrl()}
                    >
                      {copied ? "Copiado" : "Copiar enlace"}
                    </Button>
                  </>
                )}
              </div>
            </div>

            {isPublished && app.url && previewMode === "live" ? (
              <div className={styles.embedViewport}>
                <iframe
                  key={iframeKey}
                  src={app.url}
                  title={`App ${app.name}`}
                  className={styles.embedIframe}
                  sandbox="allow-scripts allow-same-origin allow-forms"
                />
              </div>
            ) : (
              <div className={styles.embedSpecWrap}>
                {!isPublished && (
                  <div className={styles.draftCallout}>
                    <span>Esta app está en borrador. Publícala para abrirla en vivo y compartirla.</span>
                    <Button
                      type="button"
                      variant="primary"
                      size="sm"
                      loading={publishing}
                      loadingLabel="Publicando…"
                      onClick={() => onPublish(app)}
                    >
                      Publicar ahora
                    </Button>
                  </div>
                )}
                <SpecPreview spec={spec} />
              </div>
            )}
          </Card>

          {/* Natural-language editor with DiffPanel */}
          <Card
            surface="glass"
            padding="md"
            className={styles.editorCard}
            aria-labelledby="nl-edit-title"
          >
            <div className={styles.editorHeader}>
              <div>
                <h3 id="nl-edit-title" className={styles.sectionTitle}>
                  Edítala con lenguaje natural
                </h3>
                <p className={styles.sectionSubtitle}>
                  Describe el cambio que necesitas. Revisarás el diff exacto de la spec antes de aplicarlo.
                </p>
              </div>
              <Badge tone="neutral">
                v{app.version} → v{app.version + 1}
              </Badge>
            </div>

            <form className={styles.editForm} onSubmit={handleProposeEdit}>
              <Textarea
                ref={editInputRef}
                name="instruction"
                autoComplete="off"
                label="¿Qué quieres cambiar?"
                placeholder="Ej. Agrega campo de descuento por cliente o columna de notas…"
                value={instruction}
                onChange={(e) => setInstruction(e.target.value)}
                rows={2}
                disabled={proposing || applying}
              />

              <div className={styles.editSuggestions}>
                {EDIT_SUGGESTIONS.map((suggestion) => (
                  <button
                    key={suggestion}
                    type="button"
                    className={styles.suggestionChip}
                    disabled={proposing || applying}
                    onClick={() => setInstruction(suggestion)}
                  >
                    {suggestion}
                  </button>
                ))}
              </div>

              <div className={styles.editSubmitRow}>
                <Button
                  type="submit"
                  variant="primary"
                  size="sm"
                  loading={proposing}
                  loadingLabel="Preparando diff…"
                  disabled={proposing || applying || instruction.trim().length === 0}
                >
                  Proponer cambio
                </Button>
              </div>
            </form>

            {(proposing || applying) && (
              <div className={styles.agentBanner}>
                <AgentPresence
                  state="working"
                  label="Constructor"
                  detail={
                    applying
                      ? `Aplicando versión ${proposal?.toVersion ?? app.version + 1}…`
                      : "Generando el diff de la spec…"
                  }
                  size={24}
                />
              </div>
            )}

            {applyError && (
              <ErrorState
                title="No pudimos aplicar el cambio"
                message={applyError}
                compact
              />
            )}

            {appliedVersion !== null && !proposal && !applying && (
              <div
                className={styles.successBanner}
                data-testid="edit-applied-banner"
                data-applied
                aria-live="polite"
              >
                <span className={styles.successDot} aria-hidden="true" />
                <span>
                  Versión {appliedVersion} aplicada correctamente. Puedes comparar los cambios en el historial.
                </span>
              </div>
            )}

            {proposal && (
              <div className={styles.proposalBox} data-testid="edit-proposal-diff" data-proposal>
                <span className={styles.proposalSweep} data-sweep aria-hidden="true" />
                <div className={styles.proposalHeader}>
                  <div>
                    <strong className={styles.proposalTitle}>
                      Vista previa del cambio: v{proposal.fromVersion} → v{proposal.toVersion}
                    </strong>
                    <p className={styles.proposalSummary}>{proposal.summary}</p>
                  </div>
                  <div className={styles.proposalActions}>
                    <Button
                      type="button"
                      variant="primary"
                      size="sm"
                      loading={applying}
                      loadingLabel="Aplicando…"
                      onClick={() => void handleApplyProposal()}
                    >
                      Aplicar
                    </Button>
                    <Button
                      type="button"
                      variant="secondary"
                      size="sm"
                      disabled={applying}
                      onClick={handleDiscardProposal}
                    >
                      Descartar
                    </Button>
                  </div>
                </div>

                <DiffPanel
                  name={`${app.family}.yaml (v${proposal.fromVersion} → v${proposal.toVersion})`}
                  from={proposal.fromYaml}
                  to={proposal.toYaml}
                  language="yaml"
                  maxHeight={320}
                />
              </div>
            )}
          </Card>
        </div>

        {/* Right column: Versions + arbitrary diff + Honest comparison */}
        <aside className={styles.detailSideCol} data-reveal>
          <Card
            surface="glass"
            padding="md"
            className={styles.versionsCard}
            aria-labelledby="versions-title"
          >
            <div className={styles.versionsHeader}>
              <h3 id="versions-title" className={styles.sectionTitle}>
                Versiones ({versions.length})
              </h3>
              <span className={styles.sectionCount}>Actual: v{app.version}</span>
            </div>

            {versionsLoading ? (
              <div className={styles.versionsLoading}>
                <AgentPresence
                  state="working"
                  label="Constructor"
                  detail="Cargando historial de versiones…"
                  size={22}
                />
                <Skeleton variant="text" lines={3} />
              </div>
            ) : (
              <>
                {versionsError && versions.length === 0 && (
                  <ErrorState
                    message={versionsError}
                    onRetry={() => setVersionsNonce((n) => n + 1)}
                    compact
                  />
                )}

                <ol className={styles.versionList} aria-label="Lista de versiones">
                  {[...versions].reverse().map((ver) => (
                    <li
                      key={ver.version}
                      className={styles.versionItem}
                      data-testid={`version-item-${ver.version}`}
                      data-current={ver.version === app.version || undefined}
                    >
                      <div className={styles.versionRowTop}>
                        <span className={styles.versionTag}>v{ver.version}</span>
                        <Badge tone={ver.author === "builder" ? "info" : "neutral"} size="sm">
                          {ver.author === "builder" ? "Constructor" : "Usuario"}
                        </Badge>
                        <span className={styles.versionDate}>{formatDateTime(ver.created_at)}</span>
                      </div>
                      <p className={styles.versionSummary}>{ver.summary}</p>
                    </li>
                  ))}
                </ol>

                {versions.length >= 2 ? (
                  <div className={styles.versionDiffSection}>
                    <div className={styles.versionDiffControls}>
                      <label className={styles.versionSelectField}>
                        <span className={styles.versionSelectLabel}>Desde</span>
                        <select
                          name="from-version"
                          aria-label="Versión inicial"
                          className={styles.select}
                          value={fromVer}
                          onChange={(e) => {
                            const nextFrom = Number(e.target.value);
                            setFromVer(nextFrom);
                            if (nextFrom >= toVer) {
                              const higher = versions.find((v) => v.version > nextFrom);
                              if (higher) setToVer(higher.version);
                            }
                          }}
                        >
                          {versions.slice(0, -1).map((v) => (
                            <option key={v.version} value={v.version}>
                              v{v.version}
                            </option>
                          ))}
                        </select>
                      </label>

                      <span className={styles.compareArrow} aria-hidden="true">
                        →
                      </span>

                      <label className={styles.versionSelectField}>
                        <span className={styles.versionSelectLabel}>Hasta</span>
                        <select
                          name="to-version"
                          aria-label="Versión final"
                          className={styles.select}
                          value={toVer}
                          onChange={(e) => {
                            const nextTo = Number(e.target.value);
                            setToVer(nextTo);
                            if (nextTo <= fromVer) {
                              const lower = [...versions]
                                .reverse()
                                .find((v) => v.version < nextTo);
                              if (lower) setFromVer(lower.version);
                            }
                          }}
                        >
                          {versions.slice(1).map((v) => (
                            <option key={v.version} value={v.version}>
                              v{v.version}
                            </option>
                          ))}
                        </select>
                      </label>
                    </div>

                    {diffLoading ? (
                      <Skeleton variant="block" height={140} />
                    ) : diffError ? (
                      <ErrorState title="Diff no disponible" message={diffError} compact />
                    ) : parsedVersionDiff && activeDiff ? (
                      <DiffPanel
                        name={`${app.family}.yaml (v${activeDiff.from} → v${activeDiff.to})`}
                        from={parsedVersionDiff.from}
                        to={parsedVersionDiff.to}
                        language="yaml"
                        maxHeight={280}
                      />
                    ) : null}
                  </div>
                ) : (
                  <p className={styles.singleVersionNote}>
                    Esta app tiene solo la versión 1. Propón un cambio arriba para comparar versiones.
                  </p>
                )}
              </>
            )}
          </Card>

          <Card surface="glass" padding="md" aria-label="Comparativa honesta">
            <div className={styles.compareHeader}>
              <div className={styles.compareSaas}>
                <span className={styles.compareEyebrow}>Comparativa honesta</span>
                <strong className={styles.compareSaasName}>
                  {app.saas_replaced ?? activeCompare.saas} vs tu app
                </strong>
              </div>
              <div className={styles.comparePricing}>
                <span className={styles.compareOldPrice}>
                  <Money amount={app.saas_annual ?? activeCompare.saas_annual} size="sm" />
                  <span>/año</span>
                </span>
                <span className={styles.compareArrow} aria-hidden="true">
                  →
                </span>
                <span className={styles.compareNewPrice}>
                  <Money amount={activeCompare.app_annual} tone="savings" size="sm" />
                </span>
              </div>
            </div>

            <div className={styles.compareColumnsCompact}>
              <div className={styles.compareCol}>
                <h4 className={styles.compareColTitleCovers}>Cubre</h4>
                <ul className={styles.compareList}>
                  {activeCompare.covers.map((item) => (
                    <li key={item} className={styles.compareItem}>
                      <span className={styles.markCover} aria-hidden="true">
                        ✓
                      </span>
                      <span>{item}</span>
                    </li>
                  ))}
                </ul>
              </div>
              <div className={styles.compareCol}>
                <h4 className={styles.compareColTitleMissing}>No cubre</h4>
                <ul className={styles.compareList}>
                  {activeCompare.missing.map((item) => (
                    <li key={item} className={styles.compareItem}>
                      <span className={styles.markMissing} aria-hidden="true">
                        —
                      </span>
                      <span>{item}</span>
                    </li>
                  ))}
                </ul>
              </div>
            </div>
          </Card>
        </aside>
      </div>
    </section>
  );
}
