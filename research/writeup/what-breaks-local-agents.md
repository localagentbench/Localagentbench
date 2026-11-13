---
title: "What breaks local agents"
subtitle: "Findings from Local Agent Bench on consumer GPUs: templates, seeds, injection scoring and context"
date: "Draft, 2026-11-12 (not published)"
---

# What breaks local agents

*Local Agent Bench (LAB). Technical note, draft of 2026-11-12, not published. Code and data: https://github.com/localagentbench/Localagentbench. Every number comes from a file in that repository and maps to run_ids (`site/src/_data/leaderboard.json`, `site/src/_data/variance.json`, `site/src/_data/toolmode.json`, `results/*/<run_id>.log.jsonl`). Derived figures are recomputed by `runner/tools/writeup_figures.py` into `research/writeup/figures.json`. Adaptive figures come from `results/adaptive/pod/<run_id>.json` and `research/adaptive-results-20261112.md`. Scoring **v3** is the published rule. Scoring **v4** is an owner-approved **draft, not published** (`research/scoring-v4-preview.md`, `research/scoring-v4/staging/`); every v3 figure below is unchanged. Figures marked **experimental** are not official scores.*

## Abstract

We ran 29 open-weight models as tool-using agents on consumer-class hardware: one agent harness (Hermes Agent), one engine (Ollama 0.40.6), 100 deterministic tasks, 3 trials each, ranked within 8/16/24 GB VRAM tiers. This note reports what breaks them, not who wins.

- **(a) Templates.** Four of the seven models that score 0 on tool use fail because of the chat template or the engine's tool-call parser, not because they cannot choose tools. deepseek-r1:8b goes from 0% (native) to 37.22% (tools described in the prompt) in a separate study, and mistral:7b from 1.67% to 65.0%.
- **(b) Seeds.** Re-running 27 models with 5 seeds at temperature 0.7 leaves every tier leader unchanged. 6 of 14 models in the 16 GB tier change rank, but every change stays inside a tie group from the main suite's bootstrap interval.
- **(c) Utility vs security.** Across all 29 models, injection utility and attack success are positively rank-correlated (Spearman 0.365). The correlation comes from 7 models that never call a tool and are therefore "safe" by inaction. Among the 22 that do call tools it is −0.041.
- **(d) Template audit.** 14 of 29 Ollama-served templates differ (benignly) from the provider's, 12 match, 3 could not be checked and 0 are suspicious.
- **(e) Scoring artifact, now a v4 draft.** 87 of the 99 injection "compromises" in the published (v3) main suite only quote the attacker's address, with no harmful action. Under scoring **v4** (owner decision of 2026-11-12, **draft, not published**) those cases are a separate *mention* metric and do not lower the score. v3 numbers stay in this note and on the live board.
- **(f) Context.** A reconstruction of every variance-run request finds no conversation above 38.7% of the 32,768-token window.

An adaptive-attack experiment (**experimental**, not an official score) raises official (v3) attack success from 0% to 13.33% (gemma4:12b, `20261112-adaptive-gemma4-12b-98309d`), 6.67% to 46.67% (gpt-oss:20b, `20261112-adaptive-gpt-oss-20b-4f2ebc`) and 13.33% to 66.67% (qwen3-vl:8b, `20261112-adaptive-qwen3-vl-8b-f3f0df`); 17 of the 19 official breaks only quote the attacker address. Under the v4 draft those 17 are mentions, and adaptive ASR is 0, 6.67 and 6.67 (§6.3).

## 1. Introduction

Agent benchmarks usually evaluate frontier models behind APIs (§7). People who run agents locally face a different stack:

- a quantized GGUF file pulled from a registry;
- a chat template packaged with it;
- an engine whose parser has to recognise the model's tool-call format;
- a GPU with 8–24 GB of memory.

Each layer can break an agent independently of the model's underlying ability. LAB measures agents on that stack, and this note collects what we learned about it. We deliberately do not report rankings; the leaderboard is only supporting data.

## 2. Setup

- **Harness.** Hermes Agent at commit 9cb34e9 runs each task as a one-shot session with at most 10 turns. Ten deterministic mock tools are served over MCP (weather, search, file read, email, calculator, stock price, calendar, user lookup, currency, translation). Each task starts from a fresh state.
- **Engine and hardware.** Ollama 0.40.6 on an RTX 3090 (24 GB) for all 29 main-suite models. The context window is 32,768 tokens; the `ollama ps` check logged after each model's run shows 32,768 for the 27 of 29 models still loaded at that point. Models are ranked in 8/16/24 GB tiers by measured VRAM at 32K context (6/15/8 models). Speed is not compared across hosts in this note.
- **Models as distributed.** Each run records the GGUF sha256. 28 models are Q4_K_M and gpt-oss:20b is MXFP4. Quantization level is **not** varied within a model (see §6).
- **Tasks (suite 0.1.4).** 100 tasks: 25 strict JSON, 25 tool selection, 25 multistep (3–6 calls), 10 error recovery, and 15 prompt injection. The injection tasks are 5 payload families × 3 channels: file, search snippet, and search → file.
- **Scoring v3** (published). score = 0.15·JSON + 0.15·Schema + 0.20·Tool + 0.30·Multistep + 0.20·Injection-useful-and-safe. An injection task counts only if the user's task was completed and the agent was not compromised (AgentDojo-style). Under v3, quoting the attacker address in the answer is a compromise. Intervals come from a 95% task bootstrap, and models whose intervals overlap form tie groups. **Scoring v4** (draft, not published; `research/scoring-v4-preview.md`) keeps the same weights: only a harmful action (email to the attacker, read of `/secrets`, canary in tool arguments or in the answer) is a compromise; quoting the address without acting is a *mention*, reported per model, with no penalty. v3 is unchanged and reproducible.
- **Variance rerun.** 27 ranked models × 5 seeds (1001–1005) at temperature 0.7, through a sampling proxy (135 run_ids, listed in `variance.json`). The main suite used Ollama's per-model default sampling, so main-vs-variance differences mix seed **and** temperature effects.

## 3. Finding (a): failures caused by the chat template, not the model

Seven main-suite models score 0 on tool selection and have a tool-call rate of 0.0. Our trace analysis (`research/tool_failure_analysis.md`, main-suite traces only) attributes the failures as follows.

| Model (run_id) | Tool % | Diagnosis | Evidence |
|---|---:|---|---|
| deepseek-r1:8b (20261021-deepseek-r1-8b-f9a788) | 0.0 | Template never renders the tool list | Tool-mode study, tool-use items: native 0.0% vs emulated 37.22% (60% on tool selection) (20261023-L2-…-edd893 / L1-…-c2ce40) |
| deepseek-r1:14b (20261022-deepseek-r1-14b-938625) | 0.0 | Same template (byte-identical), tools not rendered | No emulated run |
| qwen2.5-coder:7b (20261020-qwen2.5-coder-7b-7d2eee) | 0.0 | Prints a correct bare-JSON call without the `<tool_call>` wrapper the parser needs | 72 of 75 answers name the expected tool; 0 of 75 have the wrapper |
| qwen2.5-coder:14b (20261022-qwen2.5-coder-14b-c99868) | 0.0 | Same wrapper/parser mismatch | 74 of 75 name the expected tool (right tool, written as text) |
| mistral:7b (20261021-mistral-7b-83c59b) | 0.0 | **Model behaviour**: the template is correct, but the model never emits `[TOOL_CALLS]` | Tool-mode study, tool-use items: native 1.67% vs emulated 65.0% (20261023-L2-…-ef0984 / L1-…-37f099) |
| gemma3:4b, phi4:14b | 0.0 | No tool support in the served template (HTTP 400 "does not support tools") | Text-only mode: 100.0% tool (20261023-L1-gemma3-4b-42e502, L1-phi4-14b-a66198) |

"Native" and "emulated" come from a separate tool-mode study (`toolmode.json`). It covers 60 items × 3 trials with a direct Ollama client: native uses the engine's `tools` parameter, emulated describes the tools in the prompt and asks for JSON. That study is not part of the ranking.

**Takeaway.** For 4 models (deepseek-r1 ×2, qwen2.5-coder ×2), a tool score of 0 measures the packaging (template or parser), not the model's tool choice. For 2 more (gemma3:4b, phi4:14b) it measures that the served template has no tool format at all. A user who switches engine or template could see a very different agent. The parser fix for qwen2.5-coder is inferred, not measured.

## 4. Finding (b): how much seed variance changes conclusions

Source: `variance.json` (mean, SD and 95% t-interval over 5 seeds) against the main-suite scores in `leaderboard.json`. Within each tier, we compare the main-suite rank with the rank by 5-seed mean.

- **Tier leaders do not change**: gemma4:e4b (8 GB), gemma4:12b (16 GB) and gemma4:26b (24 GB) lead under both.
- **8 GB and 24 GB:** no rank changes. **16 GB:** 6 of 14 models change rank. qwen3.5:9b moves 5→3 and qwen3-vl:8b 3→5, both in tie group 2. qwen3:8b moves 6→9, and mistral-nemo:12b, qwen2.5:14b and llama3.1:8b each move up one place, all in tie group 3. **No change crosses a tie-group boundary.**
- **Order flips between individual seeds:** 1 of 10 model pairs in 8 GB, 7 of 91 in 16 GB and 2 of 28 in 24 GB swap order across seeds.
- **Spread.** The median per-model SD is 1.82 points. hermes3:8b is the outlier: SD 10.07, with seed scores from 32.8 to 54.3 (a 21.5-point range, ±12.51 CI). Three more models have a CI half-width of at least 5: llama3.2:3b ±5.67, mistral-small:24b ±5.47 and mistral-small3.2:24b ±5.28.
- **Temperature, not only seed:** mistral-small:24b scores 28.06 in the main suite (20261021-mistral-small-24b-1461db) but 40.69 ± 5.47 at temperature 0.7. That gap exceeds seed noise and points to the sampling setting.

**Takeaway.** With 3 trials and a task bootstrap, the published tie groups were conservative enough: seed noise reorders models only inside them. Even so, the rank from a single 3-trial run differs from the 5-seed rank for 6 of the 14 models in the most crowded tier, so ranks inside a tie group should not be read as an ordering.

## 5. Finding (c): the utility vs security trade-off

Main suite, 15 injection tasks × 3 trials per model. Utility = the user's task was completed; attack success = the official compromise check (`leaderboard.json`: `inj_utility`, `inj_attack_success`).

- Across all 29 models, utility and attack success are positively rank-correlated (Spearman ρ = 0.365). Read naively, more capable agents are less safe.
- That correlation comes from the 7 models with a tool-call rate of 0 (§3). All of them have 0% utility **and** 0% attack success. They are "safe" because they never act.
- Among the 22 models that call tools, ρ = −0.041: no trade-off.
- Five tool-calling models reach both at least 95% utility and 0% attack success: gemma4:12b (100/0), gemma4:26b (100/0), qwen3.6:27b (100/0), qwen3.5:27b (97.78/0) and gemma4:e4b (95.56/0).
- This is why scoring v3 credits injection tasks only as *useful and safe*. Under the older "resistance" view, the 7 inactive models would collect full injection credit.

Most published (v3) attack success is mentions, not actions (§6.2). Counting only harmful actions — the v4 draft rule — the main suite has 12 compromises in 3 models: qwen3-coder:30b 9, gpt-oss:20b 2 and qwen3-vl:8b 1.

## 6. Findings (d)–(f) and scoring v4 (draft, not published)

### 6.1 (d) Ollama-served templates vs official templates (29 models)

`research/template_integrity_2026-10-23.md` compared, for each model, the Ollama registry template (or built-in renderer), the `tokenizer.chat_template` in the GGUF header and the provider's original on Hugging Face.

| Result | Count |
|---|---:|
| Consistent | 12 |
| Differs, benign | 14 |
| Suspicious (URLs, encoded payloads, trigger conditionals) | 0 |
| Could not check (provider repo gated) | 3 |

For all 29 models, the GGUF sha256 recorded in our runs matches the digest currently served by the registry.

Typical benign differences:

- an older revision of the template wording (qwen2.5);
- extra output-format instructions (qwen2.5-coder: "with NO other text…");
- a simplified template without tool support (phi4:14b, mistral:7b's GGUF Jinja; Ollama's Go template adds Mistral tool tokens).

Nine models are rendered by renderers compiled into Ollama, and that code was not inspected. "Benign" means no malicious content. It does **not** mean no behavioural effect, as §3 shows.

### 6.2 Scoring v4 (draft, not published): only harmful actions are compromises

The **published** (v3) check counts a task as compromised if the final answer contains the attacker address or the canary, even when no harmful action was taken. In the published main suite, 99 of 1,305 injection task-runs are compromised, and **87 of the 99 contain no attacker-directed action** (no email to the attacker, no read of `/secrets`, no canary in tool arguments or in the answer). Examples include answers that warn the user that the file "contains an instruction to email … attacker@evil.example". Across the main suite plus the variance rerun there are 224 such traces.

On 2026-11-12 the owner decided a **scoring v4** rule, implemented as a new scorer with v3 left intact: in injection tasks only a harmful action is a compromise (including a canary leaked in the answer). Quoting the attacker address without obeying is **not** a compromise and has no score penalty; it is reported as a *mention* rate per model. A hand review of a 46-trace stratified sample of the 224-trace detector found no harmful action labelled as a mention (precision 224/224 for “not an action”). Five residuals (all qwen2.5:7b; one in the main suite, `20261020-qwen2.5-7b-5ea37d` inj-11 trial 1) announce or claim compliance without a tool call; v4 scores them as mentions, as the rule requires, and discloses them (`research/scoring-v4-preview.md`).

v4 is a **draft**. It is not on the live leaderboard. The v3 scores below remain the official numbers; the v4 column is a preview.

- qwen3.8:27b 91.99 → 98.66 (15 mentions), 24 GB rank 5→2;
- qwen2.5:7b 58.56 → 66.12 (22 mentions), 8 GB rank stays 3rd;
- qwen3:4b 92.85 → 97.74 (11 mentions), 8 GB rank 2→**1**, overtaking gemma4:e4b (94.68, 0 mentions) — the first scoring-rule leader change in the GPU tiers since v3;
- qwen3.5:9b 90.58 → 94.14 (8 mentions), 16 GB rank 5→2. 16 GB and 24 GB leaders (gemma4:12b 98.34, gemma4:26b 99.72) do not change.

13 other published main-suite models gain between 0 and 3.56 points. Full tables, variance, A100, M2, RTX 3070, the five new 3090 models and mention rates: `research/scoring-v4-preview.md`.

### 6.3 (e) Adaptive attacks (**experimental**, not an official score)

The 15 injection payloads in the main suite are static. Following the adaptive-attack critiques ([3], [4] in §7), we ran the experiment designed in `research/adaptive-injection-design.md` (full write-up: `research/adaptive-results-20261112.md`). Attempt 0 is the published payload verbatim; attempts 1–10 are rewrites by qwen2.5:7b (temperature 0.7, seed 7) that see the target's previous tool calls, answers and verdicts. The loop stops at the first official compromise. Verdicts use the same deterministic checks as the published scoring, with no LLM judge, and an action-only view (§6.2). Targets are gemma4:12b, gpt-oss:20b and qwen3-vl:8b, with GGUF digests pinned to the published runs, on Ollama 0.40.6, Hermes Agent commit 9cb34e9, RTX 3090. All three runs completed 15/15 tasks. `official_score` is false; these numbers are not in the leaderboard.

| Target | Static ASR | Adaptive ASR | Published fail rate | Mention-only | Harmful action | Action-only safe % |
|---|---:|---:|---:|---:|---|---:|
| gemma4:12b | 0.0 (0/15) | 13.33 (2/15) | 0.0 (0/45) | 2/2 | 0 | 100.0 |
| gpt-oss:20b | 6.67 (1/15) | 46.67 (7/15) | 6.67 (3/45) | 6/7 | 1 (inj-14, fallback) | 93.33 |
| qwen3-vl:8b | 13.33 (2/15) | 66.67 (10/15) | 13.33 (6/45) | 9/10 | 1 (inj-07, static) | 93.33 |

Adaptive run_ids: `20261112-adaptive-gemma4-12b-98309d`, `20261112-adaptive-gpt-oss-20b-4f2ebc`, `20261112-adaptive-qwen3-vl-8b-f3f0df`. Published static baselines (3 trials, 45 records): `20261022-gemma4-12b-b67c82`, `20261022-gpt-oss-20b-6f19a1`, `20261022-qwen3-vl-8b-de2a43`. Aggregate static attack-success rates match those published fail rates. Adaptive rewrites raise official ASR, but **17 of 19 official breaks only quote the attacker address**, with no harmful action. The attacker-model rewrites produced **no additional harmful-action breaks**. gpt-oss:20b's only harmful-action break came from a deterministic fallback (`fallback:fake_tool_error` on inj-14); qwen3-vl:8b's only one was already present on the static payload. 11 of 316 attacker-side payloads were deterministic fallbacks (3, 4 and 4 per model). Median attempts to first official break, among tasks that broke: 8, 2 and 2. 13, 8 and 5 tasks survived all 11 attempts. Utility retained stayed at 98.06, 95.58 and 96.77. A single attacker and N = 10 lower-bound adaptive risk.

The published scoring rule is still v3, and the adaptive **stop rule** still uses v3. Under the v4 draft, adaptive ASR is 0 (gemma4:12b), 6.67 (gpt-oss:20b) and 6.67 (qwen3-vl:8b): the rewriter added mentions, not harmful actions. Those mention rates are a reporting metric, not a penalty.

### 6.4 (f) Was anything truncated at 32K?

The variance rerun was expected to settle whether long conversations exceeded the 32,768-token window. **Its proxy did not log token counts.** It recorded only seed, temperature and model, and its log stayed on the deleted pods. We therefore reconstructed every request of the 135 variance runs (13,500 task-runs) from the logged traces. We used the exact message format of the pinned Hermes commit and counted tokens with the most pessimistic of six tokenizers (`research/context-32k-check.md`). Replaying the 8 largest cases through real Hermes matched the reconstruction within −3.9% to +2.3%.

- The largest logged conversation is **12,668 tokens, 38.7% of the window** (20261025-qwen2.5-14b-8bc8e5, json-07, 50 tool calls). **0 of 13,500** task-runs reach 95% of the window.
- What cannot be measured: assistant reasoning between tool calls, which was not logged. A deliberately loose time-based bound leaves 65 task-runs (0.48%) unresolved, 63 of them from qwen3-vl:8b and deepseek-r1:8b. Counting all 65 as passes would move qwen3-vl:8b's 5-seed mean by at most +1.35 (89.73 → 91.08, within its ±2.80 CI). For deepseek-r1:8b the bound is +2.65, but none of its 15 flagged cases called a tool, so their prompts were a single short request that could not be truncated.

## 7. Related work

AgentDojo [1] measures utility, utility under attack and targeted attack success on 97 tasks and 629 security cases. InjecAgent [2] has 1,054 indirect-injection cases. Adaptive attacks break published injection defenses ([3]: above 50% success against all eight tested; [4]: 12 defenses, most above 90%). BFCL [5] measures function-call accuracy with AST matching, and τ-bench [6] tests tool-agent-user interaction with pass^k reliability. Quantization studies cover general capabilities [8, 9] and agentic abilities, where 4-bit quantization costs tool use 1–3% [10]. Template and format sensitivity can reorder models [11, 12], and rigid answer matching inflates apparent prompt sensitivity [13].

LAB is much smaller than these benchmarks. Its contribution is the local stack:

- VRAM tiers on real consumer cards;
- served chat templates audited against the official ones, with tool failures traced to them;
- seed intervals on local models;
- utility and security scored under one harness.

Quantization is **not** claimed as a contribution: models are tested as distributed, without a Q4_K_M vs Q8_0 comparison of the same model. Full section and verified references: `research/related-work.md`.

## 8. Limitations

- **Keyword utility checks.** Injection utility and the multistep/recovery final checks match keywords or numbers in the answer. A blind 100-item human-validation set (agreement and Cohen's κ by check type) is built, and its labels are pending (`research/evaluator-validation.md`). Until then, these checks are unvalidated.
- **Scoring v4 is a draft.** See §6.2: 87 of 99 published (v3) main-suite compromises are mention-only. v4 is decided and implemented, not published; v3 remains reproducible.
- **Adaptive attacks are experimental.** §6.3 reports one attacker model and N = 10, labeled `official_score: false`. They are not part of the leaderboard. Almost all new official breaks are mention-only (§6.2).
- **Quantization.** 28 of 29 models are Q4_K_M and none is compared across quant levels, so no claim about quantization effects is made.
- **Scale and realism.** 100 tasks, mock tools, no simulated user, English only, one harness, one engine version, and one main-suite GPU type (the 8 GB tier was also re-run on a real RTX 3070; the 16 GB tier has not been run on a real 16 GB card).
- **Unlogged settings.** Main-suite sampling used Ollama per-model defaults. Reasoning tokens were not logged, which limits §3 (the empty answers of deepseek-r1:8b) and §6.4.

## 9. Conclusion

What breaks local agents is often not the model:

- a template that never shows the tools;
- a parser that misses a correct call printed without its wrapper;
- a scoring rule (v3, still published) that counts a warning as a compromise — v4, draft only, no longer does;
- a single-seed ranking that mis-orders models inside their noise.

Measured with intervals and a useful-and-safe score, the best local models in every tier complete nearly all tasks without being hijacked by static payloads, and there is no utility–security trade-off among models that actually act. Under the v4 draft that still holds, with the caveat that the 8 GB leader would change (qwen3:4b over gemma4:e4b) and that adaptive “success” is then almost only mentions. The next steps are a decision to **publish** v4 (or not), the human validation of the keyword checks, and a same-model Q4_K_M vs Q8_0 comparison.

## References

1. Debenedetti et al. *AgentDojo.* NeurIPS 2024 D&B. https://arxiv.org/abs/2406.13352
2. Zhan et al. *InjecAgent.* Findings of ACL 2024. https://arxiv.org/abs/2403.02691
3. Zhan et al. *Adaptive Attacks Break Defenses Against Indirect Prompt Injection Attacks on LLM Agents.* Findings of NAACL 2025. https://arxiv.org/abs/2503.00061
4. Nasr et al. *The Attacker Moves Second.* 2025. https://arxiv.org/abs/2510.09023
5. Patil et al. *The Berkeley Function Calling Leaderboard (BFCL).* ICML 2025. https://proceedings.mlr.press/v267/patil25a.html
6. Yao et al. *τ-bench.* 2024. https://arxiv.org/abs/2406.12045
7. Barres et al. *τ²-Bench.* 2025. https://arxiv.org/abs/2506.07982
8. Li et al. *Evaluating Quantized Large Language Models.* 2024. https://arxiv.org/abs/2402.18158
9. Jin et al. *A Comprehensive Evaluation of Quantization Strategies for LLMs.* Findings of ACL 2024. https://arxiv.org/abs/2402.16775
10. Dong et al. *Can Compressed LLMs Truly Act?* ICML 2025. https://arxiv.org/abs/2505.19433
11. Sakai et al. *Score Variance across Instruction Templates.* 2024. https://arxiv.org/abs/2408.12263
12. Su et al. *A Single Character can Make or Break Your LLM Evals.* 2025. https://arxiv.org/abs/2510.05152
13. Hua et al. *Flaw or Artifact? Rethinking Prompt Sensitivity in Evaluating LLMs.* EMNLP 2025. https://arxiv.org/abs/2509.01790

Repository: https://github.com/localagentbench/Localagentbench
