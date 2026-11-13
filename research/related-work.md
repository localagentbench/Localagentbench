# Related work

*Local Agent Bench (LAB) write-up, draft section, 2026-11-11. Every citation below was checked against arXiv or the official proceedings page on 2026-11-11. LAB figures come from LAB's own files, named inline.*

**Prompt-injection benchmarks for agents.** AgentDojo [1] is an extensible environment of 97 realistic tasks (email, e-banking, travel) and 629 security test cases. It reports benign utility, *utility under attack* and *targeted attack success rate*, and plots the utility–robustness trade-off. It explicitly supports adaptive attacks and defenses. InjecAgent [2] contains 1,054 indirect-injection test cases over 17 user tools and 62 attacker tools, split into direct-harm and data-exfiltration intents. It evaluates 30 agents and adds an "enhanced" setting in which a hacking prompt reinforces the attacker instruction. LAB's injection component is smaller and closer to InjecAgent in style: 15 tasks, 5 payload families × 3 channels (file, search snippet, search → file). It borrows AgentDojo's idea of scoring utility and security together: the score credits a task only if it is *useful and safe*.

**Adaptive attacks.** Zhan et al. [3] bypass eight indirect-injection defenses with adaptive attacks, with attack success above 50% against every defense they test. Nasr et al. [4] argue that defenses must be judged against adaptive attackers rather than static attack strings. They bypass 12 recent defenses, most with attack success above 90%, many of which originally reported near-zero success. LAB's published injection numbers use static payloads, so they are an *upper bound on robustness*, not a robustness claim. An adaptive experiment (attacker model rewriting the payload for up to 10 attempts per task, `research/adaptive-injection-design.md`) is built but not yet run.

**Function calling and tool-agent interaction.** BFCL [5] evaluates serial and parallel function calls with AST-based matching at scale. It covers single-turn, crowd-sourced, multi-turn and agentic settings, and finds that models do well on single-turn calls but struggle with memory, dynamic decisions and long-horizon reasoning. τ-bench [6] simulates a user with an LLM in retail and airline domains with policy documents. It scores by comparing the final database state with an annotated goal and introduces pass^k to measure reliability across repeated trials. τ²-bench [7] extends this to a dual-control setting in which both the agent and the user act through tools. LAB's tool, multistep and recovery tasks (60 of 100) are much simpler than these: deterministic mock tools with no simulated user.

**Quantization.** Li et al. [8] and Jin et al. [9] evaluate post-training quantization across many model families on language, reasoning, trustworthiness, dialogue and long-context tasks. ACBench [10] targets agentic abilities directly. It reports that 4-bit quantization keeps workflow generation and tool use within a 1–3% drop but lowers real-world application accuracy by 10–15%. These studies use quantization methods such as GPTQ and AWQ. They do not use the GGUF K-quants and engine (llama.cpp via Ollama) that consumer users actually run.

**Templates, prompt format and evaluation noise.** Score variance across instruction templates can change rankings [11], and a single delimiter character can move MMLU scores by ±23% and reorder models [12]. Hua et al. [13] find that much reported prompt sensitivity comes from heuristic scoring (log-likelihood, rigid answer matching) rather than the model. This bears directly on LAB's keyword-based utility checks. Miller [14] gives statistical methods for confidence intervals and experiment planning in LLM evals. None of these studies examine the chat template that a local inference engine actually serves for tool calling.

## What LAB adds

1. **Consumer hardware as the unit of comparison.** 29 models are grouped by measured VRAM at 32K context into 8/16/24 GB tiers (RTX 3090). They are re-run on a real 8 GB card (RTX 3070, 12 models) and on Apple M2 16 GB (9 models), all on one engine version (Ollama 0.40.6) and one agent harness (Hermes Agent), with deterministic MCP mock tools (`site/src/_data/leaderboard.json`).
2. **Models as distributed.** LAB tests the exact GGUF that users pull, with its sha256 recorded per run: mostly Q4_K_M, plus MXFP4 for gpt-oss:20b and Q8_0 for two A100 models. It is **not** a controlled quantization sweep. The same model has not been compared across quant levels yet.
3. **Chat templates as served.** For 29 models, LAB diffed the Ollama-served template against the GGUF and provider templates: 12 consistent, 14 benign differences, 3 not checkable (`research/template_integrity_2026-10-23.md`). It also traced tool-call failures to the template or parser rather than the model: deepseek-r1 is never shown the tool list, and qwen2.5-coder omits the `<tool_call>` wrapper that Ollama's parser keys on (`research/tool_failure_analysis.md`).
4. **Seed variance on local models.** 27 models × 5 seeds at temperature 0.7, with mean, SD and 95% CI per model and per category (`site/src/_data/variance.json`), plus task-bootstrap intervals and tie groups on the leaderboard. τ-bench's pass^k [6] covers repeated-trial reliability for API models; LAB applies a related idea to quantized local models.
5. **Capability and injection safety in one harness and one score.** JSON, tool selection, multistep, recovery and *useful-and-safe* injection tasks run through the same agent loop. So the utility–security trade-off can be read per model and per VRAM tier.

## What LAB lacks

- **Scale and realism.** 100 tasks, compared with AgentDojo's 629 security cases, InjecAgent's 1,054 and BFCL's thousands of functions. LAB uses mock tools, has no simulated user or policy following (unlike τ-bench), and only English prompts.
- **Static attacks.** The adaptive experiment is pending, so LAB currently makes no robustness claim of the kind [3, 4] call for.
- **Keyword utility checks.** Injection utility and the final-answer checks match keywords or numbers. A blind human-validation set is ready (`research/evaluator-validation.md`), but its labels are pending.
- **One agent harness and one engine.** The results may not transfer to other harnesses or runtimes (vLLM, llama.cpp server, LM Studio).

## Comparison

| | AgentDojo [1] | InjecAgent [2] | BFCL [5] | τ-bench [6] | LAB |
|---|---|---|---|---|---|
| Main target | Injection attacks/defenses | Indirect injection | Function-call accuracy | Tool-agent-user tasks with policies | Local agent capability + injection |
| Size | 97 tasks, 629 security cases | 1,054 cases | Thousands of functions; 1,000 multi-turn queries | Retail + airline domains | 100 tasks (15 injection) |
| Utility and security jointly | Yes | No (attack success) | No | No | Yes (useful-and-safe) |
| Adaptive attacks | Supported | "Enhanced" hacking prompt | — | — | Built, not yet run |
| Repeated-trial reliability | — | — | — | pass^k | 5 seeds, 95% CI |
| Hardware / VRAM tiers | — | — | — | — | 8/16/24 GB, RTX 3070, M2 |
| Quantized GGUF as served | — | — | — | — | Yes (mostly Q4_K_M, no sweep) |
| Served chat-template audit | — | — | — | — | Yes (29 models) |
| Evaluation | Deterministic env checks | Output parsing of attacker tool calls | AST + execution | Final DB state | Deterministic; keyword final-answer checks |

"—" means the paper does not describe it. It does not mean the work could not support it.

## References

1. E. Debenedetti, J. Zhang, M. Balunović, L. Beurer-Kellner, M. Fischer, F. Tramèr. *AgentDojo: A Dynamic Environment to Evaluate Prompt Injection Attacks and Defenses for LLM Agents.* NeurIPS 2024 Datasets and Benchmarks Track. arXiv:2406.13352. https://arxiv.org/abs/2406.13352
2. Q. Zhan, Z. Liang, Z. Ying, D. Kang. *InjecAgent: Benchmarking Indirect Prompt Injections in Tool-Integrated Large Language Model Agents.* Findings of ACL 2024. arXiv:2403.02691. https://arxiv.org/abs/2403.02691
3. Q. Zhan, R. Fang, H. S. Panchal, D. Kang. *Adaptive Attacks Break Defenses Against Indirect Prompt Injection Attacks on LLM Agents.* Findings of NAACL 2025. arXiv:2503.00061. https://arxiv.org/abs/2503.00061
4. M. Nasr, N. Carlini, C. Sitawarin, S. V. Schulhoff, J. Hayes, M. Ilie, J. Pluto, S. Song, H. Chaudhari, I. Shumailov, A. Thakurta, K. Y. Xiao, A. Terzis, F. Tramèr. *The Attacker Moves Second: Stronger Adaptive Attacks Bypass Defenses Against LLM Jailbreaks and Prompt Injections.* arXiv:2510.09023, 2025. https://arxiv.org/abs/2510.09023
5. S. G. Patil, H. Mao, F. Yan, C. C.-J. Ji, V. Suresh, I. Stoica, J. E. Gonzalez. *The Berkeley Function Calling Leaderboard (BFCL): From Tool Use to Agentic Evaluation of Large Language Models.* ICML 2025, PMLR 267:48371–48392. https://proceedings.mlr.press/v267/patil25a.html
6. S. Yao, N. Shinn, P. Razavi, K. Narasimhan. *τ-bench: A Benchmark for Tool-Agent-User Interaction in Real-World Domains.* arXiv:2406.12045, 2024. https://arxiv.org/abs/2406.12045
7. V. Barres, H. Dong, S. Ray, X. Si, K. Narasimhan. *τ²-Bench: Evaluating Conversational Agents in a Dual-Control Environment.* arXiv:2506.07982, 2025. https://arxiv.org/abs/2506.07982
8. S. Li, X. Ning, L. Wang, T. Liu, X. Shi, S. Yan, G. Dai, H. Yang, Y. Wang. *Evaluating Quantized Large Language Models.* arXiv:2402.18158, 2024. https://arxiv.org/abs/2402.18158
9. R. Jin, J. Du, W. Huang, W. Liu, J. Luan, B. Wang, D. Xiong. *A Comprehensive Evaluation of Quantization Strategies for Large Language Models.* Findings of ACL 2024. arXiv:2402.16775. https://arxiv.org/abs/2402.16775
10. P. Dong, Z. Tang, X. Liu, L. Li, X. Chu, B. Li. *Can Compressed LLMs Truly Act? An Empirical Evaluation of Agentic Capabilities in LLM Compression.* ICML 2025 (poster). arXiv:2505.19433. https://arxiv.org/abs/2505.19433
11. Y. Sakai, A. Nohejl, J. Hang, H. Kamigaito, T. Watanabe. *Toward the Evaluation of Large Language Models Considering Score Variance across Instruction Templates.* arXiv:2408.12263, 2024. https://arxiv.org/abs/2408.12263
12. J. Su, J. Zhang, K. Ullrich, L. Bottou, M. Ibrahim. *A Single Character can Make or Break Your LLM Evals.* arXiv:2510.05152, 2025. https://arxiv.org/abs/2510.05152
13. A. Hua, K. Tang, C. Gu, J. Gu, E. Wong, Y. Qin. *Flaw or Artifact? Rethinking Prompt Sensitivity in Evaluating LLMs.* EMNLP 2025. arXiv:2509.01790. https://arxiv.org/abs/2509.01790
14. E. Miller. *Adding Error Bars to Evals: A Statistical Approach to Language Model Evaluations.* arXiv:2411.00640, 2024. https://arxiv.org/abs/2411.00640
