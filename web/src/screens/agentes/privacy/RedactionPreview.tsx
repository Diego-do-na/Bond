/**
 * RedactionPreview: before/after sample of the local PII redaction, with a GSAP
 * sweep that "blacks out" each token once. Static and fully readable when motion
 * is reduced or unavailable.
 */
import { useRef, useState } from "react";
import { useGSAP } from "@gsap/react";
import gsap from "gsap";
import type { PrivacySummary } from "../../../api/v2";
import { Button } from "../../../components/ui";
import styles from "./PrivacyTab.module.css";

const TOKEN_PATTERN = /(\[[^\]\n]+\])/;
const MOTION_QUERY = "(prefers-reduced-motion: no-preference)";

export function canAnimate(): boolean {
  return typeof window !== "undefined" && typeof window.matchMedia === "function";
}

/** Splits a redacted line so each `[TOKEN]` can be highlighted on its own. */
function renderTokens(line: string) {
  return line.split(TOKEN_PATTERN).map((part, index) =>
    index % 2 === 1 ? (
      <span key={index} className={styles.token}>
        {part}
        <span className={styles.tokenCover} data-cover />
      </span>
    ) : (
      part
    )
  );
}

export function RedactionPreview({ lines }: { lines: PrivacySummary["sample"] }) {
  const rootRef = useRef<HTMLDivElement>(null);
  const [run, setRun] = useState(0);
  const motionAllowed = canAnimate() && window.matchMedia(MOTION_QUERY)?.matches === true;

  useGSAP(
    () => {
      if (!canAnimate()) return;
      const mm = gsap.matchMedia();
      mm.add(MOTION_QUERY, () => {
        const timeline = gsap.timeline({ delay: 0.25 });
        gsap.utils.toArray<HTMLElement>("[data-redaction-row]").forEach((row, index) => {
          const at = index * 0.45;
          timeline
            .fromTo(
              row.querySelector<HTMLElement>("[data-beam]")!,
              { xPercent: -100, opacity: 1 },
              { xPercent: 250, opacity: 0, duration: 0.9, ease: "power2.inOut" },
              at
            )
            .fromTo(
              row.querySelectorAll("[data-cover]"),
              { scaleX: 0, transformOrigin: "left center" },
              { scaleX: 1, duration: 0.28, ease: "power3.in", stagger: 0.08 },
              at + 0.1
            )
            .to(
              row.querySelectorAll("[data-cover]"),
              {
                scaleX: 0,
                transformOrigin: "right center",
                duration: 0.4,
                ease: "power3.out",
                stagger: 0.08,
              },
              at + 0.55
            );
        });
      });
      return () => mm.revert();
    },
    { scope: rootRef, dependencies: [run, lines], revertOnUpdate: true }
  );

  return (
    <div ref={rootRef} className={styles.redaction}>
      <div className={styles.redactionHead}>
        <span aria-hidden="true">Antes</span>
        <span aria-hidden="true">Después</span>
      </div>
      <ol className={styles.redactionList} aria-label="Cambios en tachado-muestra.txt">
        {lines.map((line, index) => (
          <li key={`${index}-${line.after}`} className={styles.redactionRow} data-redaction-row>
            <span className={styles.beforeLine} translate="no">
              <span className="sr-only">Antes: </span>
              {line.before}
            </span>
            <span className={styles.afterLine} translate="no">
              {/* One plain copy for assistive tech; the highlighted one is visual only. */}
              <span className="sr-only">Después: </span>
              <span className="sr-only">{line.after}</span>
              <span aria-hidden="true">{renderTokens(line.after)}</span>
            </span>
            <span className={styles.beam} data-beam aria-hidden="true" />
          </li>
        ))}
      </ol>
      {motionAllowed && (
        <div className={styles.replay}>
          <Button variant="ghost" size="sm" onClick={() => setRun((n) => n + 1)}>
            Repetir barrido
          </Button>
        </div>
      )}
    </div>
  );
}
