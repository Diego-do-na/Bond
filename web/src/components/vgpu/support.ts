/**
 * Capability detection and environment subscriptions for vgpu accents.
 * All helpers are safe in SSR, jsdom, Safari, and Firefox without WebGPU.
 */

export type BondThemeMode = "noche" | "claro";

/** Returns true only when the browser exposes a WebGPU navigator.gpu adapter entrypoint. */
export function hasWebGPUSupport(): boolean {
  if (typeof window === "undefined" || typeof navigator === "undefined") {
    return false;
  }
  const nav = navigator as Navigator & {
    gpu?: { requestAdapter?: () => Promise<unknown> };
  };
  return Boolean(nav.gpu && typeof nav.gpu.requestAdapter === "function");
}

/** Returns true when the user prefers reduced motion. */
export function prefersReducedMotion(): boolean {
  if (typeof window === "undefined" || typeof window.matchMedia !== "function") {
    return false;
  }
  try {
    return window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  } catch {
    return false;
  }
}

/** Subscribes to changes in prefers-reduced-motion. */
export function subscribeReducedMotion(onChange: (reduced: boolean) => void): () => void {
  if (typeof window === "undefined" || typeof window.matchMedia !== "function") {
    return () => {};
  }
  let mql: MediaQueryList;
  try {
    mql = window.matchMedia("(prefers-reduced-motion: reduce)");
  } catch {
    return () => {};
  }
  const handler = (event: MediaQueryListEvent) => onChange(event.matches);
  if (typeof mql.addEventListener === "function") {
    mql.addEventListener("change", handler);
    return () => mql.removeEventListener("change", handler);
  }
  return () => {};
}

/** Returns true when the page is currently hidden (background tab). */
export function isDocumentHidden(): boolean {
  if (typeof document === "undefined") return false;
  return document.visibilityState === "hidden";
}

/** Subscribes to tab visibility changes so GPU loops pause when hidden. */
export function subscribeVisibility(onChange: (hidden: boolean) => void): () => void {
  if (typeof document === "undefined") return () => {};
  const handler = () => onChange(document.visibilityState === "hidden");
  document.addEventListener("visibilitychange", handler);
  return () => document.removeEventListener("visibilitychange", handler);
}

/** Reads the active Bond theme ("noche" by default, "claro" when set on <html>). */
export function readThemeMode(): BondThemeMode {
  if (typeof document === "undefined") return "noche";
  return document.documentElement.getAttribute("data-theme") === "claro" ? "claro" : "noche";
}

/** Subscribes to dark/light theme toggles on document.documentElement. */
export function subscribeThemeMode(onChange: (mode: BondThemeMode) => void): () => void {
  if (typeof document === "undefined" || typeof MutationObserver === "undefined") {
    return () => {};
  }
  const observer = new MutationObserver(() => {
    onChange(readThemeMode());
  });
  observer.observe(document.documentElement, {
    attributes: true,
    attributeFilter: ["data-theme"],
  });
  return () => observer.disconnect();
}
