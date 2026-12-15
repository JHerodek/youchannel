# Comandos únicos do projeto (ver CLAUDE.md e .claude/rules/project-structure.md).
# `make dist` ainda é um alvo vazio: o instalador é gerado só no CI Windows (F1-3-T02).

ENGINE := engine
APP := app

.PHONY: install dev test lint build dist

install:
	cd $(ENGINE) && uv sync
	cd $(APP) && pnpm install

dev:
	cd $(APP) && pnpm dev

test:
	cd $(ENGINE) && uv run pytest
	cd $(APP) && pnpm test

lint:
	cd $(ENGINE) && uv run ruff check . && uv run ruff format --check . && uv run mypy src tests
	cd $(APP) && pnpm lint

build:
	cd $(ENGINE) && uv run pyinstaller --noconfirm youchannel_engine.spec
	cd $(APP) && pnpm build

dist:
	@echo "make dist: só no CI Windows (F1-3-T02)"
