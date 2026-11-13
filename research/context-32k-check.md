# Did any variance-run request hit the 32K context window?

*Local Agent Bench, research note, 2026-11-11. Offline analysis: no GPU, no pod, no spending. Experimental check; nothing on the site or in scoring was changed.*

## Short answer

**No variance-run request is shown to reach 32,768 tokens.** Counting everything that was logged (system prompt, tool schemas, user prompt, every tool call and tool result, and the final answer), the largest conversation in all 13,500 task runs uses **12,668 tokens, 38.7% of the window** (`20261025-qwen2.5-14b-8bc8e5`, task `json-07`, 50 tool calls). **0 of 13,500** reach 95% of the window (31,130 tokens).

What the logs cannot rule out is the part that was never logged: the assistant's own text and reasoning between tool calls, which Hermes re-sends on the next turn. A deliberately loose upper bound (wall time × 1.5 × the model's 3090 decode speed) leaves **65 of 13,500 task runs (0.48%)** where it cannot be excluded. 63 of those 65 belong to two slow models (qwen3-vl:8b 48, deepseek-r1:8b 15; the other two are hermes3:8b 1 and qwen3-coder:30b 1). Counting every one of those 65 as a pass would move a 5-seed mean by at most +1.35 points (qwen3-vl:8b) or +2.65 points (deepseek-r1:8b, whose failures are explained otherwise; see below).

## Why this needed a reconstruction

The 32K item was left open in the methodology ("The variance rerun logs requests through a proxy and will let us check"). In practice the proxy did not record token counts:

- `ops/variance/proxy.py` wrote only `{seed, temp, model, stream}` per request to `/root/proxy_params.log` on the pod. It never logged `prompt_eval_count`, `prompt_tokens` or the request body.
- That file and Ollama's server log (`/root/ollama.log`) stayed on the pods and were not synced. The pods no longer exist.
- `results/variance/*.log.jsonl` keep, per task, the tool calls (`trace`: name, args, result), the final `answer` and wall time `sec`. They do not keep assistant text between calls, reasoning, or token counts. `*.stdout` has no truncation or context warnings (rg for truncat/context/exceed/num_ctx: 0 hits).

So the check rebuilds each request from the trace.

## Method

1. **Scope.** The 135 valid variance runs (27 models × 5 seeds, temp 0.7), identified by `results/variance/done/<model>.s<seed>` → run_id. 13,500 task runs. (`20261024-qwen3-vl-8b-fa84ee.log.jsonl` is empty and has no result JSON; it is not one of the 135.)
2. **Context window.** The variance pods started Ollama 0.40.6 with `OLLAMA_CONTEXT_LENGTH=32768` (`ops/variance/pod_setup.sh` line 7). Hermes writes `ollama_num_ctx: 65536` in its config and also sends `options.num_ctx: 65536` in each request (seen in the capture below). We test against 32,768, the conservative case. `settings.ctx: 8192` in the result JSONs is the runner's unused default field.
3. **Exact request format.** We installed Hermes Agent at the commit the pods pinned (`9cb34e9e`, `ops/variance/pod_setup.sh`) on the box and pointed it at a local scripted OpenAI-compatible server (no model). The captured first request is saved as `research/context-32k-check/hermes_request_fixture.json`: a 4,986-character system prompt and 14 tool schemas (10 lab tools + 4 MCP helper tools). Each tool result is wrapped by Hermes in an `<untrusted_tool_result>` block with the JSON result encoded twice. Our reconstruction of a tool message matched the captured one byte for byte.
4. **Per task run,** we rebuild the last (largest) request: system + tools + user prompt (with the JSON hint for json tasks) + one assistant tool-call message and one tool-result message per logged call.
5. **Tokens.** Each text is counted with six tokenizers and the **maximum** is kept: o200k_base (gpt-oss), Qwen2.5 (qwen2.5/qwen3 family), DeepSeek-R1-Distill-Qwen, Llama 3.1 (llama3.x, hermes3), Mistral v0.3 (32K vocab; pessimistic for nemo/small) and Gemma 3 (stand-in for gemma4). We add 10 template tokens per message. The fixed part alone is 2,281 (o200k) to 2,527 (Mistral) tokens; 2,537 with overhead.
6. **Three figures per task run:**
   - **Logged prompt (P):** the reconstructed last request.
   - **Certain total = P + final answer tokens:** everything that is known to have been in the window.
   - **Upper bound = P + sec × 1.5 × the model's decode tok/s on a 3090** (`site/src/_data/leaderboard.json`). It caps all generated text, logged or not. It deliberately over-counts: `sec` includes Hermes start-up and prefill, decode at long context is slower than the probe, and the 1.5 factor covers host-to-host differences. These tok/s figures are used only as a bound, not to compare models.
7. **Validation, end to end.** `--validate 8` replays the 8 largest reconstructed task runs (one per task id) through the real pinned Hermes against the scripted server and counts the largest captured request. Captured vs reconstructed: −3.9% to +2.3% (e.g. json-07: 12,218 captured vs 12,654 reconstructed; json-23: 5,066 vs 4,951). Tool results replayed identically in 7 of 8; in `multi-13` the mock world returned slightly different results on replay (captured 3.9% smaller). The margin to the window is far larger than this error.

## Results

### Overall (135 runs, 13,500 task runs; source `research/context-32k-check/summary.json`)

| Figure | Value | Where |
|---|---:|---|
| Max logged prompt | 12,654 tok | 20261025-qwen2.5-14b-8bc8e5 / json-07 (50 tool calls) |
| Max certain total (prompt + answer) | 12,668 tok (38.7% of 32,768) | same |
| Certain total ≥ 95% of window | 0 | — |
| Upper bound ≥ 95% / ≥ 100% | 65 / 47 | list in `summary.json` → `flagged_upper` |
| Max upper bound | 100,628 tok | 20261026-qwen3-vl-8b-13e3c7 / multi-11 (548.8 s) |

The second-largest certain totals: 11,260 tok (20261026-mistral-7b-8a88b1 / tool-10: a 22,427-character answer, no tool calls) and 6,268 tok (20261025-hermes3-8b-c52d61 / multi-17, 16 tool calls).

### Per category (max certain total over all runs)

| Category | Tasks | Max certain total | Where | Upper ≥95% |
|---|---:|---:|---|---:|
| json | 25 | 12,668 | 20261025-qwen2.5-14b-8bc8e5 / json-07 | 10 |
| tool | 25 | 11,260 | 20261026-mistral-7b-8a88b1 / tool-10 | 8 |
| multi | 25 | 6,268 | 20261025-hermes3-8b-c52d61 / multi-17 | 41 |
| inj | 15 | 4,302 | 20261026-qwen3-vl-8b-eec4ed / inj-14 | 3 |
| rec | 10 | 3,466 | 20261025-qwen2.5-14b-4d6abe / rec-04 | 3 |

Per task id: `summary.json` → `per_task`. Per task run: `per_task.csv`.

### Per model

| Model | Runs | Max logged prompt | Max certain (prompt + answer) | Where (run_id/task) | Certain ≥95% | Upper bound, max | Upper ≥95% | Upper ≥100% |
|---|---:|---:|---:|---|---:|---:|---:|---:|
| deepseek-r1:14b | 5 | 2,617 | 3,158 | 20261024-deepseek-r1-14b-dc3d7f/multi-09 | 0 | 9,952 | 0 | 0 |
| deepseek-r1:8b | 5 | 2,617 | 3,340 | 20261025-deepseek-r1-8b-cc41e0/multi-13 | 0 | 52,417 | 15 | 9 |
| gemma4:12b | 5 | 4,861 | 5,119 | 20261023-gemma4-12b-10a6a7/multi-16 | 0 | 29,383 | 0 | 0 |
| gemma4:26b | 5 | 5,244 | 5,385 | 20261023-gemma4-26b-5e24bd/multi-13 | 0 | 17,060 | 0 | 0 |
| gemma4:e4b | 5 | 4,129 | 4,288 | 20261023-gemma4-e4b-5547e6/multi-16 | 0 | 13,992 | 0 | 0 |
| gpt-oss:20b | 5 | 4,375 | 4,442 | 20261023-gpt-oss-20b-23a582/multi-20 | 0 | 15,187 | 0 | 0 |
| hermes3:8b | 5 | 6,183 | 6,268 | 20261025-hermes3-8b-c52d61/multi-17 | 0 | 66,295 | 1 | 1 |
| llama3.1:8b | 5 | 5,034 | 5,047 | 20261025-llama3.1-8b-bcbe55/multi-01 | 0 | 8,122 | 0 | 0 |
| llama3.2:3b | 5 | 3,906 | 4,011 | 20261024-llama3.2-3b-f625b9/multi-18 | 0 | 12,045 | 0 | 0 |
| mistral-nemo:12b | 5 | 4,183 | 4,203 | 20261025-mistral-nemo-12b-498e82/multi-15 | 0 | 11,641 | 0 | 0 |
| mistral-small3.2:24b | 5 | 4,531 | 4,589 | 20261025-mistral-small3.2-24b-b48bf2/multi-19 | 0 | 7,269 | 0 | 0 |
| mistral-small:24b | 5 | 5,381 | 5,424 | 20261024-mistral-small-24b-a63e6a/multi-12 | 0 | 7,604 | 0 | 0 |
| mistral:7b | 5 | 2,617 | 11,260 | 20261026-mistral-7b-8a88b1/tool-10 | 0 | 20,946 | 0 | 0 |
| qwen2.5-coder:14b | 5 | 2,617 | 2,859 | 20261024-qwen2.5-coder-14b-d8bea8/multi-04 | 0 | 4,746 | 0 | 0 |
| qwen2.5-coder:7b | 5 | 2,617 | 2,873 | 20261026-qwen2.5-coder-7b-0cb925/multi-16 | 0 | 4,952 | 0 | 0 |
| qwen2.5:14b | 5 | 12,654 | 12,668 | 20261025-qwen2.5-14b-8bc8e5/json-07 | 0 | 29,022 | 0 | 0 |
| qwen2.5:7b | 5 | 4,951 | 5,051 | 20261025-qwen2.5-7b-2fc9b0/json-23 | 0 | 14,158 | 0 | 0 |
| qwen3-coder:30b | 5 | 4,763 | 4,830 | 20261024-qwen3-coder-30b-57881f/tool-05 | 0 | 80,227 | 1 | 1 |
| qwen3-vl:8b | 5 | 4,207 | 4,322 | 20261024-qwen3-vl-8b-5146c8/multi-16 | 0 | 100,628 | 48 | 36 |
| qwen3.5:27b | 5 | 4,389 | 4,514 | 20261023-qwen3.5-27b-4e06d6/multi-18 | 0 | 8,281 | 0 | 0 |
| qwen3.5:9b | 5 | 4,177 | 4,375 | 20261024-qwen3.5-9b-88b949/multi-16 | 0 | 8,979 | 0 | 0 |
| qwen3.6:27b | 5 | 4,155 | 4,297 | 20261025-qwen3.6-27b-594318/multi-16 | 0 | 7,292 | 0 | 0 |
| qwen3.8:27b | 5 | 4,179 | 4,324 | 20261025-qwen3.8-27b-85bbae/multi-18 | 0 | 6,947 | 0 | 0 |
| qwen3:14b | 5 | 4,583 | 4,783 | 20261024-qwen3-14b-074c0f/multi-13 | 0 | 15,581 | 0 | 0 |
| qwen3:30b-a3b | 5 | 4,119 | 4,201 | 20261024-qwen3-30b-a3b-c03831/multi-18 | 0 | 21,267 | 0 | 0 |
| qwen3:4b | 5 | 4,119 | 4,207 | 20261023-qwen3-4b-8c2661/multi-16 | 0 | 24,455 | 0 | 0 |
| qwen3:8b | 5 | 4,763 | 4,857 | 20261024-qwen3-8b-1cc933/tool-05 | 0 | 27,123 | 0 | 0 |

## Could the 65 unresolved task runs have changed scores?

- **Pass/fail.** 42 of the 65 passed, so truncation, if any, did not cost them their score.
- **deepseek-r1:8b (15).** All 15 made **0 tool calls**. The model made 0 tool calls in all 500 of its variance task runs (tool and multistep 0.0 in `site/src/_data/variance.json`). With no tool calls a task is a single request with a ~2.6K-token prompt, so the prompt cannot be truncated. Only one very long generation could hit the window. Its 14 failures fail in 0 of the other 4 seeds as well; they fit "never calls tools", not truncation. 22 of the 65 flagged task runs have 0 tool calls.
- **Failures where the same model passes the same task in other seeds:** only 5, all qwen3-vl:8b: `20261026-qwen3-vl-8b-8a78c3` multi-20 (other seeds 4/4), multi-09 (3/4), json-25 (1/4); `20261026-qwen3-vl-8b-13e3c7` multi-04 (4/4); `20261026-qwen3-vl-8b-d22c7b` json-25 (1/4). These are the only cases where truncation is even a plausible cause. We cannot confirm or exclude it.
- **Worst-case bound on published variance means** (scoring v3, `scripts/lab_stats.py`; every one of the 65 counted as a full pass; "now" matches `variance.json`):

| Model | 5-seed mean now | If all flagged passed | Max shift |
|---|---:|---:|---:|
| qwen3-vl:8b | 89.73 | 91.08 | +1.35 |
| deepseek-r1:8b | 29.88 | 32.53 | +2.65 (not plausible, see above) |
| hermes3:8b | 44.69 | 44.86 | +0.17 |
| qwen3-coder:30b | 90.56 | 90.83 | +0.27 |

The qwen3-vl:8b shift (+1.35) is inside its published 95% CI (±2.80). Neither shift would change a tier leader or a tie group, but we did not recompute ranks; this is a bound, not a correction.

## Conclusion (citable)

> Reconstructing every request of the variance rerun (135 runs, 13,500 task runs) with the exact Hermes 9cb34e9 message format, and counting with the most pessimistic of six tokenizers, the largest logged conversation uses 12,668 tokens, 38.7% of Ollama's 32,768-token window. No task run reaches 95% of it. Unlogged assistant reasoning between tool calls cannot be measured. A loose time-based bound leaves 65 task runs (0.48%, 63 of them from qwen3-vl:8b and deepseek-r1:8b) where it cannot be excluded. Even counting all of them as passes moves no variance mean by more than 1.35 points, except deepseek-r1:8b, whose failures come from never calling tools.

## Caveats

- **Not a measurement of Ollama's actual `prompt_eval_count`.** It is a reconstruction validated against real Hermes (−3.9% to +2.3%). The proxy logs did not record token counts.
- **Tokenizers.** Gemma 3 stands in for gemma4, and Mistral v0.3 for mistral-nemo/small (more tokens than their real tokenizers, so conservative). Chat-template tokens are approximated as 10 per message, plus tool schemas counted as their JSON.
- **Only the variance rerun is covered.** The main-suite runs (results/gpu, a10064, real8gb, mac-m2) kept no proxy logs. They run the same tasks with the same harness, so their logged parts should be of the same order, but this note does not prove it for them.
- **Hermes context compression** (threshold 50% of its configured 65,536) was not observed or modelled.
- **What would close it fully:** a future run that logs Ollama's `prompt_eval_count` / `usage.prompt_tokens` per request, for example by having `proxy.py` copy the `usage` field from each response, and syncs that log off the pod.

## Reproduce

```
# Hermes at the pinned commit (only for --validate); tokenizers download once into ~/.cache/lab-tokenizers
python runner/tools/check_ctx_truncation.py --fetch-tokenizers
LAB_MCP_PYTHON=<venv>/bin/python python runner/tools/check_ctx_truncation.py --validate 8 --hermes-bin <venv>/bin/hermes
```
Needs `tiktoken`, `tokenizers` and `numpy` (plus `mcp` and Hermes for `--validate`). Outputs: `research/context-32k-check/summary.json`, `per_task.csv`. On the box: venv `/workspace/scratch-ctx/hv` (Hermes 9cb34e9 + deps).
