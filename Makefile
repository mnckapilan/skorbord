# Common tasks. Run `make help` for a list.
.PHONY: help install dev-api dev-web lint test check api-types check-api-types docker

OPENAPI_JSON := $(CURDIR)/web/openapi.json

help: ## Show this help
	@grep -E '^[a-z-]+:.*## ' $(MAKEFILE_LIST) | awk 'BEGIN {FS = ":.*## "}; {printf "  %-16s %s\n", $$1, $$2}'

install: ## Install backend and web dependencies
	cd backend && uv sync
	cd web && pnpm install

dev-api: ## Run the API with reload on :8000
	cd backend && uv run uvicorn skorbord.app:app --reload --port 8000

dev-web: ## Run the Vite dev server (proxies /api to :8000)
	cd web && pnpm dev

lint: ## Lint, format-check and typecheck everything
	cd backend && uv run ruff check . && uv run ruff format --check . && uv run mypy
	cd web && pnpm lint && pnpm format:check && pnpm typecheck

test: ## Run all unit tests
	cd backend && uv run pytest -q
	cd web && pnpm test

check: lint test check-api-types ## Everything CI runs (except Docker)

api-types: ## Regenerate web/src/lib/api-types.ts from the backend schema
	cd backend && uv run python -c "import json; from skorbord.app import app; print(json.dumps(app.openapi(), indent=2))" > $(OPENAPI_JSON)
	cd web && pnpm exec openapi-typescript $(OPENAPI_JSON) -o src/lib/api-types.ts
	rm -f $(OPENAPI_JSON)

check-api-types: api-types ## Fail if generated API types are stale
	git diff --exit-code -- web/src/lib/api-types.ts || \
	  (echo "API types are stale: run 'make api-types' and commit." && exit 1)

docker: ## Build and run the production image on :8000
	docker build -t skorbord .
	docker run --rm -p 8000:8000 -v skorbord-data:/data skorbord
