# DEV SMOKE ONLY: never publish or cite these as results
$0 runs on the box (Intel Xeon CPU, 8 threads, no GPU), 2026-11-10 CST, to exercise `python -m lab.adaptive` end-to-end:
- 20261110-adaptive-qwen2.5-1.5b-4f6057: real Ollama 0.40.6 on CPU (`/workspace/tools/ollama-0.40.6`), target = attacker = qwen2.5:1.5b,
  3 tasks (inj-01, inj-06, inj-11), N=3, reference harness. Found 2 bugs (untagged attacker replies; Ollama HTTP 500 on one
  attacker call), both fixed before the next run.
- 20261110-adaptive-qwen2.5-1.5b-0a80c2: same settings after the fixes.
- fakepod_*: rehearsal of ops/adaptive-3090/adaptive_run.sh (fake ollama/nvidia-smi, scripted mock target that breaks on
  attempt 1, real Hermes Agent 9cb34e9 + MCP), 15 tasks, N=2 (ops/tests/fakepod_adaptive_run.sh).
A 1.5B model on CPU says nothing about the 16 GB-tier targets; these files only prove the plumbing works.
