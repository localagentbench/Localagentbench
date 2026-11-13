// "Everything that fits my VRAM" views: for each GPU tier, all ranked entries of that tier and every smaller GPU tier.
// Built from leaderboard.json at build time; no data is created, rows keep the tier they were measured in.
import fs from 'fs';
const lb = JSON.parse(fs.readFileSync(new URL('./leaderboard.json', import.meta.url)));
const gpu = lb.tiers.filter(t => t.vram_gb).sort((a, b) => a.vram_gb - b.vram_gb);
export default gpu.map(t => {
  const rows = gpu.filter(s => s.vram_gb <= t.vram_gb)
    .flatMap(s => s.entries.map(e => ({ ...e, measured_in: s.vram_gb, measured_id: s.id })));
  rows.sort((a, b) => (a.no_native_tools - b.no_native_tools) || ((b.score ?? -1) - (a.score ?? -1)));
  return { id: t.id, vram_gb: t.vram_gb, tiers: gpu.filter(s => s.vram_gb <= t.vram_gb).map(s => s.vram_gb), entries: rows };
});
