# Comandos únicos do projeto (ver CLAUDE.md e .claude/rules/project-structure.md).
# `make dist` ainda é um alvo vazio: o instalador é gerado só no CI Windows (F1-3-T02).

ENGINE := engine
APP := app
SERVICO := services/oauth-callback

.PHONY: install dev api test lint build dist

install:
	cd $(ENGINE) && uv sync
	cd $(APP) && pnpm install
	cd $(SERVICO) && pnpm install

dev:
	cd $(APP) && pnpm dev

# Gera o cliente do renderer a partir do OpenAPI do motor (F2-1-T03; ver api-conventions.md).
api:
	cd $(ENGINE) && uv run python -m youchannel_engine.openapi_export ../$(APP)/src/renderer/src/lib/api/openapi.json
	cd $(APP) && pnpm gen:api

test: api
	cd $(ENGINE) && uv run pytest
	cd $(APP) && pnpm test
	cd $(SERVICO) && pnpm test

lint: api
	cd $(ENGINE) && uv run ruff check . && uv run ruff format --check . && uv run mypy src tests
	cd $(APP) && pnpm lint
	cd $(SERVICO) && pnpm typecheck

build: api
	cd $(ENGINE) && uv run pyinstaller --noconfirm youchannel_engine.spec
	cd $(APP) && pnpm build

dist:
	@echo "make dist: só no CI Windows (F1-3-T02)"
