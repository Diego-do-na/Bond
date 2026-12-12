/**
 * LeakDrawer — Right-side evidence & action panel opened on `#/fugas/:id`.
 * Linear + Vercel v2.0 16px rounded charcoal panels with GSAP section choreography.
 *
 * Displays:
 * - Key leak figures (monthly, annual, ease, TraceLink evidence)
 * - Charge Timeline (`components/charts/Timeline`)
 * - 3-level Explain (`components/Explain`)
 * - Calibrated confidence with raw-vs-calibrated explanation
 * - Email preview with local profile fields (name, email, last 4) + Enviar
 *   (2-step `confirm_token` v1 flow) or Descartar
 * - Formal PROFECO / bank claim downloadable document when applicable (dry only)
 * - State transition controls (ignorar, marcar resuelta, reactivar)
 */
import { useEffect, useMemo, useRef, useState } from "react";
import { useGSAP } from "@gsap/react";
import gsap from "gsap";
import type { LeakStatus, LeakV2 } from "../../api/v2";
import { AgentPresence } from "../../components/AgentPresence";
import { Timeline } from "../../components/charts";
import { Explain, TraceLink } from "../../components/Explain";
import {
  Badge,
  Button,
  Drawer,
  ErrorState,
  Input,
  Money,
  Progress,
  Skeleton,
  Tag,
} from "../../components/ui";
import {
  buildEmailDraft,
  buildFormalClaim,
  downloadTextFile,
  makeLocalConfirmToken,
  type UserEmailProfile,
} from "./leakDocuments";
import {
  buildCalibrationExplanation,
  EASE_HINTS,
  EASE_LABELS,
  extractActionId,
  formatIsoDateShort,
  STATUS_LABELS,
  STATUS_TONES,
} from "./leakMeta";
import styles from "./FugasScreen.module.css";

export interface LeakDrawerProps {
  open: boolean;
  leak: LeakV2 | null;
  loading: boolean;
  error: { message: string; code?: string } | null;
  profile: UserEmailProfile;
  onProfileChange: (next: UserEmailProfile) => void;
  onClose: () => void;
  onRetry: () => void;
  onSendEmail: (
    leak: LeakV2,
    payload: {
      token: string;
      actionId: string | null;
      to: string;
      subject: string;
      profile: UserEmailProfile;
    }
  ) => Promise<void>;
  onChangeStatus: (leak: LeakV2, nextStatus: LeakStatus) => Promise<void>;
  onNotify: (toast: {
    title: string;
    description?: string;
    tone?: "info" | "savings" | "attention" | "danger";
  }) => void;
}

export function LeakDrawer({
  open,
  leak,
  loading,
  error,
  profile,
  onProfileChange,
  onClose,
  onRetry,
  onSendEmail,
  onChangeStatus,
  onNotify,
}: LeakDrawerProps) {
  const stackRef = useRef<HTMLDivElement>(null);
  const [confirmOpen, setConfirmOpen] = useState(false);
  const [busyAction, setBusyAction] = useState<string | null>(null);
  const [actionError, setActionError] = useState<string | null>(null);

  // Reset confirmation and transient errors whenever switching leaks or closing.
  useEffect(() => {
    setConfirmOpen(false);
    setActionError(null);
    setBusyAction(null);
  }, [leak?.id, open]);

  // Choreographed GSAP entrance for drawer sections (respects prefers-reduced-motion)
  useGSAP(
    () => {
      const root = stackRef.current;
      if (
        !open ||
        !leak ||
        !root ||
        typeof window === "undefined" ||
        typeof window.matchMedia !== "function"
      ) {
        return;
      }
      const mm = gsap.matchMedia();
      mm.add("(prefers-reduced-motion: no-preference)", () => {
        const sections = root.querySelectorAll("[data-drawer-reveal]");
        if (sections.length > 0) {
          gsap.from(sections, {
            opacity: 0,
            y: 10,
            duration: 0.36,
            stagger: 0.045,
            ease: "power3.out",
            clearProps: "transform,opacity",
          });
        }
      });
      return () => mm.revert();
    },
    { scope: stackRef, dependencies: [open, leak?.id] }
  );

  const calibration = useMemo(
    () => (leak ? buildCalibrationExplanation(leak) : null),
    [leak]
  );

  const emailDraft = useMemo(
    () => (leak ? buildEmailDraft(leak, profile) : null),
    [leak, profile]
  );

  const formalClaim = useMemo(
    () => (leak ? buildFormalClaim(leak, profile) : null),
    [leak, profile]
  );

  const timelineItems = useMemo(
    () =>
      leak
        ? leak.timeline.map((point) => ({
            date: point.date,
            label: `${leak.merchant} · ${point.tx_id}`,
            amount: Number(point.amount),
            leak: true,
          }))
        : [],
    [leak]
  );

  const confirmToken = useMemo(
    () => (leak ? makeLocalConfirmToken(leak.id) : ""),
    [leak]
  );

  const v1ActionId = useMemo(() => (leak ? extractActionId(leak) : null), [leak]);

  const handleConfirmSend = async () => {
    if (!leak || !emailDraft) return;
    setBusyAction("send");
    setActionError(null);
    try {
      await onSendEmail(leak, {
        token: confirmToken,
        actionId: v1ActionId,
        to: emailDraft.to,
        subject: emailDraft.subject,
        profile,
      });
      setConfirmOpen(false);
    } catch (err) {
      setActionError(
        err instanceof Error
          ? err.message
          : "No pudimos enviar el correo. Inténtalo de nuevo."
      );
    } finally {
      setBusyAction(null);
    }
  };

  const handleStatusChange = async (nextStatus: LeakStatus) => {
    if (!leak) return;
    setBusyAction(nextStatus);
    setActionError(null);
    try {
      await onChangeStatus(leak, nextStatus);
      setConfirmOpen(false);
    } catch (err) {
      setActionError(
        err instanceof Error
          ? err.message
          : "No pudimos actualizar el estado de esta fuga."
      );
    } finally {
      setBusyAction(null);
    }
  };

  const handleDownloadClaim = () => {
    if (!formalClaim) return;
    downloadTextFile(formalClaim.filename, formalClaim.content);
    onNotify({
      tone: "savings",
      title: "Reclamo formal descargado",
      description: `Se guardó ${formalClaim.filename} en tu compu (borrador local).`,
    });
  };

  const handleCopyClaim = async () => {
    if (!formalClaim) return;
    try {
      await navigator.clipboard?.writeText(formalClaim.content);
      onNotify({
        tone: "info",
        title: "Texto copiado",
        description: "Puedes pegarlo en el portal de tu banco o Concilianet.",
      });
    } catch {
      onNotify({
        tone: "attention",
        title: "No se pudo copiar al portapapeles",
        description: "Usa el botón Descargar documento para guardar el archivo.",
      });
    }
  };

  const isPending = leak?.status === "detected" || leak?.status === "proposed";
  const isSent = leak?.status === "sent";
  const isResolved = leak?.status === "resolved";
  const isVerified = leak?.status === "resolved_verified";
  const isIgnored = leak?.status === "ignored";

  const drawerTitle = leak ? (
    <span className={styles.drawerTitleRow}>
      <span>{leak.merchant}</span>
      <span className={styles.drawerId} translate="no">
        {leak.id}
      </span>
    </span>
  ) : loading ? (
    "Cargando fuga…"
  ) : (
    "Detalle de fuga"
  );

  const drawerSubtitle = leak ? (
    <span className={styles.drawerSubRow}>
      <Badge kind={leak.kind} size="sm" dot />
      <Tag tone={STATUS_TONES[leak.status]} size="sm">
        {STATUS_LABELS[leak.status]}
      </Tag>
      <span className={styles.drawerMetaDate}>
        Actualizada: {formatIsoDateShort(leak.status_changed_at)}
      </span>
    </span>
  ) : undefined;

  const drawerFooter = leak ? (
    <div className={styles.drawerFooterBar}>
      {isVerified ? (
        <p className={styles.verifiedNote}>
          Ahorro verificado con un estado de cuenta posterior. Este estado es definitivo.
        </p>
      ) : isIgnored ? (
        <Button
          variant="secondary"
          size="sm"
          loading={busyAction === "detected"}
          loadingLabel="Reactivando…"
          disabled={busyAction !== null}
          onClick={() => void handleStatusChange("detected")}
        >
          Reactivar fuga
        </Button>
      ) : (
        <>
          {!isResolved && (
            <Button
              variant="primary"
              size="sm"
              loading={busyAction === "resolved"}
              loadingLabel="Guardando…"
              disabled={busyAction !== null}
              onClick={() => void handleStatusChange("resolved")}
            >
              Marcar resuelta
            </Button>
          )}
          <Button
            variant="ghost"
            size="sm"
            loading={busyAction === "ignored"}
            loadingLabel="Ignorando…"
            disabled={busyAction !== null}
            onClick={() => void handleStatusChange("ignored")}
          >
            Ignorar fuga
          </Button>
          {isResolved && (
            <span className={styles.pendingVerifyNote}>
              En espera del siguiente estado de cuenta para verificar el ahorro.
            </span>
          )}
        </>
      )}
    </div>
  ) : undefined;

  return (
    <Drawer
      open={open}
      onClose={onClose}
      title={drawerTitle}
      subtitle={drawerSubtitle}
      footer={drawerFooter}
      size="full"
      closeLabel="Cerrar detalle de fuga"
    >
      {loading && !leak && (
        <div className={styles.drawerLoading}>
          <AgentPresence
            state="working"
            size={24}
            label="Auditor cargando evidencia…"
            detail="Recuperando cargos, explicación y confianza calibrada."
          />
          <Skeleton variant="block" height={72} />
          <Skeleton variant="text" lines={4} />
        </div>
      )}

      {error && !leak && (
        <ErrorState
          title="No pudimos abrir esta fuga"
          message={error.message}
          code={error.code}
          onRetry={onRetry}
        />
      )}

      {leak && calibration && emailDraft && (
        <div ref={stackRef} className={styles.drawerStack}>
          {actionError && (
            <div aria-live="polite">
              <ErrorState
                compact
                title="No se completó la acción"
                message={actionError}
              />
            </div>
          )}

          {/* Summary & amounts */}
          <section
            className={styles.drawerSection}
            aria-label="Resumen de la fuga"
            data-drawer-reveal
          >
            <p className={styles.drawerSummary}>{leak.summary}</p>
            <div className={styles.drawerMetrics}>
              <div className={styles.metricCell}>
                <span className={styles.metricLabel}>Al mes</span>
                <Money amount={leak.monthly_amount} size="lg" />
              </div>
              <div className={styles.metricCell}>
                <span className={styles.metricLabel}>Al año</span>
                <Money amount={leak.annual_amount} size="lg" tone="attention" />
              </div>
              <div className={styles.metricCell}>
                <span className={styles.metricLabel}>Facilidad</span>
                <span className={styles.metricText}>
                  {EASE_LABELS[leak.ease]} ({leak.ease}/3)
                </span>
                <span className={styles.metricSub}>{EASE_HINTS[leak.ease]}</span>
              </div>
              <div className={styles.metricCell}>
                <span className={styles.metricLabel}>Movimientos</span>
                <TraceLink txRefs={leak.evidence} title="Movimientos de evidencia">
                  <span className={styles.metricText}>{leak.evidence.length} cargos</span>
                </TraceLink>
              </div>
            </div>
          </section>

          {/* Timeline of charges */}
          <section
            className={styles.drawerSection}
            aria-labelledby="fuga-timeline-heading"
            data-drawer-reveal
          >
            <h3 id="fuga-timeline-heading" className={styles.sectionHeading}>
              Línea de tiempo de cargos
            </h3>
            <div className={styles.timelineCard}>
              <Timeline
                items={timelineItems}
                title={`Historial de cargos de ${leak.merchant}`}
                emptyText="Sin cargos registrados en la línea de tiempo."
              />
            </div>
          </section>

          {/* 3-level Explain */}
          <section
            className={styles.drawerSection}
            aria-label="Explicación del agente"
            data-drawer-reveal
          >
            <Explain
              explain={leak.explain}
              label="¿Cómo lo detectó Bond?"
              compact
            />
          </section>

          {/* Calibrated confidence */}
          <section
            className={styles.drawerSection}
            aria-labelledby="fuga-confidence-heading"
            data-drawer-reveal
          >
            <div className={styles.confidenceHeader}>
              <h3 id="fuga-confidence-heading" className={styles.sectionHeading}>
                Confianza calibrada
              </h3>
              <span className={styles.confidenceRaw}>
                Detector: {calibration.rawPct}% · Calibrada: {calibration.calibratedPct}%
              </span>
            </div>
            <div className={styles.confidenceCard}>
              <Progress
                value={calibration.calibratedPct}
                label="Probabilidad calibrada"
                showValue
                tone={
                  calibration.calibratedPct >= 80
                    ? "savings"
                    : calibration.calibratedPct >= 60
                      ? "attention"
                      : "danger"
                }
                size="md"
              />
              <p className={styles.confidenceSummary}>{calibration.summary}</p>
              <p className={styles.confidenceDetail}>{calibration.detail}</p>
            </div>
          </section>

          {/* Email preview & profile */}
          {!isVerified && !isIgnored && (
            <section
              className={styles.drawerSection}
              aria-labelledby="fuga-email-heading"
              data-drawer-reveal
            >
              <div className={styles.sectionHeaderRow}>
                <h3 id="fuga-email-heading" className={styles.sectionHeading}>
                  Vista previa del correo
                </h3>
                <Tag tone="info" size="sm">
                  {emailDraft.kindLabel}
                </Tag>
              </div>

              {isSent && (
                <div className={styles.sentBanner}>
                  <AgentPresence
                    state="done"
                    size={18}
                    label="Correo enviado"
                    detail="Espera la confirmación del comercio o marca la fuga como resuelta."
                  />
                </div>
              )}

              <div className={styles.profileGrid}>
                <Input
                  name="user_name"
                  autoComplete="name"
                  label="Tu nombre"
                  placeholder="Ej. Ana López…"
                  value={profile.name}
                  disabled={isSent}
                  onChange={(e) =>
                    onProfileChange({ ...profile, name: e.currentTarget.value })
                  }
                />
                <Input
                  name="user_email"
                  autoComplete="email"
                  spellCheck={false}
                  label="Tu correo"
                  type="email"
                  placeholder="ana@ejemplo.com…"
                  value={profile.email}
                  disabled={isSent}
                  onChange={(e) =>
                    onProfileChange({ ...profile, email: e.currentTarget.value })
                  }
                />
                <Input
                  name="card_last4"
                  autoComplete="off"
                  spellCheck={false}
                  label="Últimos 4 dígitos"
                  mono
                  inputMode="numeric"
                  maxLength={4}
                  placeholder="4821…"
                  value={profile.last4}
                  disabled={isSent}
                  onChange={(e) =>
                    onProfileChange({
                      ...profile,
                      last4: e.currentTarget.value.replace(/\D/g, "").slice(0, 4),
                    })
                  }
                />
              </div>

              <div className={styles.emailBox} aria-label="Borrador de correo">
                <div className={styles.emailMetaRow}>
                  <span className={styles.emailMetaKey}>Para</span>
                  <span className={styles.emailMetaVal}>{emailDraft.to}</span>
                </div>
                <div className={styles.emailMetaRow}>
                  <span className={styles.emailMetaKey}>Asunto</span>
                  <span className={styles.emailMetaVal}>{emailDraft.subject}</span>
                </div>
                <pre className={styles.emailBody}>{emailDraft.body}</pre>
              </div>

              {isPending && (
                <div className={styles.emailActionsWrap} aria-live="polite">
                  {emailDraft.missingFields.length > 0 && (
                    <p className={styles.profileHint}>
                      Opcional para personalizar: completa {emailDraft.missingFields.join(", ")}.
                    </p>
                  )}

                  {!confirmOpen ? (
                    <div className={styles.emailActions}>
                      <Button
                        variant="primary"
                        size="sm"
                        disabled={busyAction !== null}
                        onClick={() => setConfirmOpen(true)}
                      >
                        Enviar correo
                      </Button>
                      <Button
                        variant="danger"
                        size="sm"
                        loading={busyAction === "ignored"}
                        loadingLabel="Descartando…"
                        disabled={busyAction !== null}
                        onClick={() => void handleStatusChange("ignored")}
                      >
                        Descartar
                      </Button>
                    </div>
                  ) : (
                    <div
                      className={styles.confirmBox}
                      role="region"
                      aria-label="Confirmación de envío"
                    >
                      <div className={styles.confirmText}>
                        <strong>Confirmar envío con token de seguridad</strong>
                        <p>
                          Nada se envía sin tu aprobación. Se enviará a{" "}
                          <code translate="no">{emailDraft.to}</code> con{" "}
                          <code translate="no">confirm_token: {confirmToken}</code>.
                        </p>
                      </div>
                      <div className={styles.emailActions}>
                        <Button
                          variant="primary"
                          size="sm"
                          loading={busyAction === "send"}
                          loadingLabel="Enviando…"
                          disabled={busyAction !== null}
                          onClick={() => void handleConfirmSend()}
                        >
                          Confirmar envío
                        </Button>
                        <Button
                          variant="secondary"
                          size="sm"
                          disabled={busyAction !== null}
                          onClick={() => setConfirmOpen(false)}
                        >
                          Cancelar
                        </Button>
                      </div>
                    </div>
                  )}
                </div>
              )}
            </section>
          )}

          {/* Formal PROFECO / Bank claim (when applicable) */}
          {formalClaim && (
            <section
              className={styles.drawerSection}
              aria-labelledby="fuga-claim-heading"
              data-drawer-reveal
            >
              <div className={styles.sectionHeaderRow}>
                <h3 id="fuga-claim-heading" className={styles.sectionHeading}>
                  {formalClaim.title}
                </h3>
                <Tag tone="attention" size="sm">
                  Solo borrador local (dry)
                </Tag>
              </div>
              <div className={styles.claimCard}>
                <p className={styles.claimSubtitle}>{formalClaim.subtitle}</p>
                <p className={styles.claimLegal}>{formalClaim.legalNote}</p>
                <p className={styles.claimDryNote}>
                  Bond nunca envía reclamos formales automáticamente. Descarga el escrito y preséntalo directamente.
                </p>
                <details className={styles.claimDetails}>
                  <summary>Ver documento ({formalClaim.filename})</summary>
                  <pre className={styles.claimBody}>{formalClaim.content}</pre>
                </details>
                <div className={styles.emailActions}>
                  <Button variant="secondary" size="sm" onClick={handleDownloadClaim}>
                    Descargar documento
                  </Button>
                  <Button
                    variant="ghost"
                    size="sm"
                    onClick={() => void handleCopyClaim()}
                  >
                    Copiar texto
                  </Button>
                </div>
              </div>
            </section>
          )}
        </div>
      )}
    </Drawer>
  );
}
