// Presentation-only post-processor for the built HTML (format fix 2026-12-14).
// It never changes words: it only (1) splits long paragraphs at sentence boundaries into several <p>,
// (2) turns long enumerations into bullet lists keeping every word and punctuation mark,
// (3) lays out long " · " meta lines one item per line (the separators stay in the DOM, hidden by CSS),
// (4) turns literal markdown (backticks, **bold**) left in text into <code>/<strong>, and wraps run ids in <code>.
const ENT = { "&amp;": "&", "&lt;": "<", "&gt;": ">", "&quot;": '"', "&#39;": "'", "&nbsp;": " ", "&apos;": "'" };
export const plain = (h) => h.replace(/<[^>]*>/g, "").replace(/&(?:amp|lt|gt|quot|#39|nbsp|apos);/g, (m) => ENT[m]).replace(/\s+/g, " ").trim();
const ABBREV = new Set(["e.g", "i.e", "vs", "approx", "aprox", "cf", "fig", "dr", "sr", "sra", "ej", "p.ej", "ca", "incl", "etc"]);
const OPEN_OK = new Set(["b", "strong", "i", "em", "code", "a", "span"]);
const STARTCH = /[A-ZÁÉÍÓÚÑÜ¿¡“"«(\[0-9]/;

// mask[i] = 1 when index i is inside a tag, an open inline element or parentheses
function depthMask(inner) {
  const mask = new Uint8Array(inner.length);
  let depth = 0, par = 0, i = 0;
  while (i < inner.length) {
    if (inner[i] === "<") {
      const j = inner.indexOf(">", i);
      if (j < 0) { mask.fill(1, i); break; }
      const tag = inner.slice(i + 1, j);
      const m = /^(\/)?([a-zA-Z0-9]+)/.exec(tag);
      const closing = m && m[1];
      const name = m ? m[2].toLowerCase() : "";
      const selfc = /\/$/.test(tag) || ["br", "img", "wbr"].includes(name);
      if (m && !selfc && closing) depth = Math.max(0, depth - 1);
      mask.fill(1, i, j + 1);
      if (m && !selfc && !closing) depth++;
      i = j + 1;
      continue;
    }
    const c = inner[i];
    if (c === "(") par++;
    mask[i] = depth > 0 || par > 0 ? 1 : 0;
    if (c === ")") par = Math.max(0, par - 1);
    i++;
  }
  return mask;
}

export function splitSentences(inner) {
  const segs = [];
  let start = 0, depth = 0, afterTerm = false, i = 0;
  const n = inner.length;
  while (i < n) {
    const ch = inner[i];
    if (ch === "<") {
      const j = inner.indexOf(">", i);
      if (j < 0) break;
      const tag = inner.slice(i + 1, j);
      const m = /^(\/)?([a-zA-Z0-9]+)/.exec(tag);
      if (m) {
        const name = m[2].toLowerCase();
        const selfc = /\/$/.test(tag) || ["br", "img", "wbr"].includes(name);
        if (!selfc) {
          if (m[1]) depth = Math.max(0, depth - 1);
          else { depth++; afterTerm = false; }
        }
      }
      i = j + 1;
      continue;
    }
    if (ch === "&") {
      const j = inner.indexOf(";", i);
      if (j > 0 && j - i < 8) { afterTerm = false; i = j + 1; continue; }
    }
    if (/[.!?…]/.test(ch)) { afterTerm = true; i++; continue; }
    if (afterTerm && /[)\]"”»’']/.test(ch)) { i++; continue; }
    if (/\s/.test(ch)) {
      if (afterTerm && depth === 0) {
        let k = i;
        while (k < n && /\s/.test(inner[k])) k++;
        let ok = false;
        if (inner[k] === "<") {
          const tm = /^<([a-zA-Z0-9]+)/.exec(inner.slice(k, k + 12));
          ok = !!tm && OPEN_OK.has(tm[1].toLowerCase());
        } else if (k < n && STARTCH.test(inner[k])) ok = true;
        if (ok) {
          const before = plain(inner.slice(start, i));
          const wm = /(?:^|[\s(\[“"'])([A-Za-zÁÉÍÓÚáéíóúñÑ.]+)[.!?…]+[)\]"”»’']*$/.exec(before);
          const w = wm ? wm[1].toLowerCase().replace(/\.$/, "") : "";
          const lastTerm = before.replace(/[)\]"”»’'\s]+$/, "").slice(-1) === ".";
          if (lastTerm && (ABBREV.has(w) || (wm && /^[A-ZÁÉÍÓÚÑ]$/.test(wm[1])))) ok = false;
          const nextTok = inner[k] === "<" ? "" : inner[k];
          if (ok && lastTerm && /\d$/.test(before.replace(/[.!?…]+$/, "")) && /\d/.test(nextTok)) ok = false;
        }
        if (ok) { segs.push(inner.slice(start, i).trim()); start = k; afterTerm = false; i = k; continue; }
      }
      i++;
      continue;
    }
    afterTerm = false;
    i++;
  }
  segs.push(inner.slice(start).trim());
  return segs.filter((s) => s.length);
}

const LABEL_ONLY = /^<(b|strong)>[^<]*<\/\1>$/;
function isLabelStart(seg) {
  const m = /^<(b|strong)>([^<]*)<\/\1>([\s\S]{0,80})/.exec(seg);
  if (!m) return false;
  const t = m[2].trim();
  return /[:.]$/.test(t) || /^\s*\([^)]*\)\s*:/.test(m[3]);
}

// returns an array of paragraph html strings, or null when the block is fine as it is
export function paragraphize(inner) {
  const text = plain(inner);
  const segs = splitSentences(inner);
  if (segs.length < 2) return null;
  if (text.length <= 380 && segs.length <= 3) return null;
  let items = segs.map((s, k) => ({ html: s, hard: k > 0 && isLabelStart(s), len: plain(s).length }));
  const merged = [];
  for (let k = 0; k < items.length; k++) {
    const it = items[k];
    // an all-bold segment is a label: keep it with the text that follows (unless that is another label)
    if (LABEL_ONLY.test(it.html) && k + 1 < items.length && !isLabelStart(items[k + 1].html)) {
      const nx = items[k + 1];
      merged.push({ html: it.html + " " + nx.html, hard: it.hard, len: it.len + nx.len + 1 });
      k++;
    } else merged.push({ ...it, hard: it.hard || (LABEL_ONLY.test(it.html) && k > 0) });
  }
  items = merged;
  const out = [];
  let cur = [], curLen = 0;
  const flush = () => { if (cur.length) out.push(cur.join(" ")); cur = []; curLen = 0; };
  for (let k = 0; k < items.length; k++) {
    const it = items[k];
    const would = curLen + it.len + 1;
    const afterLabelAlone = cur.length === 1 && LABEL_ONLY.test(cur[0]);
    if (cur.length && !afterLabelAlone === true && (it.hard || cur.length >= 3 || (cur.length >= 2 && would > 300) || would > 380)) flush();
    else if (cur.length && afterLabelAlone) flush();
    cur.push(it.html);
    curLen += it.len + 1;
  }
  flush();
  return out.length > 1 ? out : null;
}

// long enumeration -> intro + items (every character kept)
export function listify(inner) {
  if (plain(inner).length < 380) return null;
  const mask = depthMask(inner);
  const cut = [];
  let m;
  const semi = /;\s+/g;
  while ((m = semi.exec(inner))) if (!mask[m.index]) cut.push({ at: m.index + 1, next: m.index + m[0].length });
  if (cut.length < 2) {
    cut.length = 0;
    const code = /(?:,\s+(?:and\s+|y\s+)?|\s+(?:and|y)\s+|:\s+)(?=<code>)/g;
    while ((m = code.exec(inner))) if (!mask[m.index]) cut.push({ at: m.index + (m[0].startsWith(":") ? 1 : m[0].replace(/\s+$/, "").length), next: m.index + m[0].length, colon: m[0].startsWith(":") });
    if (cut.length < 2 || !cut[0].colon) return null;
    const items = [];
    let prev = cut[0].next;
    for (let k = 1; k < cut.length; k++) { items.push(inner.slice(prev, cut[k].next).trim()); prev = cut[k].next; }
    items.push(inner.slice(prev).trim());
    return { intro: inner.slice(0, cut[0].at).trim(), items };
  }
  const bounds = [0, ...cut.map((c) => c.next)];
  const ends = [...cut.map((c) => c.at), inner.length];
  let items = bounds.map((b, k) => inner.slice(b, ends[k]).trim());
  let intro = "";
  // first clause with "intro: first item"
  const fm = /:\s+/g;
  const first = items[0];
  const fmask = depthMask(first);
  while ((m = fm.exec(first))) {
    if (!fmask[m.index] && m.index > 12) { intro = first.slice(0, m.index + 1).trim(); items[0] = first.slice(m.index + m[0].length).trim(); break; }
  }
  if (items.length < 3) return null;
  return { intro, items };
}

function withClass(attrs, cls) {
  if (/\sclass="/.test(attrs)) return attrs.replace(/\sclass="([^"]*)"/, (_, c) => ' class="' + c + " " + cls + '"');
  return attrs + ' class="' + cls + '"';
}

// long " · " meta line -> one item per line (separators stay in the DOM, hidden by CSS)
export function metalist(inner) {
  if (plain(inner).length < 120) return null;
  const mask = depthMask(inner);
  const idx = [];
  const re = /\s·\s/g;
  let m;
  while ((m = re.exec(inner))) if (!mask[m.index + 1]) idx.push({ a: m.index, b: m.index + m[0].length });
  if (idx.length < 3) return null;
  let out = "", prev = 0;
  for (const x of idx) { out += '<span class="seg">' + inner.slice(prev, x.a) + '</span><span class="sep"> · </span>'; prev = x.b; }
  out += '<span class="seg">' + inner.slice(prev) + "</span>";
  return out;
}

const LEADLABEL = /^(<(b|strong)>[^<]*:<\/\2>)\s+(?=\S)/;
function renderParagraph(g, attrs, first) {
  if (plain(g).length > 400 && !listify(g) && LEADLABEL.test(g)) {
    const m = LEADLABEL.exec(g);
    const a0 = first ? attrs : attrs.replace(/\sid="[^"]*"/, "");
    return "<p" + a0 + ">" + m[1] + "</p>\n<p" + attrs.replace(/\sid="[^"]*"/, "") + ">" + g.slice(m[0].length) + "</p>";
  }
  return renderParagraphBase(g, attrs, first);
}
function renderParagraphBase(g, attrs, first) {
  const a = first ? attrs : attrs.replace(/\sid="[^"]*"/, "");
  const l = listify(g);
  if (l) {
    const intro = l.intro ? "<p" + a + ">" + l.intro + "</p>" : "";
    return intro + '\n<ul class="enum">' + l.items.map((x) => "<li>" + x + "</li>").join("") + "</ul>";
  }
  const ml = metalist(g);
  if (ml) return "<p" + withClass(a, "metalist") + ">" + ml + "</p>";
  return "<p" + a + ">" + g + "</p>";
}

// text-heavy tables with few columns: stacked cards on narrow screens (data-label feeds the CSS labels; no text changes)
const escAttr = (s) => s.replace(/&/g, "&amp;").replace(/"/g, "&quot;");
function stackTables(html) {
  return html.replace(/<table(\s[^>]*)?>([\s\S]*?)<\/table>/g, (all, attrs, body) => {
    attrs = attrs || "";
    if (/\b(lb|lbrows|skipped-models)\b/.test(attrs)) return all;
    const head = /<thead[^>]*>([\s\S]*?)<\/thead>/.exec(body);
    if (!head) return all;
    const labels = [...head[1].matchAll(/<th[^>]*>([\s\S]*?)<\/th>/g)].map((m) => plain(m[1]));
    if (labels.length < 2 || labels.length > 5) return all;
    if (![...body.matchAll(/<td[^>]*>([\s\S]*?)<\/td>/g)].some((c) => plain(c[1]).length > 100)) return all;
    const nb = body.replace(/<tr(\s[^>]*)?>([\s\S]*?)<\/tr>/g, (rowAll, ra, rb) => {
      if (!/<td\b/.test(rb)) return rowAll;
      let k = 0;
      const cells = rb.replace(/<(td|th)(\s[^>]*)?>/g, (m, tag, a) => "<" + tag + (a || "") + ' data-label="' + escAttr(labels[k++] || "") + '">');
      return "<tr" + (ra || "") + ">" + cells + "</tr>";
    });
    return "<table" + withClass(attrs, "stack") + ">" + nb + "</table>";
  });
}

const SKIP_CLASS = /\b(hero-gloss|tip|sr)\b/;
const BLOCKY = /<(p|ul|ol|div|table|details|pre|br|h[1-6]|section|form|li)\b/i;
function processBlocks(html) {
  html = html.replace(/<p(\s[^>]*)?>((?:(?!<\/p>)[\s\S])*)<\/p>/g, (all, attrs, inner) => {
    attrs = attrs || "";
    if (SKIP_CLASS.test(attrs) || BLOCKY.test(inner)) return all;
    const groups = paragraphize(inner) || [inner];
    const rendered = groups.map((g, k) => renderParagraph(g, attrs, k === 0));
    const res = rendered.join("\n");
    return groups.length === 1 && res === "<p" + attrs + ">" + inner + "</p>" ? all : res;
  });
  // long muted notes inside table cells (<span class="muted">...</span>): one block per group of sentences
  html = html.replace(/<span(\s+class="[^"]*\bmuted\b[^"]*")>((?:(?!<\/span>)[\s\S])*)<\/span>/g, (all, attrs, inner) => {
    if (/<(p|ul|ol|li|div|table|details|pre|br|h[1-6]|section|form|span)\b/i.test(inner)) return all;
    const groups = paragraphize(inner);
    if (!groups) return all;
    return "<span" + attrs + ">" + groups.map((g) => '<span class="blk">' + g + "</span>").join("") + "</span>";
  });
  html = html.replace(/<(li|td|dd)(\s[^>]*)?>((?:(?!<\/\1>)[\s\S])*)<\/\1>/g, (all, tag, attrs, inner) => {
    attrs = attrs || "";
    if (/<(p|ul|ol|li|div|table|details|pre|br|h[1-6]|section|form)\b/i.test(inner)) return all;
    const groups = paragraphize(inner);
    if (!groups) {
      if (tag === "td") { const ml = metalist(inner); if (ml) return "<td" + withClass(attrs, "metalist") + ">" + ml + "</td>"; }
      return all;
    }
    return "<" + tag + attrs + ">" + groups.map((g) => renderParagraph(g, "", true)).join("") + "</" + tag + ">";
  });
  return html;
}

const JSONEX = /\[\{(?:&quot;|")[^\]<]{0,120}\}\}?\]/g;
const FILEPATH = /(?<![\w/.-])[\w-]+(?:\/[\w.-]+)*\.(?:py|json|jsonl|sh|yaml|yml|toml|gguf)\b/g;
const SNAKE = /(?<![\w/.<>&;#-])[a-z][a-z0-9]*(?:_[a-z0-9]+)+(?![\w-])/g;
const MODELTAG = /(?<![\w/.:<>&;#-])[a-z][a-z0-9.\-]*:(?:\d[\w.\-]*|e\d[\w.\-]*|latest|q\d[\w\-]*)(?![\w:-])/g;
const RUNID = /\b2026\d{4}-[A-Za-z0-9._]+(?:-[A-Za-z0-9._]+)*-[0-9a-f]{6}\b/g;
// literal markdown left in text nodes (never inside code/pre/script/style); run ids in <code>
function fixText(html) {
  const parts = html.split(/(<(code|pre|script|style|textarea|a|h[1-6]|summary|button|option|td|th)\b[\s\S]*?<\/\2>|<[^>]+>)/i);
  let out = "";
  for (let k = 0; k < parts.length; k += 3) {
    let t = parts[k];
    if (t) {
      if (t.includes("`") || t.includes("**")) {
        t = t.replace(/`([^`\n<>]+)`/g, "<code>$1</code>");
        t = t.replace(/\*\*([^*\n<>]+)\*\*/g, "<strong>$1</strong>");
      }
      t = t.replace(RUNID, (r) => "<code>" + r + "</code>");
      t = t.replace(JSONEX, (r) => "<code>" + r + "</code>");
      t = t.replace(FILEPATH, (r) => "<code>" + r + "</code>");
      t = t.replace(SNAKE, (r) => (/^q\d/i.test(r) ? r : "<code>" + r + "</code>"));
      t = t.replace(MODELTAG, (r) => "<code>" + r + "</code>");
    }
    out += t + (parts[k + 1] || "");
  }
  return out;
}

export function readableHtml(html) {
  const a = html.indexOf("<main");
  const b = html.lastIndexOf("</main>");
  if (a < 0 || b < 0) return html;
  let main = html.slice(a, b);
  const keep = [];
  main = main.replace(/<(script|style|pre)\b[\s\S]*?<\/\1>/gi, (m) => { keep.push(m); return "\u0000K" + (keep.length - 1) + "\u0000"; });
  main = fixText(main);
  main = stackTables(main);
  main = processBlocks(main);
  main = main.replace(/\u0000K(\d+)\u0000/g, (_, n) => keep[+n]);
  return html.slice(0, a) + main + html.slice(b);
}
