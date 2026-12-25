# Twiggy Genie

Phase 1 provides a FastAPI account and profile service with a PostgreSQL catalogue. Ordering, MCP, agent integration, UI and deployment are pending.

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

The importer upserts catalogue data by ID and validates counts before commit. Repeating it restores source fields. It never removes users. Tests use a new PostgreSQL schema in a rolled-back transaction and need the local JSON files. Run tests from the root or backend. No Gemini calls are made by pytest.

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

