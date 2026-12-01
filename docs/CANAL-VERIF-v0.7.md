# CANAL-VERIF v0.7 — generic Streamlit verifier (candidate)

This channel is maintained exclusively in henjoug/projet-test-4. Other projects use its version-pinned reusable workflow but do not change its implementation or settings.

## Consumer-owned invocation

A consumer may create the following in **its own repository**, only after a cross-repository acceptance has been completed and the owner has authorized onboarding:

```yaml
name: Verify Streamlit via CANAL-VERIF
on:
  workflow_dispatch:
permissions:
  contents: read
jobs:
  verify:
    uses: henjoug/projet-test-4/.github/workflows/reusable-streamlit.yml@<VERIFIED_COMMIT_SHA>
    with:
      app_entry: app.py
      requirements_file: requirements.txt
      cloud_url: ''
      run_project_pytest: false
```

Replace the placeholder with a verified full commit SHA. Do not use `@main` in consumer workflows. The first checkout reads the caller repository; the second checkout fetches the channel code at `job.workflow_sha`. The channel returns GitHub Actions job statuses, durations and minimal text in the **caller** repository, not a private report store.

## Current controls and limitations

- Permissions `contents: read`; GitHub checkout credentials not persisted; no `secrets: inherit`.
- Path validation; optional HTTPS root hostname `*.streamlit.app` only; read-only browser smoke and no screenshots or uploaded artifacts.
- Executes the caller's dependencies and Streamlit code on a GitHub-hosted runner. **This is not a hardened security sandbox.** Only test synthetic or intentionally public apps. Do not pass real project secrets or confidential source.
- GitHub still retains workflow logs, statuses and job summaries in the caller's repository. Private data must never be sent to a public repository.
- Cloud URL browser smoke checks only initial rendering and visible Streamlit exceptions, not full feature acceptance.
- Tests/fixtures under `channel/fixtures/` exercise two **synthetic apps in independent jobs of the same central repository**. This does not demonstrate independent consumer repositories or their access controls.
- No publication of consumer deliverables, screenshots, or source artifacts in the central repository.

Local checks: `python -m unittest discover -s tests -v`.

**FEU VERT GENERAL : NON** until evidence of successful actual GitHub Actions executions, access/permissions review, and a cross-repository acceptance test with independent synthetic callers.
