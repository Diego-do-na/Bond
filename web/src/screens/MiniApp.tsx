/**
 * Mini-app screen (Step 6: "Mini-app") for Bond.
 *
 * Shows the Builder agent's proposed replacement mini-app and lets the user publish
 * and iterate on it without writing code:
 * - Readable specification preview (`SpecPreview`: name, description, tables with field
 *   chips, and views).
 * - "Publicar" action calling `publishApp` with indeterminate `Progress` feedback.
 * - Published card with the live URL, "Abrir" link (opens in a new tab), copy button,
 *   and a self-contained ISO/IEC 18004 QR code SVG for opening on mobile.
 * - Natural-language edit box ("Pide un cambio…") calling `editApp`, updating the spec
 *   and URL, and confirming with "Versión N aplicada".
 * - "Ver resumen" link advancing the run store to step `"summary"`.
 *
 * Props (`MiniAppProps`):
 * - `useStore?: UseBoundStore<StoreApi<RunStore>>` — optional Zustand store hook
 *   override (defaults to singleton `useRunStore`).
 * - `spec?: MiniAppSpec | null` — optional spec override (defaults to store's `spec`).
 * - `url?: string | null` — optional published URL override (defaults to store's `url`).
 * - `leakId?: string` — optional leak ID to auto-propose when `spec` is not loaded yet.
 * - `onViewSummary?: () => void` — optional callback invoked alongside `goToStep("summary")`
 *   when the user clicks "Ver resumen".
 *
 * Zustand store state & actions used (`web/src/store/run.ts`):
 * - State read: `spec`, `url`, `actions`, `loading`, `errors`.
 * - Actions invoked: `proposeApp(leakId)`, `publishApp()`, `editApp(instruction)`,
 *   `goToStep("summary")`, `goToStep("actions")`.
 */

import { useEffect, useMemo, useRef, useState, type FormEvent } from "react";
import type { StoreApi, UseBoundStore } from "zustand";
import type { MiniAppSpec } from "../api/types";
import { SpecPreview } from "../components/SpecPreview";
import { Badge, Button, Card, Progress } from "../components/ui";
import { useRunStore, type RunStore } from "../store/run";
import styles from "./MiniApp.module.css";

export interface MiniAppProps {
  /** Optional Zustand store hook override (defaults to `useRunStore`). */
  useStore?: UseBoundStore<StoreApi<RunStore>>;
  /** Optional MiniAppSpec override; defaults to `useStore(s => s.spec)`. */
  spec?: MiniAppSpec | null;
  /** Optional published URL override; defaults to `useStore(s => s.url)`. */
  url?: string | null;
  /** Optional leak ID to request a proposal when no spec is loaded yet. */
  leakId?: string;
  /** Optional callback fired when clicking "Ver resumen". */
  onViewSummary?: () => void;
}

const EDIT_SUGGESTIONS = [
  "Agrega campo de descuento",
  "Agrega columna de notas",
] as const;

/* -------------------------------------------------------------------------- */
/* Self-contained ISO/IEC 18004 QR Code SVG encoder (Byte mode, ECC Level L)  */
/* -------------------------------------------------------------------------- */

interface QrVersionSpec {
  version: number;
  size: number;
  dataCodewords: number;
  ecPerBlock: number;
  blocks: number;
  align: readonly number[];
  versionBits: number;
}

const QR_VERSIONS: readonly QrVersionSpec[] = [
  { version: 1, size: 21, dataCodewords: 19, ecPerBlock: 7, blocks: 1, align: [], versionBits: 0 },
  { version: 2, size: 25, dataCodewords: 34, ecPerBlock: 10, blocks: 1, align: [6, 18], versionBits: 0 },
  { version: 3, size: 29, dataCodewords: 55, ecPerBlock: 15, blocks: 1, align: [6, 22], versionBits: 0 },
  { version: 4, size: 33, dataCodewords: 80, ecPerBlock: 20, blocks: 1, align: [6, 26], versionBits: 0 },
  { version: 5, size: 37, dataCodewords: 108, ecPerBlock: 26, blocks: 1, align: [6, 30], versionBits: 0 },
  { version: 6, size: 41, dataCodewords: 136, ecPerBlock: 18, blocks: 2, align: [6, 34], versionBits: 0 },
  { version: 7, size: 45, dataCodewords: 156, ecPerBlock: 20, blocks: 2, align: [6, 22, 38], versionBits: 0x07c94 },
  { version: 8, size: 49, dataCodewords: 194, ecPerBlock: 24, blocks: 2, align: [6, 24, 42], versionBits: 0x085bc },
  { version: 9, size: 53, dataCodewords: 232, ecPerBlock: 30, blocks: 2, align: [6, 26, 46], versionBits: 0x09a99 },
];

const GF_EXP = new Uint8Array(512);
const GF_LOG = new Uint8Array(256);
(() => {
  let x = 1;
  for (let i = 0; i < 255; i++) {
    GF_EXP[i] = x;
    GF_LOG[x] = i;
    x <<= 1;
    if (x & 0x100) x ^= 0x11d;
  }
  for (let i = 255; i < 512; i++) {
    GF_EXP[i] = GF_EXP[i - 255];
  }
})();

function gfMul(a: number, b: number): number {
  if (a === 0 || b === 0) return 0;
  return GF_EXP[GF_LOG[a] + GF_LOG[b]];
}

function reedSolomonRemainder(data: Uint8Array, ecCount: number): Uint8Array {
  let gen = new Uint8Array([1]);
  for (let i = 0; i < ecCount; i++) {
    const next = new Uint8Array(gen.length + 1);
    const factor = GF_EXP[i];
    for (let j = 0; j < gen.length; j++) {
      next[j] ^= gen[j];
      next[j + 1] ^= gfMul(gen[j], factor);
    }
    gen = next;
  }

  const rem = new Uint8Array(ecCount);
  for (let i = 0; i < data.length; i++) {
    const coef = data[i] ^ rem[0];
    rem.copyWithin(0, 1);
    rem[ecCount - 1] = 0;
    if (coef !== 0) {
      for (let j = 0; j < ecCount; j++) {
        rem[j] ^= gfMul(gen[j + 1], coef);
      }
    }
  }
  return rem;
}

/** Encodes a short UTF-8 string into a scannable QR boolean matrix (ECC Level L). */
export function encodeQrMatrix(text: string): boolean[][] {
  const bytes = new TextEncoder().encode(text);
  const spec =
    QR_VERSIONS.find((v) => bytes.length + 2 <= v.dataCodewords) ??
    QR_VERSIONS[QR_VERSIONS.length - 1];
  const clamped = bytes.slice(0, spec.dataCodewords - 2);

  // Build bit stream: mode 0100 + 8-bit length + bytes + terminator + pad bytes.
  const bits: number[] = [];
  const pushBits = (val: number, len: number) => {
    for (let i = len - 1; i >= 0; i--) {
      bits.push((val >>> i) & 1);
    }
  };
  pushBits(0b0100, 4);
  pushBits(clamped.length, 8);
  for (const b of clamped) pushBits(b, 8);
  const maxBits = spec.dataCodewords * 8;
  for (let i = 0; i < 4 && bits.length < maxBits; i++) bits.push(0);
  while (bits.length % 8 !== 0) bits.push(0);

  const data = new Uint8Array(spec.dataCodewords);
  for (let i = 0; i < bits.length; i += 8) {
    let byte = 0;
    for (let j = 0; j < 8; j++) byte = (byte << 1) | bits[i + j];
    data[i / 8] = byte;
  }
  const padBytes = [0xec, 0x11];
  for (let i = bits.length / 8, p = 0; i < spec.dataCodewords; i++, p++) {
    data[i] = padBytes[p % 2];
  }

  // Split into equal blocks, compute EC, and interleave.
  const blockSize = spec.dataCodewords / spec.blocks;
  const dataBlocks: Uint8Array[] = [];
  const ecBlocks: Uint8Array[] = [];
  for (let b = 0; b < spec.blocks; b++) {
    const slice = data.subarray(b * blockSize, (b + 1) * blockSize);
    dataBlocks.push(slice);
    ecBlocks.push(reedSolomonRemainder(slice, spec.ecPerBlock));
  }

  const codewords: number[] = [];
  for (let i = 0; i < blockSize; i++) {
    for (let b = 0; b < spec.blocks; b++) codewords.push(dataBlocks[b][i]);
  }
  for (let i = 0; i < spec.ecPerBlock; i++) {
    for (let b = 0; b < spec.blocks; b++) codewords.push(ecBlocks[b][i]);
  }

  const size = spec.size;
  const modules: boolean[][] = Array.from({ length: size }, () =>
    Array<boolean>(size).fill(false)
  );
  const isFunction: boolean[][] = Array.from({ length: size }, () =>
    Array<boolean>(size).fill(false)
  );

  const setFn = (r: number, c: number, dark: boolean) => {
    if (r >= 0 && r < size && c >= 0 && c < size) {
      modules[r][c] = dark;
      isFunction[r][c] = true;
    }
  };

  // Finder patterns + separators
  const drawFinder = (top: number, left: number) => {
    for (let dr = -1; dr <= 7; dr++) {
      for (let dc = -1; dc <= 7; dc++) {
        const inOuter = dr >= 0 && dr <= 6 && dc >= 0 && dc <= 6;
        const onBorder = dr === 0 || dr === 6 || dc === 0 || dc === 6;
        const inCenter = dr >= 2 && dr <= 4 && dc >= 2 && dc <= 4;
        setFn(top + dr, left + dc, inOuter && (onBorder || inCenter));
      }
    }
  };
  drawFinder(0, 0);
  drawFinder(0, size - 7);
  drawFinder(size - 7, 0);

  // Timing patterns
  for (let i = 8; i < size - 8; i++) {
    setFn(6, i, i % 2 === 0);
    setFn(i, 6, i % 2 === 0);
  }

  // Alignment patterns
  for (const r of spec.align) {
    for (const c of spec.align) {
      if (isFunction[r][c]) continue;
      for (let dr = -2; dr <= 2; dr++) {
        for (let dc = -2; dc <= 2; dc++) {
          const dist = Math.max(Math.abs(dr), Math.abs(dc));
          setFn(r + dr, c + dc, dist !== 1);
        }
      }
    }
  }

  // Dark module & reserve format/version areas
  setFn(4 * spec.version + 9, 8, true);
  for (let i = 0; i < 9; i++) {
    if (i !== 6) {
      isFunction[8][i] = true;
      isFunction[i][8] = true;
    }
  }
  for (let i = 0; i < 8; i++) {
    isFunction[8][size - 1 - i] = true;
    isFunction[size - 1 - i][8] = true;
  }
  if (spec.version >= 7) {
    for (let i = 0; i < 18; i++) {
      const bit = ((spec.versionBits >>> i) & 1) === 1;
      const a = Math.floor(i / 3);
      const b = size - 11 + (i % 3);
      setFn(a, b, bit);
      setFn(b, a, bit);
    }
  }

  // Place data bits in zig-zag columns, applying mask 0: (r + c) % 2 === 0
  let bitIdx = 0;
  const totalBits = codewords.length * 8;
  for (let right = size - 1; right >= 1; right -= 2) {
    if (right === 6) right = 5;
    const upward = ((right + 1) & 2) === 0;
    for (let step = 0; step < size; step++) {
      const r = upward ? size - 1 - step : step;
      for (let dx = 0; dx < 2; dx++) {
        const c = right - dx;
        if (isFunction[r][c]) continue;
        const bit =
          bitIdx < totalBits
            ? ((codewords[bitIdx >>> 3] >>> (7 - (bitIdx & 7))) & 1) === 1
            : false;
        bitIdx++;
        modules[r][c] = (r + c) % 2 === 0 ? !bit : bit;
      }
    }
  }

  // Format information for ECC Level L (01) + Mask 0 (000) -> 0x77C4 (15 bits)
  const formatBits = 0x77c4;
  for (let i = 0; i <= 5; i++) modules[8][i] = ((formatBits >>> (14 - i)) & 1) === 1;
  modules[8][7] = ((formatBits >>> 8) & 1) === 1;
  modules[8][8] = ((formatBits >>> 7) & 1) === 1;
  modules[7][8] = ((formatBits >>> 6) & 1) === 1;
  for (let i = 0; i <= 5; i++) modules[5 - i][8] = ((formatBits >>> (5 - i)) & 1) === 1;

  for (let i = 0; i < 8; i++) modules[8][size - 1 - i] = ((formatBits >>> i) & 1) === 1;
  for (let i = 0; i < 7; i++) modules[size - 7 + i][8] = ((formatBits >>> (14 - i)) & 1) === 1;

  return modules;
}

function QrCodeSvg({ value }: { value: string }) {
  const { size, pathD } = useMemo(() => {
    const matrix = encodeQrMatrix(value);
    const quiet = 4;
    const dim = matrix.length + quiet * 2;
    const parts: string[] = [];
    for (let r = 0; r < matrix.length; r++) {
      for (let c = 0; c < matrix[r].length; c++) {
        if (matrix[r][c]) {
          parts.push(`M${c + quiet},${r + quiet}h1v1h-1z`);
        }
      }
    }
    return { size: dim, pathD: parts.join("") };
  }, [value]);

  return (
    <svg
      className={styles.qrSvg}
      viewBox={`0 0 ${size} ${size}`}
      role="img"
      aria-label={`Código QR para abrir ${value}`}
      data-testid="miniapp-qr"
    >
      <rect width={size} height={size} fill="#FFFFFF" />
      <path d={pathD} fill="#0F172A" />
    </svg>
  );
}

/* -------------------------------------------------------------------------- */
/* MiniApp Screen                                                             */
/* -------------------------------------------------------------------------- */

export function MiniApp({
  useStore = useRunStore,
  spec: specProp,
  url: urlProp,
  leakId: leakIdProp,
  onViewSummary,
}: MiniAppProps) {
  const storeSpec = useStore((s) => s.spec);
  const storeUrl = useStore((s) => s.url);
  const actions = useStore((s) => s.actions);
  const loading = useStore((s) => s.loading);
  const storeErrors = useStore((s) => s.errors);
  const proposeApp = useStore((s) => s.proposeApp);
  const publishApp = useStore((s) => s.publishApp);
  const editApp = useStore((s) => s.editApp);
  const goToStep = useStore((s) => s.goToStep);

  const activeSpec = specProp !== undefined ? specProp : storeSpec;
  const activeUrl = urlProp !== undefined ? urlProp : storeUrl;

  const [isPublishing, setIsPublishing] = useState(false);
  const [isEditing, setIsEditing] = useState(false);
  const [instruction, setInstruction] = useState("");
  const [appliedVersion, setAppliedVersion] = useState<number | null>(null);
  const [copied, setCopied] = useState(false);

  const replaceableAction = useMemo(
    () => actions.find((a) => a.kind === "replace_with_miniapp") ?? null,
    [actions]
  );
  const candidateLeakId = leakIdProp ?? replaceableAction?.leak_id ?? null;

  const autoProposedRef = useRef<string | null>(null);
  useEffect(() => {
    if (
      specProp === undefined &&
      !storeSpec &&
      candidateLeakId &&
      !loading &&
      autoProposedRef.current !== candidateLeakId
    ) {
      autoProposedRef.current = candidateLeakId;
      void proposeApp(candidateLeakId);
    }
  }, [specProp, storeSpec, candidateLeakId, loading, proposeApp]);

  const miniAppErrors = storeErrors.filter(
    (err) => !err.step || err.step === "miniapp"
  );

  const handlePublish = async () => {
    if (!activeSpec || isPublishing) return;
    setIsPublishing(true);
    try {
      await publishApp(activeSpec.id);
    } finally {
      setIsPublishing(false);
    }
  };

  const handleEdit = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    const trimmed = instruction.trim();
    if (!activeSpec || !trimmed || isEditing) return;

    setIsEditing(true);
    try {
      const updated = await editApp(trimmed, activeSpec.id);
      if (updated) {
        setAppliedVersion(updated.version);
        setInstruction("");
      }
    } finally {
      setIsEditing(false);
    }
  };

  const handleCopyUrl = async () => {
    if (!activeUrl || !navigator.clipboard?.writeText) return;
    try {
      await navigator.clipboard.writeText(activeUrl);
      setCopied(true);
      setTimeout(() => setCopied(false), 2000);
    } catch {
      // Clipboard may be unavailable in restricted contexts.
    }
  };

  const handleViewSummary = () => {
    goToStep("summary");
    onViewSummary?.();
  };

  if (loading && !activeSpec) {
    return (
      <section className={styles.screen} aria-labelledby="miniapp-screen-title">
        <header className={styles.header}>
          <h1 id="miniapp-screen-title" className={styles.title}>
            Tu mini-app propia
          </h1>
        </header>
        <Card padding="lg">
          <div className={styles.loadingBox} role="status">
            <Progress label="El Constructor está diseñando tu mini-app…" />
          </div>
        </Card>
      </section>
    );
  }

  if (!activeSpec) {
    return (
      <section className={styles.screen} aria-labelledby="miniapp-screen-title">
        <header className={styles.header}>
          <h1 id="miniapp-screen-title" className={styles.title}>
            Tu mini-app propia
          </h1>
        </header>

        {miniAppErrors.length > 0 && (
          <div className={styles.errorBox} role="alert">
            {miniAppErrors.map((err, idx) => (
              <p key={`${idx}-${err.code}`}>{err.message}</p>
            ))}
          </div>
        )}

        <Card padding="lg">
          <div className={styles.emptyState}>
            <h2 className={styles.emptyTitle}>
              Aún no hay una mini-app propuesta
            </h2>
            <p className={styles.emptyBody}>
              Elige una suscripción reemplazable en la pantalla de Acciones para
              que el Constructor diseñe tu mini-app a la medida.
            </p>
            {candidateLeakId ? (
              <Button
                type="button"
                variant="primary"
                onClick={() => void proposeApp(candidateLeakId)}
              >
                Generar propuesta
              </Button>
            ) : (
              <Button
                type="button"
                variant="secondary"
                onClick={() => goToStep("actions")}
              >
                Volver a acciones
              </Button>
            )}
          </div>
        </Card>

        <footer className={styles.footer}>
          <a
            href="#summary"
            className={styles.summaryLink}
            onClick={(e) => {
              e.preventDefault();
              handleViewSummary();
            }}
          >
            Ver resumen
          </a>
        </footer>
      </section>
    );
  }

  return (
    <section className={styles.screen} aria-labelledby="miniapp-screen-title">
      <header className={styles.header}>
        <h1 id="miniapp-screen-title" className={styles.title}>
          Tu mini-app propia
        </h1>
        <p className={styles.subtitle}>
          El Constructor diseñó esta aplicación para reemplazar tu suscripción
          sin rentas mensuales.
        </p>
      </header>

      {miniAppErrors.length > 0 && (
        <div className={styles.errorBox} role="alert">
          {miniAppErrors.map((err, idx) => (
            <p key={`${idx}-${err.code}`}>{err.message}</p>
          ))}
        </div>
      )}

      <SpecPreview spec={activeSpec} />

      {!activeUrl ? (
        <Card padding="lg" aria-label="Publicar mini-app">
          <div className={styles.publishBody}>
            <p className={styles.publishText}>
              Publica tu mini-app para obtener un enlace propio y abrirla desde
              tu celular o computadora.
            </p>

            {isPublishing && (
              <div role="status">
                <Progress label="Publicando tu mini-app en línea…" />
              </div>
            )}

            <div className={styles.publishActions}>
              <Button
                type="button"
                variant="primary"
                size="lg"
                loading={isPublishing}
                loadingLabel="Publicando…"
                onClick={() => void handlePublish()}
              >
                Publicar
              </Button>
            </div>
          </div>
        </Card>
      ) : (
        <Card
          tone="savings"
          padding="lg"
          aria-label="Mini-app publicada"
          data-testid="miniapp-published-card"
        >
          <div className={styles.publishedLayout}>
            <div className={styles.publishedInfo}>
              <div className={styles.publishedHeadingRow}>
                <h2 className={styles.publishedHeading}>
                  Tu mini-app está en línea
                </h2>
                <Badge tone="savings">Publicada</Badge>
              </div>

              <code className={styles.urlBox} data-testid="miniapp-url">
                {activeUrl}
              </code>

              <div className={styles.openLinkRow}>
                <a
                  href={activeUrl}
                  target="_blank"
                  rel="noopener noreferrer"
                  className={styles.openButtonLink}
                >
                  Abrir
                </a>
                <Button
                  type="button"
                  variant="secondary"
                  size="sm"
                  onClick={() => void handleCopyUrl()}
                >
                  {copied ? "Enlace copiado" : "Copiar enlace"}
                </Button>
              </div>
            </div>

            <div className={styles.qrContainer}>
              <QrCodeSvg value={activeUrl} />
              <span className={styles.qrCaption}>
                Escanea con tu celular
              </span>
            </div>
          </div>
        </Card>
      )}

      <Card padding="lg" aria-label="Editar mini-app">
        <form className={styles.editForm} onSubmit={(e) => void handleEdit(e)}>
          <div className={styles.editFieldGroup}>
            <label htmlFor="miniapp-edit-input" className={styles.editLabel}>
              Pide un cambio…
            </label>
            <div className={styles.editInputRow}>
              <input
                id="miniapp-edit-input"
                type="text"
                className={styles.editInput}
                placeholder="Pide un cambio… (ej. agrega campo de descuento)"
                value={instruction}
                onChange={(e) => setInstruction(e.target.value)}
                disabled={isEditing}
              />
              <Button
                type="submit"
                variant="primary"
                loading={isEditing}
                loadingLabel="Aplicando…"
                disabled={isEditing || instruction.trim().length === 0}
              >
                Aplicar cambio
              </Button>
            </div>

            <div className={styles.suggestionsRow}>
              {EDIT_SUGGESTIONS.map((suggestion) => (
                <button
                  key={suggestion}
                  type="button"
                  className={styles.suggestionChip}
                  disabled={isEditing}
                  onClick={() => setInstruction(suggestion)}
                >
                  {suggestion}
                </button>
              ))}
            </div>
          </div>

          {isEditing && (
            <div role="status">
              <Progress label="Aplicando cambio a tu mini-app…" />
            </div>
          )}

          {appliedVersion !== null && !isEditing && (
            <div
              className={styles.appliedBanner}
              role="status"
              data-testid="miniapp-version-applied"
            >
              Versión {appliedVersion} aplicada
            </div>
          )}
        </form>
      </Card>

      <footer className={styles.footer}>
        <a
          href="#summary"
          className={styles.summaryLink}
          onClick={(e) => {
            e.preventDefault();
            handleViewSummary();
          }}
        >
          Ver resumen
        </a>
      </footer>
    </section>
  );
}
