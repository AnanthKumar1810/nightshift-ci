"""Validate CI events and derive private planning signals."""
from contextlib import ExitStack
import hashlib
import json
import os
import re
import stat

MAX_INPUT = 256_000
FIELDS = {"build_id", "status", "log", "python_source", "junit_xml", "junit_retry_xml"}


class InvalidEvent(ValueError):
    pass


def unique_keys(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise InvalidEvent("duplicate JSON key")
        result[key] = value
    return result


def read_artifact(path, limit=MAX_INPUT, *, dir_fd=None):
    flags = os.O_RDONLY | os.O_NONBLOCK | os.O_NOFOLLOW
    with os.fdopen(os.open(path, flags, dir_fd=dir_fd), "rb") as stream:
        if not stat.S_ISREG(os.fstat(stream.fileno()).st_mode):
            raise InvalidEvent("input must be a regular file")
        raw = stream.read(limit + 1)
    if len(raw) > limit:
        raise InvalidEvent(f"input exceeds {limit} bytes")
    return raw


def read_workspace_artifact(root, path, limit):
    """Open each path component relative to the trusted workspace descriptor."""
    if path.is_absolute():
        try:
            path = path.relative_to(root)
        except ValueError as error:
            raise InvalidEvent("CI artifact is outside the workspace") from error
    if not path.parts or ".." in path.parts:
        raise InvalidEvent("invalid CI artifact path")
    flags = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW
    with ExitStack() as cleanup:
        parent = os.open(root, flags)
        cleanup.callback(os.close, parent)
        for component in path.parts[:-1]:
            parent = os.open(component, flags, dir_fd=parent)
            cleanup.callback(os.close, parent)
        return read_artifact(path.name, limit, dir_fd=parent)


def parse_event(raw):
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
    for key in ("log", "python_source", "junit_xml", "junit_retry_xml"):
        value = data.get(key)
        if not isinstance(value, str) and (key == "log" or value is not None):
            raise InvalidEvent(f"invalid {key}")
        if key != "junit_retry_xml":
            data.setdefault(key, None)
    return data


def read_event(path):
    return parse_event(read_artifact(path))


def digest_of(data):
    canonical = json.dumps(data, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(canonical.encode()).hexdigest()


def extract_signals(data):
    log = data["log"]
    return {
        "syntax_hint": bool(re.search(r"\b(?:SyntaxError|IndentationError|TabError)\b", log)),
        "test_hint": bool(re.search(r"\b(?:FAIL(?:ED)?|AssertionError|failures?)\b", log)),
        "has_source": data["python_source"] is not None,
        "has_junit": data["junit_xml"] is not None,
        "timezone_hint": "TZ=" in log and "Expected:" in log and "Received:" in log,
    }
