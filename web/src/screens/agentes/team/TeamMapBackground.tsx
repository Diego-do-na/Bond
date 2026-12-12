/**
 * TeamMapBackground — Reserved visual backdrop slot behind `TeamMap`.
 *
 * A future vgpu task can replace this component or pass a custom `background`
 * node into `<TeamMap background={...} />` without altering the SVG graph or
 * event wiring.
 */
import type { ReactNode } from "react";
import styles from "./TeamMap.module.css";

export interface TeamMapBackgroundProps {
  children?: ReactNode;
  className?: string;
}

export function TeamMapBackground({ children, className }: TeamMapBackgroundProps) {
  return (
    <div
      className={`${styles.bgSlot} ${className ?? ""}`}
      data-slot="team-map-background"
      aria-hidden="true"
    >
      {children ?? <div className={styles.bgDefault} />}
    </div>
  );
}

export default TeamMapBackground;
