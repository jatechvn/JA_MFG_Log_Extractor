export type LogKind = 'log' | 'md' | 'json' | 'csv';

export interface LogToken {
  cls?: string;
  text: string;
}

export function detectLogKind(filename: string): LogKind {
  const low = (filename || '').toLowerCase();
  if (low.endsWith('.md')) return 'md';
  if (low.endsWith('.json')) return 'json';
  if (low.endsWith('.csv')) return 'csv';
  return 'log';
}

const INLINE_RE =
  /(20\d{2}-\d{2}-\d{2}[ T]\d{2}:\d{2}:\d{2})|(0x[0-9a-fA-F]+)|(\b\d{1,3}(?:\.\d{1,3}){3}\b)|(\b(?:PASS|OK|SUCCESS|ACTIVE|OPERATIONAL|MATCH)\b)|(\b(?:FAIL|FAILED|ERROR|CRITICAL|FAULT|DIFF|MISSING)\b)|(\b(?:WARN|WARNING|DEGRADED|DISCONNECTED|IDLE|RUNNING|RUN|N\/A)\b)/gi;

function tokenizeInline(text: string): LogToken[] {
  if (!text) return [];
  const out: LogToken[] = [];
  let last = 0;
  INLINE_RE.lastIndex = 0;
  let m: RegExpExecArray | null;
  while ((m = INLINE_RE.exec(text)) !== null) {
    if (m.index > last) out.push({ text: text.slice(last, m.index) });
    let cls = 'syn-num';
    if (m[1]) cls = 'syn-meta';
    else if (m[2]) cls = 'syn-hex';
    else if (m[3]) cls = 'syn-num';
    else if (m[4]) cls = 'syn-ok';
    else if (m[5]) cls = 'syn-err';
    else if (m[6]) cls = 'syn-warn';
    out.push({ cls, text: m[0] });
    last = m.index + m[0].length;
  }
  if (last < text.length) out.push({ text: text.slice(last) });
  return out;
}

function tokenizeHexBytes(bytesPart: string): LogToken[] {
  const out: LogToken[] = [];
  const re = /([0-9a-fA-F]{2})|(\s+)/g;
  let m: RegExpExecArray | null;
  let last = 0;
  while ((m = re.exec(bytesPart)) !== null) {
    if (m.index > last) out.push({ text: bytesPart.slice(last, m.index) });
    if (m[1]) {
      out.push({ cls: m[1].toLowerCase() === 'ff' ? 'syn-dim' : 'syn-hex', text: m[1] });
    } else {
      out.push({ text: m[2] });
    }
    last = m.index + m[0].length;
  }
  if (last < bytesPart.length) out.push({ text: bytesPart.slice(last) });
  return out;
}

function tokenizeJsonLine(line: string): LogToken[] {
  const out: LogToken[] = [];
  const re = /("(?:\\.|[^"\\])*")(\s*:)?|(-?\d+(?:\.\d+)?)|\b(true|false|null)\b/g;
  let last = 0;
  let m: RegExpExecArray | null;
  while ((m = re.exec(line)) !== null) {
    if (m.index > last) out.push({ text: line.slice(last, m.index) });
    if (m[1]) {
      if (m[2]) {
        out.push({ cls: 'syn-key', text: m[1] });
        out.push({ text: m[2] });
      } else {
        out.push({ cls: 'syn-str', text: m[1] });
      }
    } else if (m[3]) {
      out.push({ cls: 'syn-num', text: m[3] });
    } else if (m[4]) {
      out.push({ cls: 'syn-cmd', text: m[4] });
    }
    last = m.index + m[0].length;
  }
  if (last < line.length) out.push({ text: line.slice(last) });
  return out;
}

function tokenizeMdLine(line: string): LogToken[] {
  if (/^\s*#{1,6}\s/.test(line)) return [{ cls: 'syn-cmd', text: line }];
  if (/^\s*```/.test(line)) return [{ cls: 'syn-meta', text: line }];
  const yamlKey = line.match(/^(\s*(?:-\s+)?[A-Za-z0-9_.\-\[\]]+)(:)(\s*)(.*)$/);
  if (yamlKey && !/^https?:/i.test(line.trim())) {
    return [
      { cls: 'syn-key', text: yamlKey[1] },
      { text: yamlKey[2] + yamlKey[3] },
      ...tokenizeInline(yamlKey[4]),
    ];
  }
  // Inline backtick code spans
  if (line.includes('`')) {
    const out: LogToken[] = [];
    const parts = line.split(/(`[^`]+`)/g);
    for (const part of parts) {
      if (!part) continue;
      if (part.startsWith('`') && part.endsWith('`')) out.push({ cls: 'syn-str', text: part });
      else out.push(...tokenizeInline(part));
    }
    return out;
  }
  return tokenizeInline(line);
}

function tokenizePlainLog(line: string): LogToken[] {
  if (/^\s*(?:#\s+show\b|VPD\s+\d+|[-=]{8,}\s*$|===.*===\s*$)/i.test(line)) {
    return [{ cls: 'syn-cmd', text: line }];
  }

  // Hex dump line: e.g. "0000: 01 01 00 ...  ..GEMV.."
  const hexMatch = line.match(/^(\s*[0-9a-fA-F]{4}:)(\s+)((?:[0-9a-fA-F]{2}\s+){4,16})(.*)$/);
  if (hexMatch) {
    const out: LogToken[] = [
      { cls: 'syn-cmd', text: hexMatch[1] },
      { text: hexMatch[2] },
      ...tokenizeHexBytes(hexMatch[3]),
    ];
    if (hexMatch[4]) out.push({ cls: 'syn-str', text: hexMatch[4] });
    return out;
  }

  // CTP step code prefix: "|0250|..."
  const stepMatch = line.match(/^(\s*\|\d{4}\|)(.*)$/);
  if (stepMatch) {
    return [{ cls: 'syn-meta', text: stepMatch[1] }, ...tokenizePlainLog(stepMatch[2])];
  }

  // Key: Value pair
  const kv = line.match(/^(\s*[A-Za-z0-9_./()\- ]{2,44}?)(:\s+)(.+)$/);
  if (kv && !/^\s*\d{4}-\d{2}-\d{2}/.test(kv[1])) {
    return [{ cls: 'syn-key', text: kv[1] }, { text: kv[2] }, ...tokenizeInline(kv[3])];
  }

  return tokenizeInline(line);
}

export function tokenizeLogLine(line: string, kind: LogKind, lineNum: number): LogToken[] {
  if (!line) return [{ text: '' }];
  if (kind === 'json') return tokenizeJsonLine(line);
  if (kind === 'csv') {
    if (lineNum === 1) return [{ cls: 'syn-cmd', text: line }];
    return tokenizeInline(line);
  }
  if (kind === 'md') return tokenizeMdLine(line);
  return tokenizePlainLog(line);
}

export function applySearchHighlight(tokens: LogToken[], needle: string): LogToken[] {
  const q = needle.trim();
  if (!q) return tokens;
  const qLow = q.toLowerCase();
  const out: LogToken[] = [];
  for (const tok of tokens) {
    const tLow = tok.text.toLowerCase();
    let idx = tLow.indexOf(qLow);
    if (idx === -1) {
      out.push(tok);
      continue;
    }
    let pos = 0;
    while (idx !== -1) {
      if (idx > pos) out.push({ cls: tok.cls, text: tok.text.slice(pos, idx) });
      out.push({ cls: 'syn-match', text: tok.text.slice(idx, idx + q.length) });
      pos = idx + q.length;
      idx = tLow.indexOf(qLow, pos);
    }
    if (pos < tok.text.length) out.push({ cls: tok.cls, text: tok.text.slice(pos) });
  }
  return out;
}

export function isErrorLine(line: string, isErrorSummary: boolean): boolean {
  if (!isErrorSummary) return false;
  return /\b(?:FAIL|FAILED|ERROR|CRITICAL|FAULT)\b/i.test(line);
}
