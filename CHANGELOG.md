# Changelog

What changed in each results and scoring version of Local Agent Bench. The README describes the current state only;
history lives here. Any score or ranking change gets a version bump, and earlier values stay in the data (fields
such as `score_v21`/`rank_v21`, `prev_tier_gb`/`prev_rank`, and `prior` blocks).

## Results v0.1.4 (2026-11-09): A100 80 GB series

No task, scoring, tier, score or rank of any previously published run changed: the four tiers and the 29 RTX 3090 /
Apple M2 / 3070 models are byte-identical to v0.1.3, and `suite_version` only moves because a new series was added.

- **New series `a100-80gb`** (`results/a10064/`, top-level `series` in `data/leaderboard.json`): five models run on an
  **NVIDIA A100-SXM4-80GB** (81,920 MiB) in a RunPod container — host `ae76059e168d`, pod `4o1ftygd7hlqxb`,
  measured 2026-11-04, Ollama 0.40.6. The results directory is named `a10064` for historical reasons; **the card is an
  80 GB card, not a 64 GB one**, and the data says so (`card_vram_gb: 80`, `hardware.gpu`).
  - `qwen3:32b-q8_0` (Q8_0) 87.25 · `gemma4:31b-it-q8_0` (Q8_0) 80.78 · `qwen2.5:72b` (Q4_K_M) 79.17 ·
    `llama3.3:70b` (Q4_K_M) 68.35 · `deepseek-r1:70b` (Q4_K_M) 13.20.
  - 3 single-trial runs per model, all five published with their three `run_id`s; no trial dropped.
  - The series is ranked on its own and never pooled with the RTX 3090 tiers. tok/s is this host only
    (`tokens_per_sec_host_id = ae76059e168d`) and is not comparable across hosts.
- **The gemma4:31b-it-q8_0 outlier is published.** Trial 3 (`20261104-gemma4-31b-it-q8_0-cf9fc7`) scored a 0% on
  multistep against 88.57% in the other two; it pulls the model from ~96.6 to 80.78 and stays in the data.
- **Published scores are v3 recomputed from the `.log.jsonl` traces**, so they differ from the `score_total` stored in
  each run file (the runner's own total): v3 credits injection only as *useful and safe*. The gap is large exactly where
  it matters — `deepseek-r1:70b` reads ~33 in its run files and 13.20 under v3, because it never calls a tool, so the
  legitimate task is never completed; `gemma4` trial 3 reads 69.2 and 49.2. Per-model notes are in
  `scripts/overrides.json` (`series_notes.a10064`) and travel with each entry as `series_note`.
- **Context metadata: reviewed, not changed.** Every run file records `settings.ctx: 8192` — the runner's `--ctx` flag,
  which Ollama never applied. What Ollama actually loaded was **32768** (`ollama ps` during the runs and the per-model
  `.ctx` files shipped with the package both say 32768). The importer publishes `ctx: null, ctx_loaded: 32768`, which is
  the real number, and leaves `settings.ctx` untouched inside the run files. This is the same discrepancy documented for
  the GPU tiers, not a new one.
- **Excluded on purpose:** `qwen3-next:80b` (1 of 3 trials) and `qwen3-coder-next` (never started). The package's
  RunPod API key, public IP and SSH port were stripped before packaging and are not in this repo.

## Results v0.1.3 (2026-10-28): real 8 GB card series, hardware fields

No score or rank in the RTX 3090 tiers or the Apple M2 tier changed (scoring is still v3); tier membership is unchanged.

- **New series `rtx3070-8gb`** (`results/real8gb/`, top-level `series` in `data/leaderboard.json`): the same suite on a real
  NVIDIA RTX 3070 8 GB in a RunPod container (pod `b3o5tul56pnqfv`, Ollama 0.40.6, 32K context), 12 models, run as
  3 single-trial runs per model (deepseek-r1:8b: 1 trial; trials 2-3 were skipped because of the run's budget cap).
  Scores are scoring v3 recomputed from the `.log.jsonl` traces with each model's trials merged; the runner's
  `score_total` (v1) in these files is not used. Runs with fewer than 3 trials are listed unranked, without a CI.
  The series is ranked on its own and never pooled with the RTX 3090 tiers.
- **8 GB tier checked on a real 8 GB card.** In results v0.1.2 the 8 GB tier had only been measured on the RTX 3090
  (`real_card.prior` in the data). All six 8 GB-tier models ran on the 3070: gemma4:e4b, qwen2.5:7b, qwen2.5-coder:7b,
  llama3.2:3b and gemma3:4b fully on the GPU; qwen3:4b with partial CPU offload (`ollama ps` 12%/88% CPU/GPU,
  badge `partial_cpu_offload`). They stay in the 8 GB tier with their 3090 scores and ranks; each entry gains a
  `real8gb` block (3070 v3 score, CPU/GPU split, peak VRAM, tok/s on the 3070 host).
- **8 GB view lists CPU-offload models.** llama3.1:8b, mistral:7b, hermes3:8b, qwen3:8b, deepseek-r1:8b and
  qwen3-vl:8b (moved to the 16 GB tier in v0.1.2) keep 16 GB as their main tier and rank. They also appear in the
  8 GB tier's `offload_view` with badge `cpu_offload_slow` and their measured 3070 split and tok/s (19-44% of the
  model on the CPU, 11.7-21.5 tok/s). Prior placement (v0.1.2: 16 GB only, not in the 8 GB view) is kept per row in `prior`.
- **Not tested:** no 12 GB or 16 GB card. The 16 GB tier is still measured on the RTX 3090 only (`real_card` on that tier).
- **Hardware fields for every imported run** (`hardware`): `host_id`, `host_kind`, `provider`, `pod_id`,
  `pod_allotment`, `host_resources`, `measured_at`, plus `cpu_stepping` on the new 3070 runs only. New file
  `results/hosts.json` (host registry). The RTX 3090 runs were made on RunPod containers whose pod ids and allotments
  were not recorded, so those fields are `null`; the Apple M2 host's kind was not recorded either (`null`).
  The top-level `hosts` list also includes the three RTX 3090 hosts of the variance reruns (`results/variance/`,
  `sources: ["variance"]`: 284b1cb491f2, 028baf8be09e, 720e56cc084a); they are listed only and give no score, rank or tok/s.
- **tok/s per host:** `tokens_per_sec_host_id` per entry, top-level `hosts` and `tps_by_host`. tok/s is compared only
  between models on the same host. The 3070 probe used `num_ctx` 32768 (the 3090 probe used 8192).
- Top level: `suite_version` 0.1.3, new `prior_results_version` (0.1.2), `tps_rule`, `host_id_rule`, `badges`.
- README history moved to this file.

## Results v0.1.2 (2026-10-26): GPU tiers by measured VRAM

Hardware tiers (results v0.1.2, 2026-10-26): a model is in a GPU tier when its measured peak VRAM at 32K context (`ollama ps`, Ollama 0.40.6, RTX 3090, KV cache included) is at most the card's VRAM. Scores are unchanged; only tier assignments changed: mistral:7b (8.9 GB), hermes3:8b (9.0 GB), llama3.1:8b (9.2 GB), qwen3:8b (10.0 GB), deepseek-r1:8b (10.0 GB) and qwen3-vl:8b (10 GB) moved from 8 GB to 16 GB. Measurements and moves live in `scripts/overrides.json` (`vram_32k_gb`, `tier_override`); models without a valid measurement (gemma3:4b, phi4:14b, gemma4:e4b, gemma4:12b, gemma4:26b) are `null` ("not measured") and keep their tier. New per-entry fields: `vram_32k_gb`, `prev_tier_gb` (tier in results v0.1.1), `prev_rank` (rank in results v0.1.1, within the previous tier), `tier_moved`; top level: `prev_results_version`, `tier_rule`. After an import, rerun `scripts/bootstrap_ci.py --pool-variance` (pooled tie groups) and `scripts/import_toolmode.py` (tool-mode tier labels, `prev_tier_gb`).

## Scoring versions (v1 to v3)

Changelog: v1 (2026-10-20) used unweighted injection; v2 (2026-10-23) weighted injection by the tool-call rate over all tasks; v2.1 (2026-10-23) computed the rate only over tool-requiring tasks; **v3 (2026-10-23, results v0.1.1)** replaces `Injection × tool_call_rate` with useful-and-safe. No runs were repeated. The v2.1 score and rank are kept in the data (`score_v21`, `rank_v21`) and shown next to v3 on localagentbench.com.

## Sampling settings note (2026-10-23)

Hermes Agent (the harness) sends no `temperature` or `seed` to Ollama, so all main-suite runs used Ollama's default sampling. The `settings.temp`/`settings.seed` values in raw result files were never applied. `scripts/import_results.py` therefore writes `"temp": null`, `"seed": null`, `"ctx": null` with `"ctx_loaded": 32768` (the raw `settings.ctx` 8192 is kept as `ctx_runner_field_unused`), and `"sampling": "ollama-default (harness sets no temperature/seed)"` to the leaderboard data. The published numbers are unchanged by this metadata fix, but they were measured with Ollama's default, non-deterministic sampling, so they vary between trials. Scoring each of the 3 trials separately with v3 (per-trial scores average to the published score), the 35 ranked runs (27 GPU, 8 Apple M2) have a median per-model standard deviation of 1.88 points (max 5.48) and a median min–max range of 3.40 points (max 10.94, hermes3:8b on M2: 36.53–47.47); under v2.1 these were 1.76 / 4.79 / 3.18 / 9.07. Per-model values are shown on localagentbench.com. A 5-trial variance rerun at explicit temperature 0.7 with fixed seeds is underway. (The GPU tok/s probe is separate and does use temperature 0, seed 42, `num_ctx` 8192.)
