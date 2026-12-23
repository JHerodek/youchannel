# YouChannel

App desktop (Windows) que recebe vídeos brutos por arrastar e soltar, processa tudo localmente (transcrição, cortes, legendas, 9:16, thumbnails), gera metadados de SEO com um LLM por API e agenda a publicação no YouTube, Instagram Reels e TikTok (depois Facebook, LinkedIn e Kwai). Os vídeos ficam na máquina do usuário. Desenvolvedor solo.

## Stack
- **`app/`** — Electron + React + Vite + TypeScript + Tailwind (layout electron-vite: `src/main`, `src/preload`, `src/renderer`). pnpm.
- **`engine/`** — motor Python local (uv, src layout): FastAPI em `127.0.0.1` (REST `/api/v1`), fila de jobs persistida em SQLite, FFmpeg, Whisper local (faster-whisper, `int8`), detecção de rosto, clientes das APIs das redes. Iniciado e encerrado pelo processo main do Electron.
- **`services/oauth-callback/`** — Cloudflare Worker de callback OAuth (pnpm): troca o código pelo segredo do app e devolve ao `127.0.0.1`; não grava nada (RN-15). Deploy pelo CI (`.github/workflows/oauth-callback.yml`).
- **Dados:** SQLite por instalação, migrações com Alembic. Tokens OAuth no cofre do sistema (Electron `safeStorage`/Credential Manager), nunca no SQLite.
- **Distribuição (= produção):** instalador `.exe` (electron-builder) publicado no GitHub Releases pelo CI em runner Windows, disparado pela tag `v*`; auto-update com electron-updater.

## Comandos (raiz; cada um entra em `engine/`, `app/` e `services/oauth-callback/`)
Conferidos na nuvem Linux em 2026-12-23: `install`, `test`, `lint` e `build` passam; `test` dá motor 1152 testes, app 597, Worker 30. Os testes de reenquadramento exigem `libEGL.so.1` (instale `libegl1` no contêiner). `dev`, `build` e `dist`: não verificados aqui.
- `make install` — `uv sync` (engine) e `pnpm install` (app e Worker)
- `make dev` — app Electron em modo dev, subindo o motor Python
- `make api` — exporta o OpenAPI do motor e gera o cliente do renderer (`lib/api/schema.ts`, fora do git); `test`, `lint` e `build` já o rodam
- `make test` — `pytest` com cobertura ≥ 80% e sem os testes `slow`; Vitest com cobertura no app e no Worker
- `make lint` — `ruff check`, `ruff format --check`, `mypy` (engine); `eslint`, `prettier --check`, `tsc --noEmit` (app); `tsc` (Worker)
- `make build` — motor com PyInstaller (`youchannel_engine.spec`) e build do app
- `make dist` — instalador Windows; **só no CI** (runner Windows). Esta nuvem é Linux.
- `.claude/scripts/plan-progress.sh [prefixo]` — linha de progresso do plano

## Mapa da arquitetura
```
renderer (React) --IPC tipado via preload--> main (Electron) --HTTP 127.0.0.1 + token--> engine (FastAPI)
                                               |                                          |
                                     bandeja, auto-start,                       fila SQLite -> workers:
                                     cofre de tokens, OAuth, updater      transcrever, metadados (LLM),
                                                                          editar (FFmpeg), thumbnail,
                                                                          publicar (adaptador por rede)
```
Detalhes e árvore de pastas: `.claude/rules/project-structure.md`.

## Regras invioláveis
- Dúvidas e conflitos vão pela caixa de perguntas (`AskUserQuestion`), todos antes de cada subfase, com opções e uma recomendada; veja `.claude/rules/asking-questions.md`.
- **O vídeo nunca sai da máquina**, exceto no upload final para a rede escolhida. Ao LLM vai só texto (transcrição e contexto). Nada de storage em nuvem.
- Publicação real numa rede, com conta real, só com confirmação explícita do usuário. Testes usam adaptadores com mocks; veja `.claude/rules/platform-integrations.md`.
- Segredos (chave do LLM, client secrets OAuth) só em variáveis de ambiente; nunca leia nem edite `.env*` (o `.env.example` pode).
- Tudo entra na `main` por PR. Cada tarefa vira um PR empilhado sobre o anterior (`.claude/rules/pr-stack.md`); só o `/implantar` faz merge, de baixo para cima, com CI verde.
- Dúvidas e conflitos vão pela caixa de perguntas (`AskUserQuestion`), todos antes de cada subfase; veja `.claude/rules/asking-questions.md`.
- Nunca: force push, push direto na `main`, merge, tag, release ou operação em produção fora do `/implantar`; segredo em arquivo.
- Economia: uma sessão por fluxo (`/clear` entre eles); leitura mínima e saída de comandos enxuta; veja `.claude/rules/economy.md`.
- Processamento pesado (FFmpeg, Whisper) nunca roda no processo main nem no renderer: sempre na fila do motor.
- Documentação em português do Brasil; código, nomes de arquivos e identificadores em inglês.

## Convenções
- Commits: Conventional Commits (`feat(upload): ... [F2-1-T03]`). Branches: `<tipo>/<ID-da-tarefa>-<slug>`, ex.: `feat/F2-1-T03-drag-drop`.
- Estilo: `.claude/rules/code-style.md`. Testes: `.claude/rules/testing.md`. API do motor: `.claude/rules/api-conventions.md`.

## Plano de desenvolvimento
A especificação funcional (EF) está em `docs/ESPECIFICACAO-FUNCIONAL.md` e norteia tudo: quando EF e plano divergem, vale a EF; mudança de requisito passa por `/especificar mudanca`. O plano está em `docs/PLANO-DESENVOLVIMENTO.md` (índice das tarefas, uma linha por tarefa) e o detalhe das tarefas pendentes em `docs/tarefas/`. O plano termina em produção: release pública no GitHub Releases, verificada. Ordem dos fluxos: `/especificar` (Opus) → `/executar-plano` (Haiku, um PR empilhado por tarefa) → `/corrigir` (auditores Opus, correções Sonnet, no máximo 3 rodadas) → `/validar-e-limpar` (Sonnet) → `/documentar` (Sonnet) → `/implantar` (Opus); `/desbloquear` (Opus) resolve tarefas bloqueadas e `/criar-agente` (Sonnet) cria agentes. Cada fluxo começa ao ser chamado e só para por dúvida, conflito, bloqueio, limite ou pela confirmação de produção; bloqueio aberto para o plano na fronteira da subfase até o `/desbloquear` resolvê-lo. O projeto só está concluído em produção e verificado. Tarefa entregue (PR aberto) é `- [~]`; só vira `- [x]` com o PR mergeado na `main` (`.claude/rules/plan-status.md`).

Outras skills: `/revisar [PR]`, `/fix-issue <n>`, `/testar-plataforma [rede]`.

<!-- gerado por CLAUDE-SETUP em 2026-12-23 (setup v2, atualização) -->
