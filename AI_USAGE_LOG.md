# AI usage log

## 25 Dec 2026

Codex inspected the plan and workspace, prepared the Phase 0 smoke script and tested the working Flash Lite fallback. The owner confirmed the three passing smoke checks. Quota and Neon credential rotation remain unconfirmed.

For Phase 1, Codex implemented the backend, generated and reviewed the Alembic migration, ran it on the configured development PostgreSQL database, imported the authorized catalogue twice, and wrote and ran PostgreSQL integration tests. See plan.md for results. No model calls are part of the backend or pytest suite.

Owner review is pending, especially for authentication, schema constraints, dataset ingestion and test isolation. No automatic commit, push or deployment.


## Phase 2 on 25 Dec 2026

Codex read the owner request, plan, architecture, README and backend. It implemented deterministic commerce, typed REST routes, revision 0002, PostgreSQL tests and documentation. It applied the additive migration to development Neon and verified no schema drift. All 39 local tests passed in 141.73 seconds with zero failures or skips. Ruff checks passed after corrections.

The tests used isolated schemas, controlled copies of catalogue fields for edge cases and separate committed sessions for concurrency. The lifecycle test advanced the clock across fresh sessions. No real delivery, payment, hosted service test, MCP connection or LLM call was involved. Review the default budget approval scope, 50-unit line limit, five-minute challenges and 30-second simulated stages before committing. Phase 2 remains uncommitted.

## Phase 3 on 25 Dec 2026

Codex inspected the existing backend, official Python SDK v1 documentation and installed 1.30.0 implementation. It added the exact /mcp ASGI route, per-request authentication, eight typed service adapters and a separate official ClientSession smoke process. It reused the committed-schema test fixture for real HTTP integration tests and documented Inspector setup and production ingress requirements.

The combined local run passed 41 tests in 210.21 seconds with zero failures or skips. Ruff, pip check and Alembic drift checks passed. Tool discovery negotiated protocol 2025-11-25. Test fixtures left no user or order records in development. Inspector, Cursor and deployed HTTPS were not exercised. Owner review is pending. No LangGraph, UI, migration, deployment, automated commit or push was performed.

## Phase 4 on 26 Dec 2026

Codex added LangGraph routing, a LangChain Gemini structured extractor, an official loopback MCP client, authenticated chat streaming, conversation persistence, tests and documentation. It extended add_to_cart with versioned atomic replacement and an explicit previous-budget check while preserving the eight names and existing single-item input. It generated and applied the additive 0003 migration to the development PostgreSQL database.

Gemini received a synthetic food request and an extraction instruction. The configured gemini-3.1-flash-lite model returned an order intent. The independent extraction check and opt-in end-to-end smoke each reported 163 input and 108 output tokens. The end-to-end model call measured 4,225 ms. Its first turn reached a verified preview, a separate test message authorized placement, and a third canceled the simulation. The test used an isolated PostgreSQL schema. Cost and remaining quota were not verified.

The graph passes only redacted current text to the extractor. Workflow events carry measured tool metadata and sanitized results. LangSmith tracing is disabled for graph execution. The model cannot authorize an order. Confirmation IDs are sealed for the current owner, conversation and bearer. Review the approval wording, explicit budget-change semantics, interrupted-turn recovery, redaction limits and local-only MCP networking before deployment. No frontend, full intent eval, public deployment, commit or push was performed.

The first combined run had 53 passes and one Neon idle-transaction setup error. Codex shortened rollback fixture lifetime to one test module. The final default run passed all 55 tests in 532.74 seconds with zero failures, errors or skips. The opt-in live smoke passed separately in 45.47 seconds. The development catalogue retained 120 restaurants and 3,000 dishes and no fixture schemas remained.

## Render preflight on 26 Dec 2026

Codex reviewed the existing working tree and Render configuration. It added production settings validation, exact loopback port selection, stable server key material for pending approvals, bounded rolling request limits and tests. The local run passed 74 tests in 547.13 seconds. A subprocess started from application code alone with environment settings and a synthetic Gemini key, then verified health, seeded database readiness and MCP authentication rejection. No live model call, deployment, database reset, commit or push occurred. Linux dependencies were resolved with uv, and runtime tests used Windows Python 3.11.4. Review the production secret, allowlists and single-worker request budgets before release.

## Phase 5 on 26 Dec 2026

Codex reviewed the existing contracts and implemented the React client, owner-scoped conversation listing, FastAPI asset serving, Render build script, tests and documentation. Image generation produced the decorative meal photograph in frontend/src/feast.jpg. It does not represent an offered dish. The four screenshots in docs/screenshots are actual local Chrome captures.

Tests used controlled responses for edge cases and a separate live check with synthetic signup data, Gemini intent extraction, the official MCP client and an isolated seeded PostgreSQL schema. The initial live check exposed an order-link race during refresh. Two reruns passed after correction, including cancellation and mobile history. The final counts were 77 backend tests, four frontend unit tests, eight controlled Chrome tests and one opt-in live browser scenario. Public deployment and real-device review remain with the owner. No dataset changes, database reset, commit, push or deployment.

## Phase 6 on 27 Dec 2026

Codex inspected the existing plan, service, tests and browser code. It added authenticated state streaming, bounded catalogue pair ranking, delivered-order signals, cart checks, optional browser speech controls and allowlisted diagnostics. No repository AGENTS.md was found. The owner reports Phase 4 deployed successfully. Work here was local.

Live model checks used synthetic Hindi and Hinglish text. The first Hindi result retained the Devanagari dish name, which could not match English catalogue names. The search instruction now requests transliteration and keeps exact-name checks on explicit mutations. All three opt-in language cases subsequently passed in 41.26 seconds. The Hinglish scenario separately approved and canceled a simulation. Real microphone hardware and speech output were not tested.

The first mobile comparison highlighted two desserts. We added a transparent name-based variety penalty and a regression check. Adding chat diagnostics made two Playwright selectors ambiguous. Scoping assertions to the article and cart fixed the checks. The final Chrome run passed 12 controlled tests. The live smoke passed in 81.58 seconds with no browser errors. Its second HTTP client removed the ₹286 Medu Vada from a ₹629 preview. The browser reflected ₹343 and requested a fresh preview. Screenshots use synthetic user data and real local catalogue results.

No new service, migration, credentials, deployment, commit or push. Competition-wide evaluation remains separate.

## 27 December 2026 · Phase 7

Codex implemented an HTTP evaluation harness, an independent catalogue scorer, regression cases, public smoke checks, screenshots and documentation. It ran all 40 supplied requests twice with actual chat and MCP on isolated schemas. Gemini handled extraction where the graph called for it. Deterministic checks and documented human-review caveats govern the labels. The baseline informed changes to clarification, category handling and quantity-aware ranking. See [measurements](evals/report.md) for all misses, provider uncertainty and extra latency.

Codex also exercised the existing Render service with synthetic accounts, the official MCP SDK and Chrome. Simulated orders were canceled. The public build predates these local fixes. No dashboard or quota verification, release, Git commit, push or submission was performed. The owner retains review and release responsibility.
