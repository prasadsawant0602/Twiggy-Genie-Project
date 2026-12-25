# Backend architecture through Phase 3

FastAPI routes in backend/app/auth.py validate Pydantic requests and share a synchronous SQLAlchemy session per request. The database module resolves the project root from its own path, normalizes PostgreSQL URLs to psycopg 3 and preserves stronger TLS settings. Disabling automatic prepared statements supports transaction pooling. Alembic owns schema creation. API startup never runs migrations or imports.

## Ownership and credentials

A UUID user owns one profile and one UUID cart. Unique constraints enforce that relationship. Registration inserts all three and a token in one transaction. Evaluation users have no email or password and receive a synthetic address. Registered users have a normalized email and an Argon2id password hash.

Each session uses 32 random bytes encoded as an opaque bearer. Only the SHA-256 digest, owner, expiry and revocation state persist. Profile routes derive ownership from that record. Updates lock the profile and increment its version. City changes refresh the catalogue-based demo coordinates. These coordinates approximate a city centre and do not geocode addresses.

## Catalogue and testing

Restaurants and dishes retain the organizer's IDs. The importer excludes descriptions, validates the full v1 ID sets, foreign keys, 25 dishes per restaurant and spice levels 0–5, then upserts both tables in one transaction. Prices and budgets use integer paise. Cart items have a composite cart and dish key.

API tests apply the migrations to a random schema with a transaction-local search path excluding public. Dependency overrides bind sessions to the same connection using savepoints. An outer rollback removes the schema and data. The concurrency fixture creates a separate UUID schema and commits synthetic records. Every transaction sets a local search path, including on pooled connection reuse. Independent sessions synchronize before placement and cancellation. Only this fixture's schema is removed in teardown.

## Shared service boundary

The REST adapter in routes.py and MCP adapter in mcp_tools.py call commerce.py and orders.py. Both derive ownership from verified transport credentials and validate inputs using contracts.py. The server controls prices, ownership, status, eligibility and expiry. Mutating services commit success. Session closure rolls back failed work and releases locks. Late cancellation persists elapsed transitions before returning a rejection.

| MCP tool | Shared service | Contract |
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

## MCP transport and trust boundary

FastAPI registers a literal ASGI route at /mcp. Its lifespan creates a fresh official [low-level SDK server](https://py.sdk.modelcontextprotocol.io/v1/low-level-server/) and runs StreamableHTTPSessionManager for the lifetime of the app. Version 1.30.0 handles protocol negotiation, notifications, discovery, dispatch and JSON responses. The stateless transport creates no session identity or resumable event stream. Each request can reach a different worker.

MCPGateway checks for exactly one Authorization header and reuses auth.authenticate with a short-lived database session. Invalid, expired and revoked bearers receive 401. A supplied Mcp-Session-Id is rejected. Authorization, proxy authorization and cookies are removed before the SDK gets the request. The verified user UUID travels in the per-request ASGI scope read through the SDK request context. Client arguments and protocol metadata cannot set that value. Shared application state contains the transport manager and session factory, never a current user.

Each tool runs synchronous SQLAlchemy work in an AnyIO worker with its own session. A registry defines the eight names, descriptions, Pydantic models and service bindings. Pydantic rejects unknown arguments and validates output unions. The adapter handles validation instead of the SDK's generic argument error formatter so submitted values stay out of error text. Responses contain structuredContent and equivalent JSON text. A rejected tool returns isError with a code. A blocked cart and a pending second approval are typed business results. There are no separate MCP tables or duplicated checkout decisions.

Authentication adds a database read per HTTP request and revocation takes effect on subsequent requests. It does not cancel a transaction already in flight. Clients must support custom bearer headers. Production ingress must enforce HTTPS and preserve the expected Host. See README for origin policy, exact URL, manual Inspector instructions and smoke-test side effects.

The network tests start Uvicorn on a loopback socket with both REST and MCP scoped to the same test-only PostgreSQL schema. A separate process uses the [official Python client](https://py.sdk.modelcontextprotocol.io/v1/client/) to initialize two users, check discovery and validate responses against the advertised schemas. A second transport test exercises HTTP rejection paths and log redaction. This verifies loopback interoperability only.

