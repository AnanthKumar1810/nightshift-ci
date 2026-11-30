"""Collect known CI artifacts and publish the report to the runner's job summary."""
from html import escape
import json
from pathlib import Path

from .engine import triage
from .event import InvalidEvent, digest_of, parse_event, read_artifact, read_workspace_artifact
from .storage import report_for


def collect(options):
    file_options = {
        "log": options.log,
        "python_source": options.source,
        "junit_xml": options.junit,
        "junit_retry_xml": options.junit_retry,
    }
    data = {"build_id": options.build_id, "status": "failed"}
    budget = 250_000
    for field, path in file_options.items():
        if path is None:
            continue
        if options.artifact_root is None:
            artifact = read_artifact(path, budget)
        else:
            artifact = read_workspace_artifact(options.artifact_root, path, budget)
        budget -= len(artifact)
        try:
            data[field] = artifact.decode("utf-8")
        except UnicodeDecodeError as error:
            raise InvalidEvent(f"{field} must be UTF-8") from error
    return parse_event(json.dumps(data, ensure_ascii=False).encode())


def summary_of(report):
    def code(value):
        return f"<code>{escape(str(value))}</code>"

    lines = [
        "## Nightshift CI",
        "",
        f"Build {code(report['build_id'])} — **{report['status']}**",
        "",
        f"Planner {code(report['planner'])} · Audit run {code(report['run_id'])}",
        "",
    ]
    evidence = report["evidence"]
    syntax = evidence.get("syntax", {})
    if syntax.get("state") == "confirmed":
        lines.append(f"- Python compile error on line {code(syntax['line'])}: {code(syntax['message'])}")
    junit = evidence.get("junit", {})
    if junit.get("state") == "confirmed":
        lines.append(f"- JUnit records {junit['failed']} failed test(s) out of {junit['cases']}.")
        retry_tests = junit.get("recheck", {}).get("tests", [])
        for item in retry_tests:
            name = ".".join(part for part in (item["class"], item["test"]) if part)
            lines.append(f"  - {code(name)} — {code(item['outcome'])}")
    repair = evidence.get("repair", {})
    if repair.get("state") == "compile_verified":
        lines.append(f"- A candidate colon insertion on line {code(repair['line'])} compiled successfully.")
    timezone = evidence.get("timezone", {})
    if timezone.get("state") == "supported_hypothesis":
        zones = " and ".join(code(zone) for zone in timezone["retry_timezones"])
        lines.append(
            f"- The date mismatch is consistent with a timezone-dependent test. Recheck under {zones}."
        )
    if report["status"] == "inconclusive":
        lines.append("- The supplied artifacts did not confirm a supported failure.")
    return "\n".join(lines) + "\n"


async def run_ci(options, database):
    data = collect(options)
    result = await triage(data, options, database, event_label="ci-artifacts")
    if result:
        return result
    report = report_for(database, digest_of(data))
    if report is None:
        raise RuntimeError("the CI report is missing")
    if options.summary:
        with options.summary.open("a", encoding="utf-8") as stream:
            if stream.tell():
                stream.write("\n")
            stream.write(summary_of(report))
    return 0


def configure(command):
    command.add_argument("--build-id", required=True)
    command.add_argument("--log", type=Path, required=True)
    command.add_argument("--source", type=Path)
    command.add_argument("--junit", type=Path)
    command.add_argument("--junit-retry", type=Path)
    command.add_argument("--summary", type=Path)
    command.add_argument("--artifact-root", type=Path, help="confine artifacts to this trusted directory")
