# Twiggy Genie

Phase 3 exposes eight authenticated MCP tools alongside the REST account, catalogue and simulated ordering API. Agent integration, UI and deployment are pending.

## Local setup

Use Python 3.11 and PostgreSQL. Run these PowerShell commands from the repository root. Skip environment creation if you already have a working .venv.

```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r backend/requirements.txt
python -m pip check
if (!(Test-Path .env)) { Copy-Item .env.example .env }
```

Set DATABASE_URL privately in the root .env or process environment (takes precedence). Use a PostgreSQL URI with percent-encoded credentials. Remote connections require TLS. Use a dedicated development database with schema creation privileges for tests. Gemini settings are only used by the optional live Phase 0 smoke script. It consumes quota. Leave working credentials untouched.

Obtain the authorized v1 archive from the competition organizer. Extract the original restaurants.json and dishes.json into twiggy_genie_v1 at the repository root. Keep that folder and archives out of Git. On a new environment, import from a private authorized copy using the same commands. Never publish raw data.

```powershell
Set-Location backend
python -m alembic upgrade head
python -m app.seed
python -m alembic check
python -m pytest -q
python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

The importer upserts catalogue data by ID and validates counts before commit. Repeating it restores source fields. It never removes users. Existing Phase 1 databases only need the upgrade to revision `0002`. Tests require the local JSON files and a development PostgreSQL database with schema privileges. Most use a rollback-only schema. The concurrency test commits fixtures to its own random schema and drops only that schema after both sessions finish. Run tests from the root or backend. No Gemini calls are made by pytest.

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

Search is read-only. Pass the user's request limits again in the mutation's constraints. The cart retains the narrowest diet, combined exclusions, shortest ETA limit and lowest hard cap across edits until emptied or ordered. To relax an explicit cap, deliberately clear the cart and rebuild it with the revised request. A profile default overrun needs explicit approval via `override_default_budget: true` on the mutation. It covers at most the approved total on the current profile version. It cannot override max_total, allergens, diet or ETA. Prices and totals are rupees with no fees. Budgets are whole rupees.

Review the preview before sending its confirmation_id to place. Above ₹2,000 the first call returns HIGH_VALUE_CONFIRMATION_REQUIRED with a fresh ID and creates no order. Review again and submit the second ID only after separate approval. Exactly ₹2,000 requires one approval. Keep IDs private. On edits or expiry, request a fresh preview. After a lost response, check history before trying again.

Orders simulate PLACED, ACCEPTED, PREPARING, OUT_FOR_DELIVERY and DELIVERED at 30-second intervals. Reads and cancellation catch up elapsed transitions. Only PLACED and ACCEPTED can become CANCELED. No payment, driver or physical delivery is involved.

## Phase 3 MCP

Run the setup above with the updated requirements. The exact local endpoint is `http://127.0.0.1:8000/mcp`. Use Streamable HTTP with JSON responses. The [official Python SDK](https://py.sdk.modelcontextprotocol.io/v1/) is pinned to [mcp 1.30.0](https://pypi.org/project/mcp/1.30.0/). This ASGI route is separate from Swagger. No schema upgrade beyond 0002 is required.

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

These [Inspector steps](https://modelcontextprotocol.io/docs/tools/inspector) are for manual verification. The automated client tests do not establish Inspector or Cursor compatibility.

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

The service validates one opaque Authorization bearer on every request, including initialization and listing. There is no OAuth discovery or persistent MCP session. Clients must support custom headers and must omit Mcp-Session-Id. The body limit is 64 KiB. SDK host and origin validation is enabled. Defaults accept loopback hosts with ports and the two HTTP Inspector origins on localhost or 127.0.0.1 at port 6274. Clients without an Origin header are supported.

Before deployment set these comma-separated **process environment variables** before startup. Replace the examples with exact trusted values.

```powershell
$env:MCP_ALLOWED_HOSTS = 'api.example.org'
$env:MCP_ALLOWED_ORIGINS = 'https://app.example.org'
```

Use HTTPS, preserve the public Host and Authorization headers through the trusted proxy, and disable sensitive body/header tracing. Apply rate limits before exposing eval signup. An origin allowlist does not enable browser CORS. Public HTTPS, proxy behavior and external Inspector compatibility still require live verification.

