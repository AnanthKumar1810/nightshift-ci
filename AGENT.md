# Nightshift agent

**Track** Developer Workflow. **Runtime** Python 3.11+, SQLite, subprocess workers. **Model** AgentFlow/agentflow-planner-7b via a local vLLM-compatible Chat Completions API. The no-key judge path uses a deterministic planning policy.

| Stage | Input | Output |
| --- | --- | --- |
| Trigger | A failed CI event dropped atomically into the inbox | Schema-checked event and canonical content digest |
| Plan | Four booleans describing error hints and artifact presence | First diagnostic check from two permitted actions |
| Act | The corresponding artifact for each check | Structured compiler or JUnit evidence |
| Check | Evidence states returned by the workers | Supported findings or an inconclusive result |
| Report | Build ID, digest, evidence, planner and run ID | A new SQLite row and a linked JSONL trace |

The planner selects which diagnostic runs first. Both checks run in the resulting order to surface independent findings. The diagnostic workers decide whether each artifact supports a finding. The orchestrator derives final status from those results and writes the report through fixed SQLite statements.

The watcher handles one event at a time. The tool interface consists of a Python compiler check that never executes the result, a restricted JUnit parser, and an opt-in local planner request. An event supplies no filesystem paths, commands, SQL, or URLs. Operators choose input and output paths when starting Nightshift.

[Branch analysis and implementation decisions](docs/BRANCH-ANALYSIS.md)
