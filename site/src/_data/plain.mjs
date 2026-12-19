import fs from 'fs';
const lb = JSON.parse(fs.readFileSync(new URL('./leaderboard.json', import.meta.url)));

function topOf(entries) {
  const ranked = (entries || []).filter((e) => !e.no_native_tools && e.score != null);
  ranked.sort((a, b) => (b.score ?? -1) - (a.score ?? -1));
  return ranked[0] || null;
}

function verdictKey(score) {
  if (score == null) return 'na';
  if (score >= 90) return 'excellent';
  if (score >= 70) return 'solid';
  if (score >= 50) return 'mixed';
  if (score >= 30) return 'weak';
  return 'fails';
}

function pack(e, extra = {}) {
  if (!e) return null;
  return {
    model: e.model,
    slug: e.model_slug,
    score: e.score,
    disp_score: e.disp?.score ?? e.score,
    quant: e.quant,
    engine: e.engine,
    json: e.json,
    schema: e.schema,
    tool: e.tool,
    multistep: e.multistep,
    inj: e.inj_useful_safe,
    verdict: verdictKey(e.score),
    ...extra,
  };
}

const tiers = (lb.tiers || []).map((t) => {
  const top = topOf(t.entries);
  return {
    id: t.id,
    vram_gb: t.vram_gb,
    label: t.label,
    kind: t.vram_gb ? 'vram' : 'other',
    href: t.id,
    top: pack(top),
    // top 3 in published table order (same order and # as the full tier table); unranked "no native tools" rows excluded
    top3: (t.entries || []).map((e, i) => ({ e, i })).filter(({ e }) => !e.no_native_tools && e.score != null).slice(0, 3).map(({ e, i }) => pack(e, { pos: i + 1 })),
    n_ranked: (t.entries || []).filter((e) => !e.no_native_tools && e.score != null).length,
  };
});

const series = (lb.series || []).filter((s) => !s.hide_home).map((s) => {
  const ranked = (s.entries || []).filter((e) => e.rank && e.score != null);
  ranked.sort((a, b) => (a.rank ?? 999) - (b.rank ?? 999));
  const top = ranked[0] || null;
  return {
    id: s.id,
    label: s.label,
    href: s.id,
    top: pack(top, { series: true }),
    top3: ranked.slice(0, 3).map((e) => pack(e, { series: true, pos: e.rank })),
    n_ranked: ranked.length,
  };
});

export default { tiers, series, suite: lb.suite_version };
