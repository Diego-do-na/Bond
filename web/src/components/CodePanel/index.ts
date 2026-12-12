/**
 * Code panel module: VS Code style viewers for traces, specs and agent YAML.
 *
 * Example:
 *   import { CodePanel, DiffPanel } from "../components/CodePanel";
 *   <CodePanel files={[{ name: "agente.yaml", language: "yaml", content: yamlText }]} />
 *   <DiffPanel name="cotizador.json" from={before} to={after} />
 */

export { CodePanel } from "./CodePanel";
export type { CodeFile, CodePanelProps } from "./CodePanel";
export { DiffPanel } from "./DiffPanel";
export type { DiffMode, DiffPanelProps } from "./DiffPanel";
export { diffLines, diffStats, groupDiff, toSideBySide, toUnifiedText } from "./diff";
export type { DiffLine, DiffLineType, DiffSegment, DiffStats, SideBySideRow } from "./diff";
export { normalizeLanguage, splitLines, tokenizeLine } from "./highlight";
export type { CodeLanguage, Token, TokenType } from "./highlight";
