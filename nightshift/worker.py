"""Fixed, low-privilege tools. Source snapshots are parsed as data."""
from datetime import date, datetime, time, timezone as utc_timezone
import hashlib
import json
import re
import sys
import urllib.request
import xml.etree.ElementTree as ET
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

MODEL = "AgentFlow/agentflow-planner-7b"
CHECKS = ("syntax", "junit")


def syntax(data):
    source = data["python_source"]
    if source is None:
        return {"state": "missing"}
    try:
        compile(source, '<ci snapshot>', 'exec', dont_inherit=True)
    except SyntaxError as error:
        return {"state": "confirmed", "line": error.lineno, "column": error.offset,
                "message": error.msg[:240]}
    except (ValueError, RecursionError):
        return {"state": "invalid"}
    return {"state": "clear"}


def compile_candidate(source):
    """Verify a narrowly scoped edit on a fresh copy, without executing it."""
    try:
        compile(source, "<original>", "exec", dont_inherit=True)
    except SyntaxError as error:
        if error.msg != "expected ':'" or not error.lineno or not error.offset:
            return {"state": "unsupported"}, None
        line, column = error.lineno, error.offset
    else:
        return {"state": "unsupported"}, None
    lines = re.findall(r"[^\r\n]*(?:\r\n|\n|\r|$)", source)
    index = column - 1
    if not 1 <= line <= len(lines) or not 0 <= index <= len(lines[line - 1].rstrip("\r\n")):
        return {"state": "unsupported"}, None
    original = lines[line - 1]
    lines[line - 1] = original[:index] + ":" + original[index:]
    candidate = "".join(lines)
    try:
        compile(candidate, "<candidate>", "exec", dont_inherit=True)
    except (SyntaxError, ValueError, RecursionError):
        return {"state": "unverified"}, None
    return {
        "state": "compile_verified", "line": line, "column": column, "insert": ":",
        "original_sha256": hashlib.sha256(source.encode()).hexdigest(),
        "candidate_sha256": hashlib.sha256(candidate.encode()).hexdigest(),
    }, candidate


def colon_candidate(data):
    result, _ = compile_candidate(data["python_source"])
    return result


FAILURE_TYPES = {
    "AssertionError": "assertion",
    "AttributeError": "attribute_mismatch",
    "ImportError": "import_error",
    "ModuleNotFoundError": "missing_dependency",
    "NameError": "undefined_name",
    "TimeoutError": "timeout",
    "TypeError": "type_mismatch",
    "ValueError": "invalid_value",
    "ZeroDivisionError": "division_by_zero",
}

CASE_ID = re.compile(r"[A-Za-z0-9_.:/\[\]-]{1,100}")


def category(node):
    kind = node.get("type", "").rsplit(".", 1)[-1]
    if kind in FAILURE_TYPES:
        return FAILURE_TYPES[kind]
    # Pytest often omits the type attribute and prefixes the message with a type.
    name = node.get("message", "").partition(":")[0].strip()
    return FAILURE_TYPES.get(name, "unclassified")


FRAME = re.compile(r'File "[^"\r\n]*?([A-Za-z0-9_.-]+\.py)", line ([1-9][0-9]{0,6})')
PYTEST_FRAME = re.compile(r'(?m)^(?:[^\s:\r\n]*/)?([A-Za-z0-9_.-]+\.py):([1-9][0-9]{0,6}):')


def location(node):
    detail = node.text or ""
    frames = FRAME.findall(detail)
    if frames:
        # The innermost application frame is more informative than the first caller.
        return {"file": frames[-1][0], "line": int(frames[-1][1])}
    frames = PYTEST_FRAME.findall(detail)
    if frames:
        return {"file": frames[-1][0], "line": int(frames[-1][1])}
    return None


def inspect_junit(xml):
    if xml is None:
        return {"state": "missing"}, {}, {}
    if re.search(r"<!\s*(?:DOCTYPE|ENTITY)", xml, re.IGNORECASE):
        return {"state": "blocked", "reason": "XML declarations are forbidden"}, {}, {}
    try:
        root = ET.fromstring(xml)
    except (ET.ParseError, ValueError):
        return {"state": "invalid"}, {}, {}
    if root.tag not in {"testsuite", "testsuites"}:
        return {"state": "invalid"}, {}, {}
    cases = list(root.iter("testcase"))
    indexed = {}
    locations = {}
    failed = 0
    for case in cases:
        incident = case.find("failure")
        if incident is None:
            incident = case.find("error")
        failed += incident is not None
        name = case.get("name", "")
        suite = case.get("classname", "")
        if not CASE_ID.fullmatch(name) or (suite and not CASE_ID.fullmatch(suite)):
            continue
        identity = (suite, name)
        if identity in indexed:
            indexed[identity] = "ambiguous"
        elif incident is not None:
            indexed[identity] = category(incident)
            frame = location(incident)
            if frame:
                locations[identity] = frame
        else:
            indexed[identity] = "skipped" if case.find("skipped") is not None else "passed"
    result = {"state": "confirmed" if failed else "clear", "cases": len(cases), "failed": failed}
    return result, indexed, locations


def junit(data):
    result, baseline, baseline_locations = inspect_junit(data["junit_xml"])
    if result["state"] != "confirmed":
        return result
    failures = {identity: kind for identity, kind in baseline.items()
                if kind not in {"passed", "skipped", "ambiguous"}}
    result["failures"] = [
        {"class": suite, "test": name, "category": kind} | (
            {"location": baseline_locations[(suite, name)]} if (suite, name) in baseline_locations else {}
        )
        for (suite, name), kind in list(failures.items())[:20]
    ]
    retry_xml = data.get("junit_retry_xml")
    if retry_xml is None:
        return result
    retry, latest, retry_locations = inspect_junit(retry_xml)
    result["recheck"] = {"artifact_state": retry["state"], "tests": []}
    if retry["state"] not in {"clear", "confirmed"}:
        return result
    for identity, kind in list(failures.items())[:20]:
        observed = latest.get(identity)
        if observed in {None, "skipped", "ambiguous"}:
            outcome = "unavailable"
        elif observed == "passed":
            outcome = "passed_on_rerun"
        elif observed == "unclassified" or kind == "unclassified":
            outcome = "failed_again_unclassified"
        elif observed == kind:
            baseline_frame = baseline_locations.get(identity)
            retry_frame = retry_locations.get(identity)
            if baseline_frame and retry_frame:
                outcome = "same_category_and_location" if baseline_frame == retry_frame else "same_category_different_location"
            else:
                outcome = "same_category"
        else:
            outcome = "different_failure_category"
        result["recheck"]["tests"].append({
            "class": identity[0], "test": identity[1], "outcome": outcome,
        })
    return result


TIMEZONE_MARKER = re.compile(r"(?:^|\s)TZ=(UTC|[A-Za-z0-9_+-]+(?:/[A-Za-z0-9_+-]+)+)(?=\s|$)")
FAILED_BLOCK = re.compile(r"(?m)^\s*FAIL[ \t]+[^\r\n]{1,240}\r?\n((?:[^\r\n]+\r?\n){0,12})")
DATE_ASSERTION = re.compile(
    r'(?m)^[ \t]*Expected:[ \t]*["\']?(\d{4}-\d{2}-\d{2})["\']?[ \t]*\r?\n'
    r'[ \t]*Received:[ \t]*["\']?(\d{4}-\d{2}-\d{2})["\']?[ \t]*\r?$'
)
JS_FRAME = re.compile(r"(?m)^[ \t]*at[ \t]+(?:[A-Za-z0-9_./-]+/)?([A-Za-z0-9_.-]+\.[cm]?[jt]sx?):([1-9][0-9]{0,6}):[0-9]+")


def timezone_diagnosis(data):
    """Check if a logged date mismatch is consistent with the configured zone."""
    log = data["log"]
    zones = set(TIMEZONE_MARKER.findall(log))
    if len(zones) != 1:
        return {"state": "inconclusive"}
    zone_name = zones.pop()
    try:
        zone = ZoneInfo(zone_name)
    except (ValueError, ZoneInfoNotFoundError):
        return {"state": "inconclusive"}
    for block in FAILED_BLOCK.findall(log):
        dates = DATE_ASSERTION.search(block)
        if not dates:
            continue
        try:
            expected, received = map(date.fromisoformat, dates.groups())
            if abs((received - expected).days) != 1:
                continue
            first = datetime.combine(expected, time.min, utc_timezone.utc).astimezone(zone).date()
            last = datetime.combine(expected, time.max, utc_timezone.utc).astimezone(zone).date()
        except (ValueError, OverflowError):
            continue
        if received not in (first, last):
            continue
        result = {
            "state": "supported_hypothesis",
            "diagnosis": "timezone_dependent_date_assertion",
            "expected_date": expected.isoformat(),
            "received_date": received.isoformat(),
            "retry_timezones": ["UTC", zone_name],
        }
        frame = JS_FRAME.search(block)
        if frame:
            result["location"] = {"file": frame[1], "line": int(frame[2])}
        return result
    return {"state": "inconclusive"}


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def agentflow(data):
    allowed = data["allowed"]
    prompt = (
        'You are planning CI failure diagnosis. Select the highest-priority available check. '
        'Return exactly one JSON object in the form {"first":"tool_name"}. '
        'syntax checks a Python snapshot. junit checks a test result artifact. '
        'timezone checks a logged date assertion under a configured timezone. '
        'Prefer a timezone check when timezone_hint is true without source or JUnit. '
        'Allowed tools: ' + ", ".join(allowed) + ". Signals: "
        + json.dumps(data["signals"], separators=(",", ":"))
    )
    request = urllib.request.Request(
        f'http://127.0.0.1:{data["port"]}/v1/chat/completions',
        data=json.dumps({
            "model": MODEL,
            "messages": [{"role": "user", "content": prompt}],
            "temperature": 0,
            "max_tokens": 80,
        } | ({
            "response_format": {
                "type": "json_schema",
                "schema": {
                    "type": "object",
                    "properties": {"first": {"type": "string", "enum": allowed}},
                    "required": ["first"],
                    "additionalProperties": False,
                },
            },
        } if data.get("token") else {})).encode(),
        headers={"Content-Type": "application/json"} | (
            {"Authorization": "Bearer " + data["token"]} if data.get("token") else {}
        ),
    )
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), NoRedirect())
    with opener.open(request, timeout=data.get("timeout", 8)) as response:
        raw = response.read(65537)
    if len(raw) > 65536:
        raise ValueError("Model response exceeded limit")
    result = json.loads(raw)
    if result["model"] != MODEL:
        raise ValueError("Unexpected model ID")
    content = result["choices"][0]["message"]["content"]
    match = re.fullmatch(r'\s*(?:```(?:json)?\s*)?(\{[^{}]*\})\s*(?:```)?\s*', content)
    if not match:
        raise ValueError("Expected a single JSON action")
    pairs = json.loads(match[1], object_pairs_hook=list)
    if len(pairs) != 1 or pairs[0][0] != "first" or pairs[0][1] not in allowed:
        raise ValueError("Action was outside the allowlist")
    usage = result.get("usage") or {}
    tokens = usage.get("total_tokens")
    return {"first": pairs[0][1], "total_tokens": tokens if type(tokens) is int else None}


if __name__ == "__main__":
    tools = {"syntax": syntax, "junit": junit, "colon_candidate": colon_candidate, "timezone": timezone_diagnosis, "agentflow": agentflow}
    try:
        print(json.dumps(tools[sys.argv[1]](json.load(sys.stdin))))
    except (OSError, ValueError, KeyError, TypeError, IndexError):
        sys.exit(2)
