/**
 * AgentField — subtle Linear+Vercel lavender-blue & cyan WebGPU particle field backed by vgpu,
 * with automatic CSS fallback when WebGPU is unavailable, initialization fails,
 * or `prefers-reduced-motion: reduce` is enabled.
 *
 * - Capped at 30 fps (`frameLoop(..., { fps: 30 })`).
 * - Pauses completely while `document.visibilityState === "hidden"`.
 * - Accelerates smoothly whenever `eventKey` changes or `active` is true.
 */
import { useEffect, useRef, useState, type ReactNode } from "react";
import type { Effect, FrameLoopHandle, Surface } from "vgpu";
import { getVgpuRuntime } from "./runtime";
import { getAgentFieldShader } from "./shaders";
import {
  hasWebGPUSupport,
  isDocumentHidden,
  prefersReducedMotion,
  readThemeMode,
  subscribeReducedMotion,
  subscribeThemeMode,
  subscribeVisibility,
  type BondThemeMode,
} from "./support";
import styles from "./AgentField.module.css";

export type AgentFieldTone = "savings" | "info" | "attention" | "danger";
export type AgentFieldVariant = "backdrop" | "orb";

export interface AgentFieldProps {
  /** Whether agents are currently active (elevates particle speed and glow). */
  active?: boolean;
  /** Stops the backdrop render loop when the owning scene is paused. */
  paused?: boolean;
  /** Changing this key triggers a brief acceleration burst on new agent events. */
  eventKey?: string | number | null;
  /** Semantic accent tone matching Bond's palette. Defaults to "savings". */
  tone?: AgentFieldTone;
  /** "backdrop" for TeamMap stage, "orb" for AgentPresence circular aura. */
  variant?: AgentFieldVariant;
  /** Custom CSS fallback rendered when WebGPU is inactive; defaults to built-in CSS layer. */
  fallback?: ReactNode;
  /** Frame rate cap (defaults to 30, always clamped to <= 30). */
  maxFps?: number;
  className?: string;
}

const MAX_FPS = 30;

/** Normalized RGB colors matching Bond's Linear+Vercel dark ("noche") and light ("claro") tokens. */
const TONE_RGB: Record<BondThemeMode, Record<AgentFieldTone, readonly [number, number, number]>> = {
  noche: {
    savings: [0.369, 0.416, 0.824], // #5e6ad2 (Linear lavender-blue)
    info: [0.0, 0.439, 0.953], // #0070f3 (Vercel signal blue)
    attention: [0.961, 0.651, 0.137], // #f5a623
    danger: [0.933, 0.267, 0.267], // #ee4444
  },
  claro: {
    savings: [0.369, 0.416, 0.824], // #5e6ad2
    info: [0.0, 0.439, 0.953], // #0070f3
    attention: [0.671, 0.341, 0.039], // #ab570a
    danger: [0.773, 0.0, 0.0], // #c50000
  },
};

export function AgentField({
  active = false,
  paused = false,
  eventKey = null,
  tone = "savings",
  variant = "backdrop",
  fallback,
  maxFps = MAX_FPS,
  className,
}: AgentFieldProps) {
  const canvasRef = useRef<HTMLCanvasElement | null>(null);
  const [reducedMotion, setReducedMotion] = useState<boolean>(() => prefersReducedMotion());
  const [renderer, setRenderer] = useState<"webgpu" | "fallback">("fallback");

  // Mutable refs read inside the 30fps loop without recreating GPU resources
  const activeRef = useRef(active);
  const toneRef = useRef<AgentFieldTone>(tone);
  const variantRef = useRef<AgentFieldVariant>(variant);
  const themeRef = useRef<BondThemeMode>(readThemeMode());
  const boostRef = useRef(0);
  const lastEventKeyRef = useRef<string | number | null>(eventKey);

  activeRef.current = active;
  toneRef.current = tone;
  variantRef.current = variant;

  useEffect(() => {
    if (eventKey !== null && eventKey !== lastEventKeyRef.current) {
      lastEventKeyRef.current = eventKey;
      boostRef.current = 1.0;
    }
  }, [eventKey]);

  useEffect(() => subscribeReducedMotion(setReducedMotion), []);

  useEffect(() => subscribeThemeMode((mode) => {
    themeRef.current = mode;
  }), []);

  const fpsCap = Math.min(MAX_FPS, Math.max(1, Math.round(maxFps)));
  const canTryWebGPU = !paused && variant === "backdrop" && !reducedMotion && hasWebGPUSupport();

  useEffect(() => {
    if (!canTryWebGPU) {
      setRenderer("fallback");
      return;
    }

    const canvas = canvasRef.current;
    if (!canvas) {
      setRenderer("fallback");
      return;
    }

    let cancelled = false;
    let surf: Surface | null = null;
    let fx: Effect | null = null;
    let loop: FrameLoopHandle | null = null;
    let unsubVisibility: (() => void) | null = null;

    const cleanupGpu = () => {
      try {
        loop?.stop();
      } catch {
        /* ignore */
      }
      loop = null;
      try {
        fx?.dispose();
      } catch {
        /* ignore */
      }
      fx = null;
      try {
        surf?.dispose();
      } catch {
        /* ignore */
      }
      surf = null;
    };

    void (async () => {
      try {
        const [runtime, shader] = await Promise.all([
          getVgpuRuntime(),
          getAgentFieldShader(),
        ]);

        if (cancelled || !runtime) {
          if (!cancelled) setRenderer("fallback");
          return;
        }

        const { gpu, surface, effect, frameLoop } = runtime;
        surf = surface(gpu, canvas, {
          dpr: [1, 2],
          alphaMode: "premultiplied",
          clearColor: [0, 0, 0, 0],
          autoResize: true,
        });

        const initialTheme = themeRef.current;
        const [r, g, b] = TONE_RGB[initialTheme][toneRef.current];
        const [w, h] = surf.size;

        fx = effect(gpu, shader, {
          set: {
            params: {
              motion: [0, 1, activeRef.current ? 0.65 : 0.25, initialTheme === "claro" ? 1 : 0],
              viewport: [Math.max(w, 1), Math.max(h, 1), variantRef.current === "orb" ? 1 : 0, 0],
              tone_color: [r, g, b, variantRef.current === "orb" ? 0.85 : 0.72],
            },
          },
        });

        let simTime = 0;
        let lastTickMs = performance.now();

        const renderTick = (f: Parameters<Parameters<typeof frameLoop>[1]>[0]) => {
          if (!surf || !fx || surf.disposed) return;

          const now = performance.now();
          const dt = Math.min(0.1, Math.max(0, (now - lastTickMs) / 1000));
          lastTickMs = now;

          // Smoothly decay event burst back to steady ambient drift
          boostRef.current = Math.max(0, boostRef.current - dt * 0.85);
          const baseSpeed = activeRef.current ? 1.55 : 0.75;
          const speed = baseSpeed + boostRef.current * 2.1;
          simTime += dt * speed;

          const intensity = Math.min(
            1,
            (activeRef.current ? 0.68 : 0.28) + boostRef.current * 0.42
          );
          const mode = themeRef.current;
          const [tr, tg, tb] = TONE_RGB[mode][toneRef.current];
          const [sw, sh] = surf.size;

          fx.set({
            params: {
              motion: [simTime, speed, intensity, mode === "claro" ? 1 : 0],
              viewport: [
                Math.max(sw, 1),
                Math.max(sh, 1),
                variantRef.current === "orb" ? 1 : 0,
                0,
              ],
              tone_color: [tr, tg, tb, variantRef.current === "orb" ? 0.85 : 0.72],
            },
          });

          f.pass(surf, fx);
        };

        const startLoop = () => {
          if (cancelled || loop || isDocumentHidden()) return;
          lastTickMs = performance.now();
          try {
            loop = frameLoop(gpu, renderTick, { fps: fpsCap });
          } catch {
            cleanupGpu();
            if (!cancelled) setRenderer("fallback");
          }
        };

        const stopLoop = () => {
          if (!loop) return;
          try {
            loop.stop();
          } catch {
            /* ignore */
          }
          loop = null;
        };

        unsubVisibility = subscribeVisibility((hidden) => {
          if (hidden) {
            stopLoop();
          } else {
            startLoop();
          }
        });

        setRenderer("webgpu");
        startLoop();
      } catch {
        cleanupGpu();
        if (!cancelled) setRenderer("fallback");
      }
    })();

    return () => {
      cancelled = true;
      unsubVisibility?.();
      unsubVisibility = null;
      cleanupGpu();
    };
  }, [canTryWebGPU, fpsCap]);

  const fallbackOrbToneClass =
    tone === "attention"
      ? styles.fallbackOrbAttention
      : tone === "danger"
        ? styles.fallbackOrbDanger
        : tone === "info"
          ? styles.fallbackOrbInfo
          : "";

  const defaultFallback =
    variant === "orb" ? (
      <div
        className={`${styles.fallbackOrb} ${active ? styles.fallbackOrbActive : ""} ${fallbackOrbToneClass}`}
      />
    ) : (
      <div
        className={`${styles.fallbackBackdrop} ${active ? styles.fallbackBackdropActive : ""}`}
      />
    );

  return (
    <div
      className={`${styles.root} ${variant === "orb" ? styles.orb : ""} ${className ?? ""}`}
      data-vgpu="agent-field"
      data-renderer={renderer}
      data-variant={variant}
      aria-hidden="true"
    >
      {renderer === "fallback" && (
        <div className={styles.fallbackLayer} data-vgpu-fallback="true">
          {fallback ?? defaultFallback}
        </div>
      )}
      {canTryWebGPU && (
        <canvas
          ref={canvasRef}
          className={styles.canvas}
          style={{ opacity: renderer === "webgpu" ? 1 : 0 }}
        />
      )}
    </div>
  );
}

export default AgentField;
