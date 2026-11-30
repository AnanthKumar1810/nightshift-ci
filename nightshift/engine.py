"""Cancellation-aware orchestration and fixed tool dispatch."""
import asyncio
import json
import os
from pathlib import Path
import sqlite3
import sys

from .event import InvalidEvent, digest_of, extract_signals, read_event
from .storage import Trace, existing, publish
from .worker import CHECKS, MODEL

WORKER = Path(__file__).with_name("worker.py")


class ToolFailed(RuntimeError):
    pass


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
    except (ToolFailed, OSError) as error:
        trace.emit("tool_failed", tool=tool, reason=str(error))
        return None
    trace.emit("tool_finished", tool=tool, result=result)
    return result


async def triage(event, options, database, *, event_label=None):
    trace = Trace(options.traces)
    try:
        event_file = event_label or event.name
        trace.emit("triggered", event_file=event_file, planner_requested=options.planner)
        data = read_event(event) if isinstance(event, Path) else event
        digest = digest_of(data)
        trace.emit("accepted", build_id=data["build_id"], digest=digest)
        if existing(database, digest):
            trace.emit("duplicate", digest=digest)
            return 0
        signals = extract_signals(data)
        fallback = "junit" if signals["has_junit"] and (
            signals["test_hint"] or not signals["has_source"]
        ) and not signals["syntax_hint"] else "syntax"
        tools = (*CHECKS, "timezone") if signals["timezone_hint"] else CHECKS
        if signals["timezone_hint"] and not (signals["has_source"] or signals["has_junit"]):
            fallback = "timezone"
        plan = None
        if options.planner == "agentflow":
            for attempt in (1, 2):
                trace.emit("planner_attempt", model=MODEL, attempt=attempt, endpoint="loopback")
                plan = await call(trace, "agentflow", {
                    "port": options.port, "signals": signals, "token": options.model_token, "allowed": tools,
                    "timeout": options.model_timeout,
                }, options.model_timeout + 1)
                if plan is not None:
                    break
            if plan is None and options.require_model:
                trace.emit("stopped", status="planner_unavailable")
                return 4
        first = plan["first"] if plan else fallback
        planner = MODEL if plan else "offline-evidence-rules"
        order = [first, *(check for check in tools if check != first)]
        trace.emit("planned", planner=planner, signals=signals, order=order,
                   local_api_cost_usd=0)
        payloads = {
            "syntax": {"python_source": data["python_source"]},
            "junit": {"junit_xml": data["junit_xml"], "junit_retry_xml": data.get("junit_retry_xml")},
            "timezone": {"log": data["log"]},
        }
        evidence = {}
        for tool in order:
            evidence[tool] = await call(trace, tool, payloads[tool], 3) or {"state": "error"}
        if evidence["syntax"].get("message") == "expected ':'":
            evidence["repair"] = await call(
                trace, "colon_candidate", {"python_source": data["python_source"]}, 3
            ) or {"state": "error"}
        if any(result["state"] == "error" for result in evidence.values()):
            trace.emit("stopped", status="verification_error")
            return 3
        confirmed = [tool for tool in order if evidence[tool]["state"] == "confirmed"]
        hypothesis = evidence.get("timezone", {}).get("state") == "supported_hypothesis"
        if confirmed:
            status = "confirmed"
        else:
            status = "suspected" if hypothesis else "inconclusive"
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
