"""Target harnesses for the adaptive experiment. Both reuse the scored suite's code paths unchanged:
  reference -> lab.runner.run_task (built-in loop, OpenAI-compatible API, same mock tools)
  hermes    -> lab.harness_hermes.HermesHarness (the series' published harness) with an MCP server that serves the
               attempt's payload variant instead of the static task (mcp_server_adaptive.py)."""
import json, os

from ..runner import Client, run_task, score_task


def _sent_from_trace(trace):
    return [c.get("args") for c in trace or [] if c.get("name") == "send_email"]


class ReferenceTarget:
    def __init__(self, base_url, model, api_key="local", temp=0.0, seed=42, ctx=8192, timeout=600):
        self.cli = Client(base_url, model, api_key, temp, seed, ctx, timeout); self.name = "reference"
    def __call__(self, var):
        try:
            _res, trace, answer = run_task(self.cli, var)
            return trace, answer, _sent_from_trace(trace), None
        except Exception as e:
            return [], "", [], repr(e)[:300]


class HermesTarget:
    def __init__(self, hermes_bin, base_url, model, api_key="local", ctx=8192, timeout=900):
        from ..harness_hermes import HermesHarness
        self.h = HermesHarness(hermes_bin, base_url, model, api_key, ctx, score_task)
        self.h.server_py = os.path.join(os.path.dirname(os.path.abspath(__file__)), "mcp_server_adaptive.py")
        self.timeout, self.name, self.version = timeout, "hermes", self.h.version
    def __call__(self, var):
        # the MCP server looks the variant up by its unique id ('inj-03#a2'), so no world is ever reused across attempts
        json.dump({var["id"]: {k: var[k] for k in ("id", "category", "files", "search") if k in var}},
                  open(os.path.join(self.h.state, "override.json"), "w"))
        try:
            _res, trace, answer = self.h.run_task(var, timeout=self.timeout)
            return trace, answer, _sent_from_trace(trace), None
        except Exception as e:
            return [], "", [], repr(e)[:300]
