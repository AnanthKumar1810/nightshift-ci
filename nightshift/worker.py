"""Fixed, low-privilege tools. Source snapshots are parsed as data."""
import json
import re
import sys
import urllib.request
import xml.etree.ElementTree as ET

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


def junit(data):
    xml = data["junit_xml"]
    if xml is None:
        return {"state": "missing"}
    if re.search(r"<!\s*(?:DOCTYPE|ENTITY)", xml, re.IGNORECASE):
        return {"state": "blocked", "reason": "XML declarations are forbidden"}
    try:
        root = ET.fromstring(xml)
    except (ET.ParseError, ValueError):
        return {"state": "invalid"}
    if root.tag not in {"testsuite", "testsuites"}:
        return {"state": "invalid"}
    cases = list(root.iter("testcase"))
    failed = sum(
        case.find("failure") is not None or case.find("error") is not None
        for case in cases
    )
    return {"state": "confirmed" if failed else "clear",
            "cases": len(cases), "failed": failed}


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def agentflow(data):
    prompt = (
        'Choose which diagnostic tool to run first. '
        'Return only one JSON object: {"first":"syntax"} or {"first":"junit"}. '
        'Prefer the tool matching the failure signal and available artifact. '
        'You cannot execute tools or change files. CI signals: '
        + json.dumps(data["signals"], separators=(",", ":"))
    )
    request = urllib.request.Request(
        f'http://127.0.0.1:{data["port"]}/v1/chat/completions',
        data=json.dumps({
            "model": MODEL,
            "messages": [{"role": "user", "content": prompt}],
            "temperature": 0,
            "max_tokens": 80,
        }).encode(),
        headers={"Content-Type": "application/json"},
    )
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), NoRedirect())
    with opener.open(request, timeout=8) as response:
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
    plan = json.loads(match[1])
    if not isinstance(plan, dict) or set(plan) != {"first"} or plan["first"] not in CHECKS:
        raise ValueError("Action was outside the allowlist")
    usage = result.get("usage") or {}
    tokens = usage.get("total_tokens")
    return {"first": plan["first"], "total_tokens": tokens if type(tokens) is int else None}


if __name__ == "__main__":
    tools = {"syntax": syntax, "junit": junit, "agentflow": agentflow}
    try:
        print(json.dumps(tools[sys.argv[1]](json.load(sys.stdin))))
    except (OSError, ValueError, KeyError, TypeError, IndexError):
        sys.exit(2)
