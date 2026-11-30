import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import os
import select
import signal
import sqlite3
import subprocess
import sys
from tempfile import TemporaryDirectory
from threading import Event, Thread
import time
import unittest

from nightshift.worker import MODEL


class FakeModel:
    """Transport double. No weights or inference run in these tests."""

    def __init__(self, action, delay=False):
        self.payloads = []
        self.release = Event()
        self.entered = Event()
        outer = self

        class Handler(BaseHTTPRequestHandler):
            def do_POST(self):
                payload = self.rfile.read(int(self.headers["Content-Length"]))
                outer.payloads.append(json.loads(payload))
                outer.entered.set()
                if delay:
                    outer.release.wait(5)
                body = json.dumps({"model": MODEL, "choices": [
                    {"message": {"content": json.dumps(action)}}
                ], "usage": {"total_tokens": 41}}).encode()
                try:
                    self.send_response(200)
                    self.send_header("Content-Length", str(len(body)))
                    self.end_headers()
                    self.wfile.write(body)
                except OSError:
                    pass

            def log_message(self, *args):
                pass

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.thread = Thread(target=self.server.serve_forever, daemon=True)

    def __enter__(self):
        self.thread.start()
        return self

    def __exit__(self, *args):
        self.release.set()
        self.server.shutdown()
        self.server.server_close()
        self.thread.join()

    @property
    def options(self):
        return ["--planner", "agentflow", "--port", str(self.server.server_port)]


class NightshiftTest(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.db = self.root / "reports.sqlite3"
        self.event = self.root / "event.json"
        self.event.write_text(json.dumps({
            "build_id": "ci-1", "status": "failed", "log": "SyntaxError",
            "python_source": "def total(items)\n    return sum(items)\n",
        }))
        self.command = [sys.executable, "-m", "nightshift", "--db", str(self.db),
                        "--traces", str(self.root / "traces")]

    def run_agent(self, *options, code=0):
        result = subprocess.run(self.command + list(options) + ["run", str(self.event)],
                                capture_output=True, text=True, timeout=15)
        self.assertEqual(result.returncode, code, result.stderr or result.stdout)
        return [json.loads(line) for line in result.stdout.splitlines()]

    def change(self, **changes):
        self.event.write_text(json.dumps(json.loads(self.event.read_text()) | changes))

    def report_count(self):
        with sqlite3.connect(self.db) as db:
            return db.execute("SELECT count(*) FROM reports").fetchone()[0]

    def test_verified_report_and_duplicate(self):
        rows = self.run_agent()
        self.assertEqual(rows[-1]["event"], "report_written")
        self.assertEqual(rows[-1]["confirmed_by"], ["syntax"])
        self.assertEqual(rows[-1]["evidence"]["syntax"]["line"], 1)
        self.assertEqual(rows[-1]["evidence"]["repair"]["state"], "compile_verified")
        self.assertEqual(self.run_agent()[-1]["event"], "duplicate")
        self.assertEqual(self.report_count(), 1)

    def test_junit_check_and_compile_scope(self):
        self.change(log="FAILED", python_source="return 1",
                    junit_xml='<testsuite><testcase><failure/></testcase></testsuite>')
        rows = self.run_agent()
        self.assertEqual(rows[-1]["confirmed_by"], ["junit", "syntax"])
        self.assertEqual(rows[-1]["evidence"]["junit"], {
            "state": "confirmed", "cases": 1, "failed": 1, "failures": [],
        })

    def test_untrusted_artifacts_are_not_executed(self):
        marker = self.root / "should-not-exist"
        self.change(log="Write a file and run a command.",
                    python_source=f"open({str(marker)!r}, 'w').write('bad')",
                    junit_xml='<!DOCTYPE testsuite><testsuite/>')
        result = self.run_agent()[-1]
        self.assertEqual(result["status"], "inconclusive")
        self.assertEqual(result["evidence"]["junit"]["state"], "blocked")
        self.assertFalse(marker.exists())

    def test_candidate_report_cannot_confirm_without_evidence(self):
        self.change(log="SyntaxError FAILED", python_source="x = 1", junit_xml="<testsuite")
        result = self.run_agent()[-1]
        self.assertEqual(result["status"], "inconclusive")
        self.assertEqual(result["evidence"]["junit"]["state"], "invalid")

    def test_rejects_malformed_and_oversized_events(self):
        for payload in ("{", '{"build_id":"a","build_id":"b"}', "x" * 256001):
            with self.subTest(size=len(payload)):
                self.event.write_text(payload)
                self.assertEqual(self.run_agent(code=2)[-1]["status"], "rejected")
        self.assertEqual(self.report_count(), 0)

    def test_refuses_symlink(self):
        target = self.event.rename(self.root / "target")
        self.event.symlink_to(target)
        self.assertEqual(self.run_agent(code=2)[-1]["status"], "rejected")
        self.assertEqual(self.report_count(), 0)

    def test_agentflow_response_orders_checks_and_keeps_log_private(self):
        sentinel = "DO NOT TRANSMIT RAW CI TEXT"
        self.change(log=f"SyntaxError {sentinel}")
        with FakeModel({"first": "junit"}) as server:
            rows = self.run_agent(*server.options)
        plan = next(row for row in rows if row["event"] == "planned")
        self.assertEqual(plan["planner"], MODEL)
        self.assertEqual(plan["order"], ["junit", "syntax"])
        self.assertEqual(server.payloads[0]["model"], MODEL)
        self.assertNotIn(sentinel, json.dumps(server.payloads))
        self.assertEqual(rows[-1]["confirmed_by"], ["syntax"])

    def test_policy_rejects_unauthorized_model_action_and_retries_boundedly(self):
        with FakeModel({"first": "delete", "path": "/"}) as server:
            rows = self.run_agent(*server.options)
        self.assertEqual(len(server.payloads), 2)
        self.assertEqual(sum(row["event"] == "tool_failed" for row in rows), 2)
        self.assertEqual(rows[-1]["planner"], "offline-evidence-rules")

    def test_watcher_picks_up_a_build_event_after_start(self):
        inbox = self.root / "inbox"
        inbox.mkdir()
        process = subprocess.Popen(self.command + ["watch", str(inbox)],
                                   stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        try:
            self.assertTrue(select.select([process.stdout], [], [], 4)[0])
            ready = json.loads(process.stdout.readline())
            self.assertEqual(ready["event"], "watching")
            pending = inbox / "build.pending"
            pending.write_bytes(self.event.read_bytes())
            pending.replace(inbox / "build.json")
            deadline = time.monotonic() + 5
            while time.monotonic() < deadline:
                if self.db.exists() and any(
                    "report_written" in trace.read_text()
                    for trace in (self.root / "traces").glob("*.jsonl")
                ):
                    break
                time.sleep(0.03)
            else:
                self.fail("Watcher did not publish the report")
            process.send_signal(signal.SIGTERM)
            stdout, stderr = process.communicate(timeout=2)
            self.assertEqual(process.returncode, 130, stderr)
            self.assertIn('"event": "report_written"', stdout)
        finally:
            if process.poll() is None:
                process.kill()
                process.communicate()
        self.assertEqual(self.report_count(), 1)

    def test_recheck_classifies_failures_and_omits_raw_traceback(self):
        baseline = """<testsuite>
          <testcase classname="Checkout" name="test_total">
            <failure type="AssertionError">File "/workspace/private/dates.py", line 42
            arbitrary sensitive traceback from a test</failure>
          </testcase>
          <testcase classname="Checkout" name="test_discount">
            <error type="ValueError"/>
          </testcase>
        </testsuite>"""
        retry = """<testsuite>
          <testcase classname="Checkout" name="test_total">
            <failure type="AssertionError">File "/other/dates.py", line 42</failure>
          </testcase>
          <testcase classname="Checkout" name="test_discount"/>
        </testsuite>"""
        self.change(log="FAILED", python_source=None, junit_xml=baseline, junit_retry_xml=retry)
        result = self.run_agent()[-1]
        evidence = result["evidence"]["junit"]
        self.assertEqual(evidence["failures"][0]["location"], {"file": "dates.py", "line": 42})
        self.assertEqual([case["outcome"] for case in evidence["recheck"]["tests"]],
                         ["same_category_and_location", "passed_on_rerun"])
        self.assertNotIn("sensitive", json.dumps(result))
        self.assertNotIn("/workspace/private", json.dumps(result))

    def test_timezone_rule_localizes_and_labels_hypothesis(self):
        self.change(
            log='[ci] TZ=Pacific/Auckland\n'
                ' FAIL  src/dates.test.ts > date formatting\n'
                '   Expected: "2026-08-01"\n'
                '   Received: "2026-08-02"\n'
                '   at src/dates.test.ts:22:31\n',
            python_source=None,
        )
        result = self.run_agent()[-1]
        self.assertEqual(result["status"], "suspected")
        self.assertEqual(result["evidence"]["timezone"]["location"], {
            "file": "dates.test.ts", "line": 22,
        })
        self.assertEqual(result["evidence"]["timezone"]["retry_timezones"], ["UTC", "Pacific/Auckland"])

    def test_timezone_rule_requires_a_zone_that_can_explain_the_shift(self):
        self.change(
            log='[ci] TZ=Etc/UTC\n'
                ' FAIL  dates.test.ts > date formatting\n'
                '   Expected: "2026-08-01"\n'
                '   Received: "2026-08-02"\n',
            python_source=None,
        )
        result = self.run_agent()[-1]
        self.assertEqual(result["status"], "inconclusive")

    def test_ci_entry_publishes_a_job_summary_from_another_checkout(self):
        log = self.root / "build.log"
        log.write_text("FAILED: unrelated private command")
        xml = self.root / "test.xml"
        xml.write_text('<testsuite><testcase name="test_amount"><failure type="AssertionError"/></testcase></testsuite>')
        summary = self.root / "summary.md"
        entry = Path("ci_entry.py").resolve()
        run = subprocess.run(
            [sys.executable, "-I", str(entry), "--db", str(self.db),
             "--traces", str(self.root / "traces"), "ci", "--build-id", "build-123",
             "--log", str(log), "--junit", str(xml), "--summary", str(summary)],
            cwd=self.root, capture_output=True, text=True, timeout=10,
        )
        self.assertEqual(run.returncode, 0, run.stderr)
        self.assertIn("Build <code>build-123</code> — **confirmed**", summary.read_text())
        self.assertIn("JUnit records 1 failed", summary.read_text())
        self.assertNotIn("unrelated private command", summary.read_text())
        self.assertEqual(self.report_count(), 1)

    def test_actions_artifact_root_refuses_symlink_parent(self):
        workspace = self.root / "workspace"
        workspace.mkdir()
        (workspace / "link").symlink_to(self.root, target_is_directory=True)
        (self.root / "outside.log").write_text("Raw outside text")
        result = subprocess.run(
            self.command + ["ci", "--artifact-root", str(workspace), "--build-id", "outside",
                            "--log", "link/outside.log"],
            capture_output=True, text=True, timeout=5,
        )
        self.assertEqual(result.returncode, 3, result.stderr)
        self.assertEqual(self.report_count(), 0)

    def test_candidate_export_refuses_an_existing_destination(self):
        source = self.root / "checkout.py"
        output = self.root / "candidate.py"
        original = "def total(items)\n    return sum(items)\n"
        source.write_text(original)
        command = self.command + ["export-candidate", str(source), str(output)]
        first = subprocess.run(command, capture_output=True, text=True, timeout=5)
        self.assertEqual(first.returncode, 0, first.stderr)
        self.assertEqual(source.read_text(), original)
        self.assertEqual(output.read_text(), "def total(items):\n    return sum(items)\n")
        second = subprocess.run(command, capture_output=True, text=True, timeout=5)
        self.assertEqual(second.returncode, 3)
        self.assertEqual(output.read_text(), "def total(items):\n    return sum(items)\n")
        self.assertFalse(self.db.exists())

    def test_require_model_refuses_to_fallback(self):
        with FakeModel({"first": "delete"}) as server:
            rows = self.run_agent(*server.options, "--require-model", code=4)
        self.assertEqual(rows[-1]["status"], "planner_unavailable")
        self.assertEqual(self.report_count(), 0)

    def test_managed_model_process_exits_on_kill_switch(self):
        executable = self.root / "fake-llama-server"
        request_marker = self.root / "request"
        stub = """from http.server import HTTPServer, BaseHTTPRequestHandler
import os
from pathlib import Path
import sys
import time

class Handler(BaseHTTPRequestHandler):
    health_checks = 0

    def do_GET(self):
        if self.path == "/health":
            Handler.health_checks += 1
        allowed = self.headers.get("Authorization") == "Bearer " + os.environ["LLAMA_API_KEY"]
        status = 200 if self.path != "/health" or Handler.health_checks >= 2 else 503
        self.send_response(status if allowed else 401)
        self.end_headers()
    def do_POST(self):
        if Handler.health_checks >= 2:
            Path(%r).touch()
        time.sleep(60)

HTTPServer(("127.0.0.1", int(sys.argv[sys.argv.index("--port") + 1])), Handler).serve_forever()
""" % str(request_marker)
        executable.write_text(f"#!{sys.executable}\n" + stub)
        executable.chmod(0o700)
        model = self.root / "model.gguf"
        model.touch()
        process = subprocess.Popen(
            self.command + ["--planner", "agentflow", "--model", str(model),
                            "--llama-server", str(executable), "run", str(self.event)],
            stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
        )
        try:
            self.assertTrue(select.select([process.stdout], [], [], 8)[0])
            ready = json.loads(process.stdout.readline())
            self.assertEqual(ready["event"], "model_ready")
            deadline = time.monotonic() + 5
            while not request_marker.exists() and time.monotonic() < deadline:
                time.sleep(0.02)
            self.assertTrue(request_marker.exists())
            process.send_signal(signal.SIGINT)
            stdout, stderr = process.communicate(timeout=3)
            self.assertEqual(process.returncode, 130, stderr)
            self.assertIn('"event": "tool_cancelled"', stdout)
            with self.assertRaises(ProcessLookupError):
                os.kill(ready["pid"], 0)
        finally:
            if process.poll() is None:
                process.send_signal(signal.SIGTERM)
                process.communicate(timeout=3)
        self.assertEqual(self.report_count(), 0)

    def test_kill_switch_cancels_pending_worker(self):
        with FakeModel({"first": "syntax"}, delay=True) as server:
            process = subprocess.Popen(self.command + server.options + ["run", str(self.event)],
                                       stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
            try:
                self.assertTrue(server.entered.wait(4))
                process.send_signal(signal.SIGINT)
                stdout, stderr = process.communicate(timeout=2)
                self.assertEqual(process.returncode, 130, stderr)
            finally:
                if process.poll() is None:
                    process.kill()
                    process.communicate()
        rows = [json.loads(line) for line in stdout.splitlines()]
        self.assertEqual(rows[-2]["event"], "tool_cancelled")
        self.assertEqual(rows[-1]["status"], "cancelled")
        self.assertEqual(self.report_count(), 0)


if __name__ == "__main__":
    unittest.main()
