# Branch analysis and build plan

AgentFlow is an ambiguous project name. This entry uses [Stanford AgentFlow](https://github.com/lupantech/AgentFlow) because its maintainers publish the [trained 7B planner](https://huggingface.co/AgentFlow/agentflow-planner-7b), which matches the request for a base model. AgentForge is the user's prior project and was inspected as a second source of design techniques. Nightshift has its own history and implementation. It installs neither repository as an application dependency and uses AgentFlow as an optional external model.

## AgentFlow history

| Ref | Observed implementation and commit history | Effect on Nightshift |
| --- | --- | --- |
| `main` · `b940064` | The solver coordinates planner, executor, verifier and generator. Commit `dedd6e3` extracted a separate verifier from the planner. Upstream's vLLM script serves the 7B planner. | Separate planning from verification. Use the checkpoint to select an order, fixed Python workers to gather facts, and a structured report writer. Keep the vLLM binding on loopback. |
| `feature/update` · `f329966` | This tip is an ancestor of main, five commits behind and zero ahead. Its last code change modifies the executor and Python-coder tool to improve tool signaling. Tree differences since the tip are README and an image. | Keep explicit tool completion, failure and cancellation states. The application consumes structured evidence from its own diagnostic workers. |

Sources [main](https://github.com/lupantech/AgentFlow/tree/b94006436b8712ab8682846fb0d886a5f174f2d4), [branch tip](https://github.com/lupantech/AgentFlow/commit/f329966176576c64a16c5322b94b22c9f40398b6), [verifier extraction](https://github.com/lupantech/AgentFlow/commit/dedd6e3).

The upstream trainer optimizes general planning for search and reasoning benchmarks. Those scores do not establish CI diagnosis accuracy. Nightshift treats model output as a bounded proposal and verifies the claimed result from the artifacts. Finetuning would add training and deployment work without establishing either artifact provenance or tool permissions.

## AgentForge history

| Branch and tip | Technique observed | Application here |
| --- | --- | --- |
| `restore-implementation` · `30830e4` | Restored separate agent, engine, validation, workspace, reporting and protocol modules. | Separate the watcher/orchestrator from tool workers. |
| `agentforge-hackday-2026-10-31` · `b6c1735` | Background jobs, saved evidence reports, bounded model attempts and visible benchmark outcomes. | Stream progress and persist the results separately from the monitoring terminal. |
| `agentx-ps05-issue-to-pr-2026-11-02` · `41e200f` | Dedicated issue-to-draft-PR path with evidence gates before publishing. | Require diagnostic evidence before labeling a finding confirmed. Publication is a local append-only operation through the application. |
| `feature/switch-human-approved-repair` · `3620434` | Switch-mediated approval and a verified Docker validation path. | Deliberately limit unattended authority to a local report insert. The workflow requires no approval because it exposes no repository changes. |
| `codex/timeout-fail-closed-test` · `b1e6830` | Commit `19993b0` tests an ambiguous tool timeout without blind retry. | Only the read-only planner request retries. Cancellation before publication leaves no report. The write uses a transaction and a digest uniqueness constraint. |
| `codex/project-quality-agentforge` · `bee3024` | Stops pytest when syntax validation fails. | Separate compilation evidence from test execution. Nightshift inspects existing JUnit artifacts, so a syntax failure cannot cause it to run arbitrary code. |
| `codex/confine-test-manifest-targets-2026-11-26` · `7ea7baa` | Same tip as main. | Single observation for both refs. |
| `main` · `7ea7baa` | Syntax-gated validation plus the merged evidence and repair-tool benchmark changes in `4381fee`. | Validate inputs and tool choices, and require observed compiler or JUnit evidence before confirming a finding. |
| `hackathon/agntid-runtime-security` · `2f289a3` | Governed tool calls, scoped workspace routes and separate security reports. | Give input and model output no access to arbitrary tools, paths, or write operations. |
| `toggle-wars/flagsmith-planning` · `de44036` | Flagsmith selects a planning variant. Later commits enforce structured pytest evidence and log protocol verification. | Expose explicit local planner selection and record which planner actually handled the run. Keep the evidence contract common to both modes. |

Sources [branch list](https://github.com/AnanthKumar1810/agentforge/branches), [syntax gate](https://github.com/AnanthKumar1810/agentforge/commit/7ea7baa), [timeout regression](https://github.com/AnanthKumar1810/agentforge/commit/19993b0), [Flagsmith experiment](https://github.com/AnanthKumar1810/agentforge/commit/f530273), [governed tools](https://github.com/AnanthKumar1810/agentforge/commit/2f289a3).

The later AgentForge branches retain earlier application code through their ancestry. Their recent dates therefore do not make them fresh entries. The reused material here is architectural technique. Nightshift uses its own source and fixtures.

## Implementation and verification order

1. Define the CI event, safe tool set, evidence contract and local report destination.
2. Build and exercise the offline watcher and real compiler failure fixture.
3. Implement the AgentFlow chat adapter with schema enforcement, bounded retries and an explicit fallback. Check the HTTP contract and rejection behavior with a loopback test double.
4. Exercise cancellation during a pending tool call, duplicates, malformed input and hostile artifacts.
5. Package the source, judge instructions and actual traces. Validate the live checkpoint and the official Trap Pack separately. See the current verification results.
