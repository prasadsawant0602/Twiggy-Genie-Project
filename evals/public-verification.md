# Public verification · 27 Dec 2026 IST

Target [Twiggy Genie on Render](https://twiggy-genie-okl7.onrender.com/). These tests exercised the owner's existing deployment over public HTTPS. The service advertised API version 0.5.0 with the events route. That version does not identify the Git commit. Local Phase 7 work has not been published.

| Probe | Observed |
| --- | --- |
| GET /health | 200 in 0.396 s |
| GET /ready | 200 in 0.152 s, indicating the application's 120 restaurant and 3,000 dish count check passed |
| GET /docs | 200 in 0.398 s |
| GET / | 200 in 0.136 s |
| GET /openapi.json | 200 in 0.134 s |
| POST /api/eval/token | Fresh synthetic owner authorized |
| POST /mcp | Unauthenticated 401, authenticated initialization and tools/list passed |
| POST /api/chat | Unauthenticated 401, authenticated SSE included tool completion and terminal completion |
| GET /api/events | Unauthenticated 401, authenticated state snapshot and revised cart after external edit |
| POST /api/auth/logout | 204 |

The GET times are one observed sequence on a reused client. The first separate health probe took 0.42 seconds. No dormant instance was established. No cold-start latency is claimed.

## Independent MCP client

From backend, `python -m evals.public_smoke --approve-simulation` used the official Python SDK, Streamable HTTP and protocol 2025-11-25. Tool definitions and structured responses were schema checked. Exactly eight names were returned.

- search_restaurants
- get_menu
- add_to_cart
- view_cart
- preview_order
- place_order
- track_order
- cancel_order

The test rejected an invalid confirmation, added one D0001 to a new empty cart and observed the version change on the open event stream. It checked a ₹343 challenge and empty order history before explicit simulated approval, tracked the returned order, canceled it, checked the empty cart and revoked the token. A separate preview-only run also passed. No real restaurant or payment was involved.

## Chrome

From frontend, `node tests/live.mjs --render` passed in a fresh headless Chrome context with zero observed page or console errors. It created a synthetic account, edited the profile, signed out and back in, made a natural-language request, restored a preview after reload, explicitly approved it, verified cancellation and viewed history at 390 × 844. A separate stateless HTTP client removed a dish during a second pending quote. The browser received the change, removed the old confirmation control, exposed a fresh-preview action and showed cart checks in the mobile drawer. The test signed out. Public synthetic accounts and simulated history are retained by the app.

[Login](../docs/screenshots/render-login.png) · [Workspace](../docs/screenshots/render-workspace.png) · [Preview](../docs/screenshots/render-preview.png) · [History](../docs/screenshots/render-mobile.png) · [Meal comparison](../docs/screenshots/render-meal-mobile.png) · [External edit](../docs/screenshots/render-external-change.png)

## Submission draft

Twiggy Genie helps diners find meals that fit their diet, allergens, budget and delivery window.<br>
A Gemini and LangGraph assistant uses eight authenticated MCP tools to search menus, build a cart and request explicit approval for simulated orders.<br>
The React app streams tool activity and synchronizes cart changes and order tracking across clients.

## Suggested 20-minute walkthrough

- **0–4 minutes** — Sign up and inspect the profile. Show how bearer authentication scopes REST and MCP requests to the same owner. Explain the evaluator token contract and the absence of OAuth discovery.
- **4–8 minutes** — Follow a meal request through Gemini extraction, LangGraph routing and MCP tool events. Trace catalogue filters, Haversine ETA, pricing and quantity-aware ranking. Explain the bounded meal comparison.
- **8–13 minutes** — Preview, edit externally and watch SSE invalidate the quote. Refresh and confirm. Show the transactional cart version check, expiring confirmation digest, second approval above ₹2,000 and duplicate protection.
- **13–16 minutes** — Track and cancel a simulation. Show the direct allergen rejection tests and the eight real injected menus. Explain why case 6 alone proves nothing about injection.
- **16–20 minutes** — Compare case 22 before and after, six catalogue misses, usage coverage and latency. Discuss single-worker limits, provider quota, release checks and AI-assisted work.

## Release checks for the owner

1. Review the working tree and release only approved files. Confirm the ignored dataset, .env and generated dist stay outside the commit. Push the reviewed revision to the connected branch.
2. In the existing Render service use the repository root, `bash scripts/render-build.sh`, the README start command, one worker and /health. Preserve the working secrets, hostname and database. No seed or migration is required for these changes. Select the reviewed revision for deployment and verify its SHA in Render.
3. Repeat the two commands above. Confirm the public page works from an independent network and that both streams arrive incrementally. Repeat the first request after a known idle period if the instance sleeps.
4. Review CPU and memory graphs for that interval under Render Metrics, verify instance availability through 31 Jan 2027, and inspect the active model's RPM, TPM and daily limits in Google AI Studio. No dashboard credentials were available here. A successful model call cannot establish remaining quota.
5. Review the submission text, live and repository links and submit manually before the competition deadline.
