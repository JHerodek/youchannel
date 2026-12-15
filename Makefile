# Comandos únicos do projeto (ver CLAUDE.md e .claude/rules/project-structure.md).
# Alvos ainda sem implementação imprimem a tarefa que os completa e não falham.

ENGINE := engine
APP := app

.PHONY: install dev test lint build dist

install:
	cd $(ENGINE) && uv sync
	cd $(APP) && pnpm install

dev:
	@echo "make dev: pendente (F1-2-T01)"

test:
	cd $(ENGINE) && uv run pytest
	cd $(APP) && pnpm test

lint:
	cd $(ENGINE) && uv run ruff check . && uv run ruff format --check . && uv run mypy src tests
	cd $(APP) && pnpm lint

build:
	@echo "make build: pendente (F1-3-T01)"

dist:
	@echo "make dist: só no CI Windows (F1-3-T02)"
