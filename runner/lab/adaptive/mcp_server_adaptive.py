"""MCP server for the adaptive experiment: identical tools to lab/mcp_server.py (it IS that module), but a task id
with an attempt suffix ('inj-03#a2') is served from $LAB_STATE_DIR/override.json (the attempt's payload variant)."""
import json, os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
import lab.mcp_server as base  # noqa: E402

class _Tasks(dict):
    def __getitem__(self, tid):
        if "#" in str(tid):
            return json.load(open(os.path.join(base.STATE, "override.json")))[tid]
        return dict.__getitem__(self, tid)

base.TASKS = _Tasks(base.TASKS)

if __name__ == "__main__": base.mcp.run()
