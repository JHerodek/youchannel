# Comandos únicos do projeto (ver CLAUDE.md e .claude/rules/project-structure.md).
# Alvos ainda sem implementação imprimem o task que os completa e não falham.

ENGINE := engine
APP := app

.PHONY: install dev test lint build dist

install:
	cd $(ENGINE) && uv sync
	cd $(APP) && pnpm install

dev:
	@echo "make dev: pendente (F1-2-T01)"

test:
	@echo "make test: pendente (F1-1-T04)"

lint:
	@echo "make lint: pendente (F1-1-T04)"

build:
	@echo "make build: pendente (F1-3-T01)"

dist:
	@echo "make dist: só no CI Windows (F1-3-T02)"
