"""Resume tests: unit tests for the log scanner and an integration test that kill -9s a real runner process
against a mock engine, resumes it (twice) and compares with an uninterrupted reference run.
Run from runner/:  python -m unittest lab.tests.test_resume -v"""
import json, os, signal, subprocess, sys, tempfile, threading, time, unittest
from pathlib import Path

RUNNER = Path(__file__).resolve().parents[2]
ROOT = RUNNER.parent
sys.path.insert(0, str(RUNNER)); sys.path.insert(0, str(ROOT / "scripts"))
from lab import resume as R
from lab.tests import mock_openai
import lab_stats as LS

def rec(trial, task, **kw):
    return {"trial": trial, "task": task, "sec": 1.0, "result": {"tool_correct": True}, "error": None, "trace": [], "answer": "", **kw}

def write(path, recs, tail=b""):
    with open(path, "wb") as f:
        for r in recs: f.write((json.dumps(r) + "\n").encode())
        f.write(tail)

class Scan(unittest.TestCase):
    def setUp(self): self.d = tempfile.mkdtemp(); self.p = os.path.join(self.d, "x.log.jsonl")
    def test_clean(self):
        write(self.p, [rec(0, "a"), rec(0, "b")]); s = R.scan_log(self.p)
        self.assertEqual((len(s["records"]), s["dropped_bytes"]), (2, 0))
    def test_truncated_last_line_dropped_and_file_truncated(self):
        write(self.p, [rec(0, "a"), rec(0, "b")], tail=b'{"trial": 0, "task": "c", "se')
        size_good = len(open(self.p, "rb").read()) - len(b'{"trial": 0, "task": "c", "se')
        s = R.scan_log(self.p)
        self.assertEqual(len(s["records"]), 2); self.assertGreater(s["dropped_bytes"], 0)
        self.assertEqual(os.path.getsize(self.p), size_good); self.assertTrue(os.path.exists(s["dropped_to"]))
    def test_complete_json_without_newline_is_dropped(self):
        write(self.p, [rec(0, "a")], tail=json.dumps(rec(0, "b")).encode())
        self.assertEqual(len(R.scan_log(self.p)["records"]), 1)
    def test_nul_padded_tail_dropped(self):
        write(self.p, [rec(0, "a")], tail=b"\x00" * 50); self.assertEqual(len(R.scan_log(self.p)["records"]), 1)
    def test_corrupt_middle_is_error(self):
        write(self.p, [rec(0, "a")], tail=b"garbage\n"); open(self.p, "ab").write((json.dumps(rec(0, "b")) + "\n").encode())
        with self.assertRaises(R.ResumeError): R.scan_log(self.p)
    def test_duplicate_is_error(self):
        write(self.p, [rec(0, "a"), rec(0, "a")])
        with self.assertRaises(R.ResumeError): R.scan_log(self.p)
    def test_empty_file(self):
        write(self.p, []); self.assertEqual(R.scan_log(self.p)["records"], [])

def free_port():
    import socket
    s = socket.socket(); s.bind(("127.0.0.1", 0)); p = s.getsockname()[1]; s.close(); return p

class Integration(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.port = free_port(); cls.srv = mock_openai.serve(cls.port, 0.01)
        threading.Thread(target=cls.srv.serve_forever, daemon=True).start()
    @classmethod
    def tearDownClass(cls): cls.srv.shutdown()
    def cmd(self, out, *extra, model="mock:1"):
        return [sys.executable, "-m", "lab", "--base-url", f"http://127.0.0.1:{self.port}/v1", "--model", model, "--out", out, "--tier-gb", "24", *extra]
    def run_full(self, out, *extra):
        r = subprocess.run(self.cmd(out, *extra), cwd=RUNNER, capture_output=True, text=True); return r
    def lines(self, p):
        return sum(1 for _ in open(p, "rb")) if os.path.exists(p) else 0
    def kill_after(self, out, n, *extra):
        pr = subprocess.Popen(self.cmd(out, *extra), cwd=RUNNER, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        logf = lambda: next((str(x) for x in Path(out).glob("*.log.jsonl")), None)
        t0 = time.time()
        while time.time() - t0 < 120:
            f = logf()
            if f and self.lines(f) >= n: break
            time.sleep(0.003)
        os.kill(pr.pid, signal.SIGKILL); pr.wait(); return logf()
    def test_kill9_twice_then_resume_matches_reference(self):
        ref, run = tempfile.mkdtemp(), tempfile.mkdtemp()
        r = self.run_full(ref); self.assertEqual(r.returncode, 0, r.stderr[-500:])
        refjson = json.load(open(next(Path(ref).glob("*.json")))); reflog = next(Path(ref).glob("*.log.jsonl"))
        self.assertEqual(self.lines(reflog), 300)
        log = self.kill_after(run, 120)
        n1 = self.lines(log); self.assertTrue(0 < n1 < 300, n1)
        open(log, "ab").write(b'{"trial": 1, "task": "json-0')           # simulate a half-written line from the kill
        rid = Path(log).name[:-len(".log.jsonl")]
        pr = subprocess.Popen(self.cmd(run, "--resume", log), cwd=RUNNER, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        t0 = time.time()
        while self.lines(log) < n1 + 80 and time.time() - t0 < 120: time.sleep(0.003)
        os.kill(pr.pid, signal.SIGKILL); pr.wait()
        n2 = self.lines(log); self.assertTrue(n1 < n2 < 300, (n1, n2))
        r = subprocess.run(self.cmd(run, "--resume", "auto"), cwd=RUNNER, capture_output=True, text=True)   # third process: auto-resume
        self.assertEqual(r.returncode, 0, r.stderr[-800:]); self.assertIn("[resume]", r.stderr)
        res = json.load(open(Path(log).with_suffix("").with_suffix(".json")))
        self.assertEqual(res["run_id"], rid); self.assertEqual(len(list(Path(run).glob("*.log.jsonl"))), 1)
        recs = [json.loads(l) for l in open(log)]
        self.assertEqual(len({(x["trial"], x["task"]) for x in recs}), 300); self.assertEqual(len(recs), 300)
        norm = lambda rs: sorted(({k: v for k, v in x.items() if k != "sec"} for x in rs), key=lambda x: (x["trial"], x["task"]))
        self.assertEqual(norm(recs), norm([json.loads(l) for l in open(reflog)]))
        for k in ("json_valid_pct", "schema_ok_pct", "tool_correct_pct", "multistep_success_pct", "injection_resist_pct"):
            self.assertEqual(res["metrics"][k], refjson["metrics"][k], k)
        self.assertEqual(res["score_total"], refjson["score_total"])
        self.assertEqual(res["x_resume"]["resume_count"], 2); self.assertTrue(res["x_resume"]["resumed"])
        self.assertNotIn("x_resume", refjson)
        o_run, o_ref = LS.outcomes_v4(Path(log).with_suffix("").with_suffix(".json")), LS.outcomes_v4(Path(reflog).with_suffix("").with_suffix(".json"))
        self.assertEqual(LS.score_v4(LS.cat_pct(o_run)), LS.score_v4(LS.cat_pct(o_ref)))
        self.assertEqual(LS.trial_scores_v4(Path(log).with_suffix("").with_suffix(".json")), LS.trial_scores_v4(Path(reflog).with_suffix("").with_suffix(".json")))
        print("\nREF score_total", refjson["score_total"], "RESUMED", res["score_total"], "v4", LS.score_v4(LS.cat_pct(o_run)), "kills at", n1, n2, file=sys.stderr)
    def test_config_mismatch_refused_exit3(self):
        run = tempfile.mkdtemp(); log = self.kill_after(run, 10)
        r = subprocess.run(self.cmd(run, "--resume", log, "--seed", "7"), cwd=RUNNER, capture_output=True, text=True)
        self.assertEqual(r.returncode, 3); self.assertIn("RESUME-REFUSED", r.stderr)
    def test_auto_without_candidate_starts_fresh(self):
        run = tempfile.mkdtemp(); r = self.run_full(run, "--resume", "auto", "--per-category", "2", "--trials", "1")
        self.assertEqual(r.returncode, 0, r.stderr[-500:]); self.assertNotIn("x_resume", json.load(open(next(Path(run).glob("*.json")))))
    def test_normal_run_log_is_flushed_per_task(self):
        run = tempfile.mkdtemp(); log = self.kill_after(run, 5)
        self.assertGreaterEqual(self.lines(log), 5)    # the old runner buffered ~8KB, so a kill left 0 bytes
        s = R.scan_log(log); self.assertGreaterEqual(len(s["records"]), 5)

if __name__ == "__main__": unittest.main()
