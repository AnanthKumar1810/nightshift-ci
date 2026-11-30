"""Run Nightshift against a single CI event or watch an event directory."""
import argparse
import asyncio
import json
import os
from pathlib import Path
import signal
import sqlite3
import sys
import time

from .ci import configure as configure_ci, run_ci
from .engine import triage
from .event import InvalidEvent
from .model import ModelUnavailable, managed_model
from .repair import export_candidate
from .storage import open_db, reports


async def run(options, database):
    if options.command == "run":
        return await triage(options.event, options, database)
    if options.command == "ci":
        return await run_ci(options, database)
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
            previous, attempts, retry_at = seen.get(path, (None, 0, 0))
            if version != previous:
                attempts, retry_at = 0, 0
            if attempts >= 3 or time.monotonic() < retry_at:
                continue
            result = await triage(path, options, database)
            if result in {3, 4}:
                attempts += 1
                seen[path] = (version, attempts, time.monotonic() + 2 ** attempts)
                if attempts == 3:
                    print(json.dumps({"event": "retry_exhausted", "file": path.name}), flush=True)
            else:
                seen[path] = (version, 3, 0)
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
        if options.model:
            async with managed_model(options) as pid:
                print(json.dumps({"event": "model_ready", "pid": pid}), flush=True)
                return await run(options, database)
        return await run(options, database)
    except asyncio.CancelledError:
        return 130
    except ModelUnavailable as error:
        print(error, file=sys.stderr)
        return 4
    finally:
        for sig in (signal.SIGINT, signal.SIGTERM):
            loop.remove_signal_handler(sig)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--planner", choices=["offline", "agentflow"], default="offline")
    parser.add_argument("--port", type=int, choices=range(1, 65536), metavar="1–65535")
    parser.add_argument("--model", type=Path, help="local AgentFlow GGUF to serve in a managed process")
    parser.add_argument("--llama-server", default="llama-server")
    parser.add_argument("--model-threads", type=int, choices=range(1, 33), default=min(os.cpu_count() or 1, 8))
    parser.add_argument("--model-timeout", type=int, choices=range(1, 121), default=20)
    parser.add_argument("--model-startup-timeout", type=int, choices=range(1, 301), default=120)
    parser.add_argument("--require-model", action="store_true", help="reject a run if model planning fails")
    parser.add_argument("--db", type=Path, default=Path("run-data/reports.sqlite3"))
    parser.add_argument("--traces", type=Path, default=Path("run-data/traces"))
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("run").add_argument("event", type=Path)
    commands.add_parser("watch").add_argument("inbox", type=Path)
    configure_ci(commands.add_parser("ci", help="triage artifacts and update a CI job summary"))
    candidate = commands.add_parser("export-candidate", help="write a verified fix to a new file")
    candidate.add_argument("source", type=Path)
    candidate.add_argument("output", type=Path)
    report_command = commands.add_parser("reports")
    report_command.add_argument("--build-id")
    options = parser.parse_args()
    if (options.model or options.require_model) and options.planner != "agentflow":
        parser.error("--model and --require-model require --planner agentflow")
    if not options.model:
        options.port = options.port or 8000
    options.model_token = None
    try:
        if options.command == "export-candidate":
            print(json.dumps(export_candidate(options.source, options.output)))
            return 0
        database = open_db(options.db)
        if options.command == "reports":
            for row in reports(database, options.build_id):
                print(json.dumps(row, sort_keys=True))
            return 0
        return asyncio.run(supervise(options, database))
    except InvalidEvent as error:
        print(error, file=sys.stderr)
        return 2
    except (OSError, sqlite3.Error) as error:
        print(error, file=sys.stderr)
        return 3


if __name__ == "__main__":
    sys.exit(main())
