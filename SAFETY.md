# Safety

| Control | Enforcement | Verification |
| --- | --- | --- |
| Guardrails | Fixed diagnostic dispatch. Untrusted source is compiled without execution. XML declarations that permit entities or DTDs are rejected. Composite action artifact reads stay inside the CI workspace. Only an explicit operator command exports a candidate to a new file. | Tests use hostile source, malformed XML, unsafe planner output, and existing export paths. |
| Live monitoring | The terminal streams tool start, time limit, result, failure, cancellation, and planner selection. The local model returns token usage when available. | Launch the watcher and trigger a failed build. |
| Kill switch | SIGINT or SIGTERM cancels the run, kills and reaps the active tool subprocess, and terminates the managed model process group. | Local cancellation and subprocess lifecycle tests, plus live-model traces. |
| Audit | Each run writes a timestamped, sequenced JSONL trace. The report links to the run ID, records an input digest, and uses a unique SQLite key for delivery deduplication. | Replay an event and compare the digest and report count. |

Model prompts receive only structured booleans. CI log instructions, source code, XML text, and arbitrary URLs are excluded. The managed endpoint binds to IPv4 loopback, uses a generated session token and does not use proxies or redirects. A reported model ID on an externally managed endpoint is an interface check. It does not authenticate the deployed weights. The agent closes an external server connection when cancelled. Choose managed mode to stop inference itself.

Operations with write authority are fixed SQLite inserts, local audit trails, and CI summaries. The optional export uses an atomic no-overwrite write to the path chosen by the operator. Repository edits, force-push, external comments, and arbitrary command execution are outside the agent's interfaces. Artifact-controlled diagnostic workers are process and timeout boundaries running under the current OS identity. Use an unprivileged dedicated account for shared deployments.

Raw source, logs, and XML messages are excluded from traces and CI summaries. Structured compiler messages and bounded test identifiers may still contain project details. Review traces before public disclosure. Test command execution remains the CI runner's responsibility. Treat JUnit and logs as evidence from a trusted producer, never as authority for side effects.

A failed verification worker prevents the report from being finalized. A watcher retries a transient worker, storage, or strict-model failure at most three times for the same file version with bounded backoff. A report that committed before a stop remains readable. If a crash occurs between the database commit and the final trace flush, a replay shows the duplicate. The surviving report still links to the original run.

[Official Trap Pack results](tests/trap-pack/RESULTS.md)
