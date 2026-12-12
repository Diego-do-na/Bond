import { act, cleanup, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import type { Effect, Frame, FrameLoopHandle, Gpu, Surface } from "vgpu";
import { AgentPresence } from "../AgentPresence";
import { AgentField } from "./AgentField";
import { RedactionShimmer } from "./RedactionShimmer";
import { __setVgpuRuntimeForTests, type VgpuRuntime } from "./runtime";
import { getAgentFieldShader, getRedactionShimmerShader } from "./shaders";
import { hasWebGPUSupport } from "./support";

const originalGpu = (navigator as Navigator & { gpu?: unknown }).gpu;
const originalMatchMedia = window.matchMedia;
const originalVisibilityDescriptor = Object.getOwnPropertyDescriptor(
  Document.prototype,
  "visibilityState"
);

function setNavigatorGpu(value: unknown) {
  Object.defineProperty(navigator, "gpu", {
    configurable: true,
    writable: true,
    value,
  });
}

function setReducedMotion(matches: boolean) {
  Object.defineProperty(window, "matchMedia", {
    configurable: true,
    writable: true,
    value: vi.fn((query: string) => ({
      matches: query.includes("prefers-reduced-motion") ? matches : false,
      media: query,
      onchange: null,
      addEventListener: vi.fn(),
      removeEventListener: vi.fn(),
      addListener: vi.fn(),
      removeListener: vi.fn(),
      dispatchEvent: vi.fn(),
    })),
  });
}

function setVisibilityState(state: "visible" | "hidden") {
  Object.defineProperty(document, "visibilityState", {
    configurable: true,
    get: () => state,
  });
}

function createFakeRuntime() {
  const stopSpies: Array<ReturnType<typeof vi.fn>> = [];
  const effectSetSpy = vi.fn();
  const effectDisposeSpy = vi.fn();
  const surfaceDisposeSpy = vi.fn();
  const framePassSpy = vi.fn();
  let lastTick: ((frame: Frame) => void) | null = null;
  const loopOpts: Array<{ fps?: number } | undefined> = [];

  const fakeSurface = {
    size: [640, 320] as readonly [number, number],
    texelSize: [1 / 640, 1 / 320] as readonly [number, number],
    disposed: false,
    dispose: surfaceDisposeSpy,
  } as unknown as Surface;

  const fakeEffect = {
    set: effectSetSpy,
    dispose: effectDisposeSpy,
  } as unknown as Effect;

  const runtime: VgpuRuntime = {
    gpu: {} as Gpu,
    surface: vi.fn(() => fakeSurface),
    effect: vi.fn(() => fakeEffect),
    frameLoop: vi.fn((_gpu, cb, opts) => {
      lastTick = cb;
      loopOpts.push(opts);
      const stop = vi.fn();
      stopSpies.push(stop);
      return { stop } as FrameLoopHandle;
    }),
  };

  const runTick = () => {
    lastTick?.({ pass: framePassSpy } as unknown as Frame);
  };

  return {
    runtime,
    stopSpies,
    effectSetSpy,
    effectDisposeSpy,
    surfaceDisposeSpy,
    framePassSpy,
    loopOpts,
    runTick,
  };
}

afterEach(() => {
  cleanup();
  __setVgpuRuntimeForTests(null);
  setNavigatorGpu(originalGpu);
  window.matchMedia = originalMatchMedia;
  if (originalVisibilityDescriptor) {
    Object.defineProperty(Document.prototype, "visibilityState", originalVisibilityDescriptor);
  }
  setVisibilityState("visible");
  vi.restoreAllMocks();
});

describe("vgpu WGSL shader reflection", () => {
  it("prepares AgentField and RedactionShimmer WGSL shaders cleanly", async () => {
    const fieldShader = await getAgentFieldShader();
    const shimmerShader = await getRedactionShimmerShader();

    expect(fieldShader.wgsl).toContain("fs_main");
    expect(fieldShader.reflection).toBeDefined();
    expect(shimmerShader.wgsl).toContain("fs_main");
    expect(shimmerShader.reflection).toBeDefined();
  });
});

describe("AgentField", () => {
  it("falls back to CSS with zero console errors when WebGPU is unavailable", () => {
    const errorSpy = vi.spyOn(console, "error").mockImplementation(() => {});
    setNavigatorGpu(undefined);
    expect(hasWebGPUSupport()).toBe(false);

    const { container } = render(
      <AgentField fallback={<div data-testid="custom-css-fallback" />} />
    );

    const root = container.querySelector('[data-vgpu="agent-field"]');
    expect(root).toHaveAttribute("data-renderer", "fallback");
    expect(screen.getByTestId("custom-css-fallback")).toBeInTheDocument();
    expect(container.querySelector("canvas")).not.toBeInTheDocument();
    expect(errorSpy).not.toHaveBeenCalled();
  });

  it("stays in CSS fallback when prefers-reduced-motion is enabled even with WebGPU", () => {
    setNavigatorGpu({ requestAdapter: vi.fn() });
    setReducedMotion(true);
    const factory = vi.fn(async () => createFakeRuntime().runtime);
    __setVgpuRuntimeForTests(factory);

    const { container } = render(<AgentField active />);
    const root = container.querySelector('[data-vgpu="agent-field"]');
    expect(root).toHaveAttribute("data-renderer", "fallback");
    expect(factory).not.toHaveBeenCalled();
  });

  it("keeps the backdrop in a static fallback while its owning scene is paused", () => {
    setNavigatorGpu({ requestAdapter: vi.fn() });
    setReducedMotion(false);
    const factory = vi.fn(async () => createFakeRuntime().runtime);
    __setVgpuRuntimeForTests(factory);

    const { container } = render(<AgentField active paused />);
    const root = container.querySelector('[data-vgpu="agent-field"]');
    expect(root).toHaveAttribute("data-renderer", "fallback");
    expect(container.querySelector("canvas")).not.toBeInTheDocument();
    expect(factory).not.toHaveBeenCalled();
  });

  it("initializes WebGPU at <=30 fps, pauses when tab is hidden, and cleans up on unmount", async () => {
    setNavigatorGpu({ requestAdapter: vi.fn() });
    setReducedMotion(false);
    setVisibilityState("visible");

    const fake = createFakeRuntime();
    __setVgpuRuntimeForTests(async () => fake.runtime);

    const { container, unmount, rerender } = render(
      <AgentField active eventKey="ev-1" maxFps={60} />
    );

    const root = container.querySelector('[data-vgpu="agent-field"]');
    await waitFor(() => {
      expect(root).toHaveAttribute("data-renderer", "webgpu");
    });

    // Capped at 30 fps even though maxFps=60 was requested
    expect(fake.loopOpts[0]).toEqual({ fps: 30 });

    // Running a frame tick updates params and encodes a pass
    fake.runTick();
    expect(fake.effectSetSpy).toHaveBeenCalled();
    expect(fake.framePassSpy).toHaveBeenCalledTimes(1);

    // New agent event triggers boost on next tick
    rerender(<AgentField active eventKey="ev-2" maxFps={60} />);
    fake.runTick();
    expect(fake.framePassSpy).toHaveBeenCalledTimes(2);

    // Tab hidden pauses the loop
    act(() => {
      setVisibilityState("hidden");
      document.dispatchEvent(new Event("visibilitychange"));
    });
    expect(fake.stopSpies[0]).toHaveBeenCalledTimes(1);

    // Tab visible restarts the loop at 30 fps
    act(() => {
      setVisibilityState("visible");
      document.dispatchEvent(new Event("visibilitychange"));
    });
    expect(fake.loopOpts).toHaveLength(2);
    expect(fake.loopOpts[1]).toEqual({ fps: 30 });

    // Unmount disposes loop, effect, and surface
    unmount();
    expect(fake.stopSpies[1]).toHaveBeenCalledTimes(1);
    expect(fake.effectDisposeSpy).toHaveBeenCalledTimes(1);
    expect(fake.surfaceDisposeSpy).toHaveBeenCalledTimes(1);
  });

  it("falls back cleanly without console errors if WebGPU init fails", async () => {
    const errorSpy = vi.spyOn(console, "error").mockImplementation(() => {});
    setNavigatorGpu({ requestAdapter: vi.fn() });
    setReducedMotion(false);
    __setVgpuRuntimeForTests(async () => {
      throw new Error("Adapter lost");
    });

    const { container } = render(<AgentField active />);
    const root = container.querySelector('[data-vgpu="agent-field"]');

    await waitFor(() => {
      expect(root).toHaveAttribute("data-renderer", "fallback");
    });
    expect(container.querySelector('[data-vgpu-fallback="true"]')).toBeInTheDocument();
    expect(errorSpy).not.toHaveBeenCalled();
  });
});

describe("RedactionShimmer", () => {
  it("renders redacted content with CSS fallback when WebGPU is unavailable", () => {
    setNavigatorGpu(undefined);
    const { container } = render(<RedactionShimmer>[CUENTA-1]</RedactionShimmer>);

    expect(screen.getByText("[CUENTA-1]")).toBeInTheDocument();
    const root = container.querySelector('[data-vgpu="redaction-shimmer"]');
    expect(root).toHaveAttribute("data-renderer", "fallback");
    expect(container.querySelector('[data-vgpu-fallback="true"]')).toBeInTheDocument();
  });

  it("initializes WebGPU at 30 fps and pauses when hidden", async () => {
    setNavigatorGpu({ requestAdapter: vi.fn() });
    setReducedMotion(false);
    setVisibilityState("visible");

    const fake = createFakeRuntime();
    __setVgpuRuntimeForTests(async () => fake.runtime);

    const { container, unmount } = render(
      <RedactionShimmer display="block" maxFps={120}>
        [NOMBRE-1]
      </RedactionShimmer>
    );

    const root = container.querySelector('[data-vgpu="redaction-shimmer"]');
    await waitFor(() => {
      expect(root).toHaveAttribute("data-renderer", "webgpu");
    });

    expect(fake.loopOpts[0]).toEqual({ fps: 30 });
    fake.runTick();
    expect(fake.framePassSpy).toHaveBeenCalledTimes(1);

    act(() => {
      setVisibilityState("hidden");
      document.dispatchEvent(new Event("visibilitychange"));
    });
    expect(fake.stopSpies[0]).toHaveBeenCalledTimes(1);

    unmount();
    expect(fake.effectDisposeSpy).toHaveBeenCalledTimes(1);
    expect(fake.surfaceDisposeSpy).toHaveBeenCalledTimes(1);
  });
});

describe("AgentPresence integration", () => {
  it("renders orb AgentField while working or waiting and omits it when idle", () => {
    setNavigatorGpu(undefined);
    const { container, rerender } = render(
      <AgentPresence state="working" label="Consultor" detail="Analizando…" />
    );

    expect(screen.getByRole("status")).toBeInTheDocument();
    expect(container.querySelector('[data-vgpu="agent-field"][data-variant="orb"]')).toBeInTheDocument();

    rerender(<AgentPresence state="idle" label="Consultor" />);
    expect(container.querySelector('[data-vgpu="agent-field"]')).not.toBeInTheDocument();
  });
});
