/**
 * Upload screen (Step 1: "Subir") for Bond.
 *
 * Props (`UploadProps`):
 * - `useStore?: UseBoundStore<StoreApi<RunStore>>` — optional Zustand store hook
 *   override (defaults to singleton `useRunStore`). Useful in tests or isolated previews.
 * - `initialProfile?: Partial<UploadUserProfile>` — optional initial values for the
 *   optional cancellation-email fields (`name`, `email`, `last4`).
 * - `onProfileChange?: (profile: UploadUserProfile) => void` — notified whenever the
 *   user updates any optional profile field (for downstream cancellation/claim emails).
 * - `onRunStarted?: (runId: string, mode: "files" | "demo") => void` — optional callback
 *   invoked after `startRun` succeeds and the store transitions to `"privacy"`.
 *
 * Zustand store state & actions used (`web/src/store/run.ts`):
 * - State read: `status`, `loading`, `errors`.
 * - Actions invoked:
 *   - `startRun(files)` on form submit -> calls `BondClient.createRun(files)` and advances
 *     `step` from `"upload"` to `"privacy"` (`status = "redacting"`).
 *   - `startRun({ demo: true })` on "Probar con datos de ejemplo" -> calls
 *     `BondClient.createRun({ demo: true })` (`POST /runs?demo=true`) and advances `step`.
 *   - `clearErrors()` before submitting or when files change.
 */

import { useState, type FormEvent } from "react";
import type { StoreApi, UseBoundStore } from "zustand";
import {
  Dropzone,
  formatFileSize,
  MAX_FILE_SIZE_BYTES,
  validateFiles,
} from "../components/Dropzone";
import { Badge, Button, Card } from "../components/ui";
import { useRunStore, type RunStore } from "../store/run";
import styles from "./Upload.module.css";

export interface UploadUserProfile {
  name: string;
  email: string;
  last4: string;
}

export interface UploadProps {
  /** Optional Zustand store hook override (defaults to `useRunStore`). */
  useStore?: UseBoundStore<StoreApi<RunStore>>;
  /** Optional initial values for optional email-drafting profile fields. */
  initialProfile?: Partial<UploadUserProfile>;
  /** Called whenever optional profile fields change. */
  onProfileChange?: (profile: UploadUserProfile) => void;
  /** Called after `startRun` resolves with a `runId`. */
  onRunStarted?: (runId: string, mode: "files" | "demo") => void;
}

const EMAIL_PATTERN = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;
const LAST4_PATTERN = /^\d{4}$/;

function fileKey(file: File): string {
  return `${file.name}::${file.size}::${file.lastModified}`;
}

function getExtensionBadge(fileName: string): string {
  const dot = fileName.lastIndexOf(".");
  if (dot <= 0 || dot === fileName.length - 1) return "ARCHIVO";
  return fileName.slice(dot + 1).toUpperCase();
}

export function Upload({
  useStore = useRunStore,
  initialProfile,
  onProfileChange,
  onRunStarted,
}: UploadProps) {
  const status = useStore((s) => s.status);
  const storeLoading = useStore((s) => s.loading);
  const storeErrors = useStore((s) => s.errors);
  const startRun = useStore((s) => s.startRun);
  const clearErrors = useStore((s) => s.clearErrors);

  const [files, setFiles] = useState<File[]>([]);
  const [validationErrors, setValidationErrors] = useState<string[]>([]);
  const [profile, setProfile] = useState<UploadUserProfile>({
    name: initialProfile?.name ?? "",
    email: initialProfile?.email ?? "",
    last4: initialProfile?.last4 ?? "",
  });
  const [fieldErrors, setFieldErrors] = useState<{
    email?: string;
    last4?: string;
  }>({});
  const [submittingMode, setSubmittingMode] = useState<"files" | "demo" | null>(
    null
  );

  const isBusy =
    submittingMode !== null || storeLoading || status === "uploading";

  const uploadStoreErrors = storeErrors.filter(
    (err) => !err.step || err.step === "upload"
  );

  const updateProfile = (patch: Partial<UploadUserProfile>) => {
    setProfile((prev) => {
      const next = { ...prev, ...patch };
      onProfileChange?.(next);
      return next;
    });
  };

  const handleFilesSelected = (incoming: File[]) => {
    clearErrors();
    const { valid, errors } = validateFiles(incoming, {
      maxSizeBytes: MAX_FILE_SIZE_BYTES,
    });
    setValidationErrors(errors);

    if (valid.length > 0) {
      setFiles((prev) => {
        const seen = new Set(prev.map(fileKey));
        const merged = [...prev];
        for (const file of valid) {
          const key = fileKey(file);
          if (!seen.has(key)) {
            seen.add(key);
            merged.push(file);
          }
        }
        return merged;
      });
    }
  };

  const handleRemoveFile = (target: File) => {
    const key = fileKey(target);
    setFiles((prev) => prev.filter((item) => fileKey(item) !== key));
  };

  const handleClearFiles = () => {
    setFiles([]);
    setValidationErrors([]);
  };

  const validateOptionalFields = (): boolean => {
    const nextFieldErrors: { email?: string; last4?: string } = {};
    const trimmedEmail = profile.email.trim();
    const trimmedLast4 = profile.last4.trim();

    if (trimmedEmail && !EMAIL_PATTERN.test(trimmedEmail)) {
      nextFieldErrors.email =
        "Ingresa un correo electrónico válido (por ejemplo, ana@ejemplo.com).";
    }
    if (trimmedLast4 && !LAST4_PATTERN.test(trimmedLast4)) {
      nextFieldErrors.last4 =
        "Ingresa exactamente los últimos 4 dígitos numéricos.";
    }

    setFieldErrors(nextFieldErrors);
    return Object.keys(nextFieldErrors).length === 0;
  };

  const handleAnalyzeSubmit = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    if (isBusy) return;

    clearErrors();

    if (files.length === 0) {
      setValidationErrors([
        "Selecciona al menos un archivo .csv o .pdf para analizar.",
      ]);
      return;
    }

    const { valid, errors } = validateFiles(files, {
      maxSizeBytes: MAX_FILE_SIZE_BYTES,
    });
    if (errors.length > 0 || valid.length === 0) {
      setValidationErrors(errors);
      return;
    }

    if (!validateOptionalFields()) {
      return;
    }

    setValidationErrors([]);
    setSubmittingMode("files");
    try {
      const runId = await startRun(valid);
      if (runId) {
        onRunStarted?.(runId, "files");
      }
    } finally {
      setSubmittingMode(null);
    }
  };

  const handleDemoClick = async () => {
    if (isBusy) return;
    clearErrors();
    setValidationErrors([]);
    setFieldErrors({});
    setSubmittingMode("demo");
    try {
      const runId = await startRun({ demo: true });
      if (runId) {
        onRunStarted?.(runId, "demo");
      }
    } finally {
      setSubmittingMode(null);
    }
  };

  const allErrors = [
    ...validationErrors,
    ...uploadStoreErrors.map((err) => err.message),
  ];

  return (
    <section className={styles.screen} aria-labelledby="upload-screen-title">
      <header className={styles.header}>
        <h1 id="upload-screen-title" className={styles.title}>
          Sube tus estados de cuenta
        </h1>
        <p className={styles.subtitle}>
          Arrastra de 3 a 6 archivos CSV o PDF para detectar fugas de dinero y
          preparar tus bajas automáticamente.
        </p>
      </header>

      <div className={styles.privacyBanner} role="note" aria-label="Aviso de privacidad">
        <span className={styles.privacyIcon} aria-hidden="true">
          <svg
            width="20"
            height="20"
            viewBox="0 0 24 24"
            fill="none"
            stroke="currentColor"
            strokeWidth="2"
            strokeLinecap="round"
            strokeLinejoin="round"
          >
            <path d="M12 22s8-4 8-10V5l-8-3-8 3v7c0 6 8 10 8 10z" />
            <path d="m9 12 2 2 4-4" />
          </svg>
        </span>
        <div className={styles.privacyContent}>
          <p className={styles.privacyText}>
            Tus datos se tachan en tu compu antes de salir a internet
          </p>
          <p className={styles.privacyHint}>
            Nombres, tarjetas, CLABEs y correos se ocultan localmente antes de
            consultar cualquier agente.
          </p>
        </div>
      </div>

      <form className={styles.form} onSubmit={handleAnalyzeSubmit} noValidate>
        <Card padding="md">
          <div className={styles.dropzoneSection}>
            <Dropzone
              onFilesSelected={handleFilesSelected}
              disabled={isBusy}
              hasError={validationErrors.length > 0}
            />

            {allErrors.length > 0 && (
              <div className={styles.errorBox} role="alert">
                <ul className={styles.errorList}>
                  {allErrors.map((message, index) => (
                    <li key={`${index}-${message}`}>{message}</li>
                  ))}
                </ul>
              </div>
            )}

            {files.length > 0 && (
              <div>
                <div className={styles.fileListHeader}>
                  <span className={styles.fileCount}>
                    {files.length === 1
                      ? "1 archivo seleccionado"
                      : `${files.length} archivos seleccionados`}
                  </span>
                  <button
                    type="button"
                    className={styles.clearFilesButton}
                    onClick={handleClearFiles}
                    disabled={isBusy}
                  >
                    Quitar todos
                  </button>
                </div>

                <ul
                  className={styles.fileList}
                  aria-label="Archivos seleccionados"
                >
                  {files.map((file) => (
                    <li key={fileKey(file)} className={styles.fileItem}>
                      <div className={styles.fileInfo}>
                        <Badge tone="neutral">
                          {getExtensionBadge(file.name)}
                        </Badge>
                        <div className={styles.fileMeta}>
                          <span className={styles.fileName} title={file.name}>
                            {file.name}
                          </span>
                          <span className={styles.fileSize}>
                            {formatFileSize(file.size)}
                          </span>
                        </div>
                      </div>
                      <button
                        type="button"
                        className={styles.removeFileButton}
                        onClick={() => handleRemoveFile(file)}
                        disabled={isBusy}
                        aria-label={`Quitar ${file.name}`}
                      >
                        Quitar
                      </button>
                    </li>
                  ))}
                </ul>
              </div>
            )}
          </div>
        </Card>

        <Card
          title="Datos para correos de baja"
          subtitle="Opcionales. Solo se usan en tu compu para llenar las plantillas de cancelación o reclamo."
          padding="md"
        >
          <div className={styles.optionalFields}>
            <div className={styles.field}>
              <label htmlFor="bond-user-name" className={styles.fieldLabel}>
                Nombre completo{" "}
                <span className={styles.fieldOptional}>(opcional)</span>
              </label>
              <input
                id="bond-user-name"
                name="name"
                type="text"
                autoComplete="name"
                placeholder="Ej. Ana López"
                className={styles.input}
                value={profile.name}
                disabled={isBusy}
                onChange={(e) => updateProfile({ name: e.target.value })}
              />
            </div>

            <div className={styles.field}>
              <label htmlFor="bond-user-email" className={styles.fieldLabel}>
                Correo electrónico{" "}
                <span className={styles.fieldOptional}>(opcional)</span>
              </label>
              <input
                id="bond-user-email"
                name="email"
                type="email"
                autoComplete="email"
                placeholder="Ej. ana@ejemplo.com"
                className={`${styles.input} ${fieldErrors.email ? styles.inputError : ""}`}
                value={profile.email}
                disabled={isBusy}
                aria-invalid={Boolean(fieldErrors.email) || undefined}
                onChange={(e) => {
                  updateProfile({ email: e.target.value });
                  if (fieldErrors.email) {
                    setFieldErrors((prev) => ({ ...prev, email: undefined }));
                  }
                }}
              />
              {fieldErrors.email && (
                <span className={styles.fieldError} role="alert">
                  {fieldErrors.email}
                </span>
              )}
            </div>

            <div className={`${styles.field} ${styles.fieldLast4}`}>
              <label htmlFor="bond-user-last4" className={styles.fieldLabel}>
                Últimos 4 dígitos{" "}
                <span className={styles.fieldOptional}>(opcional)</span>
              </label>
              <input
                id="bond-user-last4"
                name="last4"
                type="text"
                inputMode="numeric"
                maxLength={4}
                placeholder="Ej. 4821"
                className={`${styles.input} ${fieldErrors.last4 ? styles.inputError : ""}`}
                value={profile.last4}
                disabled={isBusy}
                aria-invalid={Boolean(fieldErrors.last4) || undefined}
                onChange={(e) => {
                  updateProfile({ last4: e.target.value });
                  if (fieldErrors.last4) {
                    setFieldErrors((prev) => ({ ...prev, last4: undefined }));
                  }
                }}
              />
              {fieldErrors.last4 ? (
                <span className={styles.fieldError} role="alert">
                  {fieldErrors.last4}
                </span>
              ) : (
                <span className={styles.fieldHint}>
                  Para identificarte con el comercio sin exponer tu tarjeta.
                </span>
              )}
            </div>
          </div>
        </Card>

        <div className={styles.actions}>
          <Button
            type="submit"
            variant="primary"
            size="lg"
            fullWidth
            loading={submittingMode === "files"}
            loadingLabel="Analizando..."
            disabled={isBusy || files.length === 0}
          >
            Analizar
          </Button>
          <Button
            type="button"
            variant="secondary"
            size="lg"
            fullWidth
            loading={submittingMode === "demo"}
            loadingLabel="Cargando ejemplo..."
            disabled={isBusy}
            onClick={handleDemoClick}
          >
            Probar con datos de ejemplo
          </Button>
        </div>
      </form>
    </section>
  );
}
