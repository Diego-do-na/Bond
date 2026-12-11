/**
 * Before/after privacy samples with redacted placeholders highlighted.
 */
import type { PrivacySampleLine } from "../api";
import styles from "../screens/Privacy.module.css";

export interface RedactionSampleProps {
  samples: PrivacySampleLine[];
}

const PLACEHOLDER = /\[[A-ZÁÉÍÓÚÜ0-9]+\]/gu;

function HighlightedText({ text }: { text: string }) {
  const parts = text.split(PLACEHOLDER);
  const matches = text.match(PLACEHOLDER) ?? [];

  return (
    <>
      {parts.map((part, index) => (
        <span key={`${part}-${index}`}>
          {part}
          {matches[index] && (
            <mark className={styles.redacted}>{matches[index]}</mark>
          )}
        </span>
      ))}
    </>
  );
}

export function RedactionSample({ samples }: RedactionSampleProps) {
  if (samples.length === 0) {
    return null;
  }

  return (
    <div className={styles.sampleList} aria-label="Muestra tachada">
      {samples.slice(0, 3).map((sample, index) => (
        <article className={styles.samplePair} key={`${sample.before}-${index}`}>
          <div>
            <span className={styles.sampleLabel}>Antes</span>
            <p className={styles.sampleText}>
              <HighlightedText text={sample.before} />
            </p>
          </div>
          <div>
            <span className={styles.sampleLabel}>Después</span>
            <p className={styles.sampleText}>
              <HighlightedText text={sample.after} />
            </p>
          </div>
        </article>
      ))}
    </div>
  );
}
