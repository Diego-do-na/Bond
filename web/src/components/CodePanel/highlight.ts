/**
 * Minimal, dependency-free syntax highlighter for the code panel.
 *
 * Tokenizes one line at a time, so it composes with line numbers and with the
 * line diff. Supported languages: "json", "yaml" and "text" (no highlighting).
 * Unknown languages fall back to "text".
 *
 * Example:
 *   tokenizeLine('  "monto": 129.00,', "json")
 *   // → [{type:"plain",text:"  "},{type:"key",text:'"monto"'},{type:"punct",text:":"},
 *   //    {type:"plain",text:" "},{type:"number",text:"129.00"},{type:"punct",text:","}]
 */

export type CodeLanguage = "json" | "yaml" | "text";

export type TokenType = "key" | "string" | "number" | "keyword" | "comment" | "punct" | "plain";

export interface Token {
  type: TokenType;
  text: string;
}

const NUMBER_RE = /^-?(?:0|[1-9]\d*)(?:\.\d+)?(?:[eE][+-]?\d+)?/;
const JSON_KEYWORDS = new Set(["true", "false", "null"]);
const YAML_KEYWORDS = new Set(["true", "false", "null", "~", "yes", "no", "on", "off", "True", "False", "Null", "NULL", "TRUE", "FALSE"]);

export function normalizeLanguage(language: string | undefined): CodeLanguage {
  const lang = (language ?? "").toLowerCase();
  if (lang === "json") return "json";
  if (lang === "yaml" || lang === "yml") return "yaml";
  return "text";
}

/** Splits content into lines; a trailing newline does not create an empty last line. */
export function splitLines(content: string): string[] {
  if (content === "") return [];
  const lines = content.replace(/\r\n?/g, "\n").split("\n");
  if (lines[lines.length - 1] === "") lines.pop();
  return lines;
}

export function tokenizeLine(line: string, language: string | undefined): Token[] {
  const lang = normalizeLanguage(language);
  if (line === "") return [];
  if (lang === "json") return merge(tokenizeJson(line));
  if (lang === "yaml") return merge(tokenizeYaml(line));
  return [{ type: "plain", text: line }];
}

/** Reads a quoted string starting at `start` (which holds the quote). Unterminated strings run to the end. */
function readQuoted(line: string, start: number): number {
  const quote = line[start];
  let i = start + 1;
  while (i < line.length) {
    const ch = line[i];
    if (ch === "\\" && quote === '"') {
      i += 2;
      continue;
    }
    if (ch === quote) {
      // YAML single quotes escape themselves as ''.
      if (quote === "'" && line[i + 1] === "'") {
        i += 2;
        continue;
      }
      return i + 1;
    }
    i += 1;
  }
  return line.length;
}

function tokenizeJson(line: string): Token[] {
  const tokens: Token[] = [];
  let i = 0;
  while (i < line.length) {
    const ch = line[i];
    if (ch === " " || ch === "\t") {
      let j = i;
      while (j < line.length && (line[j] === " " || line[j] === "\t")) j += 1;
      tokens.push({ type: "plain", text: line.slice(i, j) });
      i = j;
    } else if (ch === '"') {
      const end = readQuoted(line, i);
      const rest = line.slice(end);
      tokens.push({ type: /^\s*:/.test(rest) ? "key" : "string", text: line.slice(i, end) });
      i = end;
    } else if ("{}[],:".includes(ch)) {
      tokens.push({ type: "punct", text: ch });
      i += 1;
    } else {
      const num = NUMBER_RE.exec(line.slice(i));
      if (num) {
        tokens.push({ type: "number", text: num[0] });
        i += num[0].length;
        continue;
      }
      const word = /^[A-Za-z_]+/.exec(line.slice(i));
      if (word) {
        tokens.push({ type: JSON_KEYWORDS.has(word[0]) ? "keyword" : "plain", text: word[0] });
        i += word[0].length;
        continue;
      }
      tokens.push({ type: "plain", text: ch });
      i += 1;
    }
  }
  return tokens;
}

function scalarType(value: string): TokenType {
  if (YAML_KEYWORDS.has(value)) return "keyword";
  const num = NUMBER_RE.exec(value);
  if (num && num[0].length === value.length) return "number";
  return "string";
}

function tokenizeYaml(line: string): Token[] {
  const tokens: Token[] = [];
  const indent = /^[ \t]*/.exec(line)?.[0] ?? "";
  if (indent) tokens.push({ type: "plain", text: indent });
  let i = indent.length;

  if (/^(---|\.\.\.)\s*$/.test(line.slice(i))) {
    tokens.push({ type: "punct", text: line.slice(i) });
    return tokens;
  }
  if (line[i] === "#") {
    tokens.push({ type: "comment", text: line.slice(i) });
    return tokens;
  }

  // List markers: "- ", possibly nested ("- - ").
  while (line[i] === "-" && (line[i + 1] === " " || i + 1 === line.length)) {
    tokens.push({ type: "punct", text: "-" });
    i += 1;
    const ws = /^[ \t]*/.exec(line.slice(i))?.[0] ?? "";
    if (ws) tokens.push({ type: "plain", text: ws });
    i += ws.length;
  }

  // Mapping key: plain or quoted, followed by ":" and a space or end of line.
  const keyMatch = /^("(?:[^"\\]|\\.)*"|'(?:[^']|'')*'|[^\s#:"'{}[\],][^#:]*?)(\s*)(:)(?=\s|$)/.exec(line.slice(i));
  if (keyMatch) {
    tokens.push({ type: "key", text: keyMatch[1] });
    if (keyMatch[2]) tokens.push({ type: "plain", text: keyMatch[2] });
    tokens.push({ type: "punct", text: ":" });
    i += keyMatch[0].length;
  }

  tokens.push(...tokenizeYamlValue(line, i));
  return tokens;
}

function tokenizeYamlValue(line: string, start: number): Token[] {
  const tokens: Token[] = [];
  let i = start;
  while (i < line.length) {
    const ch = line[i];
    if (ch === " " || ch === "\t") {
      let j = i;
      while (j < line.length && (line[j] === " " || line[j] === "\t")) j += 1;
      tokens.push({ type: "plain", text: line.slice(i, j) });
      i = j;
    } else if (ch === "#" && (i === 0 || /\s/.test(line[i - 1]))) {
      tokens.push({ type: "comment", text: line.slice(i) });
      break;
    } else if (ch === '"' || ch === "'") {
      const end = readQuoted(line, i);
      tokens.push({ type: "string", text: line.slice(i, end) });
      i = end;
    } else if ("[]{},".includes(ch)) {
      tokens.push({ type: "punct", text: ch });
      i += 1;
    } else if ((ch === "|" || ch === ">") && /^[|>][+-]?\d*\s*(#.*)?$/.test(line.slice(i))) {
      const marker = /^[|>][+-]?\d*/.exec(line.slice(i))?.[0] ?? ch;
      tokens.push({ type: "punct", text: marker });
      i += marker.length;
    } else if (ch === "&" || ch === "*") {
      const anchor = /^[&*][^\s,[\]{}]+/.exec(line.slice(i))?.[0] ?? ch;
      tokens.push({ type: "keyword", text: anchor });
      i += anchor.length;
    } else {
      // Plain scalar up to a comment, or a flow delimiter inside [] / {}.
      let j = i;
      while (j < line.length && !(line[j] === "#" && /\s/.test(line[j - 1] ?? " ")) && !"[]{},".includes(line[j])) j += 1;
      const raw = line.slice(i, j);
      const value = raw.replace(/\s+$/, "");
      if (value) tokens.push({ type: scalarType(value), text: value });
      if (raw.length > value.length) tokens.push({ type: "plain", text: raw.slice(value.length) });
      i = j;
    }
  }
  return tokens;
}

/** Joins adjacent tokens of the same type to keep the DOM small. */
function merge(tokens: Token[]): Token[] {
  const out: Token[] = [];
  for (const tok of tokens) {
    const last = out[out.length - 1];
    if (last && last.type === tok.type && (tok.type === "plain" || tok.type === "punct")) {
      last.text += tok.text;
    } else {
      out.push({ ...tok });
    }
  }
  return out;
}
