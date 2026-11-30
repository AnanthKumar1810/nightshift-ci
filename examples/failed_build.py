"""Generate an event from a real failed compile of a trusted fixture."""
import argparse
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("destination", type=Path)
    args = parser.parse_args()
    snapshot = "def total(items)\n    return sum(items)\n"
    with TemporaryDirectory() as folder:
        source = Path(folder) / "checkout.py"
        source.write_text(snapshot, encoding="utf-8")
        result = subprocess.run(
            [sys.executable, "-I", "-m", "py_compile", str(source)],
            capture_output=True, text=True, check=False, timeout=5,
        )
        if result.returncode == 0:
            raise RuntimeError("The sample build did not fail")
        log = result.stderr.replace(str(source), source.name)
    event = {"build_id": "checkout-build-1042", "status": "failed",
             "log": log, "python_source": snapshot}
    args.destination.parent.mkdir(parents=True, exist_ok=True)
    pending = args.destination.with_suffix(".pending")
    pending.write_text(json.dumps(event, indent=2) + "\n", encoding="utf-8")
    pending.replace(args.destination)
    print(f"Build exited {result.returncode}. Dropped {args.destination} into the CI inbox.")
    print(log.rstrip())


if __name__ == "__main__":
    main()
