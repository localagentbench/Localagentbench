import fs from "node:fs";
import { fileURLToPath } from "node:url";

// Single source of truth: scripts/overrides.json "model_labels".
const overridesPath = fileURLToPath(new URL("../../../scripts/overrides.json", import.meta.url));
const ov = JSON.parse(fs.readFileSync(overridesPath, "utf8"));
const labels = { ...(ov.model_labels || {}) };
delete labels._comment;
export default labels;
