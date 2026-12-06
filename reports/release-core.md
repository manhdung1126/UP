# UP Course Core release candidate

Candidate version: 1.2.0-core. Prepared 06/12/2026 on `codex/week13-slides`; baseline HEAD before work: `bab7b26`. The candidate has 32 implemented REST operations under `/api/v1`, migration 0002, a complete WeekPlan draft/import/confirm/reject flow and frontend. This file prepares review and release; it is not a published tag.

## Presentation artifact

[UP-core-outline.txt](slides/UP-core-outline.txt) contains eight slides of source content. PowerPoint export and layout QA remain pending because the mandated artifact-tool runtime is missing on this machine. No final Core PPTX is claimed.

## Review order

1. Common transaction, timezone and body-limit guards; Identity dependencies and pinned runtime.
2. Domain scheduling interfaces in planner/fitness/nutrition and WeekPlan lifecycle/replay.
3. Migration 0002, ownership, concurrency/failure tests and schema/response contract.
4. UI confirmation/retry/stale handling, Postman collection and local launchers.
5. Evidence and limitations in [report-core.md](report-core.md); ADR-001 and ADR-002 review.

Suggested commit groups: demo/local tooling; backend/domain/migration/tests; contract/frontend; evidence/docs. Include `backend/demo/` and evidence files explicitly. Exclude `.local-demo`, `.venv-up`, `.env`, credentials and `.DS_Store`; Git and Docker ignores cover them. No blanket `git add .` is needed.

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

## Other machines and Compose

Use the root README's `.env` setup once, then `docker compose up --build -d`. Docker installs the reviewed lock file and runs migration/seed before serving one API worker. Preserve existing `.env` and the named volume. The CI workflow uses PostgreSQL 17.7 and the same lock. Docker is not installed on the current Mac; this candidate's new Compose image and a fresh-machine run require verification on a Docker-capable machine before claiming that deployment passed.

## Rollback and release

Before a real deployment, take and verify a PostgreSQL backup with tooling available on the deployment host. Migration 0002 is additive. Roll back application code while retaining 0002 if confirmation data exists; downgrade intentionally refuses to erase accepted refs or replay records. Empty-schema down/up and preservation of existing Task data are verified on the dedicated test DB. A backup restore on a deployment host is a separate operational check.

The executable Event compatibility scenario maps candidate v2 timeRange consumers to the real v1 API and can be disabled without changing v1 storage. It does not publish v2 or announce deprecation. A real v2 release needs a dated consumer notice, compatibility window and rollback plan.

After group/instructor review and deployment checks, merge through repository review policy and create a final release/tag. Record actual reviewers and each person's commit/PR contribution; module ownership alone does not prove contributions. Timeline/Rescue, extensions and integrations remain outside this candidate.
