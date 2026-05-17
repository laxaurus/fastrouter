# LLM Router — Docker Deployment Guide

## Architecture

```
                  ┌─────────────┐
          :3001   │  Frontend   │  React + nginx (HashRouter → #/ routes)
                  └──────┬──────┘
                         │  proxy /api/*, /auth/*, /v1/* to backend
          :8000   ┌──────▼──────┐
                  │   Backend   │  FastAPI — users, API keys, billing, proxy
                  └──┬──────┬──┘
                     │      │
          :4000  ┌───▼──┐ ┌─▼──────────┐
                 │LiteLLM│ │ PostgreSQL  │  :5432 (llm_router + litellm DB)
                 └───┬───┘ └────────────┘
         :6379  ┌───▼──┐
                │ Redis │  rate limiting, caching
                └───┬───┘
        :11434 ┌───▼───┐
               │ Ollama │  local models (llama3.2, qwen2.5)
               └───────┘
```

## Quick Start

```bash
# 1. Clone and enter the project
git clone https://github.com/laxaurus/fastrouter.git
cd fastrouter

# 2. Create environment file
cp .env.example .env
# Edit .env — at minimum set SECRET_KEY, LITELLM_MASTER_KEY, and API keys for cloud providers

# 3. Set the frontend API URL (point to your server's IP or domain)
# Edit docker-compose.yml → frontend.build.args.REACT_APP_API_URL

# 4. Build all images
make build

# 5. Start all services
make up

# 6. Stamp migrations (schema already created by create_all())
docker compose exec backend alembic stamp head

# 7. Verify
curl http://localhost:8000/health
open http://localhost:3001
```

## Configuration

### 1. Environment file (`.env`)

Copy `.env.example` and fill in:

| Variable | Required | Notes |
|---|---|---|
| `SECRET_KEY` | **Yes** | JWT signing key — use a long random string in production |
| `LITELLM_MASTER_KEY` | **Yes** | Master key for LiteLLM proxy — keep secret |
| `OPENAI_API_KEY` | For OpenAI models | `sk-...` |
| `ANTHROPIC_API_KEY` | For Claude models | `sk-ant-...` |
| `STRIPE_API_KEY` | For Stripe billing | `sk_live_...` or `sk_test_...` |
| `STRIPE_WEBHOOK_SECRET` | For Stripe webhooks | `whsec_...` |
| `COINBASE_COMMERCE_API_KEY` | For Coinbase billing | |
| `PAYPAL_CLIENT_ID` | For PayPal billing | |
| `PAYPAL_CLIENT_SECRET` | For PayPal billing | |
| `PAYPAL_SANDBOX` | PayPal sandbox mode | `true` for testing |

### 2. Frontend API URL

In `docker-compose.yml`, set the build arg for the frontend:

```yaml
frontend:
  build:
    args:
      - REACT_APP_API_URL=http://YOUR_SERVER_IP:8000   # ← change this
```

For local dev: `http://localhost:8000`
For LAN access: `http://192.168.1.100:8000`
For production with a domain: `https://api.yourdomain.com`

### 3. LiteLLM Provider Keys

Set cloud API keys as environment variables in the host shell or in `.env`:

```bash
export OPENAI_API_KEY=sk-...
export ANTHROPIC_API_KEY=sk-ant-...
export DEEPSEEK_API_KEY=sk-...
```

These are passed to the LiteLLM container by docker-compose from the host environment.

## Database Migrations

Migrations run via Alembic. The `alembic/env.py` reads `DATABASE_URL` from the environment automatically.

**Important**: `Base.metadata.create_all()` in `main.py` runs on every backend startup and creates all tables with current columns. This means on a fresh deploy, tables already exist before Alembic runs. Use `stamp head` not `upgrade head`.

```bash
# First deploy: stamp (schema already matches via create_all)
docker compose exec backend alembic stamp head

# After pulling code with NEW migration files: run pending migrations
docker compose exec backend alembic upgrade head

# Generate a new migration after model changes
make makemigrations message="describe your change"

# Check current migration state
docker compose exec backend alembic current
docker compose exec backend alembic history
```

### How migrations work on first deploy

1. Postgres starts with `POSTGRES_DB=llm_router` — the `llm_router` database is created
2. The backend container starts but **tables are only created via `Base.metadata.create_all(bind=engine)` in `main.py`** — this creates tables matching the current SQLAlchemy models
3. Run `make migrate` to stamp the initial migration so Alembic knows the current state
4. Future deploys: `make migrate` runs only new migrations

### Two PostgreSQL databases

The deployment uses a single PostgreSQL instance with two databases:

| Database | Used by | Connection |
|---|---|---|
| `llm_router` | Backend (users, keys, usage, billing, subscriptions) | `DATABASE_URL` env var |
| `litellm` | LiteLLM proxy internals | Hardcoded in `litellm-proxy/config.yaml` |

Both databases are auto-created by their respective services on first start.

## Service Details

### Backend (`:8000`)

- **Dockerfile**: `backend/Dockerfile` — Python 3.11-slim
- **CMD** in Dockerfile: `alembic upgrade head && uvicorn main:app --host 0.0.0.0 --port 8000`
- **docker-compose overrides CMD** to add `--reload` for development hot-reload
- **Volume mount**: `./backend:/app` — code changes reflect immediately
- **Payment webhooks** must be forwarded to `http://YOUR_SERVER:8000/billing/webhook/{provider}`

### Frontend (`:3001`)

- **Build**: `REACT_APP_API_URL` is baked into the JS bundle at build time
- **nginx** serves on internal port 3000, mapped to host port 3001
- **HashRouter**: All URLs use `#/` prefix (e.g. `http://server:3001/#/billing`)
- **API proxy**: nginx forwards `/api/*`, `/auth/*`, `/v1/*` to backend (optional, frontend can call backend directly via `REACT_APP_API_URL`)

### LiteLLM Proxy (`:4000`)

- Uses official `ghcr.io/berriai/litellm:main-latest` image
- Config file mounted at `./litellm-proxy/config.yaml`
- **License** embedded in config.yaml (expires 2026-06-13 — update before expiry)
- API keys from host environment are picked up by LiteLLM

## Production Checklist

- [ ] Set strong `SECRET_KEY` (≥32 random chars)
- [ ] Set strong `LITELLM_MASTER_KEY`
- [ ] Change default PostgreSQL password (`POSTGRES_PASSWORD`)
- [ ] Set `REACT_APP_API_URL` to your domain
- [ ] Set `CORS_ALLOW_ALL=false` and `ALLOWED_ORIGINS` to your frontend domain
- [ ] Configure Stripe/PayPal live keys
- [ ] Set `PAYPAL_SANDBOX=false`
- [ ] Set up webhook endpoints in Stripe/PayPal/Coinbase dashboards
- [ ] Remove `--reload` flag from backend command in `docker-compose.yml`
- [ ] Set up HTTPS (reverse proxy + certbot, or Cloudflare)
- [ ] Configure backups: `make db-backup`
- [ ] Update LiteLLM license before expiry (2026-06-13)
- [ ] Remove Ollama if not using local models (save RAM)

## Production docker-compose modifications

For production, replace the backend command:

```yaml
backend:
  command: sh -c "alembic upgrade head && uvicorn main:app --host 0.0.0.0 --port 8000"
  # remove the volumes mount to use the baked-in code
  # volumes:
  #   - ./backend:/app
```

And add SSL environment variables if using a reverse proxy.

## Pulling Ollama Models

```bash
make pull-models                            # pulls llama3.2 + qwen2.5
docker compose exec ollama ollama pull llama3.2
docker compose exec ollama ollama pull qwen2.5
docker compose exec ollama ollama pull mistral
docker compose exec ollama ollama list       # list installed models
```

## Common Commands

```bash
make build              # Rebuild all images (after code changes for frontend)
make up                 # Start all services detached
make down               # Stop all services
make logs               # Tail all logs
make logs-backend       # Backend logs only
make migrate            # Run Alembic migrations
make shell-backend      # Bash inside backend container
make shell-db           # psql inside postgres container
make test-unit          # Run unit tests
make test-integration   # Run integration tests
make db-backup          # Dump database to SQL file
```

## Cloning an existing database to a new instance

Use this when migrating from a running LLM Router instance to a fresh deployment while preserving all users, API keys, usage history, and billing data.

### How schema creation works

Schema comes from two sources — this matters when cloning:

```
main.py:58   →  Base.metadata.create_all()      ← runs EVERY startup, creates ALL tables
Dockerfile   →  alembic upgrade head              ← runs on container start (migration 838ee0ae6db3)
```

The Alembic migration only adds `stripe_customer_id` + `default_payment_provider` to the `users` table. The payment tables (`subscriptions`, `invoices`, `payment_methods`, `payment_transactions`) are created by `create_all()`, not by any migration.

On a clone, the new instance's `create_all()` creates everything fresh, then the migration tries to add columns that already exist — this fails. The procedure below handles this.

### Step-by-step clone

```bash
# ========== On the OLD instance ==========

# 1. Dump the entire llm_router database
docker compose exec postgres pg_dump -U postgres llm_router > llm_router_dump.sql

# 2. Copy the dump to the new server
scp llm_router_dump.sql user@new-server:/path/to/fastrouter/


# ========== On the NEW instance ==========

# 3. Clone the project and configure
git clone https://github.com/laxaurus/fastrouter.git
cd fastrouter
cp .env.example .env
# Edit .env with your production values (SECRET_KEY, API keys, etc.)
# Edit docker-compose.yml to set REACT_APP_API_URL

# 4. Start only the database first
docker compose up -d postgres

# 5. Wait for Postgres to be healthy, then restore the dump
docker compose exec -T postgres psql -U postgres -d llm_router < llm_router_dump.sql

# 6. Stamp the migration as already applied
#    (Data already has the columns; migration doesn't need to run)
docker compose up -d backend
docker compose exec backend alembic stamp head

# 7. Start remaining services
docker compose up -d

# 8. Verify
curl http://localhost:8000/health
# Check that the frontend loads existing data at http://YOUR_IP:3001/#/dashboard
```

### Alternative: fresh deploy without cloning data

If you don't need to preserve data from the old instance:

```bash
git clone https://github.com/laxaurus/fastrouter.git
cd fastrouter
cp .env.example .env
# Edit .env and docker-compose.yml

docker compose up -d postgres
# Wait ~10s for Postgres to start

# Start backend — create_all() builds all tables fresh
docker compose up -d backend

# Stamp migration so Alembic knows it's applied
docker compose exec backend alembic stamp head

# Then run migrations going forward (for future changes)
# docker compose exec backend alembic upgrade head

# Start everything
docker compose up -d
curl http://localhost:8000/health
```

### Understanding `stamp head` vs `upgrade head`

| Command | What it does |
|---|---|
| `alembic upgrade head` | Runs all unapplied migration scripts against the database |
| `alembic stamp head` | Marks all migrations as applied **without running them** — use when the schema already matches |

Since `create_all()` in `main.py` creates the full schema including all columns and tables, there's nothing for the migration to do on a fresh DB. `stamp head` tells Alembic "the DB is already at this state" so future migrations work correctly.

### Why the migration only adds columns

The migration `838ee0ae6db3` was generated after the initial models were already deployed. At that point:
- `users`, `api_keys`, `usage_records`, `billing_records` tables already existed
- The migration only captured the **delta**: two new columns on `users`

The new payment tables (`subscriptions`, `invoices`, `payment_methods`, `payment_transactions`) are created by `create_all()` at startup because they were never delta — they were added as new models alongside the migration.

## Troubleshooting

**Backend can't connect to LiteLLM**: Check that `LITELLM_PROXY_URL` is `http://litellm-proxy:4000` (container hostname, not localhost).

**Migrations fail with "column already exists"**: `create_all()` already created the columns the migration tries to add. Use `alembic stamp head` instead of `alembic upgrade head`.

**"relation already exists" error**: Same cause — use `alembic stamp head`.

**Frontend shows blank page on refresh**: This is expected — the app uses HashRouter (`#/` URLs). Navigate to `http://server:3001/#/dashboard`.

**Payment webhooks not working**: Expose port 8000 publicly or use a tunnel (ngrok/Cloudflare Tunnel) during development. Register the webhook URL as `https://your-domain/billing/webhook/stripe`.

**Ollama GPU support**: Uncomment the `deploy.resources` section in `docker-compose.yml` and install `nvidia-container-toolkit`.
