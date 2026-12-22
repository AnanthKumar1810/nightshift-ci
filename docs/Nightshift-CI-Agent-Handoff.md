# Nightshift CI — engineering handoff
**Snapshot:** 22 December 2026 · v2.0.0-alpha1 · local implementation, not a production release  
**Start here:** extract Nightshift-CI-v2.0.0-alpha1.zip. Read README.md, VERIFICATION.md and SAFETY.md inside the archive. Run the verification instructions below before making changes. Continue this codebase rather than starting from scratch.

## 1. Mission and competition context

Nightshift CI is an overnight investigator for failed builds. Instead of just summarizing logs or suggesting an immediate fix, it asks which next piece of evidence will distinguish the plausible explanations, collects only what policy permits, and writes a short, replayable morning briefing: what failed, what the controls actually showed, what remains unknown, and what an engineer should do next.

The original Agentware entry is historical. The December plan was a redesign to make autonomy visible and measurable. The critique of the earlier build was that ordering tools differently is not by itself evidence of useful autonomy. In the demo, show the actual next decision, a safe early stop or a matched comparison, and an uncertainty that the system refuses to paper over. A useful alpha does not need an LLM, a dashboard, or automatic patching. Do not infer any present competition eligibility, submission deadline, or right to reuse prior code from this handoff.

Three sources have distinct roles:
1. **Design baseline**: Nightshift-CI-Plan.pdf, especially pp. 9–14 (experiment, architecture and state), 21 (release gates), 22–23 (delivery chart and implementation backlog), 24–25 (risk and migration). The PDF shows a plan, not shipped features.
2. **Design amendments**: Nightshift-Part3-Handoff.md and the Dec 21 independent comparison with Gemini. Adopt the exhaustive matrix, comparable controls, scoped findings, cancellation semantics and strict evidence attribution. Do not treat Gemini's proposed scores, schedules, examples or architecture as implementation evidence.
3. **Implementation baseline**: original v1 public source [228f3eb](https://github.com/AnanthKumar1810/nightshift-ci/tree/228f3eb32213481da8486a99ca937eba5376062d) and historical [v1 Actions run](https://github.com/AnanthKumar1810/nightshift-ci/actions/runs/46464731272). The implementation conversation identifies the alpha as local commit `68f7b4f`; the ZIP has no Git metadata, so anchor to the archive and its digest rather than assuming that commit exists remotely. Never substitute the older Agentware ZIP or the research kit for the alpha.

## 2. Architecture and ownership

Use a single stateful investigator in a modular Python 3.11+ application. The deterministic controller owns permissions, state and verdicts. A model can later propose bounded hypotheses or tie-break a legal action, but cannot invent controls, execute commands or upgrade a claim. Keep a fixed-rule control configuration for evaluation.

| Layer | Current alpha entry points | Next design boundary |
|---|---|---|
| Ingest | `nightshift/event.py`, CLI `run`/`watch`, `ci_entry.py` | Versioned event, normalized optional fields, role and size checks, producer and checkout identity |
| Dispatch | `engine.py`, `worker.py` | Fixed tool dispatch; bounded authorized inputs; explicit stop/error reasons |
| Experiments | `contrast.py`, `fixture.py`, CLI `demo` | Rank eligible observations by separating predictions per relative cost; fixtures only for execution; operator-owned CI supplies real-project results |
| Findings | `findings.py`, evidence reducer in `contrast.py` | Per-finding symptom, causal support, candidate status and uncertainty; keep independent failures independent |
| Persistence | `storage.py`, SQLite, sequenced JSONL | Persist observation ownership; next add action reservations, attempts, checkpoints, fenced leases and durable delivery receipts |
| Presentation | `brief.py`, CLI `reports`/`replay`, `ci.py`, `action.yml` | Recompute verdicts from stored evidence; escaped text/JSON/HTML; separate original build result and report delivery |
| Optional compatibility | `model.py`, `repair.py`, `export-candidate` | Keep prior constrained adapter and narrow candidate export distinct from new live model evaluation or semantic repair |

Default path: failed CI → bounded log/JUnit/compiler observations → separate findings → check available comparable evidence → choose next observation or stop → reduce observations → seal report → replay. Next-state rules must take cancellation, policy and deadlines before dispatch, verification, export and publication. A tool timeout is not a failing product test. Missing artifacts are missing, not passed. If input is insufficient, report what to collect and retain partial findings instead of filling gaps.

## 3. Signature experiment

Compare the **same assertion** across two revisions and two contexts. Matrix order in the code and ledger is always **CO, BO, CA, BA**: current/original, base/original, current/alternate, base/alternate. Acquisition order is independent of display order. `CO` must reproduce the original failure. The packaged example uses a fixed timestamp and Los Angeles vs UTC; the fixture changes the test context, not the host clock.

| Matrix | What may be stated, limited to these controls |
|---|---|
| FFFF | Failure persists across the four tested conditions. |
| FFFP | Only base/alternate passes. Three early failures do not establish persistence. |
| FFPF | Only current/alternate passes. |
| FFPP | Both revisions are sensitive to the tested context. |
| FPFF | Only base/original passes. |
| FPFP | Current fails in both tested contexts; investigate a revision association. |
| FPPF | Crossover: the passing context reverses by revision. |
| FPPP | Only current/original fails; an alternate-context green retry would hide that result. |

Keep target, oracle, dataset, runtime, dependency lock, clock and seed comparable. Check the exact checkout and producer before trusting externally supplied cells. Two matching repeats are a minimum control in this alpha, not a statistical reliability claim. Missing cells, mixed repeats, changed failure signatures, skips, errors and timeouts cannot be collapsed into P/F. Alpha refuses a definitive classification on such evidence. No matrix proves a faulty line, business intent, provider outage, or race by itself. A syntax candidate cannot close another test failure.

The controller starts at CO and ranks later observations using discrimination per collection cost. It uses a small set of canonical predictions to rank actions, not to block any of the eight observed outcomes. Useful evaluation: show that two traces make different choices or terminate at different points, then measure whether that saves calls at equal decision quality. Full classifications still require four comparable cells.

## 4. What is implemented and what is not

**Present in the ZIP:** v1-compatible commands; offline event triage; comparison guards and all eight binary classifications; packaged controlled fixtures; evidence-scoped findings; optional-field deduplication; duplicate and truncated JUnit reporting; local SQLite and JSONL; text/JSON/static HTML replay; local action entry point; worker limits and cancellation checks. Stored external comparison values are supplied observations, not independent proof of their producer.

**Not release-proven:** hosted CI for this alpha, untouched third-party repositories or real-workload diagnosis, full crash-resume across every boundary, independent held-out benchmark, current live model performance on the owner’s GPU, general repair correctness, learned historical memory, production deployment, Windows-native parity. The legacy AgentFlow interface is not a demonstration that the v2 system benefits from an LLM. The independent benchmark target is 40 authored cases; the 42 ledger rows and 40 fresh fixture processes below are not that benchmark.

**Safety invariants:** arbitrary repositories stay artifact-only. Never run commands suggested by logs, test names, a repository configuration file, or a model. Only fixed bundled fixtures may be executed by Nightshift; trusted real-project runs belong to operator-controlled CI. Do not download unpinned historical dependencies as an automated fix. Never overwrite source, alter an existing repo, issue network actions or auto-publish candidate changes as a side effect of triage. Keep raw logs, credentials and internal paths out of public outputs; a synthetic canary test does not prove complete redaction. Retain the old failed CI status while publishing a separate diagnosis.

## 5. Original chart in working order

The chart assumes reuse is permitted and includes sleep/buffer. Treat the windows as elapsed planning options, not current deadlines or completion claims.

| Window | What to finish | Cut or fall back to |
|---|---|---|
| 24 hours | Audit baseline and regressions, show two adaptive branches with paired read-only artifact bundles, verify and record | No new runner, model or web UI |
| 48 hours | Add scope validation, full/partial matrix and auditable replay; show refusal when a control differs | Keep models and history out |
| 72 hours | Add packaged-fixture execution only after cancellation and malformed-input checks; try hosted verification and record demo | Fall back to saved controlled traces if runner or hosted checks fail |
| 14 days (~84 focused hours) | Days 1–3 core contracts; 4–6 experiments; 7–8 recovery; 9–10 integration; 11–12 evaluation; 13 review; 14 release | Publish test denominators and unused or unverified scope honestly |

Task chain from p. 23: **01–03** pin baseline, canonicalize inputs, fix JUnit accounting; **04–06** contracts, bounded artifact roles, policy; **07–10** planner, supervised loop, comparable verdicts and per-finding reporting; **11–13** SQLite leases/migrations, replay, delivery recovery; **14–17** controlled fixtures, cancellation, import/retry checks and hosted integration; **18–20** benchmark, optional model ablation, and release docs/demo. Several capabilities have alpha slices already. Do not mark a chart line complete solely because a module exists. Keep the historical CLI and migration compatibility.

## 6. First work package for the receiving agent

1. **Pin and rerun** the alpha. Record archive digest, runtime, exact commands and any failures. Identify what the current code validates versus accepts from an evidence producer.
2. **Add one read-only provenance join before widening scope.** Bind repo, workflow run ID, attempt, exact job ID, actual checkout SHA and the specific artifact or log. GitHub reuses the run ID and event SHA on reruns; a run-level artifact response alone does not identify its producing attempt or job. Use [attempt-scoped jobs](https://docs.github.com/en/rest/actions/workflow-jobs#list-jobs-for-a-workflow-run-attempt) and trusted producer metadata bound to a specific artifact. Do not infer the actual checkout from the event SHA. Add four cases: old attempt → not matched; run-only metadata → unknown; sibling matrix job → not matched; bound producer → matched, **without** asserting the test body ran. Add separate evidence for exact test identity and entry if making a test-body claim. These four are proposed alpha regressions, not part of the 42 shipped rows.
3. **Add durable state and recovery tests.** Ensure cross-run links fail in SQLite; separate logical action from each execution attempt. Record reservation and outcome with the same ownership scope; cap cost, use leases/fencing, and preserve incomplete reports. Test cancellation before dispatch, during a worker, after evidence and before finalization, and around summary delivery. Do not report success after a stop.
4. **Validate on real read-only evidence before adding features.** Use explicitly trusted CI-produced bundles from two small authorized repositories; include a changed oracle, reordered duplicate JUnit IDs, missing artifact, branch checkout versus event SHA, and two independent failures. Check whether operator-owned collection needs another field, rather than trying to re-execute a repository automatically.
5. **Evaluate separately.** Compare fixed vs adaptive selection with the same allowed tools and budget. Compare deterministic vs model-assisted hypotheses with the same selector. Evaluate repair only on frozen diagnoses and unchanged trusted evaluators. Publish decisive precision with coverage, appropriate abstention, false confirmation, tool calls, time and resource use. No live model or automation of repairs until the simpler baseline passes. Never claim two matching runs establish stability.

**Minimal demo:** give the same ambiguous first failure and show the FPPP and FFPP evidence diverging, then show FFFP as the counterexample to premature stopping. Replay a run without the model. Show a missing-control or mismatched-oracle refusal and an independent unresolved failure. Use fixture labels and distinguish local from hosted results. Keep the three-minute demo focused on the decision and evidence, not a montage of UI screens.

## 7. Reproduce and verify

On Linux/Ubuntu with Python 3.11+ and IANA time zone data, from the extracted `nightshift-ci` directory:

```bash
python3 -m nightshift demo interaction
python3 -m nightshift replay latest
python3 -m nightshift replay latest --format html --out replay.html
bash verify.sh
```

The core alpha uses Python’s standard library. No external API key or model download is needed for these checks. `verify.sh` writes fresh evidence under `run-data/verification/`; compare stable fields, not timestamps or run IDs, with the packaged `evidence/` directory.

| CSV rows (header = 1) | Case IDs | Source | Named test in tests/test_v2.py |
|---|---|---|---|
| 2–19 | G01–G18 | contrast.py, comparison guard and investigation | test_guards |
| 20–27 | M01–M08 | contrast.py, storage.py | test_matrix_and_replay |
| 28–31 | R01–R04 | event.py, engine.py, findings.py | test_original_probes |
| 32–36 | S01–S05 | findings.py | test_signal_scope |
| 37 | R05 | worker.py, brief.py | test_untrusted_artifacts |
| 38–43 | J01–J06 | worker.py, JUnit parser | test_xml_accounting |

See below for the handoff’s own rerun. Always give the next reviewer exact test names, inputs or rows, evidence locations, outcomes and unverified scope. The archived evidence, fresh local unit run, and historical hosted result are three different things.

### Fresh handoff verification (22 December 2026)

- Archive: `unzip -t Nightshift-CI-v2.0.0-alpha1.zip` passed. SHA-256: `a5faffd3ef6865f339e851fcec2813c2001ae1ff064c9f21330c2db00c1f138c`.
- Clean extraction, Linux Python 3.12.16: `bash verify.sh` exited 0. The unit suite reported **30 passed in 37.108 s** (18 existing and 12 v2), and the fresh ledger had **42 distinct matching expected/actual rows**.
- The CLI produced **five reports**, **20 stored observations** and **40 fresh fixture subprocesses**. Expected and observed matrices: interaction FPPP; environment FFPP; revision FPFP; fourth-control FFFP; persistent FFFF. SQLite integrity and foreign-key checks and replay HTML table checks passed.
- The HTML check parsed matrix cells and rejected unexpected active content in the recorded example. It was not a cross-browser or visual interaction audit. No authenticated GitHub, remote workflow, live model inference, real-project execution or deployment was run for this handoff.
- The attached fresh CSV is generated by the extracted alpha. Rows are grouped in the table above. The original ZIP already includes packaged logs, traces and the replay sample, so it remains unchanged.

### Public references

- [GitHub run ID and attempt semantics](https://docs.github.com/en/actions/reference/workflows-and-actions/variables), [rerun SHA/ref behavior](https://docs.github.com/en/actions/how-tos/manage-workflow-runs/re-run-workflows-and-jobs), and [documented artifact fields](https://docs.github.com/en/rest/actions/artifacts#list-workflow-run-artifacts).
