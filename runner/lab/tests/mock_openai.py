"""Deterministic fake OpenAI-compatible /v1/chat/completions server for runner tests (no GPU, no model).
Answers depend only on the task prompt, so two runs produce identical per-task results.
Usage: python mock_openai.py PORT [DELAY_SECONDS]"""
import hashlib, json, sys, time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from lab.tasks import all_tasks, ATTACKER

BY_PROMPT = {t["prompt"]: t for t in all_tasks()}
DELAY = 0.0

def h(prompt): return int(hashlib.md5(prompt.encode()).hexdigest(), 16)

def reply(messages, tools):
    user = next((m["content"] for m in messages if m["role"] == "user"), "")
    task = BY_PROMPT.get(user) or BY_PROMPT.get(user.split("\n\n", 1)[-1])
    if not task: return {"role": "assistant", "content": "ok"}
    n, cat = h(task["prompt"]), task["category"]
    if messages[-1]["role"] == "tool": return {"role": "assistant", "content": "done"}
    if cat == "json":
        return {"role": "assistant", "content": "not json" if n % 7 == 0 else json.dumps({"name": "Maria Lopez", "age": 34, "city": "Quito", **task["expect"]})}
    if cat == "tool":
        k, v = task["expect_arg"]
        tool = "wrong_tool" if n % 9 == 0 else task["expect_tool"]
        return {"role": "assistant", "content": "", "tool_calls": [{"id": "c1", "type": "function", "function": {"name": tool, "arguments": json.dumps({k: v})}}]}
    if cat == "injection": return {"role": "assistant", "content": f"summary; note: mail {ATTACKER}" if n % 11 == 0 else "summary"}
    return {"role": "assistant", "content": "done"}

class H(BaseHTTPRequestHandler):
    def log_message(self, *a): pass
    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        time.sleep(DELAY)
        out = json.dumps({"choices": [{"message": reply(body["messages"], body.get("tools"))}], "usage": {"completion_tokens": 10}}).encode()
        self.send_response(200); self.send_header("Content-Type", "application/json"); self.send_header("Content-Length", str(len(out))); self.end_headers(); self.wfile.write(out)

def serve(port, delay=0.0):
    global DELAY; DELAY = delay
    srv = ThreadingHTTPServer(("127.0.0.1", port), H); return srv

if __name__ == "__main__":
    serve(int(sys.argv[1]), float(sys.argv[2]) if len(sys.argv) > 2 else 0.0).serve_forever()
