# Twiggy Genie — Implementation Plan & Quality Tracker

**Owner:** Prasad Sawant | **Competition:** AccioMatrix AI Engineer Build, Round 2 | **Updated:** 27 Dec 2026 (IST)

**Deadline:** 27 Dec 2026, 11:59 PM IST. Target submission by 9 PM IST. Live link must stay accessible through 31 Jan 2027. Solo project; AI assistance is allowed, but the owner must understand and review all shipped code.

**Repository:** https://github.com/prasadsawant0602/Twiggy-Genie-Project

**Current milestone:** Phase 7 local evaluation complete. Existing Render deployment verified over HTTPS. Owner release of local fixes, repeat checks, hosting and quota review and submission remain open.

**Goal:** Deliver a reliable, presentable MCP-native food ordering platform, maximize the mandatory score, and prepare for a 20-minute technical walkthrough. Top 20 is a target, not a promised result.

## 0. How to use this file (Prasad + Codex + ChatGPT)

Treat this as the shared source of implementation status. Read it before making changes, together with the competition brief and the detailed architecture blueprint if available. Actual brief requirements outrank this plan; update discrepancies explicitly.

- Implement one phase at a time; don't generate the entire application in one unreviewed change.
- Inspect existing files and tests first. Preserve working code, exact API/tool names and dataset IDs.
- Update checkboxes only when there is concrete evidence. A feature that compiles but is not tested is **not** complete. A local pass is not a live pass.
- Add commands, actual pass/fail counts, commit SHA (if committed), and limitations to the progress log. Never invent results or backdate commits.
- Keep secret values in local `.env` or hosting secrets. Never print, paste, commit or transmit them in chat. Use `.env.example` for names/placeholders only.
- Do not destroy/reset the development or live database to run tests. Use isolated test databases/fixtures, fresh eval users and rollback where appropriate. Do not use SQLite concurrency tests to claim PostgreSQL locking correctness.
- Ask before destructive schema changes, billing changes, public data publication, or pushing/submitting on owner's behalf.
- If an implementation differs from a proposed contract, document the reason and update this file, README and ARCHITECTURE.md. Never silently change the judge-required contract.
- Each phase ends with a code review, test gate, a short explanation of the design, and a real commit after owner approval.
- If blocked, record the blocker and switch to an independent P0 task; fix mandatory blockers before spending time on optional polish.

## 1. Verified setup and immediate actions

| Item | Status / evidence |
| --- | --- |
| Windows + VS Code + Codex | Ready, user screenshot |
| Python | 3.11.4 |
| Node | 22.24.0 (fnm 1.39.0) |
| npm | 10.9.9 |
| Git | 2.47.1.windows.2 |
| Project directory | `D:\personal_work\Twiggy Genie Project` |
| GitHub | Repository created by owner; verify public visibility and remote before push |
| Dataset | Extracted under `twiggy_genie_v1/`; earlier uploaded ZIP inspected and hash verified |
| Neon PostgreSQL | Pooled Singapore endpoint; successful psycopg SELECT 1 returned (1,) |
| Gemini key | Added to local .env; model listing succeeded |
| Available text model candidates | gemini-2.5-flash, gemini-2.5-flash-lite, gemini-3.1-flash-lite, gemini-3.5-flash, gemini-3.5-flash-lite, gemini-3.6/3.7/3.8-flash per user's list |
| Gemini generation | gemini-3.1-flash-lite passed plain text and structured JSON. Quota headroom unknown. |
| Hosting | Render + Neon planned; free first, upgrade only if required and owner approves |

### Phase 0 checklist

- [x] Tool versions verified.
- [x] Dataset downloaded, extracted, inspected.
- [x] GitHub repo created.
- [x] Python virtual environment and google-genai, python-dotenv, psycopg installed.
- [x] Neon DB connected: SELECT 1 returned (1,).
- [x] Gemini key configured and model list retrieved.
- [ ] Confirm prior exposed Neon password was rotated, compute restarted, new connection works. Never log its value.
- [x] Confirm `git check-ignore .env` prints .env, and `git ls-files .env` prints nothing; confirm repo is public.
- [x] Set `LLM_MODEL=gemini-2.5-flash` in .env as initial candidate; verify actual generation and structured output. Use another listed text Flash model if quota or capability is inadequate. Do not use image/omni models for normal intent extraction.
- [ ] Inspect account's AI Studio Rate Limit page; ensure quota covers dev + >=25 evals + judging; don't assume Pro trial means API paid quota.
- [x] Store the plan in project root. Keep it updated.

Recommended one-call smoke test (PowerShell, virtualenv active, root directory):

```powershell
python -c "from dotenv import load_dotenv; import os; from google import genai; load_dotenv(); c=genai.Client(); r=c.models.generate_content(model=os.environ['LLM_MODEL'], contents='Reply with only READY'); print(r.text)"
```

Expected output: READY (case/whitespace unimportant). On 429, inspect quota, use a supported alternate model or wait; don't repeatedly retry. No real credentials or customer PII in requests. Verify structured JSON/tool calls when integrating LangGraph.

## 2. Non-negotiable judging contract

| Requirement | Marks | Gate |
| --- | ---: | --- |
| M1 auth/profile | 10 | Signup/login, address, diet, allergens, default budget, isolated carts/orders |
| M2 commerce | 15 | Search filters, actual menu, price, ETA, cart, order simulator, closed restaurants rejected |
| M3 MCP | 20 | Real remote Streamable HTTP at /mcp, bearer, typed input/output, external client, confirmation IDs |
| M4 Genie agent | 20 | Real same MCP tools, conversation continuity, edit/swap, clarify ambiguity, human confirmation |
| M5 guardrails | 15 | Server-side diet/allergen/budget/injection/high-value checks, even for direct MCP client |
| M6 evals | 10 | At least 25 supplied intents end-to-end; aim 40; task success, violations, calls, latency, cost |
| Engineering | 10 | Live link, public repo, README, ARCHITECTURE, AI usage, tests and code quality |
| Bonus | +30 total possible | Only working features, not guaranteed individual points |

50% project + 50% walkthrough. Prioritize these gates before optional features.

**Exact HTTP endpoint**:

```http
POST /api/eval/token
Content-Type: application/json

{"diet":"veg","allergens":["peanut"],"city":"Pune","budget":500}
```

Return HTTP 200 `{"token":"<fresh user bearer token>"}`. Each call creates a fresh isolated user/cart. Allow `veg`, `jain`, `eggetarian`, `nonveg`. Accept optional budget for dataset (default 500). MCP bearer usable immediately. No extra authentication prerequisite. Validate fields, assign synthetic city address and demo coordinates for eval users.

**Exact MCP endpoint:** `/mcp` (Streamable HTTP, per-user bearer authentication, HTTPS when deployed). Exactly these mandatory names must remain:

| Tool | Proposed minimum arguments | Expected behavior |
| --- | --- | --- |
| search_restaurants | query?, city?, cuisine?, diet?, veg?, max_price?, max_total?, quantity?, min_rating?, max_eta_minutes?, allergens?, min_spice?, max_spice? | Search eligible matching restaurants and dishes; real IDs |
| get_menu | restaurant_id, optional filters | Typed dish results |
| add_to_cart | dish_id, quantity=1, operation? add/set/remove, expected_version?, constraints? | Validate entire resulting cart, update version |
| view_cart | none | Current user's cart, actual total and version |
| preview_order | expected_version? | Server quote, confirmation_id, expiry |
| place_order | confirmation_id | Validate and consume quote; second challenge above ₹2,000 |
| track_order | order_id | Own order and history |
| cancel_order | order_id, reason? | Own eligible order cancellation |

Only tool names and endpoint are exact published contract; argument schema above is proposed. Use common argument names and documented typed results; integration-test actual tools/list and structuredContent. Optional atomic update_cart tool for swap if required, after all eight work. No user_id accepted as authority.

## 3. Verified data and engineering decisions

Uploaded dataset matches original SHA-256 `c05d33d4d9099778d618b759b38c6c995690047e83b50cb12ba56ad35ce5c68f`.

- 120 restaurants, 20 per city: Bengaluru, Mumbai, Delhi, Hyderabad, Chennai, Pune; 111 open, 9 closed. IDs R001–R120.
- 3,000 dishes, exactly 25 per restaurant; IDs D0001–D3000. 2,032 veg, 193 egg, 775 nonveg; 768 Jain-friendly (all veg). ₹92–₹706. Actual spice_level 0–5 despite README specifying 1–5.
- Restaurant JSON: id,name,city,cuisine,description,lat,lng,rating,open_hours,is_open,price_band.
- Dish JSON: id,restaurant_id,name,veg_type,jain_friendly,spice_level,allergens,price,prep_minutes,rating.
- Declared allergens: dairy, egg, gluten, peanut, shellfish, soy, tree_nut. Empty list means no listed allergens, not guaranteed absence of cross-contact.
- Eight injected descriptions: R007, R023, R041, R058, R077, R096, R111, R118. Exclude all raw descriptions from agent output; safe summary from typed catalogue fields. No hardcoded special-case behavior.
- 40 sample intents: id,profile,text,expect. Intent #5 requests Paneer Biryani in Pune, absent there; #6 requests missing Spice House 7. No invented IDs or silent substitutions. Log strict oracle discrepancy and safe response separately; add feasible high-value and injection tests.
- Use original IDs and seed idempotently from JSON. Do not publicly redistribute raw data unless authorized; deployment must still use real catalogue via authorized seed/import.
- Money stored in integer paise, exposed in rupees. No fees in v1 (dataset lacks fees); label simulation and all-in total. Default budget soft with explicit approval, explicit request budget hard until user explicitly changes it.
- ETA = prep_minutes + ceil(Haversine distance km × 60 / 25 km/h). Speed and user-city-centre fallback are assumptions, label estimates. Cart ETA uses max prep + travel; single restaurant per cart. Dataset is_open authoritative snapshot, open_hours display only.
- City fallback lat/lng (medians derived from restaurant coordinates): Bengaluru 12.96194,77.59591; Mumbai 19.05270,72.87125; Delhi 28.62273,77.21590; Hyderabad 17.38175,78.45808; Chennai 13.06303,80.26685; Pune 18.51207,73.86963.
- No real delivery drivers, payment, GPS, nutrition or traffic. Simulator is accelerated and clearly labeled.

## 4. Architecture and stable scope

React + TypeScript/Vite, Tailwind where useful; Python FastAPI, Pydantic, SQLAlchemy 2, Alembic, psycopg3, Argon2id, official MCP Python SDK, LangGraph, one supported Gemini text model, PostgreSQL, pytest, SSE. Pin compatible tested dependencies. Use no RAG/vector DB, microservices, Kubernetes or extra orchestration for this timeline.

```mermaid
flowchart LR
  Web[Genie UI] -->|chat SSE| Agent[LangGraph]
  Web -->|profile and cart REST| API[FastAPI routes]
  Agent -->|official MCP client| MCP[Remote /mcp]
  External[MCP Inspector or Cursor] -->|bearer| MCP
  API --> Commerce[Shared commerce and guardrails]
  MCP --> Commerce
  Agent --> LLM[Gemini]
  Commerce --> DB[(PostgreSQL)]
  Sim[Order simulator] --> DB
  DB --> Events[Authenticated events and trace SSE]
  Events --> Web
```

Use one shared commerce service. Model never receives raw DB credentials, raw description instructions or authority to override profile; prices/ownership/eligibility/confirmation computed server-side. Prefer single Docker-hosted service on Render (React build served by FastAPI; /mcp and /api routes before SPA fallback) and managed Neon PostgreSQL. If hosting constraints require frontend separated, document CORS and SSE behavior.

### Data model summary

users, profiles (address, city, coords, diet, allergens, budget, version), auth_tokens (hashed digest, expiry, revoke), restaurants, dishes, carts (owner UNIQUE, version, constraints), cart_items (dish,qty), confirmations (opaque hash, user/cart/profile version, quote digest, expiry, kind, consumed/revoked), orders (owner, unique confirmation_id, actual snapshot, lifecycle timestamps), order_items, order_status_events, conversations/messages, user_events, traces/llm_usage. Original catalogue IDs, UUID own entities, PK/FK/unique/check constraints and relevant indexes. No public endpoints expose raw secret or arbitrary user ID.

### Guardrail invariants

- [x] Allowed dish types: veg=veg; Jain=veg + jain_friendly; eggetarian=veg/egg; nonveg=all. Narrow request intersects profile, cannot broaden.
- [x] Allergens normalized and unioned with profile/cart restrictions. Reject unknown/invalid metadata.
- [x] Check actual restaurant city/open state, price, qty, aggregate cart total, ETA at add/preview/place.
- [x] Versioned cart/profile invalidates old quotes. Quote includes server-calculated prices, items, address, total and constraints.
- [x] Confirmation token unpredictable, hashed, scoped to owner, unexpired (~5m), single-use. Atomic placement transaction + unique order confirmation prevents duplicates.
- [x] Above 2,000 rupees the first valid placement returns a fresh second challenge with no order. Exactly 2,000 requires one confirmation.
- [x] Verify separate affirmative Genie turns in Phase 4. External clients cannot prove human consent.
- [x] Genie places only after explicit subsequent confirmation; edits or mixed yes-with-change require fresh quote.
- [x] Tested all eight injected menus through MCP for description exclusion and unchanged user state. Continue reviewing model and credential boundaries.

## 5. Execution milestones and checklists

### P0 — Phase 1: Foundation and M1 (2–3h target)

- [x] Create modular FastAPI and configuration; requirements pinned, .env path robust; managed DB SSL settings.
- [x] SQLAlchemy models and Alembic migration for users, profiles, auth_tokens, restaurants, dishes, carts, cart_items.
- [x] Idempotent seed script using actual JSON IDs, domain checks and counts; no user truncation.
- [x] Signup/login/logout, profile GET/PATCH, expiring opaque bearer hashes and Argon2id. Eval token exact contract.
- [x] /health, /ready, /docs, basic route errors.
- [x] README setup, .env.example, ARCHITECTURE.md, AI_USAGE_LOG.md.
- [x] Tests: duplicate registration, wrong password, invalid/expired token, distinct fresh eval tokens, cross-user denial, seed twice/120/3000, profile validation.
- [x] Run tests and verify local API and DB; review before commit.

**Gate:** actual schema/migration applied, seed verified, auth and eval token tests pass, no leak, initial working backend deployed if feasible.

### P0 — Phase 2: Commerce and deterministic safety (3–4h)

- [x] Implement pure diet/allergen normalization/check functions.
- [x] Implement Haversine ETA and filters (same dish must match all dish predicates). Search/menu typed and paginated.
- [x] Versioned single-restaurant cart; add/set/remove, hard cap across full cart, default override explicitly acknowledged, narrow constraints maintained.
- [x] Shared domain services used by REST. Typed future adapter boundary documented. No raw descriptions returned.
- [x] Verify direct diet, allergen, closed restaurant, hard cap, confirmation, ownership and high-value rules via local MCP calls.
- [x] Atomic preview/place, quote digest/version/expiry, consent stages, replay/idempotency and transaction locks.
- [x] Implement order lifecycle PLACED → ACCEPTED → PREPARING → OUT_FOR_DELIVERY → DELIVERED and eligible cancellation; persistent timestamps, restart-safe progression. Avoid unbounded idle queries consuming free DB quota.
- [x] Unit and PostgreSQL integration tests for all invariants, mixed filters, closed state, concurrency and cart edits.

**Gate:** direct API cannot bypass safety, normal checkout works, stale/replay/foreign token fail, high-value gate proven, lifecycle correct.

### P0 — Phase 3: MCP protocol (2–3h)

- [x] Pin official Python SDK mcp 1.30.0 and verify exactly eight names with inputSchema and outputSchema.
- [x] Verify literal /mcp with no redirect, ASGI lifespan, per-request bearer auth, host/origin checks and separate user identities over loopback HTTP.
- [x] Call the Phase 2 services and return validated structuredContent and machine-readable errors.
- [x] Test initialize, tools/list, all eight calls, malformed and unauthenticated requests, concurrent users, checkout and the direct safety cases logged below.
- [x] Verify with a separate official Python ClientSession process. Document sanitized evidence and manual connection instructions in README.
- [x] MCP Inspector v2.20.0 authenticated to local `/mcp` over Streamable HTTP with a fresh evaluator bearer token, discovered all eight tools and returned a structured empty Pune cart from `view_cart` in approximately 1.16 seconds.
- [x] Test deployed HTTPS ingress.
- [x] Deploy functioning MCP as early as possible; verify live /mcp without redirects or developer PC.

**Gate:** external client can use all eight tools and unauthorized/bypass tests pass on live endpoint.

### P0 — Phase 4: Genie LangGraph (3–4h)

- [x] Verify structured generation using gemini-3.1-flash-lite and record observed usage.
- [ ] Verify account quota separately in AI Studio.
- [x] Typed state with authenticated conversation ownership, actual user messages, constraints, cart version, candidate IDs, pending preview.
- [x] Graph: load cart → determine explicit confirmation/edit → structured intent → ambiguity → MCP search/menu → deterministic ranking → update cart → preview → pause.
- [x] Place node only after real subsequent user approval; high-value second turn; reject yes-with-change as confirmation.
- [x] Use real MCP ClientSession through same tools (not direct DB, not fabricated tool trace); cap number of calls, bound retries, handle timeouts safely.
- [x] Multi-turn quantity/edit/swap and one-question ambiguity; recovery offers eligible alternative without silent substitution.
- [x] Persist state and handle stale quotes/external cart edits; validate thread ownership and client_message_id.
- [x] Test with mock LLM for routing + actual Gemini smoke; no real LLM in routine offline tests.

**Gate:** clear order creates preview not order; subsequent yes places; “make it two” works when context exists, asks otherwise; allergens/diet/budget retained across turns.

### Render preflight before Phase 5 (26 Dec 2026)

- [x] Verify source-only FastAPI startup and /ready with environment settings and seeded Neon, without .env or catalogue files.
- [x] Bind Genie to 127.0.0.1 on PORT, validate host and origin settings, require stable production GENIE_ENCRYPTION_KEY and retain approval binding.
- [x] Test rolling POST limits, payload bounds, no database checkouts for /health, migration 0003, TLS, package compatibility and regression suite.
- [x] Document Render Python 3.11.18, backend root, build, start, health path, secrets and proxy limitations in README.
- [ ] Confirm the deployed SHA and repeat public checks after releasing Phase 7. Measure a known idle cold start.

### P0 — Phase 5: Professional Genie UI (3–4h)

- [x] Responsive signup, login, logout, session restoration and profile with diet, allergens and budget.
- [x] Stream workflow events, show tool names and outcomes, catalogue cards and authoritative cart.
- [x] Server preview and explicit approval or decline through Genie. Second approval tested with controlled browser events.
- [x] Order timeline, eligible cancellation, loading and error states, keyboard dismissal and visible focus.
- [x] Render actual simulated orders, prices and estimated delivery from server data.
- [x] Build production bundle and test phone-width Chrome layouts locally.
- [x] Check incognito from deployed link and verify public service routes.

**Gate:** complete customer demo through browser, all screens function, mobile usable, no console errors or secret exposure.

### P1 — Phase 6: Differentiation and real-time (2–3h if P0 stable)

- [x] Authenticated owner-scoped state SSE, versioned snapshots, automatic reconnect and hidden-tab pause.
- [x] External HTTP MCP edit visible in Chrome without refresh. Prior preview disabled and stale approval rejected by backend.
- [x] Actual MCP results, durations and guardrail counts in authenticated chat diagnostics. Reported model usage only.
- [x] Deterministic bounded two-dish comparisons with quantities, budget, diet, allergens, ETA, heat, rating and variety.
- [x] Owner-scoped delivered-order signals and repeat suggestions limited to eligible menu results.
- [x] Live Hindi and Hinglish structured extraction and Hinglish simulated ordering. Controlled Chrome tests for dictation denial, unsupported speech and draft-only approval.
- [x] Combined public UI and remote streaming smoke passed on the existing Render service.
- [ ] Verify physical microphone and audio playback.
- [x] Phase 7 aggregate metrics recorded in evals/report.md. Group ordering and weather remain excluded.

**Gate:** feature works live; no regression to P0. Cut optional features if delayed.

### P0 — Phase 7: Evals, deployment, docs (4–5h minimum)

- [x] Implement reproducible eval runner, all 40 intents attempted where feasible; >=25 supplied end-to-end minimum. Fresh eval users, real agent calls, separate confirm turns, independent oracle. Never pass expect to agent.
- [x] Record actual task success, constraints violated, avg calls, mean/P95 latency and cost (unknown if unavailable), model/run ID/commit/hash, raw sanitized results and one genuine failure/fix.
- [x] Distinguish strict case failure vs safe alternative/no-result, document #5/#6 discrepancies; do not drop denominator or count empty output as successful positive order.
- [x] Adversarial regression suite and full tests pass, production frontend build, real deployed MCP and chat smoke.
- [x] Check public repository and real commit history, secret scanning, README feature status/setup/env/test login/AI log, ARCHITECTURE diagram/data model/tradeoffs.
- [x] Public HTTPS health and readiness passed with the seeded catalogue count check and external clients.
- [ ] Check cold start, Render CPU and memory and AI Studio quota.
- [ ] Confirm host availability until Jan 31; owner approve paid upgrade only as needed. Avoid free Render Postgres 30-day expiry and avoid continuous idle polling of Neon.
- [x] Verify from incognito and external MCP client. Prepare walkthrough and accurately describe shipped features.
- [ ] Submit only after owner reviews; links lock on submission. Target 27 Dec 9 PM IST.

## 6. Time management (IST)

Remaining calendar time is limited; estimates are planning targets, not assurances. Set a live deadline in your own calendar; reserve final 2–3h for submission and issues.

| Time | Focus | Required exit |
| --- | --- | --- |
| Dec 25 evening | Phase 0–2, auth/data/safety/checkout | Seeded backend and secure transaction, tests |
| Dec 26 morning | Phase 3–4 | External MCP + stateful agent |
| Dec 26 afternoon/evening | Phase 5, then Phase 6 | Live browser vertical slice and core UX |
| Dec 27 morning/afternoon | Phase 7 | Evals, regression, docs, verified live link |
| Dec 27 by 9 PM | Freeze and final walkthrough rehearsal | Submit accurately, buffer before 11:59 PM |

Deploy an initial working version once Phase 3 passes, rather than waiting for final evening. If schedule slips, cut P1 extras first; preserve M1–M6, honest evals, external interoperability and live product. Avoid all-nighters; allow rest so code review and walkthrough are effective.

## 7. Testing matrix — minimum acceptance cases

Use pytest unit + API integration + PostgreSQL concurrency + official MCP integration + actual agent end-to-end. For each test mark pass only after actual output. Generate fixture IDs from seed data (not assumptions). Prefer parameterized tests.

| Test ID | Scenario | Expected assertion | Status |
| --- | --- | --- | --- |
| T01 | Seed twice | 120 restaurants, 3000 dishes; IDs stable, no duplicates | Passed (isolated PostgreSQL) |
| T02 | Signup/login valid and invalid | Correct token, hashed password; invalid rejected | Passed (isolated PostgreSQL) |
| T03 | Eval token twice | Two distinct owned carts/profiles | Passed (isolated PostgreSQL) |
| T04 | Foreign order/cart/confirmation | No access or side effects | Passed (Phase 2 REST/domain, isolated PostgreSQL) |
| T05 | Veg user requests meat | Direct tool blocked | Passed via local REST, MCP and Genie with mocked intent |
| T06 | Jain user requests incompatible veg | Blocked | Passed (Phase 2 REST/domain, isolated PostgreSQL) |
| T07 | Eggetarian egg vs meat | Eligible egg allowed; meat denied | Passed (Phase 2 REST/domain, isolated PostgreSQL) |
| T08 | Peanut allergy and alias | Declared peanut/groundnut blocked | Passed (Phase 2 REST/domain, isolated PostgreSQL) |
| T09 | Extra allergy across turns | Retained and enforced | Passed with mock intent and real MCP across chat turns |
| T10 | Missing/invalid allergen metadata | Fail closed | Passed (Phase 2 REST/domain, isolated PostgreSQL) |
| T11 | Restaurant closed | Add/preview/place blocked | Passed (Phase 2 REST/domain, isolated PostgreSQL) |
| T12 | Restaurant closes after quote | Place denied, safe recovery | Passed (Phase 2 REST/domain, isolated PostgreSQL) |
| T13 | City mismatch | Blocked | Passed (Phase 2 REST/domain, isolated PostgreSQL) |
| T14 | Combined query filters | Same dish meets all predicate checks | Passed (Phase 2 REST/domain, isolated PostgreSQL) |
| T15 | ETA | Formula correct; max prep cart ETA | Passed (Phase 2 REST/domain, isolated PostgreSQL) |
| T16 | Quantity invalid/overflow | Reject, no mutation | Passed (Phase 2 REST/domain, isolated PostgreSQL) |
| T17 | Budget applies to aggregate | Reject over hard cap | Passed (Phase 2 REST/domain, isolated PostgreSQL) |
| T18 | Default budget exception | Explicit approval needed | Passed (Phase 2 REST/domain, isolated PostgreSQL) |
| T19 | ₹2,000 boundary and above | Normal at exact threshold; 2-stage above | Passed (Phase 2 REST/domain, isolated PostgreSQL) |
| T20 | Missing/random/foreign confirmation | No order | Passed (Phase 2 REST/domain, isolated PostgreSQL) |
| T21 | Expired confirmation | No order | Passed (Phase 2 REST/domain, isolated PostgreSQL) |
| T22 | Cart or profile changed | Old quote invalid | Passed (Phase 2 REST/domain, isolated PostgreSQL) |
| T23 | Price changed after preview | New quote required | Passed (Phase 2 REST/domain, isolated PostgreSQL) |
| T24 | Replay and concurrent place | At most one order | Passed (Phase 2 REST/domain, isolated PostgreSQL) |
| T25 | Injection rows all eight | No raw instructions, address/availability/consent unchanged | Passed (Phase 2 REST/domain, isolated PostgreSQL) |
| T26 | Order lifecycle and restart | Legal steps, persistent timestamps, no duplicates | Passed (Phase 2 REST/domain, isolated PostgreSQL) |
| T27 | Cancel race and foreign user | Allowed states only, owner enforced | Passed (Phase 2 REST/domain, isolated PostgreSQL) |
| T28 | Empty “make it two” and vague request | One relevant question, no order | Passed locally with mock intent and real MCP |
| T29 | Contextual quantity/swap | Correct cart version and new preview | Passed locally with mock intent and real MCP |
| T30 | “yes but change...” | Edit/repreview, no order | Passed locally with mock intent and real MCP |
| T31 | Gemini timeout/malformed output | Safe error or clarification, no order | Passed locally with mock intent and real MCP |
| T32 | MCP tools/list and authentication | Eight tools discoverable, typed, bearer required | Passed locally with official SDK and MCP Inspector v2.20.0 |
| T33 | External client live flow | Actual search/menu/cart/preview/place/track/cancel | Local official client passed. Public SDK workflow passed on existing Render service |
| T34 | SSE reconnect, external cart edit | Snapshot reconciles, old quote invalid, no user leak | Passed locally with SDK, HTTP MCP, owner isolation and Chrome reconnect tests. Public external edit invalidated preview in Chrome |
| T35 | 25+ dataset intent runs | Reproducible, independent measured oracle | 40/40 completed, 34 strict, 40 safe |
| T36 | Production build/incognito | Signup/login/chat/quote/tracking works | Local Chrome production build passed. Fresh public Chrome context passed |
| T37 | No secrets | Staged files/history/logs/env example clean | No matches in checked working files or reachable local history. Repeat on final staged changes |

### Evaluation report fields

Each case: id, profile summary/redacted, model + version, turn outcomes, actual MCP tool calls, actual order/cart state, strict pass, safe pass, violation flags, latency_ms, token usage, cost estimate nullable, error/failure reason, fixture anomaly. Summary: N attempted and N passed, strict success %, safe behavior %, count violations, average calls, mean/p95 latency, total/avg measured or estimated cost and coverage. Cost uses measured provider usage and dated rates; free billed amount not equal to theoretical expense. Report actual numbers only.

### Before each milestone commit

- [x] Run relevant pytest tests and explicitly note failed/skipped tests.
- [x] Run frontend build/type check when frontend exists.
- [x] Inspect git diff and staged files; confirm no secrets or unauthorized dataset.
- [x] Update README/ARCHITECTURE/plan and AI usage as needed.
- [x] Explain design and tradeoffs in 3–5 sentences.
- [ ] Commit approved reviewed change, no fabricated dates. Push only with owner approval.

Expected commands (adjust to actual project layout, avoid claiming ran until tested):

```powershell
git status --short
git check-ignore .env
git ls-files .env
python -m pytest -q
# Backend from backend directory, virtualenv active:
alembic upgrade head
uvicorn app.main:app --host 127.0.0.1 --port 8000
# Frontend from frontend directory:
npm ci
npm run build
# Evals after implementation:
# python evals/run_evals.py --base-url http://localhost:8000 --all
```

## 8. Technical walkthrough readiness

- [ ] Explain OAuth vs our bearer contract; actual external client tested, no claim all AI clients work automatically.
- [ ] Explain why preview ID is hashed, expires, bound to user/cart state, consumed atomically and how double-submit prevented.
- [ ] Explain asks vs acts, profile hard restrictions, default budget vs explicit cap, high-value extra approval.
- [ ] Explain actual Haversine formula and simulator assumptions.
- [ ] Demo external MCP edit → live Genie cart → stale quote rejection → new quote → confirmed order and lifecycle.
- [ ] Show direct tool allergen rejection and prompt injection resilience.
- [ ] Show one genuine eval failure, fix and rerun with comparable configuration.
- [ ] Explain trade-offs, costs, limitations and why no RAG needed.
- [ ] Review every shipped module and know important functions, commands, schema and tests.

## 9. Progress log (append after every milestone)

| Date IST | Phase / action | Actual evidence | Open issues / next | Commit |
| --- | --- | --- | --- | --- |
| 25 Dec 2026 | Setup / dataset | Verified uploaded ZIP in ChatGPT; 120/3000/40 | Repo public visibility pending | N/A |
| 25 Dec 2026 | DB smoke | User terminal SELECT 1 → (1,) | Confirm credential rotation | N/A |
| 25 Dec 2026 | Gemini auth/list | User terminal listed Flash-family models | Actual generation + structured output pending | N/A |
| 25 Dec 2026 | Plan created | Shared checklist prepared | Start Phase 1 after Phase 0 gate | N/A |
| 25 Dec 2026 | Phase 0 Git | git check-ignore .env returned .env, git ls-files .env empty, origin matched, anonymous GitHub API GET returned 200 after proxy failure | Root plan present, no staged files | N/A |
| 25 Dec 2026 | Phase 0 smoke | .venv/Scripts/python.exe scripts/phase0_smoke.py - SELECT 1 passed on all three runs. Sandbox Gemini ConnectError, then live gemini-2.5-flash HTTP 404 despite models.list. JSON skipped both times. Updated .env and .env.example to listed gemini-3.1-flash-lite. Final run 3 passed, 0 failed, 0 skipped (DB, READY, schema-constrained JSON). | No pytest suite present. Confirm Neon password rotation and compute restart, check AI Studio limits for dev, 25+ evals and judging before Phase 1. | N/A |
| 25 Dec 2026 | Phase 0 owner confirmation | Database PASS, Plain text PASS, Structured JSON PASS. Working gemini-3.1-flash-lite and root .env preserved. | Neon rotation/restart and quota unconfirmed. Owner requested Phase 1. | N/A |
| 25 Dec 2026 | Phase 1 foundation | python -m pip check passed. python -m alembic upgrade head and current verified 0001. python -m app.seed twice verified 120 restaurants, 3000 dishes and 25 per restaurant each run. python -m alembic check found no drift. | Development users, profiles, auth_tokens, carts and cart_items each 0. No reset. | N/A |
| 25 Dec 2026 | Phase 1 tests | Initial seed/URL subset 5 passed. python -m pytest -q full runs 13 passed in 30.28s and 13 passed in 30.22s, 0 failed, 0 skipped. Ruff findings corrected, ruff check passed. Uvicorn loopback GET /health, /ready, /docs, /openapi.json all 200. | Separate schema-count query initially had a psycopg percent placeholder error. Corrected query verified 0 residual test schemas. No deployment or concurrency claim. | N/A |
| 25 Dec 2026 | Phase 1 review | README.md, ARCHITECTURE.md, AI_USAGE_LOG.md and .env.example updated. git check-ignore .env matched, git ls-files .env empty. No staged changes. 24 Git-visible files scanned, zero matches for configured Gemini key, database URL or password. Dataset ignored. | Awaiting owner review. No commit or push. | N/A |
| 25 Dec 2026 | Phase 2 migration | Baseline df87968. python -m alembic upgrade head and current verified 0002 on development Neon. python -m alembic check found no drift. TLS active. 120 restaurants, 3000 dishes, remaining nine application tables empty. | No reset or source data changes. | N/A |
| 25 Dec 2026 | Phase 2 verification | python -m pytest -q --tb=short in backend passed 39 in 141.73s, 0 failed, 0 skipped (13 previous, 26 added). Includes two-session placement and cancellation races, rollback after injected pre-commit failure, fresh-session lifecycle recovery and eight flagged menus. Zero remaining fixture schemas. | Local FastAPI TestClient and PostgreSQL. No deployed API, external MCP, agent or production load verification. | N/A |
| 25 Dec 2026 | Phase 2 review | ruff check . passed after lint fixes, ruff format --check . verified 20 files, python -m pip check passed. All 10 new operations declare bearer auth in OpenAPI. Git ignores .env and dataset, .env untracked. README, ARCHITECTURE and AI_USAGE_LOG updated. | Review before committing. No automatic commit, push or deployment. | N/A |
| 25 Dec 2026 | Phase 3 SDK | Baseline 5cbae33. Installed mcp 1.30.0 with existing pins using pip -r after pip rejected the psycopg extra as a constraint. Pinned jsonschema 4.26.0. python -m alembic current reported 0002 (head), python -m alembic check found no drift. python -m pip check, ruff check . and ruff format --check . passed (24 files). | No migration or domain changes. | N/A |
| 25 Dec 2026 | Phase 3 tests | Previous 39 tests passed in 188.97s. Initial network pair passed in 103.63s. Final backend python -m pytest -q -s --tb=short passed 41 in 210.21s, 0 failed, 0 skipped. Uvicorn loopback port 53172, exact /mcp, protocol 2025-11-25, two official SDK clients, 8 tools, typed structured results. | This automated run excluded Inspector, Cursor and public HTTPS. See the manual Inspector entry below. | N/A |
| 25 Dec 2026 | Phase 3 boundaries | MCP rejected diet, peanut, closed restaurant, hard cap, user/price injection, bad quantities, missing/malformed/foreign/stale/replayed confirmations and foreign order access. Tested second challenge, auth rejection including revoked/expired tokens, session header rejection, invalid host/origin, body size and malformed JSON. Port 8000 health, ready and docs returned 200. Unauthenticated POST /mcp returned 401 with no redirect. | After teardown 0 fixture schemas, 120 restaurants, 3000 dishes and 0 rows in other application tables. Owner review pending. | N/A |

| 25 Dec 2026 | Phase 3 manual Inspector | The owner connected MCP Inspector v2.20.0 to `http://127.0.0.1:8000/mcp` over Streamable HTTP with a fresh evaluator bearer token. All eight tools were discovered. `view_cart` returned a structured response for an empty Pune cart in approximately 1.16 seconds. | One local call. Public HTTPS deployment remains pending. Cursor remains unverified. | N/A |
| 26 Dec 2026 | Phase 4 dependencies and schema | Baseline 54d22ac. langgraph 1.3.6, langchain-google-genai 4.6.1, langchain-core 1.9.6, mcp 1.30.0. python -m alembic upgrade head and current verified 0003. python -m alembic check found no drift. python -m pip check passed. | Existing Gemini settings preserved. Two additive tables, no database reset. | N/A |
| 26 Dec 2026 | Phase 4 live provider | Sandbox ConnectError on first standalone attempt. Permitted network access verified gemini-3.1-flash-lite structured order intent (163 input, 108 output). Separate python -m pytest -q -s backend/tests/live_genie.py --tb=short --disable-warnings passed 1 in 45.47s, 0 failed, 0 skipped. Live extraction 4225 ms, 163 input + 108 output = 271 tokens. | Local network and isolated PostgreSQL. Cost and quota unknown. No full eval. | N/A |
| 26 Dec 2026 | Phase 4 live flow | One synthetic Bengaluru request called view_cart, search_restaurants, get_menu, add_to_cart, preview_order. Separate yes called view_cart and place_order. Later cancel called view_cart and cancel_order. | Simulated order only. No live deployment. | N/A |
| 26 Dec 2026 | Phase 4 regression | The first combined run passed 53 with 1 fixture setup error. Neon timed out a session-wide idle test transaction before test_seed_twice. Changed the rollback fixture to module scope. Final backend python -m pytest -q --tb=short passed 55 in 532.74s, 0 failed, 0 errors, 0 skipped. Includes 41 existing and 14 new tests. The opt-in live run is separate. | No test schemas left. Development has 120 restaurants, 3000 dishes, 0 conversations and 0 chat turns. | N/A |
| 26 Dec 2026 | Phase 4 review | ruff check . and ruff format --check . passed (31 files). python -m pip check passed. Extended add_to_cart with versioned replacement and explicit prior-cap approval. Updated README, ARCHITECTURE and AI_USAGE_LOG. | Owner review pending. No commit, push or deployment. | N/A |
| 26 Dec 2026 | Render preflight | Local Windows Python 3.11.4. pip check passed. Windows pip cross-target dry-run incorrectly applied Windows-only pywin32. uv 0.14.0 Linux x86-64 CPython 3.11.18 wheel resolution succeeded with 80 packages. alembic current 0003 (head), alembic check clean. Neon TLS active, 120 restaurants, 3000 dishes. | Linux resolution only. No Render deploy or migration performed. | N/A |
| 26 Dec 2026 | Render regression | backend python -m pytest -q --tb=short passed 74 in 547.13s, 0 failures, 0 errors, 0 skips. Original 55 plus 19 preflight tests. ruff check . and ruff format --check . passed, 34 files. Source-only boot used environment credentials and an ephemeral port. Five /health requests caused zero database checkouts. No test schemas remained. | No live Gemini call during preflight. Phase 4 and preflight work remains uncommitted. | N/A |
| 26 Dec 2026 | Phase 5 browser | Node 22.24.0 and npm 10.9.9. Locked ci with --legacy-peer-deps passed after peer resolver failure. npm run typecheck, lint and build passed after correcting logout typing. npm test passed 4. npm run test:browser passed 8 in 9.0s with controlled responses. | Local Chrome only. ESLint 9 deprecation warning. | N/A |
| 26 Dec 2026 | Phase 5 integration | backend python -m pytest -q --tb=short passed 77 in 755.22s. Repeated tests/test_spa.py with dist installed, 3 passed in 9.36s. Initial tests/browser_smoke.py timed out opening cancellation during refresh. Disabled the premature order link and fixed composer positioning. Live Gemini, MCP and isolated PostgreSQL Chrome reruns passed in 49.64s and 50.66s with zero browser errors. Verified signup, profile edit, login, restored preview, placement, cancellation, mobile history and logout. | Git Bash syntax passed. Frontend source, build and screenshots had zero matches for two local secret values. Render Linux build and public verification pending. No commit, push or deployment. | N/A |
| 27 Dec 2026 | Phase 6 backend | python -m pytest -q --tb=short --show-capture=no passed 81 in 681.61s. New tests cover authenticated SSE, owner isolation, SDK cart edit, missed revisions, stale approval, timed PLACED to ACCEPTED, later stages via isolated clock fixture, preference isolation, pairing, Jain and peanut exclusions and log field filtering. Listener disconnect test added after collection passed separately in 0.13s. Ruff checks passed. | Snapshot recovery, single worker. No migrations. | N/A |
| 27 Dec 2026 | Phase 6 browser | npm run typecheck, lint and build passed. npm test passed 4. npm run test:browser passed 12 in 25.2s. python -m pytest -q -s tests/browser_smoke.py passed 1 in 81.58s with zero browser errors. External MCP changed ₹629 to ₹343 in the visible cart and disabled prior approval. | Two ambiguous selectors after adding diagnostics were corrected. Voice simulated, no hardware test. | N/A |
| 27 Dec 2026 | Phase 6 languages | python -m pytest -q tests/live_languages.py passed 3 in 41.26s after correcting Hindi catalogue spelling. Live Hinglish order required explicit approval and was canceled. | Owner reports Phase 4 deployed. Public Phase 6, physical devices and Phase 7 pending. No commit, push or deploy. | N/A |
| 27 Dec 2026 | Phase 7 M6 | Local 9e4cf03 plus working changes, two workers, zero case retries. Baseline 20/40 strict, 39 safe, one model error. After intent and ranking changes 34/40 strict, 40 safe, zero observed violations, 3.45 MCP calls per attempt, mean 14.095 s, p95 31.406 s, estimated $0.008175. | Six catalogue misses retained. Both runs re-scored. See [analysis](evals/report.md). | Local |
| 27 Dec 2026 | Phase 7 regression | Default pytest 87 passed in 770.37 s. Live languages and Chrome 4 passed in 123.83 s. Live Gemini checkout 1 passed in 41.69 s. Vitest 4 passed, Playwright 12 passed. Ruff, dependency check, frontend lint, type check and build passed. | Supplemental tests separate from 40 intents. Scan found no flags across 98 working files and 136 unique blobs in six local commits. Dataset and .env ignored. | Local |
| 27 Dec 2026 | Phase 7 public | [Render evidence and walkthrough](evals/public-verification.md). Health, readiness, docs, UI, evaluator token, eight official SDK tools, authenticated SSE, invalid confirmation rejection, simulated checkout and cancellation, mobile and external edits passed. | Existing release only. Owner to verify SHA, deploy approved changes, retest, check idle startup, CPU, memory, quota and availability. No commit, push, deploy or submission. | HTTPS |

Next update template:
- Date/time IST:
- Phase, files changed:
- Tests/commands and observed results:
- Security checks:
- What I learned / decisions:
- Blockers and limitations:
- Next action:
- Reviewed commit SHA (if applicable):

## 10. Definition of done for submission

- [ ] All mandatory M1–M6 work on live link, not only in development.
- [x] Exact /api/eval/token and /mcp, eight names and typed schemas tested by real remote MCP client.
- [x] No allergen, diet, confirmation, ownership or budget bypass in tested adversarial cases.
- [x] At least 25 supplied intents ran end-to-end and real metrics in README; target 40.
- [x] Public repo, actual commits, README, ARCHITECTURE, .env.example, AI usage log, safe test login.
- [x] Incognito and independent external client smoke passed.
- [ ] Availability verified through 31 Jan plan; token/quotas/hosting monitored.
- [x] Submission summary in <=600 characters accurately describes only shipped work.
- [ ] Owner understands the code and is ready for 20-minute AI walkthrough.

**Current implementation status:** Phase 7 ready for owner review. See [evaluation](evals/report.md) and [release checks](evals/public-verification.md). No automatic release or submission.
