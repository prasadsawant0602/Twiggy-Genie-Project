# Twiggy Genie architecture

## Service topology

```mermaid
flowchart LR
    UI[React browser] -->|HTTPS same origin| HTTP[FastAPI on Render]
    Eval[Evaluation runner] -->|Bearer + HTTP| HTTP
    Ext[External MCP client] -->|Streamable HTTP| MCP[Authenticated /mcp]
    HTTP -->|/api/chat| Graph[LangGraph]
    Graph -->|Redacted text| Model[Gemini structured extraction]
    Graph -->|Official client on loopback| MCP
    HTTP --> Commerce[Commerce and guardrails]
    MCP --> Commerce
    Commerce --> DB[(Neon PostgreSQL)]
    HTTP --> DB
    Commerce -->|Post-commit wake| Events[Owner notifications]
    Events -->|/api/events state SSE| UI
    DB -->|Authoritative snapshots| Events
```

## Data relationships

```mermaid
erDiagram
    USERS ||--|| PROFILES : owns
    USERS ||--o{ AUTH_TOKENS : authenticates
    USERS ||--|| CARTS : owns
    CARTS ||--o{ CART_ITEMS : contains
    RESTAURANTS ||--o{ DISHES : offers
    DISHES ||--o{ CART_ITEMS : references
    USERS ||--o{ CONFIRMATIONS : requests
    CARTS ||--o{ CONFIRMATIONS : versions
    CONFIRMATIONS ||--o| ORDERS : authorizes
    USERS ||--o{ ORDERS : owns
    ORDERS ||--|{ ORDER_ITEMS : snapshots
    DISHES ||--o{ ORDER_ITEMS : identifies
    ORDERS ||--|{ ORDER_STATUS_EVENTS : tracks
    USERS ||--o{ CONVERSATIONS : owns
    CONVERSATIONS ||--o{ CHAT_TURNS : records
    USERS ||--o{ CHAT_TURNS : scopes
```

## Request sequence

```mermaid
sequenceDiagram
    participant Browser
    participant API
    participant Graph
    participant Gemini
    participant MCP
    participant DB
    Browser->>API: POST /api/chat with bearer and message UUID
    API->>DB: Check owner and reserve idempotent turn
    API-->>Browser: conversation SSE
    API->>Graph: Load conversation state
    Graph->>MCP: view_cart
    opt New natural language intent
        Graph->>Gemini: Redacted text and schema
        Gemini-->>Graph: Typed fields and usage
    end
    Graph->>MCP: Search, verify menu or edit cart
    MCP->>DB: Check ownership, constraints and versions
    Graph-->>Browser: Tool events and user-facing result via API
    API->>DB: Persist sanitized turn and sealed pending state
    API-->>Browser: completion SSE
```

## Checkout sequence

```mermaid
sequenceDiagram
    participant User
    participant Genie
    participant MCP
    participant DB
    Genie->>MCP: preview_order(expected_version)
    MCP->>DB: Lock profile and cart, validate and bind quote
    MCP-->>Genie: Expiring challenge
    Genie-->>User: Show quote without secret
    User->>Genie: Explicit approval
    Genie->>MCP: place_order(first challenge)
    MCP->>DB: Lock, revalidate, check expiry and consumption
    alt Changed cart or expired challenge
        MCP-->>Genie: Reject and request fresh preview
    else Valid quote
        opt Above INR 2000
            MCP-->>Genie: New distinct second challenge
            Genie-->>User: Ask again
            User->>Genie: Second explicit approval
            Genie->>MCP: place_order(second challenge)
            MCP->>DB: Repeat all checks
        end
        MCP->>DB: Consume once, create order and events, clear cart atomically
        MCP-->>Genie: Receipt
        Genie-->>User: Simulated order status
    end
```

## Operational trade-offs

For N eligible rows with restaurant menu sizes m, the pair planner enumerates sum(m × (m − 1) / 2) pairs. It sorts each menu by ID and stores feasible pairs, yielding O(N²) worst-case time and memory within the page limit. Keeping the best candidate for each comparison would reduce memory for larger catalogues. More than 500 eligible rows require revisiting pagination. Preference signals never grant permission to relax constraints.

One process owns notification listeners and request counters. Horizontal scaling would need shared rate limiting and a committed event outbox or equivalent broker with per-owner cursors. A production release would also need managed secret rotation, account lifecycle controls, request tracing retention limits, infrastructure alerts and load tests across pooled connections. Current simulations do not implement dispatch or payment.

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
| add_to_cart | commerce.edit_cart | Mutation or CartRevision → Basket |
| view_cart | commerce.view_cart | No input → Basket or BlockedCart |
| preview_order | orders.preview_order | Version → Challenge |
| place_order | orders.place_order | Place → Receipt or Challenge |
| track_order | orders.orders with order_id | UUID → first Receipt |
| cancel_order | orders.orders with order_id and cancel=True | UUID → first Receipt |

Replacement provides atomic full-cart editing over REST. Domain errors use Rejected.code and HTTP status. Examples include DIET_VIOLATION, ALLERGEN_VIOLATION, CITY_MISMATCH, RESTAURANT_CLOSED, ETA_EXCEEDED, BUDGET_EXCEEDED, DEFAULT_BUDGET_OVERRIDE_REQUIRED, VERSION_CONFLICT, CONFIRMATION_INVALID, CONFIRMATION_STALE, CONFIRMATION_EXPIRED, CONFIRMATION_REVOKED and CONFIRMATION_USED. A second challenge is a successful response requiring further input. A bearer and confirmation ID cannot independently prove human consent. Genie waits for separate affirmative user turns.

## Decisions and transactions

The pure rules module intersects diets in increasing order of permissiveness (Jain, veg, eggetarian, nonveg). Jain additionally requires the catalogue flag. Known aliases such as groundnut and peanut normalize before union. Unknown metadata blocks the dish. Discovery evaluates each restaurant–dish join row before pagination. Haversine distance uses a 6,371 km Earth radius and the profile city centre. ETA in minutes equals maximum prep plus ceil(distance_km × 60 / 25). Speed is an assumption. The dataset's is_open flag is authoritative.

Cart operations lock the owner profile, then its unique cart, then the owner's confirmation when placing. The cart lock serializes all line edits. Catalogue reads for validation take shared locks on restaurants and then dishes in ID order, rechecking membership. The service validates the entire proposed result before replacing lines and incrementing the version. Ordinary edits can only tighten explicit limits. A versioned CartRevision with the correct previous cap and a new cap can explicitly amend the budget. Profile or cart version changes invalidate outstanding quotes. Only an explicit default budget override can authorize exceeding the profile preference, capped by its approved amount and profile version.

Revision 0002 adds confirmations, orders, order_items and order_status_events. Preview stores a SHA-256 digest of a random 32-byte ID and a digest of canonical JSON covering server prices, names, quantities, address, city, ETA, versions, total and constraints. Place checks the locked owner's record and rebuilds that snapshot under current rules. PostgreSQL wall time after lock waits determines expiry. Above 200,000 paise the first ID is consumed and a distinct five-minute challenge is committed. Final consumption, unique order confirmation reference, order and line snapshots, PLACED event and cart clear commit together.

Tracking, history and cancellation lock only owned orders in stable placement-time and ID order. Each elapsed 30-second stage is persisted once using its scheduled time relative to placed_at. A composite order/status key prevents repeat events. CANCELED is terminal and only reachable before PREPARING. With no idle polling, stored status may lag until the next service read. This trades background immediacy for restart recovery and lower idle database usage.

## MCP transport and trust boundary

FastAPI registers a literal ASGI route at /mcp. Its lifespan creates a fresh official [low-level SDK server](https://py.sdk.modelcontextprotocol.io/v1/low-level-server/) and runs StreamableHTTPSessionManager for the lifetime of the app. Version 1.30.0 handles protocol negotiation, notifications, discovery, dispatch and JSON responses. The stateless transport creates no session identity or resumable event stream. Each request can reach a different worker.

MCPGateway checks for exactly one Authorization header and reuses auth.authenticate with a short-lived database session. Invalid, expired and revoked bearers receive 401. A supplied Mcp-Session-Id is rejected. Authorization, proxy authorization and cookies are removed before the SDK gets the request. The verified user UUID travels in the per-request ASGI scope read through the SDK request context. Client arguments and protocol metadata cannot set that value. Shared application state contains the transport manager and session factory, never a current user.

Each tool runs synchronous SQLAlchemy work in an AnyIO worker with its own session. A registry defines the eight names, descriptions, Pydantic models and service bindings. Pydantic rejects unknown arguments and validates output unions. The adapter handles validation instead of the SDK's generic argument error formatter so submitted values stay out of error text. Responses contain structuredContent and equivalent JSON text. A rejected tool returns isError with a code. A blocked cart and a pending second approval are typed business results. There are no separate MCP tables or duplicated checkout decisions.

Authentication adds a database read per HTTP request and revocation takes effect on subsequent requests. It does not cancel a transaction already in flight. Clients must support custom bearer headers. Production ingress must enforce HTTPS and preserve the expected Host. See README for origin policy, exact URL, manual Inspector instructions and smoke-test side effects.

The network tests start Uvicorn on a loopback socket with both REST and MCP scoped to the same test-only PostgreSQL schema. A separate process uses the [official Python client](https://py.sdk.modelcontextprotocol.io/v1/client/) to initialize two users, check discovery and validate responses against the advertised schemas. A second transport test exercises HTTP rejection paths and log redaction. This verifies loopback interoperability only.



## Phase 4 conversation boundary

```mermaid
flowchart TD
  Auth[FastAPI bearer and owner] --> Reserve[Reserve client message ID]
  Reserve --> Load[Open MCP ClientSession and view_cart]
  Load --> Decide{Deterministic routing}
  Decide -->|decline or unclear approval| Stop[Persist events and end turn]
  Decide -->|approved current quote| Place[place_order]
  Decide -->|track or cancel| Status[Owned order tool]
  Decide -->|interpret| Intent[Local edit parser or Gemini structured intent]
  Intent --> Plan{Validate and merge constraints}
  Plan -->|ambiguous| Ask[Ask one question]
  Plan -->|discovery| Search[search_restaurants and stable ranking]
  Plan -->|meal pair| Combo[Bounded search and pair comparison]
  Combo --> Stop
  Decide -->|chosen pair with matching versions| Edit
  Search -->|show choices| Stop
  Search -->|specific selection| Menu[Verify get_menu]
  Menu --> Edit[Versioned add_to_cart]
  Plan -->|quantity or removal| Edit
  Decide -->|approved budget edit| Edit
  Decide -->|review| Preview[preview_order]
  Edit --> Preview
  Preview --> Wait[Store sealed pending approval]
  Place -->|second challenge| Wait
  Place -->|order| Stop
  Wait --> Stop
  Status --> Stop
  Ask --> Stop
  Search -->|no match| Recovery[One refresh or alternative search]
  Edit -->|conflict| Recovery
  Place -->|stale| Recovery
  Recovery --> Stop
```

### State and persistence

Revision 0003 adds conversations and chat_turns. The graph runs once per HTTP turn. The typed Turn contains the authenticated owner, conversation UUID, current message, structured intent, current cart, selected candidate, proposed edit, tool count, recovery count and outcome. Memory retains hard limits, up to five ranked candidates with original IDs, search filters, version pair, last order UUID, pending challenge and stage. PostgreSQL stores application state between runs. It does not checkpoint the bearer, HTTP client, raw model output or intermediate reasoning.

The chat endpoint locks the owned conversation and reserves a unique (user_id, client_message_id) before external work. It clears the previous stored pending approval and commits a 150-second busy lease. No conversation transaction spans Gemini or MCP awaits. The final transaction saves redacted event history and state before emitting completion. The lease protects a 120-second execution bound. A disconnected or failed worker can leave an interrupted turn until the next request after lease expiry. Reconcile cart and orders then. The chat reservation and remote commerce commit are separate transactions, so interruption can lose the final chat acknowledgement. Never replay a write to guess its outcome.

Pending confirmation IDs and pending budget changes are sealed using Fernet and a key derived through HKDF-SHA256 from the production server key plus the current high-entropy bearer with the conversation UUID as salt and owner UUID in the context. A different bearer cannot resume that approval, even for the same owner. The commerce server continues to store only the hashed confirmation ID. Conversation history and emitted tool results omit the confirmation ID, bearer and address. Chat messages are stored after pattern redaction. Only the current redacted text is sent for structured extraction. LangSmith tracing is disabled around graph execution.

### Decisions and limits

The graph checks the fresh MCP cart and the profile and cart versions before accepting a pending approval. Only exact stand-alone affirmative turns reach the place node, which checks the route again. The Gemini intent schema has no placement or confirmation action. A decline clears pending state. An edit or a new request replaces the pending context. Each high-value challenge ends the turn. Stale, unavailable or expired approvals cannot cause an automatic substitution. The commerce transaction repeats ownership, expiry, price and eligibility checks under lock.

Each tool invocation goes over loopback Streamable HTTP with the current request bearer. The destination is fixed to 127.0.0.1 and a validated server-configured port. Environment proxies and redirects are disabled. Production must run the API and MCP together and allow that loopback Host. One structured Gemini extraction is permitted per turn with a single provider attempt, an 18-second provider timeout and 22-second outer limit. A turn permits nine tools, 25 seconds per invocation and one recovery attempt. Tools use the existing checkout and status services. No model output can select a transport, price, approval ID or user.

Discovery ranks up to 100 eligible rows, preferring options affordable at the requested quantity, then exact dish names, then restaurant and dish ratings, lower ETA, lower price and stable IDs. Mild maps to spice 0–2, spicy to 4–5 and lower spice to strictly below the current line. The graph verifies a selected row against the current menu. Unavailable exact names can yield explicitly labeled alternatives. No automatic alternative order is placed. This search covers a bounded candidate set. Quantity edits target a unique line. Swaps replace the entire basket once through add_to_cart with expected_version. A user-approved budget revision must match the old cap when one exists. Ordinary quantity or substitution edits cannot relax the hard cap. Profile diet, allergies and ETA are still enforced by commerce.

Event-level streaming uses LangGraph custom events and FastAPI StreamingResponse. Durations measure actual client-side waits. Token counts come from provider usage metadata. Cost remains null without verified pricing. There is no token-by-token generation, background delivery or client-side authorization logic.


## Render runtime boundary

The native web service binds to 0.0.0.0 on PORT. Internal Genie calls are always HTTP to 127.0.0.1 on that same validated port and the fixed /mcp path. Request data, DNS, redirects, environment proxies and forwarded headers do not choose the destination. An explicit production host list replaces the Render hostname default, and the application always adds the exact loopback host. Origin validation remains enabled.

Production requires a persistent independent GENIE_ENCRYPTION_KEY in the process environment. Key material stays out of database rows, prompts and logs. Local development without a server key retains the earlier bearer-based derivation. An incompatible key or bearer discards the pending approval on resume. Conversation and commerce ownership checks still apply.

The PublicLimits ASGI middleware bounds recent POST requests by route and socket peer using a monotonic clock and a capped deque per route. It runs before body validation or authentication. The SDK body limiter bounds the buffered body on those routes. Counters are process-local, reset on restart and do not poll Neon. Liveness is independent of database availability. Readiness deliberately queries the seeded catalogue only when requested.

## Phase 5 browser and service boundary

Vite compiles strict TypeScript, React, Tailwind and local assets into frontend/dist. FastAPI mounts /assets and registers a final GET fallback only when the bundle exists at startup. Reserved API, MCP, probe, documentation and asset paths and filenames never receive the shell. The original Python service can still start without a UI build. The HTML response limits scripts and connections to the same origin, blocks framing and disables object embedding. Production uses one Render hostname. Development uses the Vite /api proxy.

- main.tsx and Profile.tsx handle account access and shared preference fields. A tab keeps only the opaque session and current thread ID in sessionStorage. JavaScript can read this storage, so XSS remains a risk. React renders text without HTML injection. Authenticated 401 responses clear the session and browser state. Logout calls the revocation endpoint. Closing a tab alone does not revoke a server token.
- api.ts sends authenticated fetch requests and incrementally decodes UTF-8 POST responses. SSE frames represent workflow events. A completion frame terminates a successful stream. Missing completion prompts manual reconciliation without automatic mutation retries.
- Workspace.tsx loads the profile, cart and recent threads. GET /api/chat adds an authenticated owner-scoped list of up to 50 threads labelled with the most recent redacted user message. GET /api/chat/{conversation_id} restores up to 50 turns. The existing POST contract is unchanged. Order history pages show 25 records with one lookahead. Status refresh and cancellation use server receipts.
- Activity.tsx selects tool names, durations, codes, candidate fields and quotes for display. UI controls send preview, yes or no through Genie. Only the latest completed turn can expose approval buttons. Quote expiry or differing cart/profile revisions prompt a new preview. The server enforces bearer binding, budget and second approval. A fresh login may require a new preview. The UI never receives an MCP confirmation secret.
- Cart snapshots update from tool events and refresh from GET /api/cart after each attempt. Order timelines use returned event timestamps.

## Phase 6 synchronization

GET /api/events accepts the usual Authorization header. The browser uses authenticated fetch so bearer values never appear in URLs. The handler derives the owner and digest from the session, releases the request transaction and registers a per-connection asyncio.Event before the first read. A thread lock guards the in-process owner map. REST and MCP share post-commit notifications for cart edits, placement and cancellation. Profile edits and logout also wake the owner's connections. Signals carry no user data. Multiple writes can coalesce.

Each wake opens a short-lived session, rechecks token ownership, expiry and revocation, reads the validated cart, releases its locks and reads up to 25 recent receipts using the normal lifecycle service. This is a pair of committed reads. Concurrent writes may briefly give different revisions and trigger another read. The state event omits addresses and confirmation secrets. An expired event ends an invalid session. While connected, the server reconciles at most 60 seconds after the last snapshot or when an active order's next 30-second transition is due. The existing simulation persists elapsed transitions on read. Heartbeat comments every 15 seconds need no SQL. No database connection is held between snapshots.

Live.tsx stops the request on page hide, hidden visibility or unmount. Reconnection fetches a complete current snapshot, with exponential retries from 1 to 30 seconds plus jitter and a 45-second silence watchdog. Cart and profile versions prevent older snapshots from replacing newer data. Receipt histories reconcile displayed order stages. Previously loaded, older orders outside the stream window can be refreshed individually. Preview buttons disappear on version mismatch. Existing server checks still reject stale approvals even during disconnects. The stream offers latest-state recovery without an event replay ledger. One worker and one service instance provide immediate local notifications. Across processes only periodic reconciliation would apply.

## Meal planning and memory

The graph asks view_cart first. An empty cart allows a two-dish comparison. At most five search_restaurants calls return 100 matches each, enough for the current maximum 19 open restaurants per city with 25 dishes each. Search enforces open status, city, combined profile and turn limits, declared allergens, Jain eligibility and requested heat (mild 0–2, spicy 4–5). The optimizer enumerates distinct base-name pairs within a restaurant, ignoring size suffixes. Each dish gets the requested quantity. Aggregate paise must fit the tighter profile or hard cap. ETA is the slower of the two estimates because travel is shared.

The score combines average dish rating, 0.25 times restaurant rating, up to three recent restaurant visits at 0.04 each, up to three cuisine visits at 0.02 each and 0.05 per previously ordered dish. A shared final word or two recognized sweets incur a one-point variety penalty. This is a name heuristic. Ties use price, ETA and original IDs. Results also include the cheapest, fastest and where relevant an eligible past pick, merging duplicate winners. Only the owner's most recent 20 persisted DELIVERED orders inform these bonuses. No inferred nutrition, servings or history is sent to Gemini.

A meals event describes choices. The conversation stores dish IDs and quantities for one follow-up. Choosing a pair checks cart and profile versions, uses versioned add_to_cart and obtains preview_order. Final placement always requires separate explicit approval, including the existing additional approval above ₹2,000. No optimization result grants a budget override.

## Diagnostics and input

Chat logs use generated request IDs, conversation UUIDs, allowlisted tool and outcome fields, timings, reported token counts and guardrail codes. External MCP invocations have independent IDs. Arguments, response bodies, headers, addresses and profile details stay out of these records. The authenticated browser displays aggregates from loaded conversation events only. Browser recognition writes a draft. Speech synthesis reads the latest assistant message on request. The browser may process voice data through its own service.
