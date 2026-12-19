import fs from "node:fs";
import { readableHtml } from "./lib/readable.mjs";
import { fileURLToPath } from "node:url";

const _ov = JSON.parse(fs.readFileSync(fileURLToPath(new URL("../scripts/overrides.json", import.meta.url)), "utf8"));
const MODEL_LABELS = Object.fromEntries(
  Object.entries(_ov.model_labels || {}).filter(([k]) => !k.startsWith("_"))
);

export default function (cfg) {
  cfg.addFilter("displayName", (name) => (MODEL_LABELS[name] && MODEL_LABELS[name].display_name) || name);
  cfg.addPassthroughCopy({ "src/assets": "assets" });
  cfg.addPassthroughCopy({ "src/_redirects": "_redirects" });
  cfg.addPassthroughCopy({ "src/_headers": "_headers" });
  cfg.addPassthroughCopy({ "src/icons": "/" });
  // presentation-only: long paragraphs -> short paragraphs/lists, literal markdown -> code/strong (see lib/readable.mjs)
  cfg.addTransform("readable", function (content) {
    const out = (this.page && this.page.outputPath) || this.outputPath || "";
    return typeof out === "string" && out.endsWith(".html") ? readableHtml(content) : content;
  });
  // Fase 1.2: selector de hardware con URL compartible. Inyecta hwsel.css/hwsel.js solo en portada y resultados (EN/ES),
  // sin tocar base.njk ni las plantillas de resultados.
  cfg.addTransform("hwsel", function (content) {
    const out = String((this.page && this.page.outputPath) || this.outputPath || "").split("\\").join("/");
    const HWSEL_PAGES = ["index.html", "results/index.html", "es/index.html", "es/resultados/index.html"];
    const hwselHit = HWSEL_PAGES.some((p) => out === p || out.endsWith("/_site/" + p));
    if (!hwselHit) return content;
    if (typeof content !== "string" || content.includes("/assets/hwsel.js")) return content;
    return content
      .replace("</head>", '<link rel="stylesheet" href="/assets/hwsel.css"></head>')
      .replace("</body>", '<script src="/assets/hwsel.js" defer></script></body>');
  });
  cfg.addGlobalData("locale", "en");
  cfg.addFilter("min", (a, b) => Math.min(Number(a), Number(b)));
  cfg.addFilter("fmt", (v, d = 1) => (v === null || v === undefined ? "—" : Number(v).toFixed(d)));
  // display value rounded once from full precision by the importer (disp = 1 dp, disp0 = 0 dp); falls back to the stored field
  cfg.addFilter("dv", (r, k, d = 1) => { const t = d === 0 ? r.disp0 : r.disp; const v = t && k in t ? t[k] : r[k]; return v === null || v === undefined ? "—" : Number(v).toFixed(d); });
  // number of distinct tok/s hosts in a list of entries: tok/s is only shown in a table whose rows all come from one host
  cfg.addFilter("nhosts", (es) => new Set((es || []).map((e) => e.tokens_per_sec_host_id).filter(Boolean)).size);
  cfg.addFilter("json", (v) => JSON.stringify(v));
  cfg.addFilter("isoDate", (d) => new Date(d).toISOString().slice(0, 10));
  // Locale helpers
  cfg.addFilter("t", function (key) {
    const loc = (this.ctx && this.ctx.locale) || "en";
    const i18n = this.ctx && this.ctx.i18n;
    if (!i18n) return key;
    const pack = i18n[loc] || i18n.en;
    return key.split(".").reduce((o, k) => (o && o[k] != null ? o[k] : null), pack) ?? key;
  });
  cfg.addFilter("tierLabel", function (t) {
    const loc = (this.ctx && this.ctx.locale) || "en";
    const i18n = this.ctx && this.ctx.i18n;
    const mapped = i18n && i18n[loc] && i18n[loc].tiers && i18n[loc].tiers[t.id];
    return (mapped && mapped.label) || t.label;
  });
  cfg.addFilter("seriesLabel", function (s) {
    const loc = (this.ctx && this.ctx.locale) || "en";
    const i18n = this.ctx && this.ctx.i18n;
    const mapped = i18n && i18n[loc] && i18n[loc].series && i18n[loc].series[s.id];
    return (mapped && mapped.label) || (loc === "es" && s.label_es) || s.label;
  });
  // split a note into sentences at ". " (decimals like 20.1 have no space, so they stay intact)
  cfg.addFilter("sentences", (s) => String(s || "").split(". "));
  cfg.addFilter("badgeLabel", function (b) {
    const loc = (this.ctx && this.ctx.locale) || "en";
    const lb = this.ctx && this.ctx.leaderboard;
    if (!lb || !lb.badges || !lb.badges[b]) return b;
    const badge = lb.badges[b];
    if (loc === "es" && badge.label_es) return badge.label_es;
    return badge.label;
  });
  cfg.addFilter("enPath", (url) => {
    if (!url) return "/";
    if (url === "/es/resultados/") return "/results/";
    if (url === "/es/" || url === "/es") return "/";
    if (url.startsWith("/es/")) return url.slice(3) || "/";
    return url;
  });
  cfg.addFilter("esPath", (url) => {
    if (!url) return "/es/";
    if (url === "/results/") return "/es/resultados/";
    if (url.startsWith("/es/") || url === "/es/" || url === "/es") return url.endsWith("/") || url.includes(".") ? url : url + "/";
    if (url === "/") return "/es/";
    return "/es" + url;
  });

  cfg.addFilter("hostNote", function (h) {
    const loc = (this.ctx && this.ctx.locale) || "en";
    const i18n = this.ctx && this.ctx.i18n;
    if (loc === "es" && i18n && i18n.es && i18n.es.hosts && i18n.es.hosts[h.host_id] && i18n.es.hosts[h.host_id].note) {
      return i18n.es.hosts[h.host_id].note;
    }
    return h.note || "";
  });
  cfg.addFilter("seriesNote", function (note, seriesId, model) {
    const loc = (this.ctx && this.ctx.locale) || "en";
    const i18n = this.ctx && this.ctx.i18n;
    if (!note) return "";
    if (loc !== "es" || !i18n || !i18n.es) return note;
    const key = (seriesId || "") + "|" + (model || "");
    if (i18n.es.series_notes && i18n.es.series_notes[key]) return i18n.es.series_notes[key];
    if (i18n.es.series_notes_by_en && i18n.es.series_notes_by_en[note]) return i18n.es.series_notes_by_en[note];
    return note;
  });
  cfg.addFilter("skipReason", function (s, tierId) {
    const loc = (this.ctx && this.ctx.locale) || "en";
    const i18n = this.ctx && this.ctx.i18n;
    if (loc === "es" && i18n && i18n.es && i18n.es.skipped) {
      const k = (tierId || "") + "|" + (s.model || "");
      if (i18n.es.skipped[k] && i18n.es.skipped[k].reason) return i18n.es.skipped[k].reason;
    }
    return s.reason;
  });
  cfg.addFilter("skipToolSupport", function (s, tierId) {
    const loc = (this.ctx && this.ctx.locale) || "en";
    const i18n = this.ctx && this.ctx.i18n;
    if (loc === "es" && i18n && i18n.es && i18n.es.skipped) {
      const k = (tierId || "") + "|" + (s.model || "");
      if (i18n.es.skipped[k] && i18n.es.skipped[k].tool_support) return i18n.es.skipped[k].tool_support;
    }
    return s.tool_support || "n/a";
  });
  return { markdownTemplateEngine: "njk", htmlTemplateEngine: "njk", dir: { input: "src", output: "_site" } };
}
