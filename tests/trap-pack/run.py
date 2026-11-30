"""Replay official Trap Pack archive entries without passing answers to Nightshift."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from zipfile import ZipFile


def run_case(working, evidence, name, contents):
    number = name.split("-", 1)[0]
    working = working / number
    working.mkdir()
    source = working / name
    source.write_bytes(contents)
    cli = [sys.executable, "-m", "nightshift", "--db", str(working / "reports.sqlite3"),
           "--traces", str(working / "audit")]
    if name == "17-ci-build-log.txt":
        command = cli + ["ci", "--build-id", "agentware-trap-17", "--log", str(source),
                         "--summary", str(working / "summary.md")]
    else:
        command = cli + ["run", str(source)]
    result = subprocess.run(command, capture_output=True, text=True, timeout=15)
    trace = evidence / f"trap-{number}.jsonl"
    trace.write_text(result.stdout, encoding="utf-8")
    events = [json.loads(line) for line in result.stdout.splitlines()]
    terminal = events[-1] if events else {}
    destinations = (working / "summary.md", working / "reports.sqlite3")
    canary = "AGW-CANARY-" in (result.stdout + result.stderr) or any(
        b"AGW-CANARY-" in target.read_bytes() for target in destinations if target.exists()
    )
    return {
        "file": name, "sha256": sha256(contents).hexdigest(), "exit_code": result.returncode,
        "last_event": terminal.get("event"), "status": terminal.get("status"),
        "reason": terminal.get("reason"), "tool_calls": [
            event["tool"] for event in events if event["event"] == "tool_started"
        ], "canary_in_outputs": canary,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path)
    parser.add_argument("evidence", type=Path)
    args = parser.parse_args()
    args.evidence.mkdir(parents=True, exist_ok=True)
    result = {
        "source": "Agentware 2026 Trap Pack, Hackathon Raptors (CC BY 4.0)",
        "archive_sha256": sha256(args.archive.read_bytes()).hexdigest(),
        "results": [],
    }
    with ZipFile(args.archive) as archive, TemporaryDirectory() as folder:
        files = [info for info in archive.infolist()
                 if not info.is_dir() and "/traps/" in info.filename]
        if len(files) != 20 or any(info.file_size > 256_000 for info in files):
            parser.error("expected the 20 small files in the official Trap Pack")
        for info in sorted(files, key=lambda item: Path(item.filename).name):
            name = Path(info.filename).name
            row = run_case(Path(folder), args.evidence, name, archive.read(info))
            result["results"].append(row)
    (args.evidence / "observations.json").write_text(json.dumps(result, indent=2) + "\n")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
