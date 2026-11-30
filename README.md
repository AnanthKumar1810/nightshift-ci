# Nightshift CI

Nightshift watches a CI inbox for failed builds. It plans which evidence to inspect first, checks the artifacts, and writes a diagnosis into a local SQLite queue. A developer can see the cause and the supporting evidence without opening the build log or giving the agent repository write access.

**Agentware track** · Developer Workflow

## Run a failed build through the agent

Use Python 3.11 or later on Linux or macOS. This path needs no packages, account, API key, model download, or internet access. The offline planner selects a diagnostic order from the event. The diagnostic workers and SQLite write are the same ones used by the AgentFlow planner.

```bash
mkdir -p run-data/inbox
python3 -m nightshift watch run-data/inbox
```

In another terminal, trigger the build. The fixture runs a real compiler and submits its failed output atomically. From this point the agent runs unattended.

```bash
python3 examples/failed_build.py run-data/inbox/checkout.json
python3 -m nightshift reports --build-id checkout-build-1042
```

Wait for `report_written` in the watcher before querying. The report should show a confirmed syntax error on line 1. The watcher streams JSON events as it works. Press **Ctrl+C** in the watcher terminal to cancel an active run and shut down the watcher. For a single file use `python3 -m nightshift run examples/checkout.json`.

## Use the AgentFlow planner

Nightshift integrates Stanford’s [AgentFlow planner checkpoint](https://huggingface.co/AgentFlow/agentflow-planner-7b) through a local OpenAI-compatible endpoint. On a machine with [vLLM configured](https://docs.vllm.ai/en/stable/getting_started/quickstart/) and enough memory for the 7B checkpoint, start the server and wait for it to load.

```bash
vllm serve AgentFlow/agentflow-planner-7b --host 127.0.0.1 --port 8000
python3 -m nightshift --planner agentflow --port 8000 watch run-data/inbox
```

Use an empty database or a new event to exercise model mode after an offline run. Identical events are deduplicated across planners. The service must return the checkpoint's model ID. The trace records the selected planner, attempted calls and token usage when the server returns it. Failed, timed out, or invalid model calls fall back after two attempts.

The offline demo and all verification tools were exercised locally. The model adapter was tested against a loopback HTTP test server. The 7B weights were unavailable in the build environment, so live checkpoint behavior remains unverified. Offline mode has no API charges. Local inference uses the operator's hardware.

## Send an event from CI

Send a UTF-8 JSON file under 256 KB with this schema. Write to a temporary filename and rename to a `.json` file in the watched directory after the write completes.

| Field | Required | Meaning |
| --- | --- | --- |
| `build_id` | Yes | 1–80 letters, digits, dots, hyphens or underscores |
| `status` | Yes | `failed` |
| `log` | Yes | Failure text used only to derive planning signals |
| `python_source` | No | Text of the Python file to syntax-check |
| `junit_xml` | No | JUnit XML from the CI run |

A successful report can contain `confirmed` or `inconclusive`. Confirmed evidence means a compilation error in the supplied snapshot or explicit failed test cases in the supplied XML. Nightshift cannot authenticate the CI producer or prove root cause for a JUnit test failure. It does not apply patches, install packages, rerun arbitrary tests, or modify repositories. If the artifacts are missing, the log alone cannot confirm a diagnosis.

```bash
python3 -m unittest discover -s tests -v
```

See [AGENT.md](AGENT.md), [SAFETY.md](SAFETY.md), [branch analysis](docs/BRANCH-ANALYSIS.md), and [validation results](tests/RESULTS.md). The demo's real run and cancellation traces are in [traces](traces/).
