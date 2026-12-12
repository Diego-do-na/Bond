/**
 * PrivacyTab — Permissions & Privacy screen under Agentes:
 * - Read-only agent × permission matrix (5 permissions)
 * - Outbound monitor with large "Datos personales que salieron de tu compu: 0" counter & sends table
 * - 3-line before/after redaction sample in DiffPanel
 * - Airplane mode Toggle
 * - "Borrar todo" with written BORRAR confirmation and deletion receipt
 * - Client-side Markdown privacy report export (.md)
 */
import { useCallback, useEffect, useMemo, useState } from "react";
import {
  api,
  type AgentInfo,
  type BondV2Client,
  type DataDeleted,
  type OutboundEntry,
  type PrivacySummary,
} from "../../../api/v2";
import { AgentPresence } from "../../../components/AgentPresence";
import { DiffPanel } from "../../../components/CodePanel";
import {
  Badge,
  Button,
  Card,
  EmptyState,
  ErrorState,
  Input,
  KPI,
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

  const sampleLines = useMemo(() => {
    const items = summary?.sample.slice(0, 3) ?? [];
    return {
      count: items.length,
      before: items.map((s) => s.before).join("\n"),
      after: items.map((s) => s.after).join("\n"),
    };
  }, [summary]);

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
          <Skeleton variant="block" height={140} />
          <Skeleton variant="block" height={140} />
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
    <div className={styles.root} data-tab="permisos" data-state="ready">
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
        <Card
          surface="glass"
          tone="savings"
          title="Monitor de privacidad"
          subtitle="Todo texto libre pasa por el tachado local antes de cualquier envío."
        >
          <div className={styles.counterWrap}>
            <span className={styles.counterLabel}>
              Datos personales que salieron de tu compu: 0
            </span>
            <div className={styles.counterRow}>
              <span className={styles.counterBig} aria-hidden="true">
                0
              </span>
              <span className={styles.counterNote}>
                Nombres, CLABEs, tarjetas, correos, teléfonos y RFCs se tachan antes de salir.
              </span>
            </div>
            <div className={styles.redactedStrip} aria-label="Desglose de datos tachados">
              {(Object.keys(REDACTION_LABELS) as Array<keyof PrivacySummary["redacted"]>).map(
                (key) => (
                  <span key={key} className={styles.redactedItem}>
                    <span>{REDACTION_LABELS[key]}</span>
                    <strong>{formatInt(summary.redacted[key])}</strong>
                  </span>
                )
              )}
            </div>
          </div>
        </Card>

        <Card
          surface="glass"
          tone={summary.airplane ? "attention" : "default"}
          title="Control de red"
          subtitle="Corta cualquier salida externa al instante."
        >
          <div className={styles.airplaneBox}>
            <Toggle
              label="Modo avión"
              description="Fuerza ejecución 100 % local (dry u Ollama) aunque tengas clave configurada."
              checked={summary.airplane}
              onChange={(checked) => void handleToggleAirplane(checked)}
              disabled={togglingAirplane}
            />
            <div className={styles.localMeta}>
              <div className={styles.localMetaRow}>
                <span>Modo activo</span>
                <span className={styles.mono}>{summary.mode}</span>
              </div>
              <div className={styles.localMetaRow}>
                <span>Modelo local</span>
                <span className={styles.mono}>
                  {summary.local_model ?? "Sin configurar"} ·{" "}
                  {summary.local_model_available ? "disponible" : "no disponible"}
                </span>
              </div>
            </div>
          </div>
        </Card>
      </div>

      {/* Summary KPIs */}
      <div className={styles.kpiGrid}>
        <KPI
          label="Datos tachados"
          value={formatInt(summary.redacted_total)}
          tone="savings"
          hint="En tu compu"
          compact
        />
        <KPI
          label="Envíos tachados"
          value={formatInt(summary.outbound_count)}
          hint={summary.airplane ? "Nuevos bloqueados" : "Todos verificados"}
          compact
        />
        <KPI
          label="Caracteres enviados"
          value={formatInt(summary.outbound_chars)}
          hint="Solo agregados y texto tachado"
          compact
        />
        <KPI
          label="Último envío"
          value={summary.last_outbound_at ? formatDateTime(summary.last_outbound_at) : "Nunca"}
          hint={summary.airplane ? "Modo avión activo" : "Bitácora local"}
          compact
        />
      </div>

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
      <Card
        surface="glass"
        title="Matriz de permisos por agente"
        subtitle="Permisos fijos de solo lectura. Ningún agente envía nada sin tu confirmación."
        headerAction={<Badge tone="neutral">Solo lectura</Badge>}
      >
        <Table
          columns={matrixColumns}
          rows={matrixRows}
          rowKey={(row) => row.agentId}
          caption="Matriz de permisos de agentes de Bond"
          emptyMessage="No hay agentes registrados."
        />
      </Card>

      {/* Before / after redaction diff (3 lines in DiffPanel) */}
      <Card
        surface="glass"
        title="Antes y después del tachado"
        subtitle="Muestra de 3 líneas de cómo Bond reemplaza datos sensibles antes de procesarlos."
        headerAction={
          <Badge tone="savings">{sampleLines.count} líneas de muestra</Badge>
        }
      >
        {sampleLines.count === 0 ? (
          <EmptyState
            compact
            title="Sin ejemplos de tachado todavía"
            description="Sube un estado de cuenta para ver el antes y después del tachado local."
          />
        ) : (
          <>
            <p className={styles.diffNote}>
              Por seguridad, el texto «antes» ya viene parcialmente enmascarado y nunca guarda el valor original completo.
            </p>
            <DiffPanel
              name="tachado-muestra.txt"
              from={sampleLines.before}
              to={sampleLines.after}
              language="text"
              mode="split"
            />
          </>
        )}
      </Card>

      {/* Outbound monitor table */}
      <Card
        surface="glass"
        title="Monitor de salida"
        subtitle="Registro de todo lo que salió hacia Claude o un cliente MCP local."
        headerAction={
          summary.airplane ? (
            <Badge tone="attention">Salida bloqueada (modo avión)</Badge>
          ) : (
            <Badge tone="savings">100 % tachado</Badge>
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
            columns={outboundColumns}
            rows={outbound}
            rowKey={(row, idx) => `${row.ts}-${row.agent}-${idx}`}
            caption="Lista de envíos salientes tachados"
            maxHeight="360px"
          />
        )}
      </Card>

      {/* Danger zone: Delete all with written confirmation and receipt */}
      <Card
        surface="solid"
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
                  placeholder="BORRAR"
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
      </Card>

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
