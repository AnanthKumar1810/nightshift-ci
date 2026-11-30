"""Run traces and idempotent SQLite reports."""
from contextlib import closing
from datetime import datetime, timezone
import json
import sqlite3
from uuid import uuid4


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


def open_db(path):
    path.parent.mkdir(parents=True, exist_ok=True)
    with closing(sqlite3.connect(path, timeout=1)) as db, db:
        db.execute("""
            CREATE TABLE IF NOT EXISTS reports (
                digest TEXT PRIMARY KEY, build_id TEXT NOT NULL, report TEXT NOT NULL
            )
        """)
    return path


def existing(path, digest):
    with closing(sqlite3.connect(path, timeout=1)) as db, db:
        row = db.execute("SELECT report FROM reports WHERE digest = ?", (digest,)).fetchone()
    return row is not None


def publish(path, digest, report):
    with closing(sqlite3.connect(path, timeout=1)) as db, db:
        result = db.execute(
            "INSERT OR IGNORE INTO reports(digest, build_id, report) VALUES (?, ?, ?)",
            (digest, report["build_id"], json.dumps(report, sort_keys=True)),
        )
        return result.rowcount == 1


def reports(path, build_id=None):
    with closing(sqlite3.connect(path, timeout=1)) as db:
        if build_id is None:
            rows = db.execute("SELECT report FROM reports ORDER BY rowid")
        else:
            rows = db.execute("SELECT report FROM reports WHERE build_id = ? ORDER BY rowid",
                              (build_id,))
        for row in rows:
            yield json.loads(row[0])


def report_for(path, digest):
    with closing(sqlite3.connect(path, timeout=1)) as db:
        row = db.execute("SELECT report FROM reports WHERE digest = ?", (digest,)).fetchone()
        return json.loads(row[0]) if row else None
