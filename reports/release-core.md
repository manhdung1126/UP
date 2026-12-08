# UP Course Core release candidate

Candidate version: 1.2.0-core. Prepared 06/12/2026 on `codex/core-delivery`; baseline HEAD before work: `bab7b26`. The candidate has 32 implemented REST operations under `/api/v1`, migration 0002, a complete WeekPlan draft/import/confirm/reject flow and frontend. Source and evidence are committed and pushed on the isolated delivery branch. This file prepares review and release; it is not a published tag.

## Presentation artifact

[UP-core.pptx](slides/UP-core.pptx) contains eight editable slides; [UP-core.pdf](slides/UP-core.pdf) is the corresponding rendered PDF. The actual PPTX was converted by LibreOffice on a Linux runner and all eight PDF pages were visually checked. [Render evidence](evidence/core/slides-render.json) records the workflow, source commit and file hashes. The outline is [UP-core-outline.txt](slides/UP-core-outline.txt); optional regeneration uses [build-core.py](slides/build-core.py) with python-pptx 1.0.2 in an isolated environment. This does not alter application dependencies.

## Review order

1. Common transaction, timezone and body-limit guards; Identity dependencies and pinned runtime.
2. Domain scheduling interfaces in planner/fitness/nutrition and WeekPlan lifecycle/replay.
3. Migration 0002, ownership, concurrency/failure tests and schema/response contract.
4. UI confirmation/retry/stale handling, Postman collection and local launchers.
5. Evidence and limitations in [report-core.md](report-core.md); ADR-001 and ADR-002 review.

Implementation commit: `c3744d5` (demo tooling, Core runtime/contract/UI, tests and evidence). Subsequent commits contain the presentation, rendering workflow and final handoff documentation. The branch is [codex/core-delivery](https://github.com/manhdung1126/UP/tree/codex/core-delivery). `.local-demo`, `.venv-up`, `.env`, credentials and `.DS_Store` stay excluded. Configured Git authorship is preserved; no individual group member is credited for work without actual contribution evidence.

## Reproduce on the Intel Mac

```sh
.venv-up/bin/python backend/demo/local.py start
.venv-up/bin/python backend/run_tests.py --local-demo
PYTHONPATH=backend .venv-up/bin/python backend/check_contract.py
npm exec --yes --package=newman@6.2.1 -- newman run reports/UP-core.postman_collection.json
```

The tests create/use `up_core_test`, never the persistent `up_week13_demo` database. The test fixture truncates its dedicated database before each case. Start/demo/database/stop buttons remain available in `backend/demo/`.

For UI regression, install Playwright locally as described in the demo README, then run:

```sh
UP_PLAYWRIGHT_PATH="$PWD/.local-demo/tools/node_modules/playwright" node backend/browser-check.cjs
```

The browser test registers a fresh demo user and exercises all four tabs; it does not use a personal Chrome profile. Actual responses and layout screenshots go to `reports/evidence/core/ui/`.

The browser check creates its private `.local-demo/` state directory when missing, including when Playwright and evidence are located outside the checkout. Saved test-account credentials stay in `.local-demo/core-ui-saved.json` with mode 0600; they are excluded from Git and CI artifacts. Backend CI now runs the same browser flows after Docker restart, verifies fresh-checkout state creation and uploads only screenshots and sanitized responses.

## Other machines and Compose

Use the root README's `.env` setup once, then `docker compose up --build -d`. Docker installs the reviewed lock file and runs migration/seed before serving one API worker. Preserve existing `.env` and the named volume. [Backend CI](https://github.com/manhdung1126/UP/actions/runs/47666198122) passed on a fresh Linux checkout of runtime commit `c3744d5`: lock installation, contract check, 67 PostgreSQL tests, Compose image build, HTTP confirmation/replay and persistence of five resources after both containers stop/start. [OpenAPI CI](https://github.com/manhdung1126/UP/actions/runs/47666198196) also passed. [cloud-ci.json](evidence/core/cloud-ci.json) preserves the results. No Docker VM was installed on this low-powered Mac.

`backend/check_deployment.py` can repeat the HTTP check with `--write-state /private/path/state.json`, then `--verify-state /private/path/state.json` after restart. This state contains test-account credentials: keep it private and delete it after use. CI uploads only sanitized before/after results and removes its temporary state and isolated volume. The runner proves Linux deployment; instructor-machine acceptance and ARM64 compatibility remain separate if those environments are required.

## Rollback and release

Before a real deployment, take and verify a PostgreSQL backup with tooling available on the deployment host. Migration 0002 is additive. Roll back application code while retaining 0002 if confirmation data exists; downgrade intentionally refuses to erase accepted refs or replay records. Empty-schema down/up and preservation of existing Task data are verified on the dedicated test DB. A backup restore on a deployment host is a separate operational check.

The executable Event compatibility scenario maps candidate v2 timeRange consumers to the real v1 API and can be disabled without changing v1 storage. It does not publish v2 or announce deprecation. A real v2 release needs a dated consumer notice, compatibility window and rollback plan.

After group/instructor review and deployment checks, merge through repository review policy and create a final release/tag. Record actual reviewers and each person's commit/PR contribution; module ownership alone does not prove contributions. Timeline/Rescue, extensions and integrations remain outside this candidate.
