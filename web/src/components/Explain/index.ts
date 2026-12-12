/**
 * Explain module — Transparency & traceability primitives for Bond v2.
 *
 * Exports:
 * - `Explain`: 3-level disclosure ("¿Cómo lo calculé?") with short summary,
 *   detail + method, and technical trace (step list + JSON in `CodePanel`).
 * - `TraceLink`: wraps a figure with a `[N mov.]` link and backing-transactions popover.
 * - `AgentSteps`: live SSE step list paired with `AgentPresence`.
 */

export { Explain } from "./Explain";
export type { ExplainProps } from "./Explain";

export { TraceLink } from "./TraceLink";
export type { TraceLinkProps } from "./TraceLink";

export { AgentSteps } from "./AgentSteps";
export type { AgentStepItem, AgentStepsProps } from "./AgentSteps";
