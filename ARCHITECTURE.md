# Phase 1 architecture

FastAPI routes in backend/app/auth.py validate Pydantic requests and share a synchronous SQLAlchemy session per request. The database module resolves the project root from its own path, normalizes PostgreSQL URLs to psycopg 3 and preserves stronger TLS settings. Disabling automatic prepared statements supports transaction pooling. Alembic owns schema creation. API startup never runs migrations or imports.

## Ownership and credentials

A UUID user owns one profile and one UUID cart. Unique constraints enforce that relationship. Registration inserts all three and a token in one transaction. Evaluation users have no email or password and receive a synthetic address. Registered users have a normalized email and an Argon2id password hash.

Each session uses 32 random bytes encoded as an opaque bearer. Only the SHA-256 digest, owner, expiry and revocation state persist. Profile routes derive ownership from that record. Updates lock the profile and increment its version. City changes refresh the catalogue-based demo coordinates. These coordinates approximate a city centre and do not geocode addresses.

## Catalogue and testing

Restaurants and dishes retain the organizer's IDs. The importer excludes descriptions, validates the full v1 ID sets, foreign keys, 25 dishes per restaurant and spice levels 0–5, then upserts both tables in one transaction. Prices and budgets use integer paise. Cart items have a composite cart and dish key. Commerce operations are deferred.

Tests apply the real migration to a random schema with a transaction-local search path excluding public. API dependency overrides bind sessions to the same connection using savepoints. An outer rollback removes the test schema and data. This verifies persistence and isolation within the fixtures. Concurrent checkout and production availability remain untested.

