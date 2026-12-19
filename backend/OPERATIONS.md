# Run, recover and verify UP

The supported deployment uses one API worker and PostgreSQL 17.7. Core behavior
works without an AI account or provider. Start with the repository README for
native Mac or Docker installation; this file covers the added operational code.

## Code checks

```sh
.venv-up/bin/python -m pip install -r backend/test-requirements.lock
.venv-up/bin/python backend/run_tests.py --local-demo --coverage backend/tests -q
PYTHONPATH=backend .venv-up/bin/python backend/check_contract.py
```

Coverage includes branch execution in `backend/app`, with an 80% development
regression gate. Recovery and audit CLI integration checks run in the same test
suite but are not included in that app-only coverage percentage. Tests use a
separate `_test` database; recovery tests create and remove their own databases.
The test role needs `CREATEDB`, as in the native and isolated CI setups.

## HTTPS behind a reverse proxy or Cloudflare Tunnel

The proxy must preserve the public `Host` and send `X-Forwarded-Proto: https`.
Uvicorn only accepts forwarded headers from trusted peers. Compose maps
`UP_TRUSTED_PROXY_IPS` from `.env` to Uvicorn's `FORWARDED_ALLOW_IPS`; the default
trusts only `127.0.0.1`.

When the tunnel runs on the Docker host, the API may see the Docker bridge
gateway instead of loopback. Find that address with:

```sh
docker network inspect up-week13_default --format '{{(index .IPAM.Config 0).Gateway}}'
```

Add the actual proxy peer to `.env`, for example
`UP_TRUSTED_PROXY_IPS=127.0.0.1,172.19.0.1`, then apply it with
`docker compose up -d --no-deps api`. Use the address from your deployment;
do not copy the example blindly or trust `*`. Keep the API port restricted to
the proxy where possible. Check again if the Docker network is recreated.

Without this configuration, the HTTPS page's session refresh can return 403
because the backend compares its HTTP origin with the browser's HTTPS origin.
With it, an unauthenticated `POST /api/v1/auth/session` with the public HTTPS
`Origin` returns 401 (no session), while a different origin still returns 403.
After signing in, reloading should restore the session, and the refresh cookie
must have `Secure`, `HttpOnly`, and `SameSite=strict` attributes.

API responses use `Cache-Control: private, no-store, no-transform`. Keep
`no-transform` through the proxy: Cloudflare compression can otherwise change a
strong ETag such as `"1"` into `W/"1"`, making the next `If-Match` mutation fail
with 412 even when no data changed. Verify both the public GET and the subsequent
write, not just a loopback health check. Do not accept weak ETags on the backend
or bypass version validation to work around this. See
[Cloudflare ETag behavior](https://developers.cloudflare.com/cache/reference/etag-headers/).

## Backup and restore

```sh
PYTHONPATH=backend .venv-up/bin/python backend/recovery.py backup --local-demo \
  --archive .local-demo/backups/manual-20261214.upbackup.zip
PYTHONPATH=backend .venv-up/bin/python backend/recovery.py rehearse --local-demo \
  --archive .local-demo/backups/manual-20261214.upbackup.zip
```

Choose a new archive name each time. An archive and its `.sha256` sidecar are
created with mode 600; existing files are refused. Keep both privately. The
archive contains all users' data, password hashes and token records and is not
encrypted; do not add it to Git or public evidence. Arrange encryption and
retention in the storage system used for the deployment.

The app-specific format uses PostgreSQL binary COPY for all 20 domain tables
plus Alembic under **one repeatable-read, read-only snapshot**. Rehearsal checks
archive integrity before creating a random `_test` database, migrates that new
database, restores data, verifies schema/counts/binary hashes for every table,
then removes only that temporary database. It never restores over an existing
database. It requires matching release code/schema and PostgreSQL major version.
Cluster roles, external secrets, media and server configuration are outside this
app archive; preserve those separately. It is not a general-purpose `pg_dump`
replacement for other databases. Local rehearsal is limited to 256 MiB of
uncompressed data to keep the development machine responsive.

To retain a restored database for use:

```sh
PYTHONPATH=backend .venv-up/bin/python backend/recovery.py restore --local-demo \
  --archive .local-demo/backups/manual-20261214.upbackup.zip \
  --database up_recovered_20261214
```

Only a NEW `up_recovered_*` database is accepted. A failed restore is cleaned up;
a pre-existing database is never overwritten. All table hashes are checked
**before** the retained restore revokes old refresh-token records. This intentional
security change prevents a backup from resurrecting previously signed-out
sessions; fresh login is required. Diary, schedule and history rows are preserved.

For native promotion, add `"database": "up_recovered_20261214"` to the existing
private `.local-demo/config.json`, retaining its other fields, then restart via
`01-start.command`. `UP_DEMO_DATABASE` can temporarily override the selection.
Names are restricted to validated `up_*` identifiers. Changing back to the prior
database is a configuration rollback; the restore does not delete it. Keep a
backup before promotion and preserve the private configuration independently.

For Docker, the same CLI accepts `--compose-env .env` instead of `--local-demo`;
it connects through the loopback DB port in that file. After a successful
retained restore, set `UP_DB_NAME=up_recovered_20261214` in the private deployment
`.env` and recreate the API. The name selects an already-restored database;
changing `POSTGRES_DB` on an existing volume does not itself restore/create data.
The default remains `up`. Do not delete the volume during recovery.

## Request logging and monitoring

The supported ASGI entrypoint emits one JSON record per request with timestamp,
method, route **template**, status, handler duration and generated request ID.
Uvicorn's raw access log is disabled. Headers, tokens, bodies, query strings,
resource UUIDs and unknown path text are not serialized. 413 and 429 responses
also receive private/no-store, nosniff and request-ID headers. Unexpected faults
remain visible to the server error handler; client responses contain no stack.

Use `/healthz` for process liveness and `/ready` for database/schema readiness.
Watch readiness failures, 5xx and 429 counts, latency by route, disk space and
backup/rehearsal success. Keep logs private and apply rotation in the process
manager. Rate limits remain per-process; do not add replicas without a shared
limiter and a defined deployment workload.

## Short load and algorithm checks

```sh
PYTHONPATH=backend .venv-up/bin/python backend/load_check.py --local-demo \
  --seconds 5 --clients 1,3 --output .local-demo/load.json
PYTHONPATH=backend .venv-up/bin/python backend/benchmark_repair.py \
  --seconds 5 --output .local-demo/repair-audit.json
```

Run the commands sequentially. The HTTP check estimates 20-30 seconds including
setup, uses a disposable `_test` database and one API worker, and cleans up its
process/database. Each client owns separate resources. It measures four operations
and checks **each operation's** p95 against an explicit 1500 ms development budget,
with no unexpected errors. It uses one repetition and 0.2-second pacing; this is
not a production SLO or capacity measurement. Checkpoints are saved after each
case. Increase the workload only after estimating cost on a suitable machine.

The independent repair audit uses 48 deterministic seeded cases plus six edge
cases, two preferences, a 15-minute grid oracle over a two-hour horizon, then
three serial 5-second timing passes. It compares Selective, Full and Hybrid,
checks every returned option for hard-constraint validity and records misses or
suboptimal scores honestly. Grid optimality is limited to those fixtures. It is
not a reproduction of the historical 61/240-case benchmark or a continuous
optimality guarantee. No solver daemon or parallel solver workers are started.

### Extended load testing with Locust (optional, outside CI)

For multi-user staging/VPS capacity testing (`p50`/`p95`/`p99` over hundreds or
thousands of samples), run `backend/locustfile.py` against a disposable test
instance (never production data):

```sh
.venv-up/bin/locust -f backend/locustfile.py --headless \
  --host http://127.0.0.1:8000 -u 20 -r 5 -t 30s
```

Each virtual user registers and signs in with an isolated `@example.test`
account, accepts one mock three-domain plan, then runs weighted reads (`GET`
tasks, timeline, nutrition summary) and writes (`POST` tasks).

## VPS deployment checklist (Ubuntu + Docker + Reverse Proxy)

1. **Firewall (UFW):** allow only `22/tcp` (SSH key auth), `80/tcp`, and
   `443/tcp`; keep PostgreSQL (`5432`) and API (`8000`) loopback-only as in
   `compose.yaml`.
2. **Checkout release tag & private `.env` (mode `0600`):** set generated
   `UP_DB_PASSWORD`, `UP_JWT_SECRET`, and exact `UP_TRUSTED_PROXY_IPS` (for
   example `127.0.0.1` for host Nginx/Caddy or the Docker bridge gateway for
   host `cloudflared`; never `*`).
3. **Start & verify:** run `docker compose up --build -d` (both `db` and `api`
   use `restart: unless-stopped` and container healthchecks), verify
   `GET /ready` returns `200`, then run `backend/check_deployment.py`.
4. **Reverse proxy (Nginx/Caddy/Cloudflare):** enforce HTTPS (`TLS 1.2+`),
   forward `Host` and `X-Forwarded-Proto: https`, bypass cache on `/api/v1/*`,
   and preserve `Cache-Control: private, no-store, no-transform` so strong
   ETags are never weakened to `W/"1"`.
5. **Backups & alerts:** schedule daily `backend/recovery.py backup` +
   `rehearse` (mode `0600`, encrypted off-site copy) and monitor `/ready`,
   `5xx`, `429`, route `durationMs`, and `up_data` disk usage.
