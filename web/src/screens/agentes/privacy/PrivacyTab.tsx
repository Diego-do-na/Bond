/**
 * PrivacyTab — Permissions & Privacy screen under Agentes:
 * - Read-only agent × permission matrix (5 permissions)
 * - Outbound monitor with large "Datos personales que salieron de tu compu: 0" counter & sends table
 * - 3-line before/after redaction sample with a GSAP sweep (RedactionPreview)
 * - Airplane mode Toggle
 * - "Borrar todo" with written BORRAR confirmation and deletion receipt
 * - Client-side Markdown privacy report export (.md)
 */
import { useCallback, useEffect, useId, useMemo, useRef, useState, type ReactNode } from "react";
import { useGSAP } from "@gsap/react";
import gsap from "gsap";
import {
  api,
  type AgentInfo,
  type BondV2Client,
  type DataDeleted,
  type OutboundEntry,
  type PrivacySummary,
} from "../../../api/v2";
import { AgentPresence } from "../../../components/AgentPresence";
import {
  Badge,
  Button,
  EmptyState,
  ErrorState,
  Input,
  Skeleton,
  Table,
  Toast,
  ToastStack,
  Toggle,
  type TableColumn,
} from "../../../components/ui";
import { navigate } from "../../../router";
import {
  buildPermissionMatrix,
  buildPrivacyReportMarkdown,
  DELETED_TABLE_LABELS,
  downloadMarkdownFile,
  formatAgentName,
  formatDateTime,
  formatDestination,
  formatInt,
  PERMISSION_LABELS,
  REDACTION_LABELS,
  type PermissionAccess,
  type PermissionMatrixRow,
} from "./privacyHelpers";
import { canAnimate, RedactionPreview } from "./RedactionPreview";
import styles from "./PrivacyTab.module.css";

export interface PrivacyTabProps {
  /** Optional API client override for deterministic tests. */
  client?: BondV2Client;
  /** Optional download override for tests. */
  onDownloadReport?: (filename: string, content: string) => void;
}

interface ToastState {
  title: string;
  description?: string;
  tone: "info" | "savings" | "attention" | "danger";
}

interface DeleteReceipt {
  at: string;
  deleted: Record<string, number>;
  total: number;
}

function permissionClass(access: PermissionAccess): string {
  switch (access) {
    case "allowed":
      return styles.permAllowed;
    case "confirm":
      return styles.permConfirm;
    case "redacted":
      return styles.permRedacted;
    case "blocked":
      return styles.permBlocked;
    case "local_only":
      return styles.permLocal;
    case "denied":
      return styles.permDenied;
  }
}

function permissionSymbol(access: PermissionAccess): string {
  switch (access) {
    case "allowed":
      return "✓";
    case "confirm":
      return "✓";
    case "redacted":
      return "◐";
    case "blocked":
      return "⊘";
    case "local_only":
      return "○";
    case "denied":
      return "—";
  }
}

function renderPermissionCell(access: PermissionAccess) {
  return (
    <span className={`${styles.permCell} ${permissionClass(access)}`} data-access={access}>
      <span aria-hidden="true">{permissionSymbol(access)}</span>
      <span>{PERMISSION_LABELS[access]}</span>
    </span>
  );
}

interface PanelProps {
  title: string;
  subtitle: string;
  action?: ReactNode;
  tone?: "danger";
  children: ReactNode;
}

function Panel({ title, subtitle, action, tone, children }: PanelProps) {
  const titleId = useId();
  return (
    <section
      className={`${styles.panel} ${tone === "danger" ? styles.panelDanger : ""}`}
      aria-labelledby={titleId}
      data-reveal
    >
      <header className={styles.panelHeader}>
        <div className={styles.panelHeading}>
          <h2 id={titleId} className={styles.panelTitle}>
            {title}
          </h2>
          <p className={styles.panelSubtitle}>{subtitle}</p>
        </div>
        {action}
      </header>
      {children}
    </section>
  );
}

function Stat({ label, value, hint }: { label: string; value: string; hint: string }) {
  return (
    <div className={styles.stat}>
      <dt className={styles.statLabel}>{label}</dt>
      <dd className={styles.statValue}>{value}</dd>
      <dd className={styles.statHint}>{hint}</dd>
    </div>
  );
}

export function PrivacyTab({
  client = api,
  onDownloadReport = downloadMarkdownFile,
}: PrivacyTabProps) {
  const [summary, setSummary] = useState<PrivacySummary | null>(null);
  const [outbound, setOutbound] = useState<OutboundEntry[]>([]);
  const [agents, setAgents] = useState<AgentInfo[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const [togglingAirplane, setTogglingAirplane] = useState(false);
  const [showDeleteForm, setShowDeleteForm] = useState(false);
  const [confirmWord, setConfirmWord] = useState("");
  const [deleting, setDeleting] = useState(false);
  const [deleteError, setDeleteError] = useState<string | null>(null);
  const [deleteReceipt, setDeleteReceipt] = useState<DeleteReceipt | null>(null);
  const [toast, setToast] = useState<ToastState | null>(null);

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const [summaryRes, outboundRes, agentsRes] = await Promise.all([
        client.privacySummary(),
        client.privacyOutbound(100),
        client.listAgents(),
      ]);
      setSummary(summaryRes);
      setOutbound(outboundRes.items);
      setAgents(agentsRes.items);
    } catch (err) {
      setError(
        err instanceof Error
          ? err.message
          : "No pudimos cargar el estado de permisos y privacidad."
      );
    } finally {
      setLoading(false);
    }
  }, [client]);

  useEffect(() => {
    void load();
  }, [load]);

  const matrixRows = useMemo(
    () => (summary ? buildPermissionMatrix(agents, summary) : []),
    [agents, summary]
  );

  const sampleLines = useMemo(() => summary?.sample.slice(0, 3) ?? [], [summary]);

  const rootRef = useRef<HTMLDivElement>(null);
  const ready = summary !== null && !error;

  // One-time entrance choreography once data is on screen.
  useGSAP(
    () => {
      if (!ready || !canAnimate()) return;
      const mm = gsap.matchMedia();
      mm.add("(prefers-reduced-motion: no-preference)", () => {
        gsap.from("[data-reveal]", {
          opacity: 0,
          y: 16,
          duration: 0.5,
          ease: "power3.out",
          stagger: 0.07,
          clearProps: "opacity,transform",
        });
        gsap.from("[data-counter]", {
          opacity: 0,
          scale: 0.8,
          transformOrigin: "left bottom",
          duration: 0.7,
          delay: 0.1,
          ease: "power4.out",
          clearProps: "opacity,transform",
        });
      });
      return () => mm.revert();
    },
    { scope: rootRef, dependencies: [ready] }
  );

  const handleToggleAirplane = async (next: boolean) => {
    setTogglingAirplane(true);
    try {
      const res = await client.setAirplane(next);
      setSummary((prev) =>
        prev ? { ...prev, airplane: res.airplane, mode: res.mode } : prev
      );
      setToast({
        tone: res.airplane ? "attention" : "savings",
        title: res.airplane ? "Modo avión activado" : "Modo avión desactivado",
        description: res.airplane
          ? "Se bloquearon las salidas a la nube. Todo corre en tu compu."
          : `Bond sigue operando en modo ${res.mode} con tachado automático.`,
      });
    } catch (err) {
      setToast({
        tone: "danger",
        title: "No pudimos cambiar el modo avión",
        description: err instanceof Error ? err.message : "Intenta de nuevo.",
      });
    } finally {
      setTogglingAirplane(false);
    }
  };

  const handleExportReport = () => {
    if (!summary) return;
    const now = new Date();
    const dateStamp = now.toISOString().slice(0, 10);
    const filename = `bond-reporte-privacidad-${dateStamp}.md`;
    const md = buildPrivacyReportMarkdown(summary, outbound, agents, now);
    onDownloadReport(filename, md);
    setToast({
      tone: "savings",
      title: "Reporte de privacidad descargado",
      description: `Se generó ${filename} en tu compu.`,
    });
  };

  const handleDeleteAll = async () => {
    if (confirmWord.trim() !== "BORRAR") {
      setDeleteError("Escribe BORRAR en mayúsculas para confirmar.");
      return;
    }
    setDeleting(true);
    setDeleteError(null);
    try {
      const res: DataDeleted = await client.deleteAllData();
      const total = Object.values(res.deleted).reduce((acc, n) => acc + n, 0);
      setDeleteReceipt({
        at: new Date().toISOString(),
        deleted: res.deleted,
        total,
      });
      setShowDeleteForm(false);
      setConfirmWord("");
      setOutbound([]);
      setSummary((prev) =>
        prev
          ? {
              ...prev,
              stored_runs: 0,
              stored_transactions: 0,
              outbound_count: 0,
              outbound_chars: 0,
              last_outbound_at: null,
              redacted_total: 0,
              redacted: { names: 0, clabes: 0, cards: 0, emails: 0, phones: 0, rfcs: 0 },
              sample: [],
            }
          : prev
      );
      setToast({
        tone: "savings",
        title: "Datos locales borrados",
        description: `Se eliminaron ${formatInt(total)} registros de tu compu.`,
      });
    } catch (err) {
      setDeleteError(
        err instanceof Error ? err.message : "No pudimos borrar los datos locales."
      );
    } finally {
      setDeleting(false);
    }
  };

  const matrixColumns: readonly TableColumn<PermissionMatrixRow>[] = useMemo(
    () => [
      {
        key: "agentName",
        label: "Agente",
        render: (row) => (
          <span className={styles.agentCell}>
            <span className={styles.agentName}>{row.agentName}</span>
            {!row.builtin && (
              <Badge tone="info" size="sm">
                Propio
              </Badge>
            )}
          </span>
        ),
      },
      {
        key: "readTransactions",
        label: "Leer movimientos",
        render: (row) => renderPermissionCell(row.readTransactions),
      },
      {
        key: "readLeaks",
        label: "Leer fugas",
        render: (row) => renderPermissionCell(row.readLeaks),
      },
      {
        key: "proposeActions",
        label: "Proponer acciones",
        render: (row) => renderPermissionCell(row.proposeActions),
      },
      {
        key: "sendWithConfirmation",
        label: "Enviar con confirmación",
        render: (row) => renderPermissionCell(row.sendWithConfirmation),
      },
      {
        key: "cloudExit",
        label: "Salir a la nube",
        render: (row) => renderPermissionCell(row.cloudExit),
      },
    ],
    []
  );

  const outboundColumns: readonly TableColumn<OutboundEntry>[] = useMemo(
    () => [
      {
        key: "ts",
        label: "Fecha",
        mono: true,
        sortable: true,
        render: (row) => formatDateTime(row.ts),
      },
      {
        key: "agent",
        label: "Agente",
        sortable: true,
        render: (row) => formatAgentName(row.agent, agents),
      },
      {
        key: "destination",
        label: "Destino",
        sortable: true,
        render: (row) => (
          <Badge tone={row.destination === "claude" ? "info" : "neutral"} size="sm">
            {formatDestination(row.destination)}
          </Badge>
        ),
      },
      {
        key: "chars",
        label: "Caracteres",
        align: "right",
        mono: true,
        sortable: true,
        render: (row) => formatInt(row.chars),
      },
      {
        key: "preview",
        label: "Vista previa tachada",
        render: (row) => <span className={styles.previewText}>{row.preview}</span>,
      },
    ],
    [agents]
  );

  // 1. Loading state (with AgentPresence)
  if (loading && !summary) {
    return (
      <div className={styles.loadingWrap} data-tab="permisos" data-state="loading">
        <AgentPresence
          state="working"
          label="Privacidad"
          detail="Verificando permisos, tachado y monitor de salida…"
        />
        <div className={styles.loadingGrid}>
          <Skeleton variant="block" height={340} />
          <Skeleton variant="block" height={340} />
        </div>
        <Skeleton variant="row" lines={5} />
      </div>
    );
  }

  // 2. Error state (with retry)
  if (error || !summary) {
    return (
      <div className={styles.root} data-tab="permisos" data-state="error">
        <ErrorState
          title="No pudimos cargar permisos y privacidad"
          message={error ?? "Respuesta vacía del servidor local."}
          onRetry={() => void load()}
          retrying={loading}
        />
      </div>
    );
  }

  const isWorkspaceEmpty =
    summary.stored_runs === 0 &&
    summary.stored_transactions === 0 &&
    outbound.length === 0;

  return (
    <div ref={rootRef} className={styles.root} data-tab="permisos" data-state="ready">
      {/* Top status bar & export action */}
      <div className={styles.topBar}>
        <div className={styles.statusPills}>
          <Badge tone={summary.airplane ? "attention" : "savings"} dot>
            {summary.airplane
              ? "Modo avión activo"
              : summary.mode === "live"
                ? "Modo live (tachado obligatorio)"
                : "Modo local (dry)"}
          </Badge>
          <Badge tone="neutral">
            {formatInt(summary.stored_runs)} corridas ·{" "}
            {formatInt(summary.stored_transactions)} movimientos en tu compu
          </Badge>
        </div>
        <div className={styles.topActions}>
          <Button variant="secondary" size="sm" onClick={handleExportReport}>
            Exportar reporte de privacidad (.md)
          </Button>
        </div>
      </div>

      {/* Airplane mode active banner */}
      {summary.airplane && (
        <div
          className={styles.airplaneBanner}
          role="region"
          aria-label="Modo avión activo"
          data-airplane-banner="true"
        >
          <div className={styles.airplaneBannerText}>
            <span className={styles.airplaneTitle}>
              Modo avión activo: nada sale de tu compu
            </span>
            <span className={styles.airplaneDesc}>
              Las llamadas a la nube están bloqueadas. Bond trabaja solo en local (modo{" "}
              {summary.mode}
              {summary.local_model_available && summary.local_model
                ? ` con ${summary.local_model}`
                : ""}
              ).
            </span>
          </div>
          <Badge tone="attention">Salida bloqueada</Badge>
        </div>
      )}

      {/* Hero: PII counter + Airplane toggle */}
      <div className={styles.heroGrid}>
        <section className={styles.hero} aria-labelledby="privacy-counter" data-reveal>
          <span className={styles.counterBig} aria-hidden="true" data-counter>
            0
          </span>
          <h2 id="privacy-counter" className={styles.counterLabel}>
            Datos personales que salieron de tu compu: 0
          </h2>
          <p className={styles.counterNote}>
            Todo texto libre pasa por el tachado local antes de cualquier envío. Nombres,
            CLABEs, tarjetas, correos, teléfonos y RFCs se tachan antes de salir.
          </p>
          <ul className={styles.redactedStrip} aria-label="Desglose de datos tachados">
            {(Object.keys(REDACTION_LABELS) as Array<keyof PrivacySummary["redacted"]>).map(
              (key) => (
                <li key={key} className={styles.redactedItem}>
                  <span>{REDACTION_LABELS[key]}</span>
                  <strong>{formatInt(summary.redacted[key])}</strong>
                </li>
              )
            )}
          </ul>
        </section>

        <Panel title="Control de red" subtitle="Corta cualquier salida externa al instante.">
          <div className={styles.airplaneBox}>
            <Toggle
              label="Modo avión"
              description="Fuerza ejecución 100 % local (dry u Ollama) aunque tengas clave configurada."
              checked={summary.airplane}
              onChange={(checked) => void handleToggleAirplane(checked)}
              disabled={togglingAirplane}
            />
            <dl className={styles.localMeta}>
              <div className={styles.localMetaRow}>
                <dt>Modo activo</dt>
                <dd className={styles.mono}>{summary.mode}</dd>
              </div>
              <div className={styles.localMetaRow}>
                <dt>Modelo local</dt>
                <dd className={styles.mono}>
                  <span translate="no">{summary.local_model ?? "Sin configurar"}</span> ·{" "}
                  {summary.local_model_available ? "disponible" : "no disponible"}
                </dd>
              </div>
            </dl>
          </div>
        </Panel>
      </div>

      {/* Summary figures */}
      <dl className={styles.statStrip} data-reveal>
        <Stat
          label="Datos tachados"
          value={formatInt(summary.redacted_total)}
          hint="En tu compu"
        />
        <Stat
          label="Envíos tachados"
          value={formatInt(summary.outbound_count)}
          hint={summary.airplane ? "Nuevos bloqueados" : "Todos verificados"}
        />
        <Stat
          label="Caracteres enviados"
          value={formatInt(summary.outbound_chars)}
          hint="Solo agregados y texto tachado"
        />
        <Stat
          label="Último envío"
          value={summary.last_outbound_at ? formatDateTime(summary.last_outbound_at) : "Nunca"}
          hint={summary.airplane ? "Modo avión activo" : "Bitácora local"}
        />
      </dl>

      {/* Useful empty state when workspace has no data yet (or was just wiped) */}
      {isWorkspaceEmpty && (
        <EmptyState
          compact
          title="Tu equipo está limpio y sin movimientos cargados"
          description="Cuando subas un estado de cuenta, Bond tachará tus datos personales en local y aquí verás el detalle."
          action={
            <Button
              variant="primary"
              size="sm"
              onClick={() => navigate({ section: "dinero", tab: "fuentes" })}
            >
              Subir estado de cuenta
            </Button>
          }
        />
      )}

      {/* Read-only Agent × Permission matrix */}
      <Panel
        title="Matriz de permisos por agente"
        subtitle="Permisos fijos de solo lectura. Ningún agente envía nada sin tu confirmación."
        action={<Badge tone="neutral">Solo lectura</Badge>}
      >
        <ul className={styles.permCards}>
          {matrixRows.map((row) => {
            const items: [string, PermissionAccess][] = [
              ["Lee tus movimientos", row.readTransactions],
              ["Lee tus fugas", row.readLeaks],
              ["Propone acciones", row.proposeActions],
              ["Envía (con tu confirmación)", row.sendWithConfirmation],
              ["Sale a la nube", row.cloudExit],
            ];
            const can = items.filter(([, a]) => a !== "denied" && a !== "blocked");
            return (
              <li key={row.agentId} className={styles.permCard}>
                <span className={styles.permName}>
                  {row.agentName}
                  {!row.builtin && <Badge tone="neutral" size="sm">Propio</Badge>}
                </span>
                <span className={styles.permSummary}>
                  Puede {can.length} de {items.length} cosas
                </span>
                <ul className={styles.permList}>
                  {items.map(([label, access]) => (
                    <li key={label} data-access={access}>
                      <span aria-hidden="true">{access === "denied" || access === "blocked" ? "🔒" : "✓"}</span>
                      <span>{label}</span>
                      {access !== "allowed" && access !== "denied" && (
                        <em>{PERMISSION_LABELS[access]}</em>
                      )}
                    </li>
                  ))}
                </ul>
              </li>
            );
          })}
        </ul>
        <details className={styles.permTable}>
          <summary>Ver como tabla</summary>
          <Table
            className={styles.flushTable}
            columns={matrixColumns}
            rows={matrixRows}
            rowKey={(row) => row.agentId}
            caption="Matriz de permisos de agentes de Bond"
            emptyMessage="No hay agentes registrados."
          />
        </details>
      </Panel>

      {/* Before / after redaction preview (3 lines) */}
      <Panel
        title="Antes y después del tachado"
        subtitle="Muestra de cómo Bond reemplaza datos sensibles antes de procesarlos."
        action={<Badge tone="savings">{sampleLines.length} líneas de muestra</Badge>}
      >
        {sampleLines.length === 0 ? (
          <EmptyState
            compact
            title="Sin ejemplos de tachado todavía"
            description="Sube un estado de cuenta para ver el antes y después del tachado local."
          />
        ) : (
          <>
            <p className={styles.diffNote}>
              Por seguridad, el texto «antes» ya viene parcialmente enmascarado y nunca
              guarda el valor original completo.
            </p>
            <RedactionPreview lines={sampleLines} />
          </>
        )}
      </Panel>

      {/* Outbound monitor table */}
      <Panel
        title="Monitor de salida"
        subtitle="Registro de todo lo que salió hacia Claude o un cliente MCP local."
        action={
          summary.airplane ? (
            <Badge tone="attention">Salida bloqueada (modo avión)</Badge>
          ) : (
            <Badge tone="savings" dot>
              100 % tachado
            </Badge>
          )
        }
      >
        {outbound.length === 0 ? (
          <EmptyState
            compact
            title="Sin envíos registrados"
            description="Todavía no ha salido ningún dato de tu compu. Todo se procesó en local."
          />
        ) : (
          <Table
            className={styles.flushTable}
            columns={outboundColumns}
            rows={outbound}
            rowKey={(row, idx) => `${row.ts}-${row.agent}-${idx}`}
            caption="Lista de envíos salientes tachados"
            maxHeight="360px"
          />
        )}
      </Panel>

      {/* Danger zone: Delete all with written confirmation and receipt */}
      <Panel
        tone="danger"
        title="Borrar todos tus datos locales"
        subtitle="Elimina movimientos, fugas, conversaciones, widgets y la bitácora de salida guardados en esta compu."
      >
        <div className={styles.dangerContent}>
          {deleteReceipt && (
            <div
              className={styles.receipt}
              role="region"
              aria-label="Recibo de borrado"
              data-delete-receipt="true"
            >
              <div className={styles.receiptHeader}>
                <span className={styles.receiptTitle}>
                  Recibo de borrado · {formatInt(deleteReceipt.total)} registros eliminados
                </span>
                <span className={styles.receiptTs}>{formatDateTime(deleteReceipt.at)}</span>
              </div>
              <div className={styles.receiptList}>
                {Object.entries(deleteReceipt.deleted).map(([table, count]) => (
                  <div key={table} className={styles.receiptItem}>
                    <span>{DELETED_TABLE_LABELS[table] ?? table}</span>
                    <span className={styles.receiptCount}>{formatInt(count)}</span>
                  </div>
                ))}
              </div>
            </div>
          )}

          {!showDeleteForm ? (
            <div className={styles.dangerActions}>
              <Button
                variant="danger"
                size="sm"
                onClick={() => {
                  setShowDeleteForm(true);
                  setDeleteError(null);
                }}
              >
                Borrar todo
              </Button>
            </div>
          ) : (
            <div className={styles.dangerRow}>
              <div className={styles.confirmInputWrap}>
                <Input
                  label="Escribe BORRAR para confirmar"
                  placeholder="BORRAR…"
                  name="confirm-delete"
                  spellCheck={false}
                  value={confirmWord}
                  onChange={(e) => {
                    setConfirmWord(e.target.value);
                    if (deleteError) setDeleteError(null);
                  }}
                  error={deleteError ?? undefined}
                  mono
                  autoComplete="off"
                />
              </div>
              <div className={styles.dangerActions}>
                <Button
                  variant="danger"
                  size="sm"
                  disabled={confirmWord.trim() !== "BORRAR"}
                  loading={deleting}
                  loadingLabel="Borrando…"
                  onClick={() => void handleDeleteAll()}
                >
                  Confirmar borrado
                </Button>
                <Button
                  variant="ghost"
                  size="sm"
                  disabled={deleting}
                  onClick={() => {
                    setShowDeleteForm(false);
                    setConfirmWord("");
                    setDeleteError(null);
                  }}
                >
                  Cancelar
                </Button>
              </div>
            </div>
          )}
        </div>
      </Panel>

      {toast && (
        <ToastStack>
          <Toast
            tone={toast.tone}
            title={toast.title}
            description={toast.description}
            duration={4500}
            onClose={() => setToast(null)}
          />
        </ToastStack>
      )}
    </div>
  );
}

export default PrivacyTab;
