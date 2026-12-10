# Nightshift CI

## Review the project

**Review a CI diagnosis against two test artifacts.** Start with the included examples and validation results. Compare an initial failure with its independent rerun, then inspect whether the report marks the proposed cause confirmed, suspected or inconclusive.

[Examples](examples/) · [Validation](tests/RESULTS.md) · [Architecture](AGENT.md)

Nightshift takes the first pass on a failed CI build. It inspects the available evidence, records what it can verify, and publishes a report with enough detail for the next developer to act. Its Agentware track is **Developer Workflow**.

## Judge quick start

Use Python 3.11 or later on Linux or macOS. This path requires no credentials, GPU, model download, or Python packages.

```bash
mkdir -p run-data/inbox
python3 -m nightshift watch run-data/inbox
```

In another terminal, trigger a real compiler failure and drop its event into the inbox.

```bash
python3 examples/failed_build.py run-data/inbox/checkout.json
```

The watcher takes over automatically. When it emits `report_written`, query the saved result.

```bash
python3 -m nightshift reports --build-id checkout-build-1042
```

The report shows a compilation error at line 1 and a one-character candidate that was separately compiled. The original source is untouched. **Ctrl+C** stops the watcher and cancels an active tool call. To process a single event, run `python3 -m nightshift run examples/checkout.json`.

## What Nightshift verifies

- **Python syntax.** Compiles the supplied source snapshot without executing it. A supported missing-colon error triggers a second compilation on a modified copy. The report records an edit and hashes for both snapshots.
- **Test failures and rechecks.** Reads JUnit XML, classifies recognized exception types, and extracts the innermost available file name and line. A second JUnit artifact shows whether each matching failed test passed on rerun, failed in the same category and location, or changed.
- **Timezone-dependent date assertions.** Recognizes a specific failed-test log structure. It evaluates whether the date shift is consistent with the logged timezone and reports the zones for a controlled rerun. This is a supported hypothesis until the test is rerun with the original code.

To save a separately compiled candidate for review, give Nightshift a **new** destination.

```bash
python3 -m nightshift export-candidate run-data/ci/checkout.py run-data/ci/checkout.candidate.py
```

The export refuses to overwrite any file. A successful compile validates syntax. Functional behavior still depends on the project's tests.

## GitHub Actions

This repository contains an [Actions workflow](.github/workflows/nightshift.yml) and a [composite action](action.yml). The workflow executes a failing test in a disposable runner, reruns that CI-owned test, feeds the same baseline and retry artifacts through Nightshift, and uploads the report database and audit traces. Nightshift places the diagnosis in the job summary without posting comments or requesting write access.

To adopt it, place the composite action after a failed build step. Set `build-id` and `log`, plus available `source`, `junit`, and `junit-retry`. Supply the retry artifact from an explicitly configured rerun job. Keep build execution with the CI runner. Use the agent from a pinned revision and keep `GITHUB_TOKEN` permissions read-only. [Integration example and notes](docs/CI.md)

For a local equivalent, run the fixture twice and feed its real output to the CI entry point. Each fixture invocation is expected to exit with status 1.

```bash
python3 examples/ci_fixture.py baseline
python3 examples/ci_fixture.py retry
python3 -m nightshift ci --build-id local-ci-1 --log run-data/ci/build.log \
  --source run-data/ci/checkout.py --junit run-data/ci/baseline.xml \
  --junit-retry run-data/ci/retry.xml --summary run-data/ci/summary.md
```

## Run the actual AgentFlow model

The no-key judge path uses a deterministic planning policy. For live inference, use the [AgentFlow 7B planner](https://huggingface.co/AgentFlow/agentflow-planner-7b), a local llama.cpp `llama-server`, and the [Q4_K_M GGUF quantization](https://huggingface.co/bartowski/AgentFlow_agentflow-planner-7b-GGUF/blob/main/AgentFlow_agentflow-planner-7b-Q4_K_M.gguf). The CPU model download is about 4.68 GB and needs several additional GB of system memory. Keep the model and binary outside this repository.

```bash
python3 -m nightshift --db run-data/live.sqlite3 --traces run-data/live-traces \
  --planner agentflow --require-model --model /path/to/agentflow.gguf \
  --llama-server /path/to/llama-server --model-timeout 60 run examples/checkout.json
```

Managed mode starts the model on an authenticated loopback port, uses the planner's validated choice, then terminates its process group when the agent stops. Change `run examples/checkout.json` to `watch run-data/inbox` to reuse the running model across events. `--require-model` prevents a deterministic fallback from being mistaken for a model run.

The legacy external loopback mode also accepts a compatible server returning model ID `AgentFlow/agentflow-planner-7b` via `--planner agentflow --port 8000`. In that mode Nightshift can cancel its request. The operator retains ownership of the model server process.

Use a fresh database or build event to rerun a previously processed input. Audit traces record which planner ran. Neither model route charges an API fee. See the [live verification results](tests/RESULTS.md#live-agentflow-inference).

## Send an event

Write the JSON below to a temporary path and atomically rename it to `.json` inside the watched directory. The whole event must be at most 256,000 bytes.

| Field | Required | Meaning |
| --- | --- | --- |
| `build_id` | Yes | 1–80 letters, digits, dots, hyphens or underscores |
| `status` | Yes | `failed` |
| `log` | Yes | Failed build text |
| `python_source` | No | Python source snapshot to compile |
| `junit_xml` | No | JUnit XML from the failed build |
| `junit_retry_xml` | No | JUnit XML from an operator-configured rerun of the same build |

Reports distinguish `confirmed`, `suspected`, and `inconclusive`. Confirmed means an artifact supports the reported finding. Nightshift relies on the CI runner to supply authentic artifacts for the same revision. It cannot independently establish cause for arbitrary compiler, test, infrastructure, or application failures.

```bash
python3 -m unittest discover -s tests -v
```

[Architecture](AGENT.md) · [Safety](SAFETY.md) · [Branch analysis](docs/BRANCH-ANALYSIS.md) · [Validation](tests/RESULTS.md) · [Official Trap Pack results](tests/trap-pack/RESULTS.md)
