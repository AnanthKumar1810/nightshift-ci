# Safety

| Control | Enforcement | Verification |
| --- | --- | --- |
| Guardrails | A worker dispatch table has two artifact checks and an optional model client. The model can select one known tool name. Supplied Python is compiled and never executed. XML DTD/entity declarations are rejected. | Tests exercise hostile log/source, XML declarations, unknown tool requests and symlink inputs. |
| Live monitoring | The terminal streams timestamped tool calls, deadlines, sanitized results, decisions, planner status and token counts. All calls are local and have zero API fees. | Run the watcher against the sample build. |
| Kill switch | Ctrl+C or SIGTERM cancels the supervisor, terminates and reaps the pending worker, closes its model connection and abandons uncommitted work. | The delayed HTTP transport test verifies cancellation and no report write. |
| Audit trail | A unique JSONL file captures each run ID, input digest, sequence numbers, decisions and tool results. SQLite stores the result by digest with the same run ID. | Replay a bundled fixture and compare decisions, diagnostic evidence and digest. |

Model requests contain only four derived booleans, never the raw CI log or source. The endpoint is restricted to IPv4 loopback, with no proxy or redirects. It is an operator-trusted local service. The reported model ID is checked, but the client cannot authenticate what weights the local server is running. Cancellation immediately stops Nightshift's work and closes the connection. Compute inside an independently managed inference service may continue until that service observes the disconnect.

Input files are read-only and capped. No dynamic command construction, external posting, repository writes, or paid API calls are exposed. The subprocesses run as the current OS user. They are a cancellation and timeout boundary, rather than a container or a separate OS identity. Use a dedicated unprivileged user and a CI-owned inbox for deployment.

Identical event content yields one durable report through an atomic SQLite uniqueness check. A process crash after the report transaction commits can leave its trace without a final marker. A replay emits a duplicate event, and the report remains readable in SQLite. Report commits already completed before a stop are retained. Raw logs and source are excluded from traces. Compiler messages may still include identifiers. Review real traces before publication.
