/**
 * Shared lazy vgpu runtime manager.
 *
 * - Dynamically imports `vgpu` only when WebGPU is actually supported.
 * - Shares a single `Gpu` context across all mounted Bond accents so multiple
 *   `AgentPresence` / `TeamMap` instances never exhaust browser WebGPU devices.
 * - Swallows initialization failures cleanly (returning `null`) so callers fall
 *   back to CSS with zero console errors.
 */
import type {
  Effect,
  EffectOptions,
  Frame,
  FrameLoopHandle,
  FrameLoopOptions,
  Gpu,
  ShaderSource,
  Surface,
  SurfaceCanvas,
  SurfaceOptions,
} from "vgpu";
import { hasWebGPUSupport } from "./support";

export interface VgpuRuntime {
  gpu: Gpu;
  surface: (gpu: Gpu, canvas: SurfaceCanvas, opts?: SurfaceOptions) => Surface;
  effect: (gpu: Gpu, source: ShaderSource, opts?: EffectOptions) => Effect;
  frameLoop: (
    gpu: Gpu,
    cb: (frame: Frame) => void,
    opts?: FrameLoopOptions
  ) => FrameLoopHandle;
}

let runtimePromise: Promise<VgpuRuntime | null> | null = null;
let testOverride: (() => Promise<VgpuRuntime | null>) | null = null;

/**
 * Returns the shared vgpu runtime, or `null` if WebGPU is unavailable or fails
 * to initialize. Cached after the first attempt.
 */
export function getVgpuRuntime(): Promise<VgpuRuntime | null> {
  if (testOverride) {
    return testOverride();
  }
  if (!hasWebGPUSupport()) {
    return Promise.resolve(null);
  }
  if (!runtimePromise) {
    runtimePromise = (async () => {
      try {
        const mod = await import("vgpu");
        const gpu = await mod.init();
        return {
          gpu,
          surface: mod.surface,
          effect: mod.effect,
          frameLoop: mod.frameLoop,
        };
      } catch {
        return null;
      }
    })();
  }
  return runtimePromise;
}

/**
 * Test-only hook to inject a deterministic mock runtime (e.g. `vgpu/mock`)
 * or reset cached runtime state between tests.
 */
export function __setVgpuRuntimeForTests(
  factory: (() => Promise<VgpuRuntime | null>) | null
): void {
  testOverride = factory;
  runtimePromise = null;
}
