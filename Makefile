# Common tasks. Run `make help` for a list.
# Ports are overridable so several worktrees can run side by side (see paseo.json):
#   make dev-api API_PORT=8100
#   make dev-web WEB_PORT=5200 API_PORT=8100
#   make dev-web HOST=0.0.0.0        # reachable from a phone on the same Wi-Fi
.PHONY: help install e2e-install sim-install sim sim-cleanup prod-wipe dev-api dev-web lint fix test e2e check api-types check-api-types reset-data ikea-snapshot catalogue catalogue-upload docker

HOST ?= 127.0.0.1
API_PORT ?= 8000
WEB_PORT ?= 5173
OPENAPI_JSON := $(CURDIR)/web/openapi.json
# IKEA catalogue: which snapshot to build from, and which server to upload it to.
CATALOGUE_SNAPSHOT ?= data/ikea/latest
CATALOGUE_URL ?= http://127.0.0.1:$(API_PORT)

help: ## Show this help
	@grep -E '^[a-z0-9-]+:.*## ' $(MAKEFILE_LIST) | awk 'BEGIN {FS = ":.*## "}; {printf "  %-16s %s\n", $$1, $$2}'

install: ## Install backend, simulator and web dependencies
	cd backend && uv sync
	cd sim && uv sync
	cd web && pnpm install

e2e-install: ## Download the browsers the e2e tests use (Chromium, WebKit)
	cd web && pnpm exec playwright install chromium webkit

# Local secrets (e.g. OPENROUTER_API_KEY for the answer judge) come from a git-ignored .env in
# the repo root, loaded for the dev server only so tests never see them. See .env.example.
dev-api: ## Run the API with reload (HOST, API_PORT), with .env loaded
	set -a; [ ! -f .env ] || . ./.env; set +a; \
	  cd backend && uv run uvicorn skorbord.app:app --reload --host $(HOST) --port $(API_PORT)

dev-web: ## Run the Vite dev server, proxying /api to API_PORT (HOST, WEB_PORT, API_PORT)
	cd web && API_URL=http://127.0.0.1:$(API_PORT) pnpm dev --host $(HOST) --port $(WEB_PORT) --strictPort

lint: ## Lint, format-check and typecheck everything
	cd backend && uv run ruff check . && uv run ruff format --check . && uv run mypy
	cd sim && uv run ruff check . && uv run ruff format --check . && uv run mypy
	cd web && pnpm lint && pnpm format:check && pnpm typecheck

fix: ## Auto-fix lint and formatting everywhere
	cd backend && uv run ruff check --fix . && uv run ruff format .
	cd sim && uv run ruff check --fix . && uv run ruff format .
	cd web && pnpm lint --fix && pnpm format

test: ## Run all unit tests
	cd backend && uv run pytest -q
	cd sim && uv run pytest -q
	cd web && pnpm test

# Builds the web app, serves it with uvicorn on a temp data dir (one per worker) and drives it
# in phone-sized Chromium and WebKit. ARGS go to Playwright, e.g. ARGS="-g offline --headed".
e2e: ## Browser tests (Playwright) against a production build (ARGS=...)
	cd web && pnpm e2e $(ARGS)

# Game simulator (sim/README.md): bots and browser phones play whole games against a server.
#   make sim TARGET=prod                      every scenario but the slow ones
#   make sim TARGET=prod ARGS="--scenario races --witnesses 2 --keep"
TARGET ?= local
sim-install: ## One-off: Chromium for the simulator's browser phones
	cd sim && uv sync && uv run playwright install chromium

sim: ## Simulate games against TARGET (prod, local or a URL); report in sim/reports/
	cd sim && uv run skorbord-sim run --target $(TARGET) $(ARGS)

sim-cleanup: ## Delete every game the simulator left on TARGET
	cd sim && uv run skorbord-sim cleanup --target $(TARGET)

prod-wipe: ## Wipe production's games, players, answers and photos (asks first; keeps the IKEA catalogue)
	./scripts/prod/wipe-game-db.sh

check: lint test check-api-types ## Everything CI runs (except Docker and e2e)

api-types: ## Regenerate web/src/lib/api-types.ts from the backend schema
	cd backend && uv run python -c "import json; from skorbord.app import app; print(json.dumps(app.openapi(), indent=2))" > $(OPENAPI_JSON)
	cd web && pnpm exec openapi-typescript $(OPENAPI_JSON) -o src/lib/api-types.ts
	rm -f $(OPENAPI_JSON)

check-api-types: api-types ## Fail if generated API types are stale
	git diff --exit-code -- web/src/lib/api-types.ts || \
	  (echo "API types are stale: run 'make api-types' and commit." && exit 1)

reset-data: ## Delete the local dev database and photos (backend/data)
	rm -rf backend/data

ikea-snapshot: ## Snapshot IKEA GB catalogue + Croydon stock to data/ikea/<date> (ARGS=--fresh etc.)
	uv run scripts/ikea/snapshot.py $(ARGS)

catalogue: ## Build ikea.db from an IKEA snapshot (CATALOGUE_SNAPSHOT, default data/ikea/latest)
	cd backend && uv run python -m skorbord.catalogue build "$(CURDIR)/$(CATALOGUE_SNAPSHOT)"

# curl reads the key from the environment (--variable), so it never appears in the process list.
catalogue-upload: catalogue ## Upload ikea.db to CATALOGUE_URL (needs ADMIN_KEY: env or .env)
	@set -a; [ ! -f .env ] || . ./.env; set +a; \
	export ADMIN_KEY="$${ADMIN_KEY:-dev-admin-key}"; \
	gzip -c "$(CATALOGUE_SNAPSHOT)/ikea.db" | \
	  curl -sS --fail-with-body -X PUT --variable %ADMIN_KEY \
	    --expand-header 'X-Admin-Token: {{ADMIN_KEY}}' -H 'Content-Encoding: gzip' \
	    -H 'Content-Type: application/octet-stream' --data-binary @- \
	    "$(CATALOGUE_URL)/api/catalogue" && echo

docker: ## Build and run the production image on :8000
	docker build -t skorbord .
	docker run --rm -p 8000:8000 -v skorbord-data:/data skorbord
