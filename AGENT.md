# Nightshift agent

**Track** Developer Workflow. **Runtime** Python 3.11+, SQLite, and isolated tool subprocesses. **Inference** AgentFlow/agentflow-planner-7b via a managed local llama.cpp server or an existing trusted loopback endpoint. The judge can also use deterministic planning without downloading a model.

| Stage | Input | Output |
| --- | --- | --- |
| Trigger | Atomic inbox event or an Actions artifact set | Validated event and canonical digest |
| Plan | Boolean hints about failure and artifact availability | Ordered diagnostic checks selected from a fixed tool set |
| Act | Artifact data passed to a specific isolated subprocess | Compiler, JUnit or timezone evidence |
| Check | Observed evidence and bounded follow-up checks | Verified failure, a supported timezone hypothesis, or an inconclusive result |
| Report | Build identity, digest, evidence, and run ID | Idempotent SQLite row, audit trace and optional CI job summary |

The planner can choose which available diagnostic runs first. The engine runs both primary checks to surface independent findings. It invokes a separate candidate compiler for supported syntax failures and checks timezone evidence only when the log contains the required cues. It derives the outcome from the tool results. A backend failure stays distinct from weak or missing evidence.

The CI operator owns test execution and chooses the retry command. Event content and model output never grant access to a shell, a write target, or a URL. SQLite parameters come from validated data. Audit events include resolved planner choices and tool results.

The package separates event validation, inference ownership, orchestration, subprocess tools, report storage, the CI adapter, and manual candidate export. GitHub workflows call the same engine through the artifact adapter. [Branch research and design decisions](docs/BRANCH-ANALYSIS.md)
