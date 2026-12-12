/**
 * Line diff for the code panel: a longest-common-subsequence (LCS) diff by
 * lines, grouped into visible hunks and collapsible runs of unchanged context.
 *
 * Example:
 *   const lines = diffLines("a\nb\nc", "a\nB\nc");
 *   // → [{type:"context",text:"a",oldNo:1,newNo:1},
 *   //    {type:"del",text:"b",oldNo:2},{type:"add",text:"B",newNo:2},
 *   //    {type:"context",text:"c",oldNo:3,newNo:3}]
 *   groupDiff(lines, 3)  // → segments: hunks of lines and "gap" runs of hidden context
 *   toSideBySide(lines)  // → rows of {left, right} for the split view
 */

import { splitLines } from "./highlight";

export type DiffLineType = "context" | "add" | "del";

export interface DiffLine {
  type: DiffLineType;
  text: string;
  /** 1-based line number in `from` (context and deletions). */
  oldNo?: number;
  /** 1-based line number in `to` (context and additions). */
  newNo?: number;
}

export type DiffSegment =
  | { kind: "lines"; lines: DiffLine[] }
  | { kind: "gap"; lines: DiffLine[] };

export interface SideBySideRow {
  left?: DiffLine;
  right?: DiffLine;
}

export interface DiffStats {
  added: number;
  removed: number;
}

/** Above this many DP cells the middle block is reported as a full replacement. */
const MAX_LCS_CELLS = 4_000_000;

export function diffLines(from: string, to: string): DiffLine[] {
  const a = splitLines(from);
  const b = splitLines(to);

  // Common prefix and suffix are cheap and shrink the LCS table.
  let start = 0;
  while (start < a.length && start < b.length && a[start] === b[start]) start += 1;
  let endA = a.length;
  let endB = b.length;
  while (endA > start && endB > start && a[endA - 1] === b[endB - 1]) {
    endA -= 1;
    endB -= 1;
  }

  const out: DiffLine[] = [];
  for (let i = 0; i < start; i += 1) out.push({ type: "context", text: a[i], oldNo: i + 1, newNo: i + 1 });
  out.push(...diffMiddle(a, b, start, endA, start, endB));
  for (let i = endA, j = endB; i < a.length; i += 1, j += 1) {
    out.push({ type: "context", text: a[i], oldNo: i + 1, newNo: j + 1 });
  }
  return out;
}

function diffMiddle(a: string[], b: string[], a0: number, a1: number, b0: number, b1: number): DiffLine[] {
  const n = a1 - a0;
  const m = b1 - b0;
  const out: DiffLine[] = [];
  if (n === 0 && m === 0) return out;

  if (n * m > MAX_LCS_CELLS || n === 0 || m === 0) {
    for (let i = a0; i < a1; i += 1) out.push({ type: "del", text: a[i], oldNo: i + 1 });
    for (let j = b0; j < b1; j += 1) out.push({ type: "add", text: b[j], newNo: j + 1 });
    return out;
  }

  // lcs[i][j] = LCS length of a[a0+i..a1) and b[b0+j..b1), stored flat.
  const width = m + 1;
  const lcs = new Uint32Array((n + 1) * width);
  for (let i = n - 1; i >= 0; i -= 1) {
    for (let j = m - 1; j >= 0; j -= 1) {
      lcs[i * width + j] =
        a[a0 + i] === b[b0 + j]
          ? lcs[(i + 1) * width + j + 1] + 1
          : Math.max(lcs[(i + 1) * width + j], lcs[i * width + j + 1]);
    }
  }

  let i = 0;
  let j = 0;
  while (i < n || j < m) {
    if (i < n && j < m && a[a0 + i] === b[b0 + j]) {
      out.push({ type: "context", text: a[a0 + i], oldNo: a0 + i + 1, newNo: b0 + j + 1 });
      i += 1;
      j += 1;
    } else if (i < n && (j === m || lcs[(i + 1) * width + j] >= lcs[i * width + j + 1])) {
      out.push({ type: "del", text: a[a0 + i], oldNo: a0 + i + 1 });
      i += 1;
    } else {
      out.push({ type: "add", text: b[b0 + j], newNo: b0 + j + 1 });
      j += 1;
    }
  }
  return reorderChangeBlocks(out);
}

/** Within each run of consecutive changes, list every deletion before the additions. */
function reorderChangeBlocks(lines: DiffLine[]): DiffLine[] {
  const out: DiffLine[] = [];
  let dels: DiffLine[] = [];
  let adds: DiffLine[] = [];
  const flush = () => {
    out.push(...dels, ...adds);
    dels = [];
    adds = [];
  };
  for (const line of lines) {
    if (line.type === "del") dels.push(line);
    else if (line.type === "add") adds.push(line);
    else {
      flush();
      out.push(line);
    }
  }
  flush();
  return out;
}

export function diffStats(lines: DiffLine[]): DiffStats {
  let added = 0;
  let removed = 0;
  for (const line of lines) {
    if (line.type === "add") added += 1;
    else if (line.type === "del") removed += 1;
  }
  return { added, removed };
}

/**
 * Keeps `context` unchanged lines around each change and folds longer runs of
 * unchanged lines into "gap" segments the UI can expand. A gap is only made
 * when it hides at least two lines (hiding one line saves nothing).
 */
export function groupDiff(lines: DiffLine[], context = 3): DiffSegment[] {
  const keep = new Array<boolean>(lines.length).fill(false);
  lines.forEach((line, idx) => {
    if (line.type === "context") return;
    const lo = Math.max(0, idx - context);
    const hi = Math.min(lines.length - 1, idx + context);
    for (let k = lo; k <= hi; k += 1) keep[k] = true;
  });

  const segments: DiffSegment[] = [];
  let idx = 0;
  while (idx < lines.length) {
    const visible = keep[idx];
    let end = idx;
    while (end < lines.length && keep[end] === visible) end += 1;
    const chunk = lines.slice(idx, end);
    if (!visible && chunk.length < 2) {
      appendLines(segments, chunk);
    } else if (visible) {
      appendLines(segments, chunk);
    } else {
      segments.push({ kind: "gap", lines: chunk });
    }
    idx = end;
  }
  return segments;
}

function appendLines(segments: DiffSegment[], chunk: DiffLine[]): void {
  const last = segments[segments.length - 1];
  if (last && last.kind === "lines") last.lines.push(...chunk);
  else segments.push({ kind: "lines", lines: [...chunk] });
}

/** Pairs each run of deletions with the following run of additions, row by row. */
export function toSideBySide(lines: DiffLine[]): SideBySideRow[] {
  const rows: SideBySideRow[] = [];
  let idx = 0;
  while (idx < lines.length) {
    const line = lines[idx];
    if (line.type === "context") {
      rows.push({ left: line, right: line });
      idx += 1;
      continue;
    }
    const dels: DiffLine[] = [];
    const adds: DiffLine[] = [];
    while (idx < lines.length && lines[idx].type === "del") dels.push(lines[idx++]);
    while (idx < lines.length && lines[idx].type === "add") adds.push(lines[idx++]);
    const count = Math.max(dels.length, adds.length);
    for (let k = 0; k < count; k += 1) rows.push({ left: dels[k], right: adds[k] });
  }
  return rows;
}

/** Renders the diff as unified-diff text (used by the copy button). */
export function toUnifiedText(name: string, lines: DiffLine[]): string {
  const body = lines.map((line) => (line.type === "add" ? "+" : line.type === "del" ? "-" : " ") + line.text);
  return [`--- a/${name}`, `+++ b/${name}`, ...body].join("\n") + "\n";
}
