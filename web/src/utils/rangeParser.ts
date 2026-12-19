export interface IpPreviewResult {
  ips: string[];
  error?: string;
}

export interface SnPreviewResult {
  sns: string[];
  error?: string;
}

const BASE36 = '0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ';
const ALPHA = 'ABCDEFGHIJKLMNOPQRSTUVWXYZ';

function normalizeSingleIp(raw: string, ipPrefix: string, octet3: string): string | null {
  const s = raw.trim();
  if (!s) return null;
  const single = s.startsWith('.') ? s.slice(1) : s;
  if (/^\d{1,3}$/.test(single)) {
    const val = Number(single);
    return val >= 1 && val <= 254 ? `${ipPrefix}.${octet3}.${val}` : null;
  }
  const parts = s.split('.');
  if (parts.length === 2 && parts.every((p) => /^\d{1,3}$/.test(p))) {
    const o3 = Number(parts[0]);
    const o4 = Number(parts[1]);
    if (o3 <= 255 && o4 <= 255) return `${ipPrefix}.${o3}.${o4}`;
    return null;
  }
  if (/^\d{4,6}$/.test(s)) {
    const o3 = Number(s.slice(0, 3));
    const o4 = Number(s.slice(3));
    if (o3 <= 255 && o4 <= 255) return `${ipPrefix}.${o3}.${o4}`;
    return null;
  }
  if (parts.length === 4 && parts.every((p) => /^\d{1,3}$/.test(p) && Number(p) <= 255)) {
    return parts.map((p) => String(Number(p))).join('.');
  }
  return null;
}

export function previewIpList(raw: string, ipPrefix = '172.19', octet3 = '116', maxHosts = 128): IpPreviewResult {
  const cleaned = raw.trim();
  if (!cleaned) return { ips: [] };

  const norm = cleaned
    .replace(/\s*(?:~|\.\.)\s*/g, '~')
    .replace(/\s*-\s*/g, '~');
  const tokens = norm.split(/[,;\r\n\s]+/).filter(Boolean);
  const ips: string[] = [];
  const seen = new Set<string>();

  const pushIp = (ip: string) => {
    if (!seen.has(ip)) {
      seen.add(ip);
      ips.push(ip);
    }
  };

  for (const tok of tokens) {
    if (tok.includes('~')) {
      const [leftRaw, rightRaw, extra] = tok.split('~');
      if (!leftRaw || !rightRaw || extra !== undefined) {
        return { ips, error: `Invalid IP range: ${tok}` };
      }
      const leftIp = normalizeSingleIp(leftRaw, ipPrefix, octet3);
      if (!leftIp) return { ips, error: `Invalid IP: ${leftRaw}` };
      const rStrip = rightRaw.replace(/^\.+/, '');
      let rightIp: string | null;
      if (/^\d{1,3}$/.test(rStrip)) {
        const val = Number(rStrip);
        if (val < 1 || val > 254) return { ips, error: `Out of range: ${tok}` };
        rightIp = `${leftIp.slice(0, leftIp.lastIndexOf('.'))}.${val}`;
      } else {
        rightIp = normalizeSingleIp(rightRaw, ipPrefix, octet3);
      }
      if (!rightIp) return { ips, error: `Invalid IP: ${rightRaw}` };
      const lp = leftIp.split('.').map(Number);
      const rp = rightIp.split('.').map(Number);
      if (lp[0] !== rp[0] || lp[1] !== rp[1] || lp[2] !== rp[2]) {
        return { ips, error: `Different /24 subnet: ${tok}` };
      }
      const start = Math.min(lp[3], rp[3]);
      const end = Math.max(lp[3], rp[3]);
      if (end - start + 1 > maxHosts) return { ips, error: `Max ${maxHosts} hosts` };
      const base = `${lp[0]}.${lp[1]}.${lp[2]}`;
      for (let o = start; o <= end; o += 1) {
        pushIp(`${base}.${o}`);
      }
    } else {
      const ip = normalizeSingleIp(tok, ipPrefix, octet3);
      if (!ip) return { ips, error: `Invalid IP: ${tok}` };
      pushIp(ip);
    }
    if (ips.length > maxHosts) return { ips: ips.slice(0, maxHosts), error: `Max ${maxHosts} hosts` };
  }
  return { ips };
}

function strToBase(text: string, alphabet: string): number {
  let val = 0;
  for (const ch of text) {
    val = val * alphabet.length + alphabet.indexOf(ch);
  }
  return val;
}

function baseToStr(val: number, alphabet: string, width: number): string {
  if (val === 0) return alphabet[0].repeat(Math.max(1, width));
  let n = val;
  let out = '';
  while (n > 0) {
    out = alphabet[n % alphabet.length] + out;
    n = Math.floor(n / alphabet.length);
  }
  return out.length < width ? alphabet[0].repeat(width - out.length) + out : out;
}

function expandSnRange(leftIn: string, rightIn: string, maxCount = 200): string[] {
  const left = leftIn.trim();
  let right = rightIn.trim();
  if (!left || !right) throw new Error(`Invalid SN range: ${left} ~ ${right}`);
  if (left.toUpperCase() === right.toUpperCase()) return [left];

  if (right.length < left.length) {
    if (/^\d+$/.test(right)) {
      const m = left.match(/(\d+)$/);
      if (m && right.length <= m[1].length) {
        const padded = right.padStart(m[1].length, '0');
        right = left.slice(0, left.length - padded.length) + padded;
      } else {
        right = left.slice(0, left.length - right.length) + right;
      }
    } else {
      right = left.slice(0, left.length - right.length) + right;
    }
  }
  if (left.length !== right.length) throw new Error(`Mismatched SN range: ${left} ~ ${right}`);

  let pLen = 0;
  while (pLen < left.length && left[pLen].toUpperCase() === right[pLen].toUpperCase()) {
    pLen += 1;
  }
  const prefix = left.slice(0, pLen);
  const sStart = left.slice(pLen);
  const sEnd = right.slice(pLen);
  const width = sStart.length;

  const ensureCap = (a: number, b: number) => {
    const lo = Math.min(a, b);
    const hi = Math.max(a, b);
    if (hi - lo + 1 > maxCount) throw new Error(`Max ${maxCount} SNs per range`);
    return [lo, hi] as const;
  };

  if (/^\d+$/.test(sStart) && /^\d+$/.test(sEnd)) {
    const [lo, hi] = ensureCap(parseInt(sStart, 10), parseInt(sEnd, 10));
    const out: string[] = [];
    for (let v = lo; v <= hi; v += 1) out.push(`${prefix}${String(v).padStart(width, '0')}`);
    return out;
  }
  if (/^[0-9A-Fa-f]+$/.test(sStart) && /^[0-9A-Fa-f]+$/.test(sEnd)) {
    const [lo, hi] = ensureCap(parseInt(sStart, 16), parseInt(sEnd, 16));
    const isLow = sStart === sStart.toLowerCase() && sEnd === sEnd.toLowerCase();
    const out: string[] = [];
    for (let v = lo; v <= hi; v += 1) {
      const hex = v.toString(16).padStart(width, '0');
      out.push(`${prefix}${isLow ? hex : hex.toUpperCase()}`);
    }
    return out;
  }
  if (/^[A-Za-z]+$/.test(sStart) && /^[A-Za-z]+$/.test(sEnd)) {
    const [lo, hi] = ensureCap(strToBase(sStart.toUpperCase(), ALPHA), strToBase(sEnd.toUpperCase(), ALPHA));
    const out: string[] = [];
    for (let v = lo; v <= hi; v += 1) out.push(`${prefix}${baseToStr(v, ALPHA, width)}`);
    return out;
  }
  if (/^[0-9A-Za-z]+$/.test(sStart) && /^[0-9A-Za-z]+$/.test(sEnd)) {
    const [lo, hi] = ensureCap(strToBase(sStart.toUpperCase(), BASE36), strToBase(sEnd.toUpperCase(), BASE36));
    const out: string[] = [];
    for (let v = lo; v <= hi; v += 1) out.push(`${prefix}${baseToStr(v, BASE36, width)}`);
    return out;
  }
  throw new Error(`Unsupported SN range: ${left} ~ ${right}`);
}

export function previewSnList(raw: string, maxCount = 200): SnPreviewResult {
  const cleaned = raw.trim();
  if (!cleaned) return { sns: [] };
  const norm = cleaned
    .replace(/\s*(?:~|\.\.)\s*/g, '~')
    .replace(/\s+-\s+/g, '~');
  const tokens = norm.split(/[,;\r\n\s]+/).filter(Boolean);
  const sns: string[] = [];
  const seen = new Set<string>();
  try {
    for (const tok of tokens) {
      if (tok.includes('~')) {
        const [left, right, extra] = tok.split('~');
        if (!left || !right || extra !== undefined) return { sns, error: `Invalid SN range: ${tok}` };
        for (const item of expandSnRange(left, right, maxCount)) {
          if (!seen.has(item)) {
            seen.add(item);
            sns.push(item);
          }
        }
      } else if (!seen.has(tok)) {
        seen.add(tok);
        sns.push(tok);
      }
    }
  } catch (e: any) {
    return { sns, error: e?.message || String(e) };
  }
  return { sns };
}

export function applyStationPick(currentRaw: string, short2: string, mode: 'replace' | 'append' | 'range'): string {
  const cur = currentRaw.trim();
  if (!cur || mode === 'replace') return short2;
  if (mode === 'range') {
    return `${cur} ~ ${short2}`;
  }
  const tokens = cur.split(/[,;\r\n\s]+/).filter(Boolean);
  if (tokens[tokens.length - 1] === short2) return cur;
  return `${cur}, ${short2}`;
}
