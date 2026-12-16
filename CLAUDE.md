# YouChannel

App desktop (Windows) que recebe vídeos brutos por arrastar e soltar, processa tudo localmente (transcrição, cortes, legendas, 9:16, thumbnails), gera metadados de SEO com um LLM por API e agenda a publicação no YouTube, Instagram Reels e TikTok (depois Facebook, LinkedIn e Kwai). Os vídeos ficam na máquina do usuário. Desenvolvedor solo.

## Stack
- **`app/`** — Electron + React + Vite + TypeScript + Tailwind (layout electron-vite: `src/main`, `src/preload`, `src/renderer`). pnpm.
- **`engine/`** — motor Python local (uv, src layout): FastAPI em `127.0.0.1` (REST `/api/v1`), fila de jobs persistida em SQLite, FFmpeg, Whisper local, detecção de rosto, clientes das APIs das redes. Iniciado e encerrado pelo processo main do Electron.
- **`services/oauth-callback/`** — Cloudflare Worker de callback OAuth (pnpm): troca o código pelo segredo do app e devolve ao `127.0.0.1`; não grava nada (RN-15). Deploy pelo CI (`.github/workflows/oauth-callback.yml`).
- **Dados:** SQLite por instalação, migrações com Alembic. Tokens OAuth no cofre do sistema (Electron `safeStorage`/Credential Manager), nunca no SQLite.
- **Distribuição (= produção):** instalador `.exe` (electron-builder) publicado no GitHub Releases pelo CI em runner Windows; auto-update com electron-updater.

## Comandos
Todos **não verificados**: o projeto ainda está vazio e a Fase 1 do plano cria o `Makefile`.
- `make install` — `uv sync` (engine) e `pnpm install` (app)
- `make dev` — app Electron em modo dev, subindo o motor Python
- `make test` — `uv run pytest --cov` e `pnpm test` (Vitest); cobertura mínima 80% em cada parte
- `make lint` — `ruff check`, `ruff format --check`, `mypy` (engine); `eslint`, `prettier --check`, `tsc --noEmit` (app)
- `make build` — build do app e empacotamento do motor
- `make dist` — instalador Windows; **só no CI** (runner Windows). Esta nuvem é Linux.

## Mapa da arquitetura
```
renderer (React) --IPC tipado via preload--> main (Electron) --HTTP 127.0.0.1 + token--> engine (FastAPI)
                                               |                                          |
                                     bandeja, auto-start,                       fila SQLite -> workers:
                                     cofre de tokens, updater             transcrever, metadados (LLM),
                                                                          editar (FFmpeg), thumbnail,
                                                                          publicar (adaptador por rede)
```
Detalhes e árvore de pastas: `.claude/rules/project-structure.md`.

## Regras invioláveis
- Toda dúvida sobre o projeto é feita pela caixa de perguntas (`AskUserQuestion`), com opções e uma recomendada; veja `.claude/rules/asking-questions.md`.
- **O vídeo nunca sai da máquina**, exceto no upload final para a rede escolhida. Ao LLM vai só texto (transcrição e contexto). Nada de storage em nuvem.
- Publicação real numa rede, com conta real, só com confirmação explícita do usuário. Testes usam adaptadores com mocks; veja `.claude/rules/platform-integrations.md`.
- Segredos (chave do LLM, client secrets OAuth) só em variáveis de ambiente; nunca leia nem edite `.env*` (o `.env.example` pode).
- Nunca force push nem push direto na `main`: tudo entra por PR. Quem abre o PR faz o merge na `main` logo após a verificação passar (lint, testes e CI verdes), sem pilha; ver "Entrega na `main`" em `.claude/rules/plan-status.md`. Tag e release só pelo `/implantar`.
- Processamento pesado (FFmpeg, Whisper) nunca roda no processo main nem no renderer: sempre na fila do motor.
- Documentação em português do Brasil; código, nomes de arquivos e identificadores em inglês.

## Convenções
- Commits: Conventional Commits (`feat(upload): ...`). Branches: `<tipo>/<ID-da-tarefa>-<slug>`, ex.: `feat/F2-1-T03-drag-drop`.
- Estilo: `.claude/rules/code-style.md`. Testes: `.claude/rules/testing.md`. API do motor: `.claude/rules/api-conventions.md`.

## Plano de desenvolvimento
A especificação funcional (EF) está em `docs/ESPECIFICACAO-FUNCIONAL.md` e norteia todo o desenvolvimento: quando EF e plano divergem, vale a EF, e mudança de requisito passa por `/especificar mudanca`. O plano está em `docs/PLANO-DESENVOLVIMENTO.md`, em fases e subfases que terminam em produção (release pública no GitHub Releases, verificada). A ordem dos fluxos é: `/especificar` (Opus) escreve a EF e define as fases; `/executar-plano` (Haiku) cumpre uma tarefa por vez, com um PR por tarefa que ele mesmo leva à `main`, e só para por dúvida ou limite; `/corrigir` (auditores Opus, correções Sonnet) repete auditoria e correção até uma rodada sem achados; `/validar-e-limpar` (Sonnet) valida e limpa; `/implantar` (Opus) leva a aplicação a produção. O projeto só está concluído em produção e verificado. Tarefa concluída `- [x]` é a que teve o PR mergeado na main; o próprio fluxo marca no PR, antes do merge. `- [~]` fica só para PR aberto com merge pendente (`.claude/rules/plan-status.md`).

Outras skills: `/review`, `/fix-issue <n>`, `/testar-plataforma [rede]`.
