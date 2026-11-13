# Pending RTX 3090 models (approved, not launched)

Status: **queued only**. No pod launched. No spend authorized from this file.

## Source of the list

- **2026-11-01:** owner approved a RunPod RTX 3090 batch after the v0.1.3 3070 patch closed. The approval lived in the bot journal/memory; it was not yet a file under `research/`. Models:
  - `ornith-1.5:9b`
  - `qwen3:32b`
  - `glm-4.7-flash`
  - `nemotron-3-nano` (4b + 30b)
  - `ministral-3` (8b + 14b)
  - Then estimate: about **2.5–4 USD** total; pod must self-terminate and have a RunPod time limit.
- **2026-11-09:** owner approved adding **NVIDIA Nemotron 3.5 Bolt E4B** (from the Tenotia Instagram comparison vs Qwen3.8 27B). Added below. Still no launch.

Earlier gap note (different shortlist): `research/model_gap_2026-10-22.md`.

## Current pending tags

| # | Model | Intended Ollama tag | Notes |
|---|---|---|---|
| 1 | Ornith 1.5 9B | `ornith-1.5:9b` | Approved 2026-11-01 |
| 2 | Qwen3 32B | `qwen3:32b` | Approved 2026-11-01 (Q4_K_M on 24 GB; not the A100 q8_0) |
| 3 | GLM-4.7-Flash | `glm-4.7-flash` | Approved 2026-11-01 |
| 4 | Nemotron 3 Nano 4B | `nemotron-3-nano:4b` (confirm exact tag at launch) | Approved 2026-11-01 |
| 5 | Nemotron 3 Nano 30B | `nemotron-3-nano:30b-a3b` (confirm exact tag at launch) | Approved 2026-11-01 |
| 6 | Ministral 3 8B | `ministral-3:8b` | Approved 2026-11-01 |
| 7 | Ministral 3 14B | `ministral-3:14b` | Approved 2026-11-01 |
| 8 | **Nemotron 3.5 Bolt E4B** | **`nemotron-3.5-bolt:e4b-q4_K_M`** (or `:e4b`) | **Added 2026-11-09.** Based on Gemma 4 E4B. Do **not** use untagged `nemotron-3.5-bolt` (that pulls 74B-A9B, ~25 GB). |

## Nemotron 3.5 Bolt E4B — availability (checked 2026-11-09, America/Mexico_City)

- **On Ollama library:** yes. Prefer `nemotron-3.5-bolt:e4b` or `nemotron-3.5-bolt:e4b-q4_K_M` (7.9 GB). Page: https://ollama.com/library/nemotron-3.5-bolt — tags page lists capability badges including **tools**.
- **Native tools:** library describes multi-turn tool use; the model page shows a **tools** badge. Chat template is Gemma-4-based (NVIDIA card uses gemma4 tool parser under vLLM). Bench should treat it as tools-capable unless a run shows otherwise.
- **GGUF (also available; not required if using Ollama library):**
  - NVIDIA official Q4_K_M: https://huggingface.co/nvidia/NVIDIA-Nemotron-3.5-Bolt-E4B-4GB
  - BF16 weights: https://huggingface.co/nvidia/NVIDIA-Nemotron-3.5-Bolt-E4B-BF16
  - lmstudio-community: https://huggingface.co/lmstudio-community/NVIDIA-Nemotron-3.5-Bolt-E4B-GGUF
  - unsloth: https://huggingface.co/unsloth/NVIDIA-Nemotron-3.5-Bolt-E4B-GGUF
  - Optional HF→Ollama pull example: `ollama run hf.co/unsloth/NVIDIA-Nemotron-3.5-Bolt-E4B-GGUF:NVIDIA-Nemotron-3.5-Bolt-E4B-UD-Q6_K_XL.gguf`

## Cost estimate (no pod launched)

Suite used in past GPU runs: **100 tasks × 3 trials** (not 15×3). Evidence: `results/gpu/20261021-gemma4-e4b-239167.json` (`x_tasks_run: 100`, `n_trials: 3`).

### Price source (read-only, 2026-11-09)

- RunPod GraphQL via `ops/.runpod_key` + `ops/rp.py` pattern: RTX 3090 `communityPrice` **0.22 USD/h**, `securePrice` 0.50 USD/h.
- Past billed community rate seen in `ops/gpu_run2.log`: **0.237 USD/h**.
- Client balance now: **1.97765875 USD** (no pods running).

### Nemotron alone

- Proxy: same-size base model **gemma4:e4b** on RTX 3090 community.
- Wall clock from `ops/pod_gpu_run2.log`: BEGIN `2026-10-21T21:40:47+00:00` → DONE `2026-10-21T23:05:32+00:00` = **1.413 h** for the full 3-trial suite (task-seconds in the log sum to ~1.41 h).
- Decode speed recorded: ~200.6 tok/s (`results/gpu/gemma4_e4b.tps.json`). Nemotron is the same E4B class; treat runtime as comparable, not proven identical.
- **Estimate Nemotron alone: ~0.31 USD @ 0.22/h, or ~0.34 USD @ 0.237/h.** Add a small pull/setup buffer → about **0.35–0.45 USD**.

### Updated total for the whole pending list

- Nov 1 quote for items 1–7: **~2.5–4 USD**.
- Plus Nemotron: **+0.35–0.45 USD**.
- **Updated total: about 2.9–4.5 USD** (still assumes one community 3090 pod, shared setup, self-terminate + time limit).
- **Balance (~1.98 USD) is below that range.** Do not launch until the owner tops up and re-approves spend.

## Rules reminder

- Ask before any spend.
- Every paid run: in-pod self-terminate + RunPod time limit (REGLAS rule 8).
- No published figure without a `run_id` (rule 7).
