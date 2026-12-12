/**
 * Skeleton — Straight-edged loading placeholder (radius 0) with shimmer
 * animation that gracefully disables under `prefers-reduced-motion`.
 *
 * Props:
 * - `variant`: `"text" | "block" | "row" | "kpi"` (default `"text"`).
 * - `lines`: number of stacked placeholders to render (default `1`).
 * - `width` / `height`: optional explicit CSS dimensions.
 *
 * Example:
 * ```tsx
 * <Skeleton variant="text" lines={3} />
 * <Skeleton variant="kpi" />
 * ```
 */
import type { HTMLAttributes } from "react";
import styles from "./Skeleton.module.css";

export type SkeletonVariant = "text" | "block" | "row" | "kpi";

export interface SkeletonProps extends HTMLAttributes<HTMLDivElement> {
  variant?: SkeletonVariant;
  lines?: number;
  width?: string | number;
  height?: string | number;
}

export function Skeleton({
  variant = "text",
  lines = 1,
  width,
  height,
  className,
  style,
  ...rest
}: SkeletonProps) {
  const count = Math.max(1, Math.floor(lines));
  const customStyle = {
    ...style,
    ...(width !== undefined ? { width } : {}),
    ...(height !== undefined ? { height } : {}),
  };

  if (count === 1) {
    return (
      <div
        aria-hidden="true"
        className={`${styles.skeleton} ${styles[variant]} ${className ?? ""}`}
        style={customStyle}
        {...rest}
      />
    );
  }

  return (
    <div
      aria-hidden="true"
      className={`${styles.group} ${className ?? ""}`}
      {...rest}
    >
      {Array.from({ length: count }).map((_, idx) => (
        <span
          key={idx}
          className={[
            styles.skeleton,
            styles[variant],
            variant === "text" && idx === count - 1 ? styles.shortLine : "",
          ]
            .filter(Boolean)
            .join(" ")}
          style={customStyle}
        />
      ))}
    </div>
  );
}
