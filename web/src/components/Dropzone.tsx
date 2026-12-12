/**
 * Reusable drag-and-drop and multi-file picker component for bank statements.
 *
 * Exports:
 * - `Dropzone`: Accessible drop target + hidden `<input type="file">`.
 * - `validateFiles`: Client-side extension (.csv, .pdf) and size (<= 10 MB) validator
 *   returning valid files and es-MX error messages.
 * - `formatFileSize`: Human-readable byte formatter (`B`, `KB`, `MB`).
 * - `ALLOWED_EXTENSIONS`, `MAX_FILE_SIZE_BYTES`, `DEFAULT_ACCEPT`.
 */

import {
  useId,
  useRef,
  useState,
  type ChangeEvent,
  type CSSProperties,
  type DragEvent,
  type KeyboardEvent,
} from "react";

export const ALLOWED_EXTENSIONS = [".csv", ".pdf"] as const;
export const DEFAULT_ACCEPT = ALLOWED_EXTENSIONS.join(",");
export const MAX_FILE_SIZE_BYTES = 10 * 1024 * 1024; // 10 MB (SPEC section 5.9)

export interface FileValidationOptions {
  allowedExtensions?: readonly string[];
  maxSizeBytes?: number;
}

export interface FileValidationResult {
  valid: File[];
  errors: string[];
}

/** Formats a byte count into a concise human-readable string (e.g. `24.5 KB`, `1.8 MB`). */
export function formatFileSize(bytes: number): string {
  if (!Number.isFinite(bytes) || bytes < 0) return "0 B";
  if (bytes < 1024) return `${Math.round(bytes)} B`;
  const kb = bytes / 1024;
  if (kb < 1024) {
    return `${kb < 10 ? kb.toFixed(1) : Math.round(kb)} KB`;
  }
  const mb = kb / 1024;
  return `${mb.toFixed(1)} MB`;
}

function getFileExtension(fileName: string): string {
  const trimmed = fileName.trim();
  const dotIndex = trimmed.lastIndexOf(".");
  if (dotIndex <= 0 || dotIndex === trimmed.length - 1) {
    return "";
  }
  return trimmed.slice(dotIndex).toLowerCase();
}

/**
 * Validates selected files against allowed extensions and maximum size.
 * Returns accepted files and user-facing es-MX error messages for rejected ones.
 */
export function validateFiles(
  files: readonly File[],
  options: FileValidationOptions = {}
): FileValidationResult {
  const allowedExtensions = (options.allowedExtensions ?? ALLOWED_EXTENSIONS).map(
    (ext) => ext.toLowerCase()
  );
  const maxSizeBytes = options.maxSizeBytes ?? MAX_FILE_SIZE_BYTES;
  const maxSizeMb = Math.round(maxSizeBytes / (1024 * 1024));

  const valid: File[] = [];
  const errors: string[] = [];

  for (const file of files) {
    const ext = getFileExtension(file.name);
    if (!ext || !allowedExtensions.includes(ext)) {
      errors.push(
        `El archivo "${file.name}" no tiene un formato compatible. Solo se aceptan archivos ${allowedExtensions.join(" o ")}.`
      );
      continue;
    }

    if (file.size === 0) {
      errors.push(`El archivo "${file.name}" está vacío.`);
      continue;
    }

    if (file.size > maxSizeBytes) {
      errors.push(
        `El archivo "${file.name}" supera el límite de ${maxSizeMb} MB (${formatFileSize(file.size)}).`
      );
      continue;
    }

    valid.push(file);
  }

  return { valid, errors };
}

export interface DropzoneProps {
  /** Called whenever the user drops or selects one or more files. */
  onFilesSelected: (files: File[]) => void;
  /** File input `accept` attribute (default: `".csv,.pdf"`). */
  accept?: string;
  /** Allow selecting multiple files at once (default: `true`). */
  multiple?: boolean;
  /** Disables drag-and-drop and file selection. */
  disabled?: boolean;
  /** Highlights the dropzone border in danger tone when validation failed. */
  hasError?: boolean;
  /** Optional id applied to the hidden file input. */
  id?: string;
  /** Optional className applied to the outer dropzone container. */
  className?: string;
  /** Main call-to-action text inside the dropzone. */
  label?: string;
  /** Supporting helper text below the main label. */
  helperText?: string;
}

export function Dropzone({
  onFilesSelected,
  accept = DEFAULT_ACCEPT,
  multiple = true,
  disabled = false,
  hasError = false,
  id,
  className,
  label = "Arrastra tus estados de cuenta aquí",
  helperText = "O toca para elegir archivos .csv o .pdf (máximo 10 MB por archivo)",
}: DropzoneProps) {
  const generatedId = useId();
  const inputId = id ?? `bond-dropzone-${generatedId}`;
  const inputRef = useRef<HTMLInputElement | null>(null);
  const dragDepthRef = useRef(0);
  const [isDragging, setIsDragging] = useState(false);

  const openFilePicker = () => {
    if (disabled) return;
    inputRef.current?.click();
  };

  const handleInputChange = (event: ChangeEvent<HTMLInputElement>) => {
    const fileList = event.target.files;
    if (fileList && fileList.length > 0) {
      onFilesSelected(Array.from(fileList));
    }
    // Reset value so picking the same file again still triggers onChange.
    event.target.value = "";
  };

  const handleDragEnter = (event: DragEvent<HTMLDivElement>) => {
    event.preventDefault();
    event.stopPropagation();
    if (disabled) return;
    dragDepthRef.current += 1;
    setIsDragging(true);
  };

  const handleDragOver = (event: DragEvent<HTMLDivElement>) => {
    event.preventDefault();
    event.stopPropagation();
    if (disabled) return;
    event.dataTransfer.dropEffect = "copy";
    if (!isDragging) {
      setIsDragging(true);
    }
  };

  const handleDragLeave = (event: DragEvent<HTMLDivElement>) => {
    event.preventDefault();
    event.stopPropagation();
    dragDepthRef.current = Math.max(0, dragDepthRef.current - 1);
    if (dragDepthRef.current === 0) {
      setIsDragging(false);
    }
  };

  const handleDrop = (event: DragEvent<HTMLDivElement>) => {
    event.preventDefault();
    event.stopPropagation();
    dragDepthRef.current = 0;
    setIsDragging(false);
    if (disabled) return;

    const dropped = event.dataTransfer?.files;
    if (dropped && dropped.length > 0) {
      onFilesSelected(Array.from(dropped));
    }
  };

  const handleKeyDown = (event: KeyboardEvent<HTMLDivElement>) => {
    if (disabled) return;
    if (event.key === "Enter" || event.key === " ") {
      event.preventDefault();
      openFilePicker();
    }
  };

  const containerStyle: CSSProperties = {
    display: "flex",
    flexDirection: "column",
    alignItems: "center",
    justifyContent: "center",
    gap: "var(--bond-space-8)",
    width: "100%",
    minHeight: "164px",
    padding: "var(--bond-space-24) var(--bond-space-16)",
    borderRadius: "var(--bond-radius-xl, 16px)",
    border: `1.5px dashed ${
      isDragging
        ? "var(--bond-primary)"
        : hasError
          ? "var(--bond-danger)"
          : "var(--bond-border-strong)"
    }`,
    backgroundColor: isDragging
      ? "rgba(var(--bond-primary-rgb), 0.12)"
      : hasError
        ? "var(--bond-danger-soft)"
        : "var(--bond-surface)",
    boxShadow: isDragging
      ? "var(--bond-edge-highlight), 0 0 0 1px rgba(var(--bond-primary-rgb), 0.55), 0 0 32px -6px rgba(var(--bond-primary-rgb), 0.45)"
      : hasError
        ? "var(--bond-edge-highlight), 0 0 20px -8px rgba(238, 68, 68, 0.25)"
        : "var(--bond-edge-highlight), var(--bond-shadow-sm)",
    textAlign: "center",
    cursor: disabled ? "not-allowed" : "pointer",
    opacity: disabled ? 0.55 : 1,
    touchAction: "manipulation",
    transition:
      "border-color 160ms cubic-bezier(0.22, 1, 0.36, 1), background-color 160ms cubic-bezier(0.22, 1, 0.36, 1), box-shadow 160ms cubic-bezier(0.22, 1, 0.36, 1)",
  };

  const iconWrapStyle: CSSProperties = {
    display: "inline-flex",
    alignItems: "center",
    justifyContent: "center",
    width: "46px",
    height: "46px",
    borderRadius: "var(--bond-radius-pill, 9999px)",
    border: `1px solid ${
      isDragging
        ? "rgba(var(--bond-primary-rgb), 0.55)"
        : hasError
          ? "var(--bond-danger-border)"
          : "rgba(var(--bond-primary-rgb), 0.32)"
    }`,
    backgroundColor: isDragging
      ? "rgba(var(--bond-primary-rgb), 0.22)"
      : hasError
        ? "var(--bond-danger-soft)"
        : "rgba(var(--bond-primary-rgb), 0.12)",
    color: hasError ? "var(--bond-danger-text)" : "var(--bond-primary)",
    transform: isDragging ? "translateY(-2px)" : "none",
    transition:
      "transform 160ms cubic-bezier(0.22, 1, 0.36, 1), background-color 160ms cubic-bezier(0.22, 1, 0.36, 1), border-color 160ms cubic-bezier(0.22, 1, 0.36, 1)",
  };

  return (
    <div
      role="button"
      tabIndex={disabled ? -1 : 0}
      aria-disabled={disabled || undefined}
      aria-label={label}
      data-dragging={isDragging ? "true" : "false"}
      className={className}
      style={containerStyle}
      onClick={openFilePicker}
      onKeyDown={handleKeyDown}
      onDragEnter={handleDragEnter}
      onDragOver={handleDragOver}
      onDragLeave={handleDragLeave}
      onDrop={handleDrop}
    >
      <input
        ref={inputRef}
        id={inputId}
        type="file"
        accept={accept}
        multiple={multiple}
        disabled={disabled}
        onChange={handleInputChange}
        aria-label="Seleccionar archivos de estado de cuenta (.csv, .pdf)"
        className="sr-only"
        tabIndex={-1}
      />

      <span style={iconWrapStyle} aria-hidden="true">
        <svg
          width="22"
          height="22"
          viewBox="0 0 24 24"
          fill="none"
          stroke="currentColor"
          strokeWidth="2"
          strokeLinecap="round"
          strokeLinejoin="round"
        >
          <path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4" />
          <polyline points="17 8 12 3 7 8" />
          <line x1="12" y1="3" x2="12" y2="15" />
        </svg>
      </span>

      <span
        style={{
          fontSize: "var(--bond-text-base)",
          fontWeight: 600,
          letterSpacing: "-0.01em",
          textWrap: "balance",
          color: "var(--bond-text)",
        }}
      >
        {isDragging ? "Suelta tus archivos aquí" : label}
      </span>

      <span
        style={{
          fontSize: "var(--bond-text-sm)",
          color: "var(--bond-text-muted)",
          maxWidth: "38ch",
          lineHeight: 1.45,
        }}
      >
        {helperText}
      </span>
    </div>
  );
}
