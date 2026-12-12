/**
 * FuentesTab — `#/dinero/fuentes`: list of loaded bank statements, drag-and-drop
 * upload zone (reusing `components/Dropzone.tsx`), and watched-folder status.
 */
import { useRef, useState } from "react";
import { useGSAP } from "@gsap/react";
import gsap from "gsap";
import type { Source, SourceList } from "../../api/v2";
import { AgentPresence } from "../../components/AgentPresence";
import { Dropzone, validateFiles } from "../../components/Dropzone";
import {
  Badge,
  Card,
  EmptyState,
  ErrorState,
  Skeleton,
  Table,
  type TableColumn,
} from "../../components/ui";
import {
  formatDateTime,
  formatShortDate,
  SOURCE_ORIGIN_LABELS,
  SOURCE_STATUS_LABELS,
  SOURCE_STATUS_TONES,
} from "./dineroHelpers";
import styles from "./DineroScreen.module.css";

export interface FuentesTabProps {
  sources: SourceList | null;
  loading: boolean;
  error: string | null;
  onRetry: () => void;
  onFilesAccepted: (files: File[]) => Promise<void>;
}

export function FuentesTab({
  sources,
  loading,
  error,
  onRetry,
  onFilesAccepted,
}: FuentesTabProps) {
  const [uploadErrors, setUploadErrors] = useState<string[]>([]);
  const [uploading, setUploading] = useState(false);
  const tabRef = useRef<HTMLDivElement>(null);

  useGSAP(
    () => {
      const root = tabRef.current;
      if (!root || typeof window === "undefined" || typeof window.matchMedia !== "function") return;
      const mm = gsap.matchMedia();
      mm.add("(prefers-reduced-motion: no-preference)", () => {
        const cards = root.querySelectorAll("[data-fuentes-card]");
        if (cards.length > 0) {
          gsap.from(cards, {
            opacity: 0,
            y: 12,
            duration: 0.38,
            stagger: 0.045,
            ease: "power3.out",
            clearProps: "transform,opacity",
          });
        }
      });
      return () => mm.revert();
    },
    { scope: tabRef, dependencies: [Boolean(sources)] }
  );

  const handleFilesSelected = async (files: File[]) => {
    const { valid, errors } = validateFiles(files);
    setUploadErrors(errors);
    if (valid.length === 0) return;

    setUploading(true);
    try {
      await onFilesAccepted(valid);
    } catch (err) {
      setUploadErrors([
        err instanceof Error && err.message
          ? err.message
          : "No pudimos cargar los archivos seleccionados.",
      ]);
    } finally {
      setUploading(false);
    }
  };

  if (loading && !sources) {
    return (
      <div className={styles.loadingWrap}>
        <div className={styles.loadingBanner}>
          <AgentPresence
            state="working"
            size={24}
            label="Revisando tus estados de cuenta…"
            detail="Consultando archivos cargados y carpeta vigilada"
          />
        </div>
        <Skeleton variant="block" height={180} />
      </div>
    );
  }

  if (error && !sources) {
    return (
      <ErrorState
        title="No pudimos cargar tus fuentes"
        message={error}
        onRetry={onRetry}
      />
    );
  }

  const columns: TableColumn<Source>[] = [
    {
      key: "bank",
      label: "Banco",
      sortable: true,
      sortValue: (row) => row.bank ?? "",
      render: (row) => row.bank ?? "Sin identificar",
    },
    {
      key: "filename",
      label: "Archivo",
      mono: true,
      sortable: true,
    },
    {
      key: "period_start",
      label: "Periodo",
      mono: true,
      sortable: true,
      render: (row) => `${formatShortDate(row.period_start)} – ${formatShortDate(row.period_end)}`,
    },
    {
      key: "transactions",
      label: "Movimientos",
      align: "right",
      mono: true,
      sortable: true,
    },
    {
      key: "loaded_at",
      label: "Cargado",
      mono: true,
      sortable: true,
      render: (row) => formatDateTime(row.loaded_at),
    },
    {
      key: "origin",
      label: "Origen",
      render: (row) => (
        <Badge tone="neutral" size="sm">
          {SOURCE_ORIGIN_LABELS[row.origin]}
        </Badge>
      ),
    },
    {
      key: "status",
      label: "Estado",
      render: (row) => (
        <Badge tone={SOURCE_STATUS_TONES[row.status]} size="sm">
          {SOURCE_STATUS_LABELS[row.status]}
        </Badge>
      ),
    },
  ];

  const items = sources?.items ?? [];

  return (
    <div ref={tabRef} className={styles.fuentesStack}>
      <div className={styles.fuentesGrid}>
        <Card
          className={styles.panelCard}
          surface="glass"
          title="Subir estados de cuenta"
          subtitle="Suelta archivos .csv o .pdf; se tachan en tu compu antes de analizarse."
          data-fuentes-card
        >
          <Dropzone
            onFilesSelected={(files) => void handleFilesSelected(files)}
            disabled={uploading}
            hasError={uploadErrors.length > 0}
          />
          {uploading && (
            <div className={styles.uploadWorking}>
              <AgentPresence
                state="working"
                size={22}
                label="Cargando estados de cuenta…"
                detail="Tachando datos personales en tu compu"
              />
            </div>
          )}
          {uploadErrors.length > 0 && (
            <ul className={styles.uploadErrors} role="alert">
              {uploadErrors.map((msg, idx) => (
                <li key={idx}>{msg}</li>
              ))}
            </ul>
          )}
        </Card>

        <Card
          className={styles.panelCard}
          surface="solid"
          title="Carpeta vigilada"
          subtitle="Bond revisa esta carpeta local para detectar nuevos estados de cuenta."
          data-fuentes-card
        >
          <div className={styles.watchStatusRow}>
            <span
              className={`${styles.watchDot} ${
                sources?.watching ? styles.watchDotActive : ""
              }`}
              aria-hidden="true"
            />
            <strong>
              {sources?.watching ? "Vigilancia activa" : "Vigilancia en pausa"}
            </strong>
          </div>
          <code className={styles.watchPath} data-testid="watch-dir-path" translate="no">
            {sources?.watch_dir ?? "./bandeja"}
          </code>
          <p className={styles.watchHint}>
            Guarda aquí tus estados de cuenta mensuales y Bond los sumará a tu historial sin que tengas que subirlos a mano.
          </p>
        </Card>
      </div>

      <Card
        className={styles.panelCard}
        surface="glass"
        title="Estados de cuenta cargados"
        subtitle={`${items.length} ${items.length === 1 ? "archivo" : "archivos"} en tu historial local`}
        data-fuentes-card
      >
        {items.length === 0 ? (
          <EmptyState
            title="Aún no has cargado estados de cuenta"
            description="Suelta un archivo .csv o .pdf arriba o colócalo en tu carpeta vigilada para ver tus ingresos, gastos y pronósticos."
          />
        ) : (
          <Table
            columns={columns}
            rows={items}
            rowKey={(row) => row.run_id}
            defaultSort={{ key: "period_start", direction: "desc" }}
            caption="Estados de cuenta cargados"
          />
        )}
      </Card>
    </div>
  );
}
