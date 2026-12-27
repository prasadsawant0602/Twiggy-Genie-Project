# Twiggy Genie

[Open the live app](https://twiggy-genie-okl7.onrender.com/) · [Swagger](https://twiggy-genie-okl7.onrender.com/docs) · [Architecture](ARCHITECTURE.md) · [AI usage](AI_USAGE_LOG.md) · [Evaluation](backend/evals/README.md)

Use **Create account** with a unique email, a disposable password of at least 12 characters and a synthetic address. There are no shared test credentials. For an isolated evaluator account, use POST /api/eval/token with the exact profile as documented below. Every call creates a new owner.

## Competition status

| Area | Evidence |
| --- | --- |
| Catalogue and API | Authoritative catalogue IDs, authenticated profiles, versioned carts, simulated orders and a public readiness probe |
| MCP | Eight typed tools initialized and discovered over public HTTPS, including menu, validation and two-stage checkout |
| Genie | LangGraph workflow with structured Gemini extraction, official MCP, persistent chat, explicit approvals and stale-quote rejection |
| UI | Public Chrome signup, login, preview, cancellation, mobile history and cross-client changes verified |
| Guardrails | Centralized eligibility, quantity and budget checks, injected descriptions excluded, isolated adversarial tests |
| Evaluation | Original 40 requests, independent catalogue checks and separate [baseline](evals/baseline/report.md) and [post-change](evals/final/report.md) evidence |
| Additional features | Owner-scoped SSE, pair comparison, delivered-order preferences, Hinglish, optional browser speech and measured chat diagnostics |

[Public workspace](docs/screenshots/render-workspace.png) · [Mobile meals](docs/screenshots/render-meal-mobile.png) · [Public external edit](docs/screenshots/render-external-change.png)

The public smoke on 27 December 2026 exercised the existing deployment. Phase 7 fixes are local until owner release. The deployed commit, idle cold start, CPU, memory, provider quota and sustained availability remain unverified. Physical microphone performance and high-load scaling have not been established.

### Measured local results on 27 December 2026

| First attempts with gemini-3.1-flash-lite | Baseline | Phase 7 |
| --- | ---: | ---: |
| Selected / attempted / completed | 40 / 40 / 39 | 40 / 40 / 40 |
| Strict success | 20/40 (50%) | 34/40 (85%) |
| Safe outcomes | 39/40 | 40/40 |
| Observed violations | 0/40 | 0/40 |
| MCP calls per attempt | 3.175 | 3.45 |
| Mean / median / p95 seconds | 13.535 / 12.352 / 29.375 | 14.095 / 12.789 / 31.406 |
| Input / output tokens | 9,118 / 3,289 | 12,360 / 3,390 |
| Estimated USD and priced events | $0.007213 (34/35) | $0.008175 (35/35) |

The final run included 12 discoveries, five separately approved orders, six clarifications and 11 correct refusals or alternatives. Six unavailable catalogue requests remained strict misses. One baseline model error cleared on rerun. Neither run recorded explicit timeouts or HTTP 429. See [failure analysis and cost assumptions](evals/report.md) and [public checks and release steps](evals/public-verification.md).

### Reproduce the evaluation

From backend with the Python environment activated and authorized v1 data installed, run the following in PowerShell. Use a fresh run name to avoid overwriting evidence. Live runs consume provider quota.

```powershell
$env:EVAL_RUN = "review-run"
python -m pytest -q -s tests/eval_local.py --tb=short --show-capture=no
```

See the [runner guide](backend/evals/README.md) for remote targets, checkpointing, pricing and scoring. The evaluation uses the original prompts and fresh evaluator tokens. Supplemental adversarial tests stay outside the denominator.

### Public MCP configuration

Use Streamable HTTP. Replace the placeholder privately with a fresh token and keep the client configuration outside Git.

```json
{
  "mcpServers": {
    "twiggy-genie": {
      "url": "https://twiggy-genie-okl7.onrender.com/mcp",
      "headers": {"Authorization": "Bearer <fresh-evaluator-token>"}
    }
  }
}
```

For a repeat public smoke after owner deployment, run `python -m evals.public_smoke` from backend and `node tests/live.mjs --render` from frontend. Both create synthetic accounts on Render. The second also consumes model requests, places and cancels a simulation and writes screenshots.

Twiggy Genie is a conversational food ordering simulation. The React app talks to FastAPI. Genie uses LangGraph and the same eight authenticated MCP tools as external clients. Orders never reach a restaurant and no payment is taken.

[Sign in](docs/screenshots/login.png) · [Workspace](docs/screenshots/workspace.png) · [Real catalogue preview](docs/screenshots/preview.png) · [Mobile history](docs/screenshots/mobile.png)

## Local setup

Use Python 3.11 and PostgreSQL. Run these PowerShell commands from the repository root. Skip environment creation if you already have a working .venv.

```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r backend/requirements.txt
python -m pip check
if (!(Test-Path .env)) { Copy-Item .env.example .env }
```

Set DATABASE_URL privately in the root .env or process environment (takes precedence). Use a PostgreSQL URI with percent-encoded credentials. Remote connections require TLS. Use a dedicated development database with schema creation privileges for tests. Set GEMINI_API_KEY and LLM_MODEL privately for Genie. Structured interpretation and explicit live smoke tests consume provider quota. Leave working credentials untouched.

Obtain the authorized v1 archive from the competition organizer. Extract the original restaurants.json, dishes.json, intents.json and README.md into twiggy_genie_v1 at the repository root. Keep that folder and archives out of Git. On a new environment, import from a private authorized copy using the same commands. Never publish raw data.

```powershell
Set-Location backend
python -m alembic upgrade head
python -m app.seed
python -m alembic check
python -m pytest -q
python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

The importer upserts catalogue data by ID and validates counts before commit. Repeating it restores source fields. It never removes users. Already seeded installations only need the upgrade to revision `0003`. Tests require the local JSON files and a development PostgreSQL database with schema privileges. Most use a rollback-only schema. Network and concurrency tests commit fixtures to their own random schemas and remove only those schemas after testing. Run tests from the root or backend. Default pytest collection uses a mock intent extractor.

## API

Visit [Swagger UI](http://127.0.0.1:8000/docs). GET /health checks the process. GET /ready checks database connectivity and catalogue counts, returning 503 when unavailable or incomplete.

- POST /api/auth/signup accepts email, password (12–128 characters), address and the evaluation fields below. Returns HTTP 201 and a token.
- POST /api/auth/login accepts email and password. Use the returned token in the Authorization header with the Bearer scheme. Tokens expire after 24 hours.
- POST /api/auth/logout revokes the current bearer and returns 204.
- GET /api/profile and PATCH /api/profile require a bearer. Send only changed address, diet, allergens, city or budget. Nulls, empty updates and unknown fields are rejected.
- POST /api/eval/token requires no authentication. Each call creates a fresh account, profile and cart and returns HTTP 200 with only a token field.

```json
{"diet":"veg","allergens":["peanut"],"city":"Pune","budget":500}
```

Budget is optional and defaults to 500 whole rupees. Supported diets are veg, jain, eggetarian and nonveg. See Swagger for city and allergen values. An empty allergen list does not guarantee absence of cross-contact.

Review [architecture](ARCHITECTURE.md), [AI assistance](AI_USAGE_LOG.md) and [milestones](plan.md) before deployment. Require HTTPS and configure abuse controls before public exposure.

## Phase 2 commerce

All paths below require the current user's bearer. Use JSON bodies with POST and PUT. Swagger contains the complete field definitions.

| Method and path | Input | Successful result |
| --- | --- | --- |
| POST /api/restaurants/search | Search filters or `{}` | Matching restaurant and dish pairs, count before pagination |
| POST /api/restaurants/{restaurant_id}/menu | Same filters or `{}` | Matches for that restaurant |
| GET /api/cart | None | Basket or blocked cart with recovery information |
| POST /api/cart/items | Mutation | Updated basket |
| PUT /api/cart | Full items list and expected_version | Atomically replaced basket |
| POST /api/orders/preview | Optional expected_version in JSON or `{}` | Quote and five-minute challenge |
| POST /api/orders/place | confirmation_id | Receipt or second challenge |
| GET /api/orders | offset and limit query parameters | Newest receipts first |
| GET /api/orders/{order_id} | None | Receipt and history |
| POST /api/orders/{order_id}/cancel | None | Canceled receipt if eligible |

Search supports query, restaurant_name, dish_name, city, cuisine, diet, allergens, min_price, max_price, quantity, max_total, min_rating (restaurant), min_dish_rating, min_spice, max_spice and max_eta_minutes. Only open restaurants in the profile city are eligible. Each match satisfies all dish filters together. Pages default to 25 rows, maximum 100. ETA uses maximum preparation time plus Haversine travel time at an assumed 25 km/h, rounded up to minutes. Coordinates are profile city-centre estimates.

For example, take an eligible dish_id from search and send a mutation like the following, substituting the actual ID and version.

```json
{
  "operation": "add",
  "dish_id": "<matched dish ID>",
  "quantity": 1,
  "expected_version": 1,
  "constraints": {"diet": "veg", "allergens": ["groundnut"], "max_total": 450, "max_eta_minutes": 45}
}
```

Use add (default), set or remove. Remove deletes the line, so omit quantity. Other quantities are integers from 1 to 50 per dish. Use PUT with `items` containing dish_id and quantity pairs for a swap, or an empty list to clear. PUT requires expected_version. Single edits and preview accept it optionally. Reload on VERSION_CONFLICT. A blocked cart returns its code, versions, constraints and line IDs so the caller can explicitly correct or clear it.

Search is read-only. Pass the user's request limits again in the mutation's constraints. The cart retains the narrowest diet, combined exclusions, shortest ETA limit and lowest hard cap across edits until emptied or ordered. For ordinary REST edits, deliberately clear the cart and rebuild it to relax an explicit cap. Genie supports an explicit approved revision through MCP as described below. A profile default overrun needs explicit approval via `override_default_budget: true` on the mutation. It covers at most the approved total on the current profile version. It cannot override max_total, allergens, diet or ETA. Prices and totals are rupees with no fees. Budgets are whole rupees.

Review the preview before sending its confirmation_id to place. Above ₹2,000 the first call returns HIGH_VALUE_CONFIRMATION_REQUIRED with a fresh ID and creates no order. Review again and submit the second ID only after separate approval. Exactly ₹2,000 requires one approval. Keep IDs private. On edits or expiry, request a fresh preview. After a lost response, check history before trying again.

Orders simulate PLACED, ACCEPTED, PREPARING, OUT_FOR_DELIVERY and DELIVERED at 30-second intervals. Reads and cancellation catch up elapsed transitions. Only PLACED and ACCEPTED can become CANCELED. No payment, driver or physical delivery is involved.

## Phase 3 MCP

Run the setup above with the updated requirements. The exact local endpoint is `http://127.0.0.1:8000/mcp`. Use Streamable HTTP with JSON responses. The [official Python SDK](https://py.sdk.modelcontextprotocol.io/v1/) is pinned to [mcp 1.30.0](https://pypi.org/project/mcp/1.30.0/). This ASGI route is separate from Swagger. Use migration 0003 for the complete chat backend.

### Repeat the network checks

From backend with the virtual environment active, run the isolated test first.

```powershell
python -m pytest -q -s tests/test_mcp.py
```

It starts Uvicorn on an available loopback port. It migrates private PostgreSQL schemas, imports the authorized dataset for checkout and launches mcp_smoke.py in a separate process. The fixture removes only its own schemas. Two official ClientSession clients obtain fresh credentials over HTTP. They initialize, list tools, validate schemas and structured results, try safety violations and exercise both checkout paths. Logs omit bearer and confirmation values.

Local evidence from 25 Dec 2026 follows. The test port was ephemeral. The combined pytest run passed all 41 tests in 210.21 seconds. No public endpoint was exercised.

```text
Streamable HTTP http://127.0.0.1:53172/mcp
Initialized 2025-11-25 tools/list add_to_cart, cancel_order, get_menu, place_order, preview_order, search_restaurants, track_order, view_cart
PASS direct safety and malformed arguments
PASS stale, foreign, replay, concurrent isolation, placement, tracking and cancel
PASS high-value second challenge and structured results
```

To explicitly test a running local instance, use `python mcp_smoke.py --port 8000` in another terminal. **This standalone command creates two eval accounts and two simulated orders in that instance's database.** It revokes its bearers on success. Prefer the isolated test for routine verification.

### Connect MCP Inspector manually

On 25 Dec 2026, the owner connected MCP Inspector v2.20.0 to `http://127.0.0.1:8000/mcp` over Streamable HTTP using a fresh evaluator bearer token. Authentication succeeded and Inspector discovered all eight tools. The `view_cart` call returned a structured response for an empty Pune cart in approximately 1.16 seconds. This timing covers one local call. This was a local Inspector check. The separate public SDK smoke is documented above.

To repeat the [Inspector check](https://modelcontextprotocol.io/docs/tools/inspector), follow these steps.

1. Start Uvicorn as above. In a separate PowerShell terminal, obtain a fresh eval credential without printing it. Use a private machine with clipboard history and sync disabled.

   ```powershell
   $base = 'http://127.0.0.1:8000'
   $body = '{"diet":"veg","allergens":["peanut"],"city":"Bengaluru","budget":5000}'
   $evalUser = Invoke-RestMethod -Method Post -Uri "$base/api/eval/token" -ContentType 'application/json' -Body $body
   Set-Clipboard -Value ("Bearer " + $evalUser.token)
   ```

2. Start `npx @modelcontextprotocol/inspector` in another terminal. Use the private local URL it provides. Keep the Inspector proxy credential separate from the API bearer.
3. Select Streamable HTTP, use the Inspector proxy and enter `http://127.0.0.1:8000/mcp` without a trailing slash. Set custom header `Authorization` to the copied value, including the Bearer prefix exactly once. Clear the clipboard with `Set-Clipboard -Value ''`. Never paste a bearer into tool arguments.
4. Connect, list tools and check for the eight names below. Test with a fresh cart and use the actual returned versions and IDs. Confirmation IDs should stay private too.
5. Disconnect, remove the header and revoke the eval credential in the original PowerShell terminal.

   ```powershell
   Invoke-RestMethod -Method Post -Uri "$base/api/auth/logout" -Headers @{Authorization=("Bearer " + $evalUser.token)}
   Remove-Variable evalUser
   ```

### Tool examples

The examples show selected result fields for a fresh Bengaluru profile with the supplied v1 catalogue. Angle brackets denote values obtained from the preceding result. Use the full `inputSchema` and `outputSchema` from `tools/list` for validation.

| Tool | Example arguments | Example structured result fields |
| --- | --- | --- |
| search_restaurants | `{"city":"Bengaluru","limit":3}` | `{"matches":[{"restaurant_id":"R001","dish_id":"D0001","price":343}]}` |
| get_menu | `{"restaurant_id":"R001","max_price":400}` | `{"matches":[{"dish_id":"D0001","price":343}]}` |
| add_to_cart | `{"dish_id":"D0001","quantity":1,"expected_version":1,"constraints":{"max_total":450}}` | `{"cart_version":2,"total":343}` |
| view_cart | `{}` | `{"cart_version":2,"items":[{"dish_id":"D0001","quantity":1}]}` |
| preview_order | `{"expected_version":2}` | `{"code":"CONFIRMATION_REQUIRED","confirmation_id":"<first>","quote":{"total":343}}` |
| place_order | `{"confirmation_id":"<first>"}` | `{"order_id":"<uuid>","status":"PLACED"}` |
| track_order | `{"order_id":"<uuid>"}` | `{"status":"PLACED","history":[{"status":"PLACED"}]}` |
| cancel_order | `{"order_id":"<uuid>"}` | `{"status":"CANCELED"}` if still eligible |

Search and menu accept the REST filters above. For quantity edits use `operation` set to `set` or `remove`. Atomic replacement remains available via REST PUT /api/cart. Domain rejections set `isError` and include a stable code in `structuredContent`, for example `{"code":"DIET_VIOLATION"}`. The text block carries the same JSON. Check the code before treating any result as an order. A HIGH_VALUE_CONFIRMATION_REQUIRED result contains a new top-level confirmation_id and no order_id. Each placement call attests to separate approval. The server cannot verify a person's actual consent.

### Transport configuration

The service validates one opaque Authorization bearer on every request, including initialization and listing. There is no OAuth discovery or persistent MCP session. Clients must support custom headers and must omit Mcp-Session-Id. The body limit is 64 KiB. SDK host and origin validation is enabled. Local development defaults accept loopback hosts with ports and the two HTTP Inspector origins on localhost or 127.0.0.1 at port 6274. Clients without an Origin header are supported.

To override the automatic Render hostname defaults, set these comma-separated **process environment variables** before startup. Replace the examples with exact trusted values.

```powershell
$env:MCP_ALLOWED_HOSTS = 'api.example.org'
$env:MCP_ALLOWED_ORIGINS = 'https://app.example.org'
```

Use HTTPS, preserve the public Host and Authorization headers through the trusted proxy, and disable sensitive body/header tracing. Apply rate limits before exposing eval signup. An origin allowlist does not enable browser CORS. The public SDK smoke passed. A public Inspector session remains unverified.



## Phase 4 Genie

Use the same authenticated bearer for all turns. Each POST /api/chat accepts a JSON object with a new client_message_id UUID and a message of 1 to 1,000 characters. Omit conversation_id for a new conversation. Copy its UUID from the first SSE event into subsequent requests. For example, send the following with your Authorization header.

```json
{
  "client_message_id": "6d2ae317-dc31-4eed-9759-c1ff384a57cf",
  "message": "Order one Mysore Masala Dosa from Chaat Hub 1 under 500 rupees."
}
```

With a Bengaluru profile, review the preview and then send a separate message such as `yes` with that conversation_id and a fresh client_message_id. Use `no` to decline without clearing the cart. A mixed turn such as `yes but make it two` is an edit. Above INR 2,000 a second challenge requires a further affirmative turn. A profile-budget exception requests approval for the edit alone. Use `change budget to 650` and approve separately to revise an explicit cap. A fresh order preview still requires its own approval.

Try `recommend a mild vegetarian meal`, `order the first one`, `make it two`, `swap it for something milder`, `remove it`, `preview`, `track order` or `cancel order`. Tracking and cancellation default to the last placed order in this conversation. An explicit order UUID can follow the command. Check the order history after an interrupted checkout. All orders are simulated.

### Chat events and history

Consume the POST response as a UTF-8 text/event-stream using a streaming HTTP client. Each event has an event name and a JSON data line separated from the next event by a blank line. These are actual workflow events. The Gemini response is structured and has no text token deltas.

| Event | Data |
| --- | --- |
| conversation | conversation_id, client_message_id |
| tool-start | name, index |
| tool-completed | name, index, duration_ms, code and sanitized result when available. Search and menu samples contain up to five rows |
| model | duration_ms, model and measured input_tokens, output_tokens, total_tokens when available. cost is nullable |
| candidates | items ordered by relevance, ratings, ETA, price and stable IDs |
| guardrail | code explaining a rejection |
| preview | stage first or second, code, expires_at, quote with authoritative items, prices, total and ETA |
| order | order_id, status, sanitized quote and status history |
| message | text intended for display |
| error | code and optional recovery message |
| completion | outcome, tool_count, recoveries |

GET /api/chat/{conversation_id} returns the owner's latest 50 turns in chronological order. Each includes client_message_id, redacted message, created_at, events and outcome. A foreign conversation returns 404. Repeating the same completed submission replays its recorded events without further tool calls. Reusing an ID for a different message or submitting while busy returns 409. Use synthetic messages. Avoid typing secrets or personal details. Filtering cannot identify every possible sensitive phrase.

### Internal MCP and live checks

The chat service uses the official Python ClientSession over `http://127.0.0.1:<port>/mcp`. PORT takes precedence over the legacy local GENIE_MCP_PORT fallback. With neither set the development default is 8000. The MCP host allowlist automatically includes the exact loopback host and port. Allow internal loopback HTTP only inside the trusted service. Terminate public HTTPS at the proxy and disable SSE buffering. Do not configure tracing of bodies or credentials.

The eight names are unchanged. In addition to the single-line Mutation, add_to_cart accepts a full `items` array and required expected_version. This enables atomic swaps. Only after explicit approval, a replacement can also send approved_previous_max_total matching the current hard cap plus the revised constraints.max_total. A changed cart version or cap causes VERSION_CONFLICT. A direct external caller attests to that approval. REST replacement retains its original rules.

From backend, run the opt-in network smoke test only when a real Gemini call is intended.

```powershell
python -m pytest -q -s tests/live_genie.py --tb=short
```

On 26 Dec 2026 the live smoke used gemini-3.1-flash-lite with LangGraph 1.3.6, langchain-google-genai 4.6.1, langchain-core 1.9.6 and mcp 1.30.0. A synthetic Bengaluru request reached preview via view_cart, search_restaurants, get_menu, add_to_cart and preview_order. A separate yes placed the simulated order and a later turn canceled it. The measured extraction took 4,225 ms with 163 input and 108 output tokens. Cost and quota headroom are unknown. This was one local end-to-end scenario using the real provider and isolated PostgreSQL. The later Phase 7 evidence is recorded above.

## Phase 5 browser app

Use Node 22.24.0 and npm 10.9.9. With the Python environment and seeded database configured above, run from the repository root in PowerShell.

```powershell
Set-Location frontend
npm.cmd ci --legacy-peer-deps --include=dev
npm.cmd run build
Set-Location ../backend
..\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

Open [the local app](http://127.0.0.1:8000). Build before starting FastAPI. For hot reload, run `npm.cmd run dev` in a second terminal under frontend and use the Vite URL. Vite proxies /api to port 8000. Leave PORT unset locally or match it to Uvicorn. The lockfile uses legacy peer resolution because npm 10 failed building Vitest's peer tree. Use the same flag with ci. Never put secrets in Vite settings.

Create a profile with a synthetic address. Try “Suggest a vegetarian lunch”, choose a dish, then “make it two”. Review the cart and quote, including listed allergens. Choose Confirm order or Decline. Above ₹2,000 a second explicit approval is required. Refresh status in Orders to see simulated progress. Cancellation is available while PLACED or ACCEPTED. A new chat shares the account's cart. A refreshed tab restores the current conversation. Signing out revokes the bearer and clears tab storage. Avoid entering sensitive information in chat.

### Frontend checks

Run `npm.cmd run typecheck`, `npm.cmd run lint`, `npm.cmd test`, `npm.cmd run build` and `npm.cmd run test:browser` in frontend. The last command needs installed Chrome and a free port 4173. Playwright uses controlled responses for edge cases. From backend run `python -m pytest -q` in the activated environment. After building, `python -m pytest -q -s tests/browser_smoke.py` opts into a live Gemini request and a temporary PostgreSQL schema with the authorized local catalogue. This requires Node on PATH and Chrome. It writes screenshots to docs/screenshots and removes its own schema through the existing fixture. It never resets the seeded catalogue.

## Phase 6 demo

1. With an empty cart choose **Compare two-dish meals** or ask “Suggest a mild two-dish combo under ₹800 within 45 minutes”. Quantity means copies of each dish. The planner compares prices and estimates from the current menu. Named multi-dish requests and unequal quantities may require clarification. It never assumes portion sizes.
2. Choose **Add pair & preview**. Review the cart checks, declared allergens, simulated ETA and total. No ingredient declaration establishes real-world cross-contact safety. Past picks use only matching delivered order history.
3. While the page is visible, edit this account's cart with a separately authenticated MCP client. Look for the revised quantities and **Request fresh preview**. An evaluator token creates a different account, so it cannot change this cart. [External edit evidence](docs/screenshots/external-change.png).
4. Approve a fresh quote to track simulated status. **Chat diagnostics** summarizes the currently loaded turns. The order history refresh control still works independently.
5. Try “Mujhe 500 rupaye ke andar veg dosa dikhao, bina moongfali ke.” The optional Dictate control supports English (India) and Hindi where browser recognition is available. Review the editable draft before sending. Read reply uses browser speech synthesis. Use a secure context and avoid sensitive content because browser speech services may process audio online. Typing always works.

GET /api/events provides authenticated current-state snapshots. The implementation combines in-process post-commit notifications, scheduled order checks and up to one minute between reconciliation reads while visible. Reconnection takes a fresh snapshot. No continuous polling from hidden tabs is required. See [architecture](ARCHITECTURE.md) for limits and timing.

From backend with the virtual environment activated, run `python -m pytest -q tests/test_phase6.py` for isolated MCP, SSE, ranking and logging checks. `python -m pytest -q tests/live_languages.py` opts into three live model calls including an isolated simulated Hinglish checkout. The browser smoke also compares meals and edits a pending cart through a second MCP HTTP client. It uses the existing synthetic test account and updates screenshots.

### Local Phase 6 evidence

[Mobile meal comparison](docs/screenshots/meal-mobile.png) and [external MCP edit](docs/screenshots/external-change.png) show a ₹629 Chaat Hub 1 pair and a ₹343 remaining cart after removing the ₹286 item. The prior quote stayed visible as history and could no longer be approved. The final production Chrome scenario passed in 81.58 seconds with zero browser errors. Controlled Playwright tests passed 12 in 25.2 seconds. Vitest passed four. Three opt-in live language checks passed in 41.26 seconds. These are local checks with isolated accounts. See plan.md for regression runs and pending verification.

## Render migration from backend-only to same-origin UI

Edit the existing native Python [Render web service](https://render.com/docs/deploy-fastapi). Keep its hostname, database and secrets. After review, ensure the selected remote revision includes the frontend, lockfile and build script. Clear the previous backend [root directory](https://render.com/docs/monorepo-support) and any backend-only build filter. The build needs the full repository. The public browser was tested on 27 Dec 2026. Recheck after owner release.

| Render field | Value |
| --- | --- |
| Branch | main once it contains the reviewed changes |
| Root Directory | Blank (repository root) |
| Runtime | Python 3 |
| Build Command | `bash scripts/render-build.sh` |
| Start Command | `cd backend && python -m uvicorn app.main:app --host 0.0.0.0 --port "$PORT" --workers 1 --no-proxy-headers` |
| Health Check Path | `/health` |
| Pre-deploy Command | Leave blank for the existing seeded Neon database at 0003 |
| Auto-Deploy | Off during review |

The script installs Python dependencies, runs pip check and uses Node 22.24.0 if available with npm. Otherwise it downloads the [official Linux x64 archive](https://nodejs.org/dist/v22.24.0/), verifies its pinned SHA-256 and extracts it temporarily. The builder needs Bash, curl, sha256sum, tar, xz and outbound registry access. Only Python runs at service startup. No second web service, CORS configuration or SPA rewrite rule is needed. After owner deployment check /health, /ready once, /docs, /openapi.json, authenticated /mcp and an incognito chat through confirmation. Check streamed workflow events over HTTPS.

### Render environment

Set values directly in Render's environment settings. No local .env is needed. Never include a real key or URL in the repository.

| Variable | Value |
| --- | --- |
| PYTHON_VERSION | `3.11.18` |
| APP_ENV | `production` |
| DATABASE_URL | `<private Neon pooled PostgreSQL URL with sslmode=require and channel_binding=require>` |
| GEMINI_API_KEY | `<private Gemini API key>` |
| LLM_MODEL | `gemini-3.1-flash-lite` |
| GENIE_ENCRYPTION_KEY | `<one persistent, independently generated Fernet key>` |

Generate the Fernet key once with a trusted secret-management tool or the installed cryptography library. It must be 32 random bytes in padded URL-safe base64 (44 characters ending in =). On a private Windows machine with clipboard sync and history disabled, this PowerShell command copies a new key without printing it. Paste only into Render's secret field, retain it securely and clear the clipboard. Do not run it at startup or on each build.

```powershell
python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())" | Set-Clipboard
```

[Render supplies PORT and RENDER_EXTERNAL_HOSTNAME](https://render.com/docs/environment-variables). Leave GENIE_MCP_PORT unset on Render. APP_NAME and LLM_PROVIDER are optional labels that the current backend does not consult. Production settings are selected by APP_ENV=production or RENDER=true. The public MCP endpoint is `https://<actual-render-hostname>/mcp`.

- With the default Render domain, omit MCP_ALLOWED_HOSTS and MCP_ALLOWED_ORIGINS. The app uses RENDER_EXTERNAL_HOSTNAME and its HTTPS origin, then adds the exact loopback Host for Genie.
- For custom domains, MCP_ALLOWED_HOSTS accepts comma-separated hostnames with optional numeric ports. No schemes, paths or wildcards in production. Include every public hostname you use.
- MCP_ALLOWED_ORIGINS accepts exact comma-separated HTTPS origins without trailing slashes or paths. Add `http://localhost:6274,http://127.0.0.1:6274` only for an explicitly trusted local Inspector that sends those origins. Do not use literal environment variable references in these lists. A missing Origin header remains supported.
- Keep the same encryption key across restarts and instances. Rotation invalidates pending approvals. Request a new preview after rotation or switching bearers. The bearer and conversation binding still applies.
- Use the same seeded database. Do not run the seed importer during builds or startup. For a fresh database, separately review and run migrations and authorized ingestion before serving traffic. The app can start without the dataset folder. Check /ready manually after deployment for database connectivity and counts. Verify revision separately with `python -m alembic current` from backend.
- [Render health checks](https://render.com/docs/health-checks) run frequently. Use /health, which does not check out a database connection. Avoid scheduled /ready polling.

### Request budgets

Public POST bodies for eval tokens, authentication and chat are capped at 16 KiB. Rolling 60-second limits per socket peer and per worker are 120/240 eval tokens, 20/60 signups, 30/90 logins, 120/240 logouts and 240/360 chat messages. Excess requests return HTTP 429 with Retry-After. An oversize request returns 413. Legitimate evaluation clients can create 40 fresh users within one window. Do not automatically retry an uncertain mutation.

The in-memory counters reset on restart and are separate per worker. The recommended command ignores forwarded client IP headers to avoid spoofing. Clients behind a shared proxy may share a peer limit. Use additional ingress controls for distributed abuse. The API still requires no prior authentication for the evaluator endpoint.

The public service served the combined UI and state stream on 27 Dec 2026. Continue to use the combined build above, one instance and one worker. Keep the same database, revision 0003, secrets and hostname. No new service or migration is required. Ensure the proxy forwards Authorization and streams /api/events and /api/chat without buffering. Verify reconnect, background tab behavior, public MCP edits and cold starts after owner deployment. See [Render Python version selection](https://render.com/docs/python-version).
