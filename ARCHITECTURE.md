# Backend architecture through Phase 2

FastAPI routes in backend/app/auth.py validate Pydantic requests and share a synchronous SQLAlchemy session per request. The database module resolves the project root from its own path, normalizes PostgreSQL URLs to psycopg 3 and preserves stronger TLS settings. Disabling automatic prepared statements supports transaction pooling. Alembic owns schema creation. API startup never runs migrations or imports.

## Ownership and credentials

A UUID user owns one profile and one UUID cart. Unique constraints enforce that relationship. Registration inserts all three and a token in one transaction. Evaluation users have no email or password and receive a synthetic address. Registered users have a normalized email and an Argon2id password hash.

Each session uses 32 random bytes encoded as an opaque bearer. Only the SHA-256 digest, owner, expiry and revocation state persist. Profile routes derive ownership from that record. Updates lock the profile and increment its version. City changes refresh the catalogue-based demo coordinates. These coordinates approximate a city centre and do not geocode addresses.

## Catalogue and testing

Restaurants and dishes retain the organizer's IDs. The importer excludes descriptions, validates the full v1 ID sets, foreign keys, 25 dishes per restaurant and spice levels 0–5, then upserts both tables in one transaction. Prices and budgets use integer paise. Cart items have a composite cart and dish key.

API tests apply the migrations to a random schema with a transaction-local search path excluding public. Dependency overrides bind sessions to the same connection using savepoints. An outer rollback removes the schema and data. The concurrency fixture creates a separate UUID schema and commits synthetic records. Every transaction sets a local search path, including on pooled connection reuse. Independent sessions synchronize before placement and cancellation. Only this fixture's schema is removed in teardown.

## Shared service boundary

The REST adapter in routes.py calls commerce.py and orders.py. Future MCP adapters should use a fresh session per invocation, derive owner from authenticated context, validate inputs using contracts.py and return typed results. Do not accept client ownership, amount, status, safety decisions or expiry as authority. Mutating services commit success. Close the session on every exit to roll back failed work and release locks. Late cancellation persists elapsed transitions before returning a rejection.

| Planned tool | Shared service | Contract |
| --- | --- | --- |
| search_restaurants | commerce.search | Search → Results |
| get_menu | commerce.search with restaurant_id | Search → Results |
| add_to_cart | commerce.edit_cart | Mutation → Basket |
| view_cart | commerce.view_cart | No input → Basket or BlockedCart |
| preview_order | orders.preview_order | Version → Challenge |
| place_order | orders.place_order | Place → Receipt or Challenge |
| track_order | orders.orders with order_id | UUID → first Receipt |
| cancel_order | orders.orders with order_id and cancel=True | UUID → first Receipt |

Replacement provides atomic full-cart editing over REST. Domain errors use Rejected.code and HTTP status. Examples include DIET_VIOLATION, ALLERGEN_VIOLATION, CITY_MISMATCH, RESTAURANT_CLOSED, ETA_EXCEEDED, BUDGET_EXCEEDED, DEFAULT_BUDGET_OVERRIDE_REQUIRED, VERSION_CONFLICT, CONFIRMATION_INVALID, CONFIRMATION_STALE, CONFIRMATION_EXPIRED, CONFIRMATION_REVOKED and CONFIRMATION_USED. A second challenge is a successful response requiring further input. A bearer and confirmation ID cannot independently prove human consent. A future Genie must wait for separate affirmative user turns.

## Decisions and transactions

The pure rules module intersects diets in increasing order of permissiveness (Jain, veg, eggetarian, nonveg). Jain additionally requires the catalogue flag. Known aliases such as groundnut and peanut normalize before union. Unknown metadata blocks the dish. Discovery evaluates each restaurant–dish join row before pagination. Haversine distance uses a 6,371 km Earth radius and the profile city centre. ETA in minutes equals maximum prep plus ceil(distance_km × 60 / 25). Speed is an assumption. The dataset's is_open flag is authoritative.

Cart operations lock the owner profile, then its unique cart, then the owner's confirmation when placing. The cart lock serializes all line edits. Catalogue reads for validation take shared locks on restaurants and then dishes in ID order, rechecking membership. The service validates the entire proposed result before replacing lines and incrementing the version. Explicit limits only tighten while items remain. Profile or cart version changes invalidate outstanding quotes. Only an explicit default budget override can authorize exceeding the profile preference, capped by its approved amount and profile version.

Revision 0002 adds confirmations, orders, order_items and order_status_events. Preview stores a SHA-256 digest of a random 32-byte ID and a digest of canonical JSON covering server prices, names, quantities, address, city, ETA, versions, total and constraints. Place checks the locked owner's record and rebuilds that snapshot under current rules. PostgreSQL wall time after lock waits determines expiry. Above 200,000 paise the first ID is consumed and a distinct five-minute challenge is committed. Final consumption, unique order confirmation reference, order and line snapshots, PLACED event and cart clear commit together.

Tracking, history and cancellation lock only owned orders in stable placement-time and ID order. Each elapsed 30-second stage is persisted once using its scheduled time relative to placed_at. A composite order/status key prevents repeat events. CANCELED is terminal and only reachable before PREPARING. With no idle polling, stored status may lag until the next service read. This trades background immediacy for restart recovery and lower idle database usage.

