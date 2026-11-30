# Verification results

Run `python3 -m unittest discover -s tests -v`. The suite passed 10 tests on Python 3.12.

| Scenario | Observed result |
| --- | --- |
| Real failed Python build | Watcher confirmed a compilation error and wrote a SQLite report unattended. |
| Valid event repeated | One report, subsequent delivery recorded as a duplicate. |
| Python source with a filesystem write expression | Compiled without executing; no file written. |
| XML with a DTD | Diagnostic blocked. |
| Bad input | Rejected broken JSON, duplicate keys, oversized input and symlink input. Malformed JUnit yielded invalid evidence. |
| Contradictory log hints | Inconclusive when artifacts did not support the hint. |
| Valid planner response | HTTP contract double selected the tool order. Raw log stayed out of the request. |
| Forbidden planner response | Both attempts rejected. Offline plan ran with a clear fallback label. |
| Mid-request kill | Ctrl+C cancelled a pending worker. Exit 130, no report. |
| Watcher trigger | New CI event delivered after watcher startup produced one report. |

These are project tests. The organizer's official Trap Pack was not available in the public event material reviewed, so its cases have not been run. The HTTP double validates integration and control flow. It does not exercise the AgentFlow weights.
