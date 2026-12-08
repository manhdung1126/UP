# ADR 002 WeekPlan confirmation and Course Core

Date: 06/12/2026. Status: implemented for local verification; group/instructor review remains open. This record extends ADR-001 and does not claim its external approval.

WeekPlan import, accept and reject complete the 32-operation Course Core. Mock remains a labelled Monday fixture, not a weekly optimizer. No Timeline, Rescue, MCP, official provider or paid integration is included.

## Domain ownership and transaction

Planner owns Task/Event creation, Fitness owns planned WorkoutSession, and Nutrition owns PlannedMeal. Their scheduling read interfaces export numeric/time constraints rather than private titles. The orchestrator reads and writes through these services, uses one request session, and never calls a provider or commits inside a domain service.

Every scheduling writer locks PlanningContext before resource rows. Import validates the entire typed request before saving a draft; it does not change scheduling revision. Accept checks owner, resource ETag, lifecycle and context revision, then validates the selected combination against existing Event/planned workout/planned meal windows. An ongoing workout with unknown end blocks its remaining horizon. Adjacent intervals are valid. Task slots must fit estimates/deadlines and the plan's daily limit; workout duration must match the slot, selected workout days cannot exceed the goal, and meal duration is a positive integer number of minutes. Catalog items are rechecked. Unknown allergy data and unsupported dietary restrictions fail closed when selecting meals.

Accept creates Task + Event for a new task, only Event for an existing task, planned WorkoutSession with snapshot, or PlannedMeal with snapshot. It stores resource refs on the item, marks accepted, updates plan version/context revision, and increments user revision in the same transaction. It never creates WorkoutSet or MealLog. Partial accept can continue at the new plan ETag/revision; another scheduling writer makes the remaining draft stale. Reject only closes unaccepted items and preserves resources already created; it can close a stale draft.

## Replay and input limits

IdempotencyRecord is scoped by user + canonical POST path + key. The fingerprint includes the parsed typed body and If-Match. Exact replay returns the original response and ETag after authentication/ownership, before stale checks; another fingerprint with the same key returns 422. Context locking serializes competing confirmations, and a unique constraint protects replay records. Invalid selections fail atomically.

Keys contain 1–128 printable ASCII characters without spaces. Responses are retained for at least 24 hours. There is no automatic purge in this release; expiry marks eligibility for a future controlled cleanup. Keeping a record longer preserves replay. Accepted flags and resource lifecycle prevent duplicate acceptance independently of key retention.

JSON request bodies are limited to 256 KiB before parsing, including streamed bodies. Imports and selected IDs are bounded at 200 items, workout proposals at 50 exercises, and meals at 30 portions. API responses use private/no-store cache policy; the frontend is same-origin and does not enable cross-origin access. Rate limiting remains process-local for one worker. Scoped tokens/shared rate limiting are prerequisites for future MCP/multiple replicas.

## UTC and schema lifecycle

Application connections explicitly set PostgreSQL timezone UTC. Scheduling exports normalize timestamps to UTC as well. User-local day/week validation uses the user's IANA timezone. This avoids JSON changing offsets when records are read on a Mac-configured database.

Migration 0002 adds one table and item refs; existing data is retained. Downgrade refuses to drop confirmation data if replay records or accepted items exist. A code rollback can keep the additive 0002 schema; never downgrade a populated confirmation database to erase refs. Full down/up verification runs only on a dedicated `_test` database.

`app/compatibility.py` is an executable v1→hypothetical-v2 boundary adapter scenario. It preserves Event startAt/endAt storage while a candidate consumer uses timeRange, with round-trip and real-v1 consumer tests. No `/api/v2` API is published.

## Verification and limits

Commands and current evidence are in [the Core report](../reports/report-core.md). Tests use PostgreSQL, including rollback after the replay INSERT and two competing confirms. A short paced HTTP run is separated from the plan's longer performance protocol. Human review, final release approval, deployment on another machine and Docker execution are tracked separately from local test results.
