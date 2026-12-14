# AI connections and the local MCP consumer

UP accounts own the user's data. Connecting ChatGPT is optional and separate
from UP login. Manual planning, tracking and rule-based Rescue work without it.
The current contract has 70 operations: 62 existing operations plus seven local
AI operations and one scoped-token operation. Database schema remains 0005.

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
