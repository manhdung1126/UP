# AI connections and the local MCP consumer

## Guided weekly planner and server fallback

The weekly planner now follows **Nhu cầu → Duyệt lịch → Hoàn tất**. The review
screen opens a weekly shift table on phones and a daily hourly view on desktop.
Both use the UP account timezone. Tap a column heading to see that day by hour.
The table highlights proposals with a star. Selection survives day
changes; the final confirmation accepts the selected items across the week via
the existing ETag/idempotent confirmation endpoint. Generating never creates
actual sets, meal logs or scheduled resources.

The composer starts with the week, busy schedule and request. Optional limits
and provider settings are grouped under **Tùy chọn thêm**. Clicking the generate
button authorizes sharing the request and necessary calendar context with the
provider named beside it. Photo sharing has its own explicit action.

The **Đã lưu** tab offers deletion with a confirmation. Authenticated
`DELETE /week-plans/{id}` requires the current ETag, checks ownership and
atomically deletes the plan and its proposal items. Previously accepted tasks,
workouts and meals remain available in the calendar. Deletion does not bump the
calendar revision because it changes no calendar activity.

**Schedule photos.** The authenticated `POST /ai/schedule-image` endpoint
requires a separate `shareImage: true` action. The browser resizes and encodes
one JPEG at a time. Only the configured Google Gemini endpoint receives the
photo. UP does not store it or send it to the text fallback. The user reviews
the extracted weekday and time ranges, can combine screenshots or enter
hours manually, and applies them as `plan.goals.busySlots` in account time
(Monday = 1, Sunday = 7). The draft stores the reviewed constraints. Generation,
editing and acceptance check conflicts. Named and typed slots become proposed calendar events, created only after confirmation.

**Running.** The AI receives a reduced running catalog and must preserve the
requested count, duration and local time preference. The server validates those
constraints and conflicts before saving its draft. An unfinished workout blocks
time through the current local day or its estimated end, whichever is later.
This projection leaves the workout open.

The web composer separates availability, its confirmation, the request, and AI
draft review. The first screen loads the chosen week's existing timeline and
accepts images, manual intervals, or CSV. Importing a file does not submit a plan:
users review the busy periods, confirm them, and then enter their request. Changing
the week requires confirming availability again. Provider details stay under
advanced settings rather than occupying the main composer.

CSV import runs locally and shares only the reviewed busy slots. The downloadable
`/schedule-template.csv` uses `Thứ,Bắt đầu,Kết thúc,Tên lịch,Loại lịch`. ISO `weekday`
is Monday=1; numeric values in a Vietnamese `Thứ` column follow Thứ 2=Monday.
Date-based exports use `date`/`Ngày` (YYYY-MM-DD or DD/MM/YYYY) and are filtered to
the selected week. UTF-8 BOM, comma/semicolon/tab separators and quoted fields are
supported. Invalid intervals, missing columns and oversized imports leave the
previous schedule intact. Files are limited to 128 KB and 80 intervals in the week.

The default `provider: automatic` on `POST /ai/week-plans` tries every configured
general-purpose Gemini model in order, then Groq, then OpenRouter.
The default order prioritizes latency: 3.5 Flash-Lite, 3.1 Flash-Lite, 3.5 Flash,
3 Flash Preview, Hydrogen, then Neon. The same order applies to timetable image
extraction and weekly planning. Carbon, Pro and other heavier routes are excluded
from the defaults. The complete ordered list lives in `app/gemini_models.py`.
This is a routing preference, not a benchmark ranking across all tasks.
Availability depends on the API key and its quotas.
For image extraction the model copies the visible weekday label; the server maps
Vietnamese/English labels to Monday=1 through Sunday=7, avoiding the common
mistake of interpreting "Thứ 2" as weekday 2.
All results go through the same catalog, calendar and
request validation. One repair call is allowed across the chain. Exhaustion
returns 503 and never creates a template or synthetic draft.

The web composer uses `POST /ai/week-plan-requests` (202). Migration **0006**
persists the request, session family, attempts, next retry time and result in
PostgreSQL. The server worker claims due jobs with a lease calculated from the
entire configured model chain, one repair and network/commit overhead (at least
four minutes), and retries
at most six times with increasing delays, respecting provider cooldowns. It
prepares fresh calendar context for every attempt. A restart recovers expired
leases. The UI restores pending/ready requests through the authenticated list
endpoint after reload. GET by ID reports queued, running, ready, failed or cancelled.
DELETE cancels pending work or dismisses a finished result. Only the owner can
read or cancel a request. Cancellation and successful draft creation serialize
under the same calendar/job locks, so cancelled work cannot save a later draft.
A ready result and its draft are stored atomically. Calendar activities require
separate user confirmation. Exhausted requests remain available for an explicit
retry. The Compose deployment runs one worker thread per API process.

Configure the server, keeping secrets in the private `.env`:

```dotenv
UP_LLM_API_KEY=<Gemini API key>
UP_LLM_BASE_URL=https://generativelanguage.googleapis.com/v1beta/openai
# Empty selects the six fast-first Gemini models. Override with an ordered CSV.
UP_LLM_MODEL=
UP_LLM_TIMEOUT_SECONDS=15
UP_GROQ_API_KEY=<independent Groq API key>
UP_GROQ_MODEL=openai/gpt-oss-20b
UP_GROQ_TIMEOUT_SECONDS=25
UP_OPENROUTER_API_KEY=<OpenRouter API key>
UP_OPENROUTER_MODEL=openrouter/free
UP_OPENROUTER_TIMEOUT_SECONDS=30
```

Compose passes these settings to the backend; recreate the API container after
changing them (`docker compose up -d --force-recreate api`). Never add keys to
frontend code. Model availability, account quotas and billing are controlled by
each provider; automatic routing only uses these configured credentials.
Each model is tried sequentially and stops the chain only after a valid plan.
HTTP 429/503, network timeouts, unsupported models and invalid output advance to
the next model. Transport failures cool down only the failing model, respecting
bounded Retry-After; unsupported models cool down for five minutes. Subsequent
requests skip cooling models and restore their original priority after expiry.
Gemini uses low reasoning effort to reduce latency. The timeout settings bound
HTTP inactivity and the response elapsed-time check; these are not a strict
end-to-end wall-clock deadline. Image reading also falls through the Gemini list.
The catalog and configuration follow Google's [model documentation](https://aistudio.google.com/docs/models)
and [OpenAI compatibility guide](https://aistudio.google.com/docs/openai).
Groq's endpoint and model selection follow its
[OpenAI compatibility guide](https://console.groq.com/docs/openai) and
[model catalog](https://console.groq.com/docs/models).

The consent control covers Gemini, Groq and OpenRouter before sharing the allowlisted
planning context. The response identifies the source (`api-key`, `groq` or
`openrouter`) and configured model. The UI explains fallback without asking users to
choose a model. Existing explicit `chatgpt` and `api-key` API modes retain their
behavior; the ChatGPT connector is available under advanced AI settings.

Automatic requests include the public exercise and food names, equipment, muscle
groups, portion energy and local class times. Per-request codes such as E1 and F1
map back to the corresponding catalog UUID before validation. Private food names,
event titles and task titles stay out of this context.

The request validator recognizes explicit Vietnamese class, running and gym
constraints. It verifies provider output against the requested count, duration,
weekday and time. It never supplies a template when providers fail.

Offline verification:

```sh
PYTHONPATH=backend python -m pytest backend/unit_tests -q
node --test frontend/weekplan-timeline.test.cjs
PYTHONPATH=backend python backend/check_contract.py
```

On Windows use `python -X utf8` for Python commands. The serial HTTP tests use a
dedicated in-memory SQLite adapter and fake provider transports; they do not
replace the PostgreSQL locking/concurrency suite in CI. Real inference requires
configured eligible accounts. The local ChatGPT credential vault remains Unix
only; it no longer prevents API-key/template mode from importing on Windows.

UP accounts own the user's data. Connecting ChatGPT is optional and separate
from UP login. Manual planning, tracking and rule-based Rescue work without it.
The current contract has 70 operations: 62 existing operations plus seven local
AI operations and one scoped-token operation. Database schema is 0006.

## Use ChatGPT in the native app

Start `backend/demo/01-start.command` and open **http://127.0.0.1:8000/**.
Sign into UP, open **Kế hoạch tuần**, then choose **Continue with ChatGPT**.
Complete the official OpenAI sign-in and consent screen, return to UP, and check
the selected account/model. If the browser blocks the window, use the displayed
sign-in link. **Cập nhật kết nối** can refresh the connection/model list.

Choose the week's Monday and goals in the ordinary planning form, enter a
Vietnamese request in the AI form, and explicitly approve sharing the stated
context. Generate a draft, review/edit its items, then confirm selected items or
all items. Generating does not create actual workout sets or meal logs, or change
scheduled resources. The existing confirmation path retains ownership checks,
ETag, context revision, transactions and idempotency.

Use **Tài khoản đã kết nối** to select, reconnect or disconnect a saved
registration. Open **Quản lý hạn mức ChatGPT** to manage provider usage. UP never
switches to an API-key billing path, another profile or another provider after
an error. A valid identity login without the plan-use scope keeps generation
disabled. Limits and provider eligibility remain controlled by OpenAI.

## Supported deployment and protocol

This implements the official public-client
[Sign in with ChatGPT open-source flow](https://developers.openai.com/siwc/token-sharing-open-source/sign-in).
Eligible ChatGPT plans and allowed local/personal runtimes are described in the
[official quickstart](https://developers.openai.com/siwc/quickstart). Hosted shared
web deployment requires a separately supported/approved integration; enabling
the local feature flag is not approval for that deployment.

Native startup enables `UP_AI_LOCAL=1`, sets `UP_AI_ORIGIN` to the exact loopback
origin and stores credentials under `.local-demo/chatgpt/`. The supported origin
uses `127.0.0.1`, not `localhost`; OAuth callbacks must use the same scheme, host
and path, with the exact selected port retained for each attempt. Docker leaves
the local integration disabled. Its ordinary features and BYOAI export/import
remain available.

First connection uses dynamic public-client registration, a stable opaque host
UUID, random state/nonce and S256 PKCE. Returning connections reuse the issued
client ID. The backend verifies RS256 ID-token signature against OpenAI JWKS,
issuer, audience, expiry and nonce; the same selected identity is required on
reconnection. Granted scopes, not callback query claims, determine plan use.
Tokens remain in protected local files (directory 700, files 600, atomic writes),
separate for each UP user and registration. Refresh is serialized with a process
lock and a file lock; replacement tokens are saved together. Terminal refresh
errors clear unusable tokens while preserving the registration for sign-in.

Sign-out attempts official session revocation, then clears local credentials.
If remote revocation fails, UP reports that explicitly and links to ChatGPT
settings. Signing out of UP clears the browser's account display and stops OAuth
polling; a saved ChatGPT connection can be reused after the same UP user logs in.
UP never receives the ChatGPT password. Access/refresh tokens never enter browser
storage, the application database, backup archives, telemetry or public evidence.
Protect the private vault separately from DB backup; do not publish or casually
copy host identities/credentials between installations.

Inference uses account-specific model discovery and the public Responses API,
OAuth bearer credentials, `store:false`, `stream:true`, an input array and a
strict JSON schema derived from the import model. It omits fields unsupported by
the [plan-use route](https://developers.openai.com/siwc/token-sharing-open-source/preview-limitations),
including `max_output_tokens`, and requires `response.completed`. Bounded stream
bytes, read timeouts, an elapsed-time check and one generation per user constrain
local work; these are not a monetary spending cap. Set usage limits in ChatGPT.
There are no automatic inference retries or background inference jobs.
The `ai.response.completed` log event records only provider/model and reported
input/output token counts. It means provider completion, not accepted/scheduled
plan or a monetary billing record; validation can still reject the output.

Only the request explicitly entered in the AI form and the documented minimal
planning context are sent. Existing focus/notes and account email are excluded
from that context. Network I/O runs after releasing the planning lock. A changed
context/session/selected profile causes the result to be discarded. Output is
validated by existing domain validators before a draft is stored. Incomplete
streams, malformed output, unavailable models and quota failures leave tracking
and the manual plan workflow usable. Provider diagnostic bodies are not echoed.

## Local MCP consumer

The optional stdio server implements **MCP 2025-11-25** lifecycle and tools. It
negotiates that revision explicitly; it does not claim newer-protocol features.
It exposes exactly:

- `get_today_context`: the owner's one-day timeline and coverage flags;
- `get_schedule_conflicts`: conflicts and coverage from the same REST timeline;
- `create_rescue_proposal`: immutable preview using explicit opt-in flags.

There is no apply/accept/delete tool. Unknown tools and additional arguments are
rejected. Stored titles are data, not tool instructions. REST does all ownership
and domain validation; MCP has no database client or provider credentials.

After native UP startup, run:

```sh
.venv-up/bin/python backend/mcp_login.py
```

The CLI prompts for UP email/password (password hidden), obtains a separate
15-minute token restricted to `context:read` and `proposal:create`, and writes
`.local-demo/mcp-session.json` with mode 600. It does not save the password or the
full UP token. This is a separate UP login session; signing out of the browser
does not sign out another device/session. The scoped token expires after 15
minutes; remove only that expired private file and rerun the CLI to renew.

Configure your MCP client's stdio command with absolute paths:

```json
{
  "mcpServers": {
    "up-local": {
      "command": "/absolute/path/UP/.venv-up/bin/python",
      "args": ["/absolute/path/UP/backend/mcp_server.py"],
      "env": {"UP_MCP_TOKEN_FILE": "/absolute/path/UP/.local-demo/mcp-session.json"}
    }
  }
}
```

The server only connects to HTTP loopback, does not follow redirects, bounds
response bytes/time and never prints token values or request payloads. The token
has a separate audience and cannot mint another token, access arbitrary routes
or confirm a proposal. Expiry and family revocation are enforced by Core.
Confirm a successful preview in the UP UI. This is a local PoC, not remote MCP
OAuth/hosting. It starts only when explicitly launched by a client.

## Verification and remaining external acceptance

```sh
.venv-up/bin/python backend/run_tests.py --local-demo backend/tests/test_ai.py backend/tests/test_mcp.py -q
UP_PLAYWRIGHT_PATH=/path/to/playwright .venv-up/bin/python backend/check_ai_browser.py --local-demo --output .local-demo/ai-browser
```

Provider tests use an explicit offline fixture with RSA-signed ID tokens and a
Responses event stream. Browser tests cover connection, quota feedback, draft,
confirmation, disconnect, logout and 320px/390px layouts. The separate-process
MCP test initializes, lists and calls all three tools over real HTTP against a
temporary PostgreSQL database, including a two-domain Rescue preview. No fixture
switch is exposed by the production entrypoint. CI also runs existing Core,
Connected and everyday browser tests, contract checks and DB recovery.

Offline fixture success does not establish real-account eligibility, consent or
completed inference. A real user must complete OpenAI sign-in and an explicit
generation in the running native app before that account's live integration can
be marked accepted. No paid or user-plan inference is started by setup/tests.

## Fixed weekly schedule and requested activities

Busy intervals may include an optional title and calendarType (study, work,
rest or busy). They become proposal items for review, then actual Events on
acceptance. These fixed events do not create generic tasks or count toward
study limits. Existing events at the same interval are not imported twice.
Legacy intervals without calendarType remain availability constraints.

Automatic generation no longer fills unknown requests with generic weekly meals,
study blocks or workouts. Failed providers leave the original request in the durable retry queue.
Running requests send a reduced exercise catalog and omit the food catalog.

GET /week-schedules/{week_start} previews account-local scheduled counts and
returns the calendar revision as ETag. DELETE requires that revision and removes
one week's scheduled activities atomically. It soft-deletes events and unshared
unfinished linked tasks, removes planned workouts/meals, and preserves actual
workouts and meal logs. A calendar change invalidates the preview. Saved plans
are deleted independently using DELETE /week-plans/{id}.

Phone background push reminders are not implemented in this change.

The default OpenRouter route is `openrouter/free`, documented at
https://openrouter.ai/docs/guides/routing/routers/free-router. API keys remain
server-only. The queued request contains reviewed schedule intervals and user
instructions, without photo bytes or provider credentials.

OpenRouter uses a 4096-token completion cap and low reasoning effort, excluding
reasoning text from the response, to leave room for the final schedule JSON.
