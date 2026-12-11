/**
 * Bond's logo ("Ahorro": dots that grow on a rising diagonal) and its Lora wordmark.
 * Below 24px the mark drops to three larger dots so it stays crisp.
 */

const FULL: ReadonlyArray<readonly [number, number, number]> = [
  [9, 37, 2.8],
  [18, 31, 3.8],
  [28.5, 23.5, 5],
  [40, 13, 6.4],
];
const SMALL: ReadonlyArray<readonly [number, number, number]> = [
  [11, 36, 4.2],
  [24, 25, 5.6],
  [38, 12, 7.4],
];

export interface BondMarkProps {
  /** Mark size in px. */
  size?: number;
  /** Show "Bond" in Lora beside the mark. */
  wordmark?: boolean;
  /** Color of the smaller dots; the largest uses `currentColor`. */
  accent?: string;
  className?: string;
}

export function BondMark({
  size = 24,
  wordmark = false,
  accent = "var(--bond-savings)",
  className,
}: BondMarkProps) {
  const dots = size < 24 ? SMALL : FULL;
  return (
    <span
      className={className}
      style={{ display: "inline-flex", alignItems: "center", gap: size * 0.36 }}
    >
      <svg
        width={size}
        height={size}
        viewBox="0 0 48 48"
        aria-hidden="true"
        style={{ flex: "none" }}
      >
        {dots.map(([cx, cy, r], i) => (
          <circle
            key={i}
            cx={cx}
            cy={cy}
            r={r}
            fill={i === dots.length - 1 ? "currentColor" : accent}
          />
        ))}
      </svg>
      {wordmark && (
        <span
          style={{
            fontFamily: "var(--bond-font-serif)",
            fontWeight: 600,
            fontSize: size * 0.92,
            letterSpacing: "-0.015em",
            lineHeight: 1,
          }}
        >
          Bond
        </span>
      )}
    </span>
  );
}
