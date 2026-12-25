# AI usage log

## 25 Dec 2026

Codex inspected the plan and workspace, prepared the Phase 0 smoke script and tested the working Flash Lite fallback. The owner confirmed the three passing smoke checks. Quota and Neon credential rotation remain unconfirmed.

For Phase 1, Codex implemented the backend, generated and reviewed the Alembic migration, ran it on the configured development PostgreSQL database, imported the authorized catalogue twice, and wrote and ran PostgreSQL integration tests. See plan.md for results. No model calls are part of the backend or pytest suite.

Owner review is pending, especially for authentication, schema constraints, dataset ingestion and test isolation. No automatic commit, push or deployment.


## Phase 2 on 25 Dec 2026

Codex read the owner request, plan, architecture, README and backend. It implemented deterministic commerce, typed REST routes, revision 0002, PostgreSQL tests and documentation. It applied the additive migration to development Neon and verified no schema drift. All 39 local tests passed in 141.73 seconds with zero failures or skips. Ruff checks passed after corrections.

The tests used isolated schemas, controlled copies of catalogue fields for edge cases and separate committed sessions for concurrency. The lifecycle test advanced the clock across fresh sessions. No real delivery, payment, hosted service test, MCP connection or LLM call was involved. Review the default budget approval scope, 50-unit line limit, five-minute challenges and 30-second simulated stages before committing. Phase 2 remains uncommitted.
