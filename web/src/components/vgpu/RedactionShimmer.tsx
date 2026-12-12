/**
 * RedactionShimmer — WebGPU shimmer accent for redacted privacy tokens/blocks,
 * with automatic CSS fallback when WebGPU is unavailable, initialization fails,
 * or `prefers-reduced-motion: reduce` is enabled.
 *
 * - Rounded corners (`6px` inline / `8px` block), Linear+Vercel lavender-blue & cyan privacy surface.
 * - Capped at 30 fps and pauses when the browser tab is hidden.
 */
import { useEffect, useRef, useState, type ReactNode } from "react";
import type { Effect, FrameLoopHandle, Surface } from "vgpu";
import { getVgpuRuntime } from "./runtime";
import { getRedactionShimmerShader } from "./shaders";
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
import styles from "./RedactionShimmer.module.css";

export interface RedactionShimmerProps {
  /** Whether the shimmer sweep is active. Defaults to true. */
  active?: boolean;
  /** Inline token badge or block container. Defaults to "inline". */
  display?: "inline" | "block";
  /** Text or redacted content rendered cleanly above the shimmer layer. */
  children?: ReactNode;
  /** Frame rate cap (defaults to 30, always clamped to <= 30). */
  maxFps?: number;
  className?: string;
}

const MAX_FPS = 30;

export function RedactionShimmer({
  active = true,
  display = "inline",
  children,
  maxFps = MAX_FPS,
  className,
}: RedactionShimmerProps) {
  const canvasRef = useRef<HTMLCanvasElement | null>(null);
  const [reducedMotion, setReducedMotion] = useState<boolean>(() => prefersReducedMotion());
  const [renderer, setRenderer] = useState<"webgpu" | "fallback">("fallback");

  const activeRef = useRef(active);
  const themeRef = useRef<BondThemeMode>(readThemeMode());
  activeRef.current = active;

  useEffect(() => subscribeReducedMotion(setReducedMotion), []);
  useEffect(
    () =>
      subscribeThemeMode((mode) => {
        themeRef.current = mode;
      }),
    []
  );

  const fpsCap = Math.min(MAX_FPS, Math.max(1, Math.round(maxFps)));
  const canTryWebGPU = active && !reducedMotion && hasWebGPUSupport();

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
    let finishTimer: number | null = null;
    let animationFinished = false;

    const cleanupGpu = () => {
      try {
        loop?.stop();
      } catch {
        /* ignore */
      }
      loop = null;
      if (finishTimer !== null) {
        window.clearTimeout(finishTimer);
        finishTimer = null;
      }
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
          getRedactionShimmerShader(),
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

        const [w, h] = surf.size;
        fx = effect(gpu, shader, {
          set: {
            params: {
              motion: [0, activeRef.current ? 1 : 0, themeRef.current === "claro" ? 1 : 0, 0],
              viewport: [Math.max(w, 1), Math.max(h, 1), 0, 0],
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
          simTime += dt;

          const [sw, sh] = surf.size;
          fx.set({
            params: {
              motion: [
                simTime,
                activeRef.current ? 1 : 0,
                themeRef.current === "claro" ? 1 : 0,
                0,
              ],
              viewport: [Math.max(sw, 1), Math.max(sh, 1), 0, 0],
            },
          });

          f.pass(surf, fx);
        };

        const startLoop = () => {
          if (cancelled || animationFinished || loop || isDocumentHidden()) return;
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
        // Match the CSS fallback sweep; privacy accents do not run unattended.
        finishTimer = window.setTimeout(() => {
          animationFinished = true;
          stopLoop();
        }, 2400);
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

  const Tag = display === "block" ? "div" : "span";

  return (
    <Tag
      className={`${styles.root} ${display === "block" ? styles.block : styles.inline} ${className ?? ""}`}
      data-vgpu="redaction-shimmer"
      data-renderer={renderer}
      data-active={active ? "true" : "false"}
    >
      {renderer === "fallback" && (
        <span
          className={`${styles.fallbackSweep} ${active ? styles.fallbackSweepActive : ""}`}
          data-vgpu-fallback="true"
          aria-hidden="true"
        />
      )}
      {canTryWebGPU && (
        <canvas
          ref={canvasRef}
          className={styles.canvas}
          style={{ opacity: renderer === "webgpu" ? 1 : 0 }}
          aria-hidden="true"
        />
      )}
      <span className={styles.content}>{children}</span>
    </Tag>
  );
}

export default RedactionShimmer;
