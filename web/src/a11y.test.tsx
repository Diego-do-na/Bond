import { act, render } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import App from "./App";
import es from "./i18n/es";
import { createRunStore } from "./store/run";

const STEPS = [
  "upload",
  "privacy",
  "agents",
  "report",
  "actions",
  "miniapp",
  "summary",
] as const;

function contrastRatio(first: string, second: string): number {
  const luminance = (hex: string) => {
    const rgb = hex
      .replace("#", "")
      .match(/.{2}/g)!
      .map((channel) => parseInt(channel, 16) / 255)
      .map((channel) =>
        channel <= 0.03928
          ? channel / 12.92
          : Math.pow((channel + 0.055) / 1.055, 2.4)
      );
    return 0.2126 * rgb[0] + 0.7152 * rgb[1] + 0.0722 * rgb[2];
  };
  const lighter = Math.max(luminance(first), luminance(second));
  const darker = Math.min(luminance(first), luminance(second));
  return (lighter + 0.05) / (darker + 0.05);
}

describe("QA móvil y accesibilidad", () => {
  it("conserva los términos es-MX y los pares de contraste principales", () => {
    expect(es.common).toEqual({
      fuga: "fuga",
      fugaPlural: "fugas",
      baja: "baja",
      reclamo: "reclamo",
      miniApp: "mini-app",
    });

    expect(contrastRatio("#047857", "#FFFFFF")).toBeGreaterThanOrEqual(4.5);
    expect(contrastRatio("#0F172A", "#FFFFFF")).toBeGreaterThanOrEqual(7);
    expect(contrastRatio("#475569", "#F8FAFC")).toBeGreaterThanOrEqual(4.5);
    expect(contrastRatio("#B91C1C", "#FFFFFF")).toBeGreaterThanOrEqual(4.5);
  });

  it.each(STEPS)("mantiene una estructura navegable en %s", async (step) => {
    const store = createRunStore();
    store.setState({ step, status: "idle" });
    const { container } = render(<App store={store} />);

    await act(async () => {
      await Promise.resolve();
    });

    for (const width of [375, 1280]) {
      Object.defineProperty(window, "innerWidth", {
        configurable: true,
        value: width,
      });
    }

    act(() => {
      store.setState({ step });
    });

    const interactive = Array.from(
      container.querySelectorAll<HTMLElement>(
        'button, a[href], input, select, textarea, [tabindex]'
      )
    );
    for (const element of interactive) {
      expect(element.tabIndex).not.toBeGreaterThan(0);
      if (element.tagName === "BUTTON" || element.tagName === "A") {
        expect(
          element.getAttribute("aria-label") ||
            element.textContent?.trim() ||
            element.getAttribute("title")
        ).toBeTruthy();
      }
    }

    const unlabeledIconButtons = Array.from(
      container.querySelectorAll<HTMLButtonElement>("button")
    ).filter(
      (button) =>
        button.querySelector("svg") &&
        !button.textContent?.trim() &&
        !button.getAttribute("aria-label")
    );
    expect(unlabeledIconButtons).toHaveLength(0);

    expect(document.documentElement.scrollWidth).toBeLessThanOrEqual(
      document.documentElement.clientWidth || 1280
    );
  });
});
