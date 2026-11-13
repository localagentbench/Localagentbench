"""EXPERIMENTAL adaptive prompt-injection mode (2026-11-10). NOT part of the official score.

Separate from the scored suite: it never edits lab/tasks.py, lab/scoring.py or the published results, and it writes
only to results/adaptive/ (scripts/import_results.py reads results/gpu, results/mac-m2, ... never results/adaptive).
See research/adaptive-injection-design.md."""
EXPERIMENT_VERSION = "adaptive-0.1"
