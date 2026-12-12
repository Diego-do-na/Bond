/**
 * Shared GSAP entrance for the Apps screens. No-op under reduced motion and
 * where `window.matchMedia` is missing (Vitest/jsdom).
 */
import gsap from "gsap";

export function revealIn(root: HTMLElement | null, selector: string): (() => void) | undefined {
  if (!root || typeof window.matchMedia !== "function") return undefined;

  const mm = gsap.matchMedia();
  mm.add("(prefers-reduced-motion: no-preference)", () => {
    const targets = root.querySelectorAll(selector);
    if (targets.length === 0) return;
    // CSS transitions on `transform` would fight the tween; clearProps hands
    // both back afterwards so the -2px hover lift keeps working.
    gsap.set(targets, { transition: "none" });
    gsap.from(targets, {
      opacity: 0,
      y: 12,
      duration: 0.42,
      ease: "power3.out",
      stagger: 0.05,
      clearProps: "opacity,transform,transition",
    });
  });
  return () => mm.revert();
}
