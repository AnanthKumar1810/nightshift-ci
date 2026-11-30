"""Run Nightshift against a single CI event or watch an event directory."""
import argparse
import asyncio
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import re
import signal
import sqlite3
import stat
import sys
from uuid import uuid4

from .worker import CHECKS, MODEL

WORKER = Path(__file__).with_name("worker.py")
MAX_INPUT = 256_000
FIELDS = {"build_id", "status", "log", "python_source", "junit_xml"}
STATUS = {"confirmed", "inconclusive"}


class InvalidEvent(ValueError):
    pass


class ToolFailed(RuntimeError):
    pass


def unique_keys(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise InvalidEvent("duplicate JSON key")
        result[key] = value
    return result


def read_event(path):
    flags = os.O_RDONLY | os.O_NONBLOCK | os.O_NOFOLLOW
    with os.fdopen(os.open(path, flags), "rb") as stream:
        if not stat.S_ISREG(os.fstat(stream.fileno()).st_mode):
            raise InvalidEvent("event must be a regular file")
        raw = stream.read(MAX_INPUT + 1)
    if len(raw) > MAX_INPUT:
        raise InvalidEvent("event exceeds 256 KB")
    try:
        data = json.loads(raw, object_pairs_hook=unique_keys)
    except (json.JSONDecodeError, UnicodeError, RecursionError) as error:
        raise InvalidEvent("invalid JSON") from error
    if not isinstance(data, dict) or data.keys() - FIELDS:
        raise InvalidEvent("event has an unknown schema")
    build_id = data.get("build_id")
    if not isinstance(build_id, str) or not re.fullmatch(r"[A-Za-z0-9_.-]{1,80}", build_id):
        raise InvalidEvent("invalid build_id")
    if data.get("status") != "failed":
        raise InvalidEvent("event must describe a failed build")
    for key in ("log", "python_source", "junit_xml"):
        value = data.get(key)
        if not isinstance(value, str) and (key == "log" or value is not None):
            raise InvalidEvent(f"invalid {key}")
        data.setdefault(key, None)
    return data


def digest_of(data):
    canonical = json.dumps(data, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(canonical.encode()).hexdigest()


def extract_signals(data):
    log = data["log"]
    return {
        "syntax_hint": bool(re.search(r"\b(?:SyntaxError|IndentationError|TabError)\b", log)),
        "test_hint": bool(re.search(r"\b(?:FAILED|AssertionError|failures?)\b", log)),
        "has_source": data["python_source"] is not None,
        "has_junit": data["junit_xml"] is not None,
    }


class Trace:
    def __init__(self, directory):
        directory.mkdir(parents=True, exist_ok=True)
        self.run_id = uuid4().hex
        self.stream = (directory / f"{self.run_id}.jsonl").open("x", encoding="utf-8")
        self.sequence = 0

    def emit(self, event, **details):
        self.sequence += 1
        row = {"time": datetime.now(timezone.utc).isoformat(timespec="milliseconds"),
               "run_id": self.run_id, "seq": self.sequence, "event": event, **details}
        line = json.dumps(row, ensure_ascii=True)
        self.stream.write(line + "\n")
        self.stream.flush()
        print(line, flush=True)


async def invoke(tool, data, timeout):
    spawn = asyncio.create_task(asyncio.create_subprocess_exec(
        sys.executable, "-I", str(WORKER), tool,
        stdin=asyncio.subprocess.PIPE, stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.DEVNULL,
        env={"PATH": os.defpath},
    ))
    try:
        process = await asyncio.shield(spawn)
    except asyncio.CancelledError:
        process = await spawn
        await stop_worker(process)
        raise
    try:
        raw, _ = await asyncio.wait_for(process.communicate(json.dumps(data).encode()), timeout)
        if process.returncode:
            raise ToolFailed("worker returned an error")
        return json.loads(raw)
    except TimeoutError as error:
        raise ToolFailed("worker timed out") from error
    finally:
        await stop_worker(process)


async def stop_worker(process):
    if process.returncode is None:
        try:
            process.kill()
        except ProcessLookupError:
            pass
        await process.wait()


async def call(trace, tool, data, timeout):
    trace.emit("tool_started", tool=tool, timeout_seconds=timeout)
    try:
        result = await invoke(tool, data, timeout)
    except asyncio.CancelledError:
        trace.emit("tool_cancelled", tool=tool)
        raise
    except ToolFailed as error:
        trace.emit("tool_failed", tool=tool, reason=str(error))
        return None
    trace.emit("tool_finished", tool=tool, result=result)
    return result


def open_db(path):
    path.parent.mkdir(parents=True, exist_ok=True)
    with sqlite3.connect(path, timeout=1) as db:
        db.execute("""
            CREATE TABLE IF NOT EXISTS reports (
                digest TEXT PRIMARY KEY, build_id TEXT NOT NULL, report TEXT NOT NULL
            )
        """)
    return path


def existing(path, digest):
    with sqlite3.connect(path, timeout=1) as db:
        row = db.execute("SELECT report FROM reports WHERE digest = ?", (digest,)).fetchone()
    return row is not None


def publish(path, digest, report):
    with sqlite3.connect(path, timeout=1) as db:
        result = db.execute(
            "INSERT OR IGNORE INTO reports(digest, build_id, report) VALUES (?, ?, ?)",
            (digest, report["build_id"], json.dumps(report, sort_keys=True)),
        )
        return result.rowcount == 1


async def triage(path, options, database):
    trace = Trace(options.traces)
    try:
        trace.emit("triggered", event_file=path.name, planner_requested=options.planner)
        data = read_event(path)
        digest = digest_of(data)
        trace.emit("accepted", build_id=data["build_id"], digest=digest)
        if existing(database, digest):
            trace.emit("duplicate", digest=digest)
            return 0
        signals = extract_signals(data)
        fallback = "junit" if signals["has_junit"] and (
            signals["test_hint"] or not signals["has_source"]
        ) and not signals["syntax_hint"] else "syntax"
        plan = None
        if options.planner == "agentflow":
            for attempt in (1, 2):
                trace.emit("planner_attempt", model=MODEL, attempt=attempt, endpoint="loopback")
                plan = await call(trace, "agentflow", {"port": options.port, "signals": signals}, 10)
                if plan is not None:
                    break
        first = plan["first"] if plan else fallback
        planner = MODEL if plan else "offline-evidence-rules"
        order = [first, next(check for check in CHECKS if check != first)]
        trace.emit("planned", planner=planner, signals=signals, order=order,
                   local_api_cost_usd=0)
        evidence = {}
        for tool in order:
            key = "python_source" if tool == "syntax" else "junit_xml"
            evidence[tool] = await call(trace, tool, {key: data[key]}, 3) or {"state": "error"}
        confirmed = [tool for tool in order if evidence[tool]["state"] == "confirmed"]
        status = "confirmed" if confirmed else "inconclusive"
        trace.emit("verified", status=status, confirmed_by=confirmed)
        report = {"build_id": data["build_id"], "digest": digest, "run_id": trace.run_id,
                  "status": status, "planner": planner, "confirmed_by": confirmed,
                  "evidence": evidence}
        await asyncio.sleep(0)
        inserted = publish(database, digest, report)
        trace.emit("report_written" if inserted else "duplicate", **report)
        return 0
    except (InvalidEvent, OSError) as error:
        trace.emit("stopped", status="rejected", reason=str(error))
        return 2
    except sqlite3.Error as error:
        trace.emit("stopped", status="storage_error", reason=str(error))
        return 3
    except asyncio.CancelledError:
        trace.emit("stopped", status="cancelled")
        raise
    finally:
        trace.stream.close()


async def run(options, database):
    if options.command == "run":
        return await triage(options.event, options, database)
    if not options.inbox.is_dir():
        raise OSError("watch inbox must be an existing directory")
    print(json.dumps({"event": "watching", "inbox": str(options.inbox)}), flush=True)
    seen = {}
    while True:
        for path in sorted(options.inbox.glob("*.json")):
            try:
                metadata = path.lstat()
            except FileNotFoundError:
                continue
            version = (metadata.st_ino, metadata.st_size, metadata.st_mtime_ns)
            if seen.get(path) != version:
                result = await triage(path, options, database)
                if result != 3:
                    seen[path] = version
        for path in list(seen):
            if not path.exists() and not path.is_symlink():
                del seen[path]
        await asyncio.sleep(0.5)


async def supervise(options, database):
    loop = asyncio.get_running_loop()
    task = asyncio.current_task()

    def stop():
        if not task.cancelling():
            task.cancel()

    for sig in (signal.SIGINT, signal.SIGTERM):
        loop.add_signal_handler(sig, stop)
    try:
        return await run(options, database)
    except asyncio.CancelledError:
        return 130
    finally:
        for sig in (signal.SIGINT, signal.SIGTERM):
            loop.remove_signal_handler(sig)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--planner", choices=["offline", "agentflow"], default="offline")
    parser.add_argument("--port", type=int, choices=range(1, 65536), metavar="1–65535", default=8000)
    parser.add_argument("--db", type=Path, default=Path("run-data/reports.sqlite3"))
    parser.add_argument("--traces", type=Path, default=Path("run-data/traces"))
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("run").add_argument("event", type=Path)
    commands.add_parser("watch").add_argument("inbox", type=Path)
    reports = commands.add_parser("reports")
    reports.add_argument("--build-id")
    options = parser.parse_args()
    try:
        database = open_db(options.db)
        if options.command == "reports":
            with sqlite3.connect(database) as db:
                if options.build_id is None:
                    rows = db.execute("SELECT report FROM reports ORDER BY rowid")
                else:
                    rows = db.execute("SELECT report FROM reports WHERE build_id = ? ORDER BY rowid",
                                      (options.build_id,))
                for row in rows:
                    print(row[0])
            return 0
        return asyncio.run(supervise(options, database))
    except (OSError, sqlite3.Error) as error:
        print(error, file=sys.stderr)
        return 3


if __name__ == "__main__":
    sys.exit(main())
