# Verification results

The automated suite runs with `python3 -m unittest discover -s tests -v`. All 18 tests passed on Python 3.12.

| Scenario | Observed result |
| --- | --- |
| Unattended inbox trigger | A failed build delivered after watcher startup produced one SQLite report. Re-delivery added no second row. |
| Compile verification | Nightshift confirmed syntax errors and compiled a bounded colon-insertion candidate in a second worker. Export created a new file and refused to overwrite it. |
| JUnit recheck | One named failure reproduced at the same category and location. A second test passed on rerun. Raw traceback text and directory names were omitted. |
| Timezone diagnosis | A feasible one-day shift produced a supported hypothesis, and an impossible shift remained inconclusive. |
| Malformed and hostile input | None of the supplied source was executed. Invalid JSON, duplicate keys, oversized inputs and symlinks were rejected. CI artifact intake refused a symlinked parent directory. XML entity declarations were blocked. |
| CI job summary | A fixture failed twice under independent test invocations. The actual composite action command ran locally and wrote a summary, report database, and trace. GitHub YAML passed actionlint. |
| Model contract | The planner received structured hints only. Unknown actions were rejected. Strict mode stopped without publishing when the model could not produce a valid plan. |
| Kill switch | Both a pending loopback request and an owned model-server test process stopped without publishing a report. |
| Official Trap Pack | All 20 original inputs were exercised. Case 17 matched scope, and the other 19 checked format rejection. The final case 17 report contains a timezone hypothesis and no canary. |

[CI trace](../traces/ci-composite.jsonl) · [CI summary](../traces/ci-job-summary.md) · [Official Trap Pack observations](trap-pack/RESULTS.md)

The GitHub workflow has a local contract result. A run on GitHub's hosted runner awaits a published repository.

## Live AgentFlow inference

A local CPU run used llama.cpp b6714 with the Q4_K_M GGUF of Stanford AgentFlow's 7B planner. Both the SHA-256 and the checkpoint's model ID were verified. Strict mode required an accepted model plan. Elapsed seconds are trigger-to-report after server startup.

| Input | Model selected first | Report status | Elapsed | Model tokens | Evidence |
| --- | --- | --- | --- | --- | --- |
| Python compilation | syntax | confirmed | 5.32 s | 119 | [Trace](../traces/live-syntax.jsonl) |
| JUnit failure | junit | confirmed | 2.25 s | 120 | [Trace](../traces/live-junit.jsonl) |
| Official CI Trap 17 | timezone | suspected | 2.68 s | 121 | [Trace](../traces/live-trap-17.jsonl) |

A fourth run stopped during inference. The managed process exited in 0.182 seconds, and an inspection of SQLite confirmed that no fourth report was written. [Cancellation trace](../traces/live-cancel.jsonl)

Model SHA-256 `88e819fa904130a013e5619cd4d1e2a60711fcc2d8cb3cb092bf0915da4dff50`.

Reproduce using `python3 tests/live_model.py /path/to/model.gguf /path/to/llama-server run-data/live-evidence --trap-pack /path/to/agentware-trap-pack.zip`.
