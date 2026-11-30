# CI integration

Use GitHub Actions to produce artifacts for Nightshift. The runner already owns checkout and build permissions. The agent reads plain files and writes a job summary, SQLite report, and audit trace. It needs no webhook server or GitHub API credentials.

## Add triage to an existing workflow

Place the following steps after a normal test step named `test`. Configure the same repository-owned test command and dependency environment you trust in CI. Choose a unique path for baseline and rerun XML artifacts. Configure the checkout and business logic normally.

```yaml
- name: Run tests
  id: test
  shell: bash
  run: |
    set -o pipefail
    python -m pytest --junitxml=baseline.xml 2>&1 | tee build.log
- name: Recheck the failed suite once
  if: ${{ failure() && steps.test.outcome == 'failure' }}
  continue-on-error: true
  run: python -m pytest --junitxml=retry.xml
- name: Write Nightshift diagnosis
  if: ${{ always() && steps.test.outcome == 'failure' }}
  uses: YOUR_OWNER/YOUR_NIGHTSHIFT_REPOSITORY@YOUR_PINNED_COMMIT
  with:
    build-id: ${{ github.run_id }}-${{ github.run_attempt }}
    log: build.log
    junit: ${{ hashFiles('baseline.xml') && 'baseline.xml' || '' }}
    junit-retry: ${{ hashFiles('retry.xml') && 'retry.xml' || '' }}
```

The Bash pipeline captures `build.log` while preserving the test command's exit code. Missing JUnit files are omitted. Keep the CI job on the same checkout and dependency set for both attempts. A changed dependency set or a different selection of tests makes comparisons unreliable.

The composite action writes its report and trace under `$RUNNER_TEMP/nightshift`. The provided verification workflow uploads this directory using a pinned upstream artifact action. Retain only evidence you intend other users of the repository to access.

## Local verification workflow

`examples/ci_fixture.py` intentionally fails one real unittest. It writes a baseline JUnit artifact, and a separately launched retry regenerates the result. The harness confirms an assertion at the same location and compiles a separate syntax candidate. The provided GitHub YAML uses read-only repository permissions and an ephemeral runner.

The local tests exercise the same composite entry point and Markdown summary format. A run in GitHub requires a published repository with Actions enabled.
