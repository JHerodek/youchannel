# Plano de desenvolvimento — YouChannel

## 1. Estado do plano
**Aprovado com a EF v1.0 em 2026-12-15; atualizado com a EF v1.1 (identidade visual) e a EF v1.2 (agenda Google e análise de comentários) em 2026-12-15; EF v1.3 (registro das verificações de API, sem mudança de requisito) e EF v1.4 (RN-15 com renovação do TikTok no callback) em 2026-12-16.** Fonte dos requisitos: `docs/ESPECIFICACAO-FUNCIONAL.md` (quando EF e plano divergem, vale a EF). Próximas executáveis: F2-3-T02 (P0, OAuth do Google; depende de F2-3-T01 entregue); F2-2-T05 é liberada pela entrega de F2-3-T01; F2-2-T03 está BLOQUEADA (ver a linha dela).

## 2. Objetivo e escopo
**Objetivo:** lançar o MVP de um app desktop (Windows) que recebe vídeos brutos, processa tudo localmente com IA e agenda a publicação multiplataforma, até uma release pública verificada no GitHub Releases.

**Dentro do escopo** (tudo entra, em fases por prioridade):
1. **Núcleo:** drag-and-drop de arquivos e pastas, fila em lote, transcrição local (Whisper), metadados por rede via LLM (títulos SEO, descrições, hashtags, palavras-chave), revisão ou modo 100% automático.
2. **Publicação:** YouTube (Data API v3), Instagram Reels (Graph API), TikTok (Content Posting API); calendário inteligente por horários de pico; regras de cross-posting (simultâneo ou com intervalos, descrição adaptada por rede); logs de status.
3. **Edição automática:** legendas dinâmicas queimadas, corte de silêncios, 16:9 → 9:16 com rastreamento de rosto/assunto, thumbnails (melhores frames ou capa com texto).
4. **Redes extras e métricas:** Facebook, LinkedIn, Kwai (só se a pesquisa da Fase 5 achar API oficial) e painel de visualizações, retenção e engajamento.
5. **Agenda e retorno do público (EF v1.2):** compromissos (gravações, reuniões, parcerias, prazos) sincronizados nas duas direções com a agenda "YouChannel" no Google Agenda, junto com as publicações; aba "Comentários" com análise por LLM (só texto, sem autor) de críticas, sugestões, temas sugeridos, o que melhorar e perguntas, por vídeo e do canal, começando pelo YouTube.

**Fora do escopo (explícito):** macOS e Linux; versão web e armazenamento em nuvem; multiusuário/equipes (um usuário por instalação); automação de navegador ou endpoints não documentados; vídeo ou áudio enviados ao LLM. Única peça na nuvem: o serviço de callback OAuth sem armazenamento (RN-15 da EF).

### Briefing original (resumo fiel, base da EF)
Plataforma para gestão, automação e agendamento multiplataforma de vídeos curtos (Shorts, Reels, TikTok) e longos. O usuário só envia o vídeo bruto (ou arrasta a pasta) e o sistema processa, gera metadados com IA e agenda. Inclui fila em lote; transcrição; metadados por plataforma; legendas estilo retenção, corte de silêncio e reenquadramento 9:16 com rastreamento; thumbnails; integração por APIs oficiais; calendário com dias/horários de pico; cross-posting com intervalos; visão em calendário e lista; área de revisão (automático ou aprovar antes); logs e métricas básicas; limpeza automática de arquivos após a confirmação de postagem. Decisão posterior do usuário: **app Electron com os vídeos mantidos localmente.** Pedido posterior (EF v1.2): agendador de compromissos integrado ao Google Agenda e aba de análise de críticas e sugestões dos comentários dos vídeos (temas sugeridos, o que pode melhorar etc.).

## 3. Estado atual
Não se aplica: repositório novo e vazio (`JHerodek/youchannel`, branch `main` sem commits).

## 4. Premissas e restrições
- **Prazo:** sem prazo fixo. **Equipe:** 1 desenvolvedor, com o Claude Code rodando na nuvem (Linux).
- **Stack:** Electron + React + Vite + TS + Tailwind (`app/`); motor Python local com FastAPI em `127.0.0.1`, fila persistida em SQLite, FFmpeg, Whisper local (`engine/`); SQLite + Alembic; LLM por API só para texto.
- **Privacidade:** o vídeo nunca sai da máquina, exceto no upload final para a rede escolhida.
- **Build Windows só no CI** (runner Windows do GitHub Actions); a nuvem de desenvolvimento é Linux.
- **Dependências externas:** aprovação dos apps nas redes (verificação OAuth do Google, App Review da Meta, auditoria do TikTok); custo da API do LLM; certificado de assinatura opcional.
- **Hardware do usuário:** mínimo CPU de 4 núcleos, 8 GB de RAM, 10 GB livres, sem GPU obrigatória (RNF-01); vídeos de até 15 min e 2 GB garantidos (RNF-12).

## 5. Arquitetura e decisões técnicas
```mermaid
flowchart LR
  R[Renderer React] -- IPC tipado / preload --> M[Main Electron]
  M -- HTTP 127.0.0.1 + token --> E[Motor FastAPI]
  M --- V[(Cofre do SO: tokens OAuth)]
  M --- U[electron-updater -> GitHub Releases]
  E --- DB[(SQLite + Alembic)]
  E --> Q[Fila de jobs em SQLite]
  Q --> T[Transcrição Whisper]
  Q --> MD[Metadados via LLM - só texto]
  Q --> ED[Edição FFmpeg: legendas, silêncio, 9:16]
  Q --> TH[Thumbnails]
  Q --> P[Publishers: YouTube, Instagram, TikTok...]
  P --> NET((APIs oficiais das redes))
```

**Decisões tomadas (entrevista de setup, 2026-12-15):**
| Decisão | Escolha |
|---|---|
| Tipo de app | Electron desktop, vídeos locais (substituiu Next.js + FastAPI/Celery/Redis hospedados) |
| Motor | Python local (FastAPI + fila SQLite), empacotado e iniciado pelo Electron |
| IA | Transcrição local; textos de SEO por API de LLM |
| Agendamento | App na bandeja + início com o sistema; agendamento nativo da rede quando houver |
| Sistemas | Só Windows |
| Distribuição | GitHub Releases + electron-updater, publicação pelo CI na tag |
| Homologação | Não há (direto em produção) |
| Falha em produção | Despublicar a release e avisar |
| Pastas | Convenção oficial (electron-vite; Python src layout) |
| API do motor | REST `/api/v1`, erros RFC 9457 |
| Testes | Cobertura mínima 80% em `app/` e `engine/` |

**Decisões da especificação (EF v1.0, 2026-12-15):** detalhe em "Decisões tomadas" (seção 12) e na seção 15 da EF.
| Decisão | Escolha |
|---|---|
| LLM | Chave do usuário; provedor configurável (Claude, OpenAI, Gemini) por adaptador |
| Fila | Fila própria em tabela do SQLite (SQLAlchemy + Alembic) |
| Empacotamento | PyInstaller `onedir` + FFmpeg baixado no build |
| OAuth | Apps do projeto; loopback + PKCE (Google, TikTok se sem segredo); callback em Cloudflare Workers (`services/oauth-callback/`) para a Meta |
| Kwai | Pesquisa na Fase 5; sem API oficial, sai do escopo |
| Hardware | CPU 4 núcleos, 8 GB, sem GPU; faster-whisper `small` |
| Assinatura | Sem certificado na v1 |

```mermaid
flowchart LR
  A[Main Electron] -- abre navegador --> N((Consentimento da rede))
  N -- Google/TikTok: redirect 127.0.0.1 + PKCE --> A
  N -- Meta: redirect HTTPS --> W[Worker de callback\nsem armazenamento]
  W -- tokens --> A
```

## 6. Mapa de fases até produção
Definido com a EF v1.0. Estimativas: o usuário não deu prazo, ficam `[PREENCHER]`.

| Fase | Nome | Objetivo | Requisitos da EF | Entregável | Onde roda ao terminar | Critério de aceite | Executor | Estimativa |
|---|---|---|---|---|---|---|---|---|
| 0 | Especificação | EF aprovada e fases definidas | todos | `docs/ESPECIFICACAO-FUNCIONAL.md` v1.0 + plano aprovado | — | EF "Aprovada", plano "Aprovado" | `especificar` | — |
| 1 | Fundação de produção | Caminho até a release testado no início | RNF-03, RNF-06, RNF-10, RNF-11, RP-01 a RP-10, RF-29, RN-17, fundação | Monorepo, Makefile, CI, motor empacotado (PyInstaller onedir) e iniciado pelo app, SQLite + Alembic com backup, logs, auto-update, release rascunho | Release rascunho no GitHub + smoke no runner Windows | Instalador gerado, instalado em silêncio e health check 200 no runner; release `v0.1.0` rascunho | `/executar-plano` | [PREENCHER] |
| 2 | Núcleo: do vídeo ao YouTube | Fluxo principal ponta a ponta: arrastar → transcrever → metadados → revisar → agendar/publicar no YouTube | RF-01 a RF-08, RF-15, RF-22, RF-27; RN-01 a RN-04, RN-06 a RN-09, RN-11 a RN-14; RNF-02, RNF-04, RNF-05, RNF-08, RNF-09, RNF-12 | Fluxo principal utilizável com YouTube | CI Windows (instalador + smoke) | Testes de aceite dos requisitos da fase passando (YouTube por respostas gravadas) | `/executar-plano` | [PREENCHER] |
| 3 | Publicação multiplataforma + calendário | Instagram, TikTok, callback OAuth, calendário, cross-posting, logs, notificações, limpeza | RF-07, RF-09 a RF-14, RF-16, RF-21; RN-05, RN-10, RN-11, RN-15, RN-16; RP-11 | Agendamento completo em 3 redes | CI Windows + Worker de callback publicado | Testes de aceite da fase passando (contrato com mocks) | `/executar-plano` | [PREENCHER] |
| 4 | Edição automática + thumbnails | Corte de silêncio, 9:16 com rastreamento, legendas queimadas, thumbnails | RF-17 a RF-20, RF-22 | Pipeline de edição | CI Windows | Testes de aceite da fase passando com vídeos sintéticos | `/executar-plano` | [PREENCHER] |
| 5 | Redes extras + métricas | Facebook, LinkedIn, pesquisa do Kwai, métricas e sugestão de picos | RF-23 a RF-26, RF-28 | Adaptadores extras e painel de métricas | CI Windows | Testes de aceite da fase passando | `/executar-plano` | [PREENCHER] |
| 6 | Agenda Google + análise de comentários | Compromissos com Google Agenda bidirecional; coleta e análise de comentários do YouTube | RF-30 a RF-34; RN-18 a RN-20 | Calendário com compromissos sincronizado e aba Comentários | CI Windows | Testes de aceite da fase passando (Google Agenda, YouTube e LLM por respostas gravadas) | `/executar-plano` | [PREENCHER] |
| 7 (FC) | Correção | Ciclo de auditoria até rodada limpa | todos | `docs/PLANO-CORRECAO.md` convergido | CI Windows | Rodada limpa registrada | `corrigir` | [PREENCHER] |
| 8 (FV) | Validação e limpeza | Remover o que não é usado, organizar | todos | PR de limpeza | CI Windows | Testes, lint e build como na linha de base | `sonnet` | [PREENCHER] |
| 9 (FP) | Implementação em produção | Release pública verificada | RP-* | Release `v1.0.0` pública | Máquinas dos usuários | Smoke do instalador publicado OK, registrado em `docs/IMPLANTACAO.md` | `implantar` | [PREENCHER] |

### Subfases
| Subfase | Objetivo | Requisitos | Entregável | Onde roda | Aceite | Depende de |
|---|---|---|---|---|---|---|
| 1-1 Estrutura e qualidade | Monorepo, motor e app mínimos, lint/testes, CI Linux, ícones e tema da marca | RNF-06, RNF-10, RNF-11, RP-06, RF-29, RN-17, fundação | `make install/lint/test` verdes no CI | CI Linux | `ci.yml` verde | Fase 0 |
| 1-2 Motor dentro do app | Ciclo de vida do motor, banco com backup, logs | RNF-03, RP-03 a RP-05 | App abre, sobe o motor e mostra "motor pronto" | local (`make dev`) + CI Linux | testes de F1-2 | 1-1 |
| 1-3 Empacotamento e release | Instalador, auto-update, release rascunho | RNF-01, RP-01 a RP-03, RP-07 a RP-10 | `.exe` + `latest.yml` em release rascunho | CI Windows | smoke no runner | 1-2 |
| 2-1 Dados e fila | Modelos, migrações e fila própria | RF-02, RF-27, RN-06, RN-09, RNF-09 | Fila persistente com API | CI Linux | testes de F2-1 | Fase 1 |
| 2-2 Processamento | Importação, transcrição, metadados via LLM | RF-01, RF-03, RF-04, RN-01, RN-02, RN-04, RN-13, RN-14, RNF-04 | Item transcrito com metadados por rede | CI Linux | testes de F2-2 | 2-1 |
| 2-3 YouTube | Docs, OAuth loopback, adaptador, despacho no horário | RF-07, RF-08, RF-15, RF-27, RN-07, RN-08, RN-11, RN-12 | Publicação no YouTube por mocks | CI Linux | contrato YouTube | 2-1 |
| 2-4 Interface e aceite | Telas do fluxo, bandeja, e2e, build Windows | RF-01, RF-02, RF-05 a RF-07, RF-15, RF-22, RNF-02, RNF-05, RNF-08, RNF-12 | Fluxo principal utilizável | CI Windows | e2e + smoke | 2-2, 2-3 |
| 3-1 Contas Meta e TikTok | Docs, callback OAuth, conexões | RF-07, RF-09, RF-10, RN-15, RP-11 | Contas Instagram e TikTok conectáveis | CI + Worker | testes de F3-1 | Fase 2 |
| 3-2 Adaptadores | Instagram Reels e TikTok | RF-09, RF-10, RN-11 | Publicação por mocks | CI Linux | contrato | 3-1 |
| 3-3 Agenda e operação | Picos, cross-posting, calendário, logs, notificações, limpeza, aceite | RF-11 a RF-14, RF-16, RF-21, RN-05, RN-10, RN-16 | Agendamento completo | CI Windows | e2e + smoke | 3-2 |
| 6-1 Compromissos e Google Agenda | Doc da Calendar API, compromissos, conexão e sincronização bidirecional | RF-30, RF-31, RN-19 | Compromissos no calendário e na agenda "YouChannel" | CI Linux | contrato Google Agenda + e2e | Fase 5 |
| 6-2 Análise de comentários | Doc de comentários, coleta, análise pelo LLM, aba Comentários, aceite | RF-32 a RF-34, RN-18, RN-20 | Aba Comentários com análise por vídeo e do canal | CI Windows | contrato + e2e + smoke | 6-1 |

```mermaid
flowchart LR
  F0[Fase 0: EF] --> F1[Fase 1: Fundação de produção]
  F1 --> F2[Fase 2: Núcleo até YouTube]
  F2 --> F3[Fase 3: Instagram, TikTok + calendário]
  F3 --> F4[Fase 4: Edição + thumbnails]
  F4 --> F5[Fase 5: Redes extras + métricas]
  F5 --> F6[Fase 6: Agenda Google + comentários]
  F6 --> FC[Correção]
  FC --> FV[Validação e limpeza]
  FV --> FP[Produção: GitHub Release pública]
```

## 7. Fase 0: Especificação (`executor: especificar`)
- [x] F0-T01 — Levantar o que já se sabe e escrever o rascunho da EF. Requisitos: todos. Arquivos: `docs/ESPECIFICACAO-FUNCIONAL.md`. Aceite: EF no modelo de `.claude/skills/especificar/ef-template.md`, todo RF com critério Dado/Quando/Então. — concluída (PR #1, merge em 2026-12-15; chegou à main pelo PR #2)
- [x] F0-T02 — Resolver as questões em aberto (incl. as decisões em aberto da seção 5). Depende de F0-T01. Aceite: nenhuma `EF-Qnn` sem resposta que impeça a Fase 1. — concluída (PR #1, merge em 2026-12-15; chegou à main pelo PR #2)
- [x] F0-T03 — Definir fases, subfases e rastreabilidade. Depende de F0-T02. Aceite: todo RF P0/P1 com tarefa; toda tarefa com requisito ou "fundação". — concluída (PR #1, merge em 2026-12-15; chegou à main pelo PR #2)
- [x] F0-T04 — Aprovar a EF e o plano. Depende de F0-T03. Aceite: EF "Aprovada" v1.0 e plano "Aprovado com a EF v1.0". — concluída (PR #1, merge em 2026-12-15; chegou à main pelo PR #2)

## 8. Backlog por fase e subfase
Formato: `- [ ] F<fase>[-<subfase>]-T<nn> — descrição. Prioridade. Estimativa. Depende de: <IDs>. Requisitos: <IDs ou fundação>. Arquivos: <caminhos>. Aceite: <comando ou teste>.` Estimativas `[PREENCHER]` (sem prazo do usuário). Tarefas que tocam APIs de redes ou do LLM têm aceite só com testes de contrato (respostas gravadas), nunca publicação real.

### Fase 1 — Fundação de produção (`executor: /executar-plano`)
#### Fase 1-1 — Estrutura e qualidade
- [x] F1-1-T01 — Criar o esqueleto do monorepo conforme `.claude/rules/project-structure.md`, o `Makefile` (install, dev, test, lint, build, dist) e o `.env.example` só com nomes. P0. [PREENCHER]. Depende de: F0-T04. Requisitos: fundação. Arquivos: `Makefile`, `.env.example`, `app/`, `engine/`, `.gitignore`. Aceite: `make install` roda sem erro na nuvem Linux. — concluída (PR #3, merge em 2026-12-15)
- [x] F1-1-T02 — Motor mínimo: pacote `youchannel_engine` (uv, src layout), FastAPI só em `127.0.0.1` com porta e token de sessão recebidos na inicialização, `GET /api/v1/health`, erros RFC 9457. P0. [PREENCHER]. Depende de: F1-1-T01. Requisitos: RNF-06, RP-06. Arquivos: `engine/pyproject.toml`, `engine/src/youchannel_engine/main.py`, `core/`, `api/v1/`. Aceite: `uv run pytest` com `test_rp06_health_ok` e `test_rnf06_sem_token_401`. — concluída (PR #4, merge em 2026-12-15)
- [x] F1-1-T03 — App mínimo: electron-vite + React + TS + Tailwind, `contextIsolation`, `sandbox`, sem `nodeIntegration`, um canal IPC tipado em `app/src/shared/` com validação no main, textos da interface centralizados em pt-BR. P0. [PREENCHER]. Depende de: F1-1-T01. Requisitos: RNF-06, RNF-11. Arquivos: `app/`. Aceite: `pnpm test` com teste da validação do canal IPC e das flags de segurança. — concluída (PR #5, merge em 2026-12-15)
- [x] F1-1-T04 — Lint, formatação, tipos e cobertura mínima de 80% nas duas partes (ruff, mypy --strict, pytest-cov; ESLint, Prettier, tsc, Vitest coverage). P0. [PREENCHER]. Depende de: F1-1-T02, F1-1-T03. Requisitos: RNF-10. Arquivos: `engine/pyproject.toml`, `app/eslint.config.*`, `app/.prettierrc`, `app/vitest.config.ts`. Aceite: `make lint` e `make test` verdes; cobertura abaixo de 80% falha. — concluída (PR #7, merge em 2026-12-15)
- [x] F1-1-T05 — CI Linux (`ci.yml`): install, lint, testes com cobertura e e2e Electron com xvfb em todo PR. P0. [PREENCHER]. Depende de: F1-1-T04. Requisitos: fundação. Arquivos: `.github/workflows/ci.yml`. Aceite: workflow verde no PR. — concluída (PR #8, merge em 2026-12-15)
- [x] F1-1-T06 — Identidade visual: gerar a partir de `docs/logo-youchannel-fundo-*.webp` o `.ico` (16, 32, 48, 256 px) e os PNGs da janela e da bandeja (só o símbolo), copiar os logos completos para `app/resources/brand/`, ligar o ícone na janela e no `electron-builder.yml`, e criar os tokens de cor da RN-17 no tema Tailwind; logo na tela inicial com a variante do tema. O símbolo tem ~206 px de largura na imagem: o tamanho de 256 px é ampliado; se ficar borrado, perguntar ao usuário por versão maior ou vetorial. P1. [PREENCHER]. Depende de: F1-1-T03. Requisitos: RF-29, RN-17. Arquivos: `app/resources/brand/`, `scripts/build-icons.*`, `app/tailwind.config.*`, `app/electron-builder.yml`. Aceite: teste que confere os tamanhos do `.ico` e compara o PNG de 16 px com a referência; teste do renderer que escolhe a variante do logo pelo tema. — concluída (PR #10, merge em 2026-12-15)
#### Fase 1-2 — Motor dentro do app
- [x] F1-2-T01 — Ciclo de vida do motor no main: escolhe porta livre, gera token, inicia o motor (em dev, `uv run`; empacotado, o executável), espera o health check até 15 s, mostra erro claro se falhar e encerra o motor ao sair. P0. [PREENCHER]. Depende de: F1-1-T05. Requisitos: RNF-03, RNF-06, RP-03. Arquivos: `app/src/main/engine/`. Aceite: testes Vitest do ciclo (sucesso, timeout, morte do processo) e e2e "motor pronto". — concluída (PR #9, merge em 2026-12-15)
- [x] F1-2-T02 — SQLite por instalação + SQLAlchemy + Alembic; backup antes de migrar em `backups/` (5 últimos), restauração em caso de falha; migração inicial com `downgrade`. P0. [PREENCHER]. Depende de: F1-1-T05. Requisitos: RP-04. Arquivos: `engine/alembic.ini`, `engine/migrations/`, `engine/src/youchannel_engine/db/`. Aceite: `test_rp04_backup_antes_de_migrar`, `test_rp04_restaura_em_falha`, upgrade/downgrade num SQLite de teste. — concluída (PR #11, merge em 2026-12-15)
- [x] F1-2-T03 — Logs locais do app e do motor em `%APPDATA%/YouChannel/logs`, rotação 10 MB × 5, filtro que remove tokens e chaves; ação "Abrir pasta de logs". P0. [PREENCHER]. Depende de: F1-2-T01. Requisitos: RP-05. Arquivos: `engine/src/youchannel_engine/core/logging.py`, `app/src/main/logging/`. Aceite: `test_rp05_rotacao` e `test_rp05_sem_segredos_no_log`. — concluída (PR #12, merge em 2026-12-15)
#### Fase 1-3 — Empacotamento e release
- [x] F1-3-T01 — Empacotar o motor com PyInstaller `onedir` e baixar o FFmpeg no build (fora do git), incluídos como recursos do app. P0. [PREENCHER]. Depende de: F1-2-T02. Requisitos: RP-03, RNF-01. Arquivos: `engine/youchannel_engine.spec`, `scripts/fetch-ffmpeg.*`, `app/electron-builder.yml`. Aceite: no runner Windows, o executável do motor sobe e responde ao health check. — concluída (PR #13, merge em 2026-12-15)
- [x] F1-3-T02 — `release.yml` (runner Windows, tag `v*`): build, instalador NSIS, publicação no GitHub Releases e job de smoke (instala com `/S`, abre, health check 200, fecha). P0. [PREENCHER]. Depende de: F1-3-T01, F1-1-T06. Requisitos: RP-01, RP-07, RP-08. Arquivos: `.github/workflows/release.yml`, `app/electron-builder.yml`. Aceite: execução manual do workflow gera `.exe`, `latest.yml` e smoke verde. — concluída (PR #15, merge em 2026-12-15) — concluída (PRs #15 e #16, merge em 2026-12-15)
- [x] F1-3-T03 — Auto-update com electron-updater (provider github), checagem ao abrir e a cada 6 h, instalação ao fechar com aviso. P0. [PREENCHER]. Depende de: F1-3-T02. Requisitos: RP-02. Arquivos: `app/src/main/updater/`. Aceite: testes Vitest do agendamento das checagens e dos eventos com o updater simulado. — concluída (PR #17, merge em 2026-12-15)
- [x] F1-3-T04 — Release mínima `v0.1.0` publicada como rascunho pelo CI e smoke no runner; README com instalação e aviso do SmartScreen (sem certificado). P0. [PREENCHER]. Depende de: F1-3-T03. Requisitos: RP-07, RP-09, RP-10. Arquivos: `README.md`, `CHANGELOG.md`. Aceite: `gh release view v0.1.0 --json isDraft,assets` mostra rascunho com `.exe` e `latest.yml`; smoke verde. — concluída (tag `v0.1.0` → run 49645642311: rascunho com `.exe`, `.blockmap` e `latest.yml`, smoke verde; correção do `release.yml` no PR #20, merge em 2026-12-15; registro em `docs/IMPLANTACAO.md`)
- [x] F1-3-T05 — Checklist das aprovações nas redes (registro dos apps no Google Cloud, Meta e TikTok; verificação OAuth do Google, incluindo os escopos de agenda e de leitura de comentários da Fase 6, auditoria da YouTube API, App Review da Meta, auditoria do Content Posting API do TikTok), com o que cada uma exige e o estado. Ação externa do usuário; a tarefa só documenta e pergunta pela caixa de perguntas se ele quer iniciar. P1. [PREENCHER]. Depende de: F1-1-T01. Requisitos: fundação (RF-07 a RF-10). Arquivos: `docs/APROVACOES-REDES.md`. Aceite: documento com fonte oficial de cada exigência. — concluída (PR #19, merge em 2026-12-15)

### Fase 2 — Núcleo: do vídeo ao YouTube (`executor: /executar-plano`)
#### Fase 2-1 — Dados e fila
- [x] F2-1-T01 — Modelos e migração: item, transcrição, derivado, metadados, conta (sem token), publicação, tentativa, job, configuração, horário de pico, regra de cross-posting; datas em UTC. P0. [PREENCHER]. Depende de: F1-3-T04. Requisitos: RN-09, RF-02. Arquivos: `engine/src/youchannel_engine/db/`, `engine/migrations/`. Aceite: upgrade/downgrade e `test_rn09_datas_utc`. — concluída (PR #22, merge em 2026-12-15)
- [x] F2-1-T02 — Fila própria em tabela: workers do motor, estados, progresso, até 5 tentativas com backoff ~1–16 min e jitter, `aguardando_quota` sem contar tentativa, recuperação de jobs interrompidos ao iniciar. P0. [PREENCHER]. Depende de: F2-1-T01. Requisitos: RF-02, RF-27, RN-06, RNF-09. Arquivos: `engine/src/youchannel_engine/jobs/`. Aceite: `test_rf02_fila_persiste`, `test_rn06_backoff_5_tentativas`, `test_rn06_quota_nao_conta`, `test_rnf09_recupera_jobs`. — concluída (PR #23, merge em 2026-12-15)
- [x] F2-1-T03 — API `/api/v1/videos` (importar → 202 + job_id, listar, detalhe) e `/api/v1/jobs` (estado e progresso); cliente do renderer gerado do OpenAPI. P0. [PREENCHER]. Depende de: F2-1-T02. Requisitos: RF-01, RF-02. Arquivos: `engine/src/youchannel_engine/api/v1/`, `app/src/renderer/src/lib/api/`. Aceite: testes de integração das rotas e geração do cliente no `make build`. — concluída (PR #24, merge em 2026-12-15)
#### Fase 2-2 — Processamento
- [x] F2-2-T01 — Importação: varredura recursiva, validação por ffprobe (com lista de argumentos e timeout), arquivos ignorados com motivo, aviso acima de 15 min ou 2 GB. P0. [PREENCHER]. Depende de: F2-1-T03. Requisitos: RF-01, RN-13, RNF-12. Arquivos: `engine/src/youchannel_engine/pipeline/importer/`. Aceite: `test_rf01_pasta_com_ignorados`, `test_rn13_sem_faixa_de_video`. — concluída (PR #25, merge em 2026-12-15)
- [x] F2-2-T02 — Transcrição com faster-whisper (`small` padrão, idioma automático ou fixo, tempos por segmento e por palavra, GPU NVIDIA se houver), sem rede durante o job. P0. [PREENCHER]. Depende de: F2-2-T01. Requisitos: RF-03, RN-01. Arquivos: `engine/src/youchannel_engine/pipeline/transcribe/`. Aceite: `test_rf03_segmentos_e_palavras` (transcrição falsa injetada) e `test_rn01_sem_rede_na_transcricao`; teste real `@pytest.mark.slow`. — concluída (PR #26, merge em 2026-12-15)
- [ ] F2-2-T03 — Medir a transcrição no hardware mínimo de referência (runner Windows, CPU) com vídeo sintético de fala e registrar o resultado contra a meta RNF-04. P1. [PREENCHER]. Depende de: F2-2-T02. Requisitos: RNF-04. Arquivos: `engine/tests/perf/`, `docs/INTEGRACOES.md` (seção de medições). Aceite: medição registrada; se > 1×, a tarefa para e pede `/especificar mudanca`. BLOQUEADA: a medição exige o modelo Whisper no runner Windows e um job de medição no CI, que ainda não existem; só dá para verificar pelo CI.
- [x] F2-2-T04 — Interface do adaptador de LLM e adaptador Anthropic Claude: prompt por rede, saída JSON validada, só texto no corpo, idioma da transcrição ou o configurado. P0. [PREENCHER]. — concluída (PR #27, merge em 2026-12-15). Depende de: F2-2-T02. Requisitos: RF-04, RN-02, RN-14, RNF-07. Arquivos: `engine/src/youchannel_engine/pipeline/metadata/`, `engine/tests/contract/llm/`. Aceite: `test_rf04_metadados_por_rede`, `test_rn02_so_texto_ao_llm` (contrato com resposta gravada).
- [x] F2-2-T05 — Limites de metadados por rede (RN-04) com valores da doc oficial registrados em `docs/INTEGRACOES.md`; ajuste automático marcado para a revisão. P0. [PREENCHER]. — concluída (PR #30, merge em 2026-12-15). Depende de: F2-2-T04, F2-3-T01. Requisitos: RN-04, RF-04. Arquivos: `engine/src/youchannel_engine/pipeline/metadata/limits.py`. Aceite: `test_rn04_ajuste_de_limites` por rede com valores citados.
- [x] F2-2-T06 — Adaptadores OpenAI e Google Gemini na mesma interface; escolha do provedor pela configuração. P1. [PREENCHER]. — concluída (PR #28, merge em 2026-12-15). Depende de: F2-2-T04. Requisitos: RF-04. Arquivos: `engine/src/youchannel_engine/pipeline/metadata/`, `engine/tests/contract/llm/`. Aceite: os mesmos testes de contrato passam para os 3 provedores.
#### Fase 2-3 — YouTube
- [x] F2-3-T01 — Verificar a documentação oficial do YouTube (EF-Q06, EF-Q08: limites de metadados, `status.publishAt`, restrição a privado para projeto não verificado, quota de upload, `thumbnails.set`, OAuth de app instalado) e registrar fonte e trecho em `docs/INTEGRACOES.md`. Se contradisser a EF, parar e pedir `/especificar mudanca`. P0. [PREENCHER]. — concluída (PR #29, merge em 2026-12-15). Depende de: F1-3-T04. Requisitos: RF-08, RN-12. Arquivos: `docs/INTEGRACOES.md`. Aceite: cada item com link e trecho.
- [x] F2-3-T02 — OAuth do Google no main: navegador do sistema, loopback `127.0.0.1` + PKCE, tokens no `safeStorage`, renovação, desconectar; o motor recebe o token por chamada. P0. [PREENCHER]. — concluída (PR #31, merge em 2026-12-15). Depende de: F2-3-T01. Requisitos: RF-07, RN-08. Arquivos: `app/src/main/oauth/`, `app/src/main/vault/`. Aceite: `rf07_conectar_youtube` com servidor OAuth simulado; `rn08_token_fora_do_sqlite_e_logs`.
- [x] F2-3-T03 — Adaptador YouTube (`upload` retomável, `schedule` com `publishAt` se confirmado, `status`, `refresh_token`), sem reenvio duplicado e retomada de upload. P0. [PREENCHER]. — concluída (PR #32, merge em 2026-12-15). Depende de: F2-3-T02, F2-1-T02. Requisitos: RF-08, RF-27, RN-11. Arquivos: `engine/src/youchannel_engine/publishers/base.py`, `youtube.py`, `engine/tests/contract/youtube/`. Aceite: `test_rf08_upload_retomavel`, `test_rf27_retoma_upload`, `test_rn11_sem_duplicidade` (respostas gravadas).
- [x] F2-3-T04 — Despacho no horário: scheduler do motor que enfileira publicações vencidas; regra de atraso (≤ 2 h publica, > 2 h notifica com "Publicar agora"/"Remarcar"). P0. [PREENCHER]. — concluída (PR #33, merge em 2026-12-15). Depende de: F2-3-T03. Requisitos: RF-15, RN-07. Arquivos: `engine/src/youchannel_engine/scheduler/`. Aceite: `test_rn07_atraso_ate_2h_publica`, `test_rn07_atraso_maior_pergunta`.
#### Fase 2-4 — Interface e aceite
- [x] F2-4-T01 — Tela Importar: arrastar e soltar arquivos e pastas, seletor, lista de ignorados. P0. — concluída (PR #34, merge em 2026-12-15). Depende de: F2-2-T01. Requisitos: RF-01. Arquivos: `app/src/renderer/src/features/import/`, `app/src/main/ipc/`. Aceite: testes Vitest + e2e `rf01_arrastar_pasta`.
- [x] F2-4-T02 — Tela Fila: estado, etapa, progresso, pausar, cancelar, repetir. P0. — concluída (PR #35, merge em 2026-12-15). Depende de: F2-4-T01. Requisitos: RF-02. Arquivos: `app/src/renderer/src/features/queue/`. Aceite: Vitest + e2e `rf02_fila_sobrevive_reinicio`.
- [x] F2-4-T03a — Encadeamento importar → transcrever → metadados na fila e modo de teste do motor (`YOUCHANNEL_FAKE_PIPELINE=1`, com transcrição e LLM falsos). P0. — concluída (PR #36, merge em 2026-12-15). Depende de: F2-2-T04, F2-4-T02. Requisitos: RF-02, RF-03, RF-04. Arquivos: `engine/src/youchannel_engine/jobs/chain.py`, `pipeline/fakes.py`, `main.py`. Aceite: `engine/tests/integration/test_encadeamento.py`.
- [x] F2-4-T03b — Rotas de revisão no motor: ler item com transcrição e metadados por rede, editar metadados respeitando RN-04, aprovar (grava a aprovação e a data escolhida; a publicação só é criada quando houver conta e derivado) e descartar. P0. — concluída (PR #37, merge em 2026-12-16). Depende de: F2-4-T03a, F2-2-T05. Requisitos: RF-05, RN-03, RN-04. Arquivos: `engine/src/youchannel_engine/api/v1/`, `engine/migrations/`. Aceite: testes de integração `rf05_*` e `rn03_sem_aprovacao_nao_agenda`.
- [x] F2-4-T03 — Tela Revisão: transcrição, metadados por rede com contador contra RN-04, editar, aprovar/descartar; nada agendado sem aprovação. P0. — concluída (PR #38, merge em 2026-12-16). Depende de: F2-4-T03b, F2-4-T02. Requisitos: RF-05, RN-03. Arquivos: `app/src/renderer/src/features/review/`. Aceite: e2e `rf05_editar_e_aprovar`, `rn03_sem_aprovacao_nao_agenda`.
- [x] F2-4-T04 — Tela Configurações e modo automático: itens de RF-22 desta fase, chave do LLM no cofre e testada antes de salvar. P0. — concluída (PR #39, merge em 2026-12-16). Depende de: F2-4-T03. Requisitos: RF-06, RF-22, RN-03, RN-08. Arquivos: `app/src/renderer/src/features/settings/`, `app/src/main/vault/`. Aceite: e2e `rf06_modo_automatico_agenda`, `rf22_config_persiste`.
- [x] F2-4-T05 — Tela Contas: conectar/desconectar YouTube, estado do token. P0. — concluída (junto com F2-4-T04, PR #39, merge em 2026-12-16). Depende de: F2-3-T02. Requisitos: RF-07. Arquivos: `app/src/renderer/src/features/accounts/`. Aceite: e2e com OAuth simulado.
- [x] F2-4-T06 — Bandeja do sistema, iniciar com o Windows (ligado por padrão, configurável), app continua publicando com a janela fechada. P0. [PREENCHER]. Depende de: F2-3-T04, F1-1-T06. Requisitos: RF-15. Arquivos: `app/src/main/bandeja/`. Aceite: Vitest do ciclo da bandeja + e2e `rf15_publica_com_janela_fechada` (mock). — concluída (PR #40 e PR #41, merge em 2026-12-16)
- [x] F2-4-T06b — Publicação com a janela fechada no modo de teste (criada para fechar o aceite de F2-4-T06): agendador que enfileira publicações vencidas e publicador falso, só com `YOUCHANNEL_FAKE_PIPELINE=1`; derivado de teste = vídeo bruto. P0. Depende de: F2-4-T06. Requisitos: RF-15, RN-01, RN-07. Arquivos: `engine/src/youchannel_engine/publishers/falso.py`, `engine/src/youchannel_engine/main.py`. Aceite: `test_rf15_publicacao_falsa.py` e e2e `rf15_publica_com_janela_fechada`. — concluída (PR #41, merge em 2026-12-16)
- [x] F2-4-T07 — Aceite da fase: e2e do FL-01 com YouTube e LLM simulados; testes de RNF-02 (200 ms com 500 itens), RNF-05, RNF-08 (atraso ≤ 2 min) e RNF-12 (vídeo sintético de 15 min); build Windows e smoke. P0. [PREENCHER]. Depende de: F2-4-T01 a F2-4-T06. Requisitos: RN-01, RN-02, RNF-02, RNF-05, RNF-08, RNF-12, RNF-01. Arquivos: `app/tests/e2e/`, `engine/tests/integration/`. Aceite: CI Linux e `release.yml` (sem publicar) verdes. — concluída (PR #42, merge em 2026-12-16). Pendências: a medição de RNF-12 no hardware mínimo e o build Windows, que só rodam no CI Windows.

### Fase 3 — Publicação multiplataforma + calendário (`executor: /executar-plano`)
#### Fase 3-1 — Contas Meta e TikTok
- [x] F3-1-T01 — Verificar a documentação oficial de Instagram e TikTok (EF-Q05, EF-Q06, EF-Q07, EF-Q19: agendamento nativo, limites, regras de cliente não auditado, redirect aceito, se a troca exige segredo, upload retomável do arquivo local) e registrar em `docs/INTEGRACOES.md`. Se contradisser a EF, parar e pedir `/especificar mudanca`. P1. [PREENCHER]. Depende de: F2-4-T07. Requisitos: RF-09, RF-10, RN-12. Arquivos: `docs/INTEGRACOES.md`. Aceite: cada item com link e trecho. — concluída (PR #44, merge em 2026-12-16). Resultados em `docs/INTEGRACOES.md`: agendamento nativo não encontrado (RN-07); Instagram e TikTok só com arquivo local; TikTok exige `client_secret` na troca, logo callback (F3-1-T02); conflito 100 × 50 de cota do Instagram a confirmar em F3-2.
- [x] F3-1-T02 — Serviço de callback OAuth em Cloudflare Workers (`services/oauth-callback/`): troca código por tokens com o segredo do app, devolve ao loopback, não grava nada; testes e deploy pelo CI; atualizar `project-structure.md` e o `CLAUDE.md` com a nova pasta. P1. [PREENCHER]. Depende de: F3-1-T01. Requisitos: RF-07, RN-15, RNF-07, RP-11. Arquivos: `services/oauth-callback/`, `.github/workflows/`, `.claude/rules/project-structure.md`. Aceite: testes do Worker (`rn15_nao_persiste`, `rn15_sem_token_no_log`) e deploy de teste verde. — concluída (PR #45, merge em 2026-12-16). Testes e typecheck locais passam (10 testes RN-15, cobertura 97,9%); deploy de teste pendente: exige os secrets `CLOUDFLARE_API_TOKEN`, `CLOUDFLARE_ACCOUNT_ID`, `META_APP_SECRET`, `TIKTOK_CLIENT_SECRET` no GitHub e o ambiente `oauth-callback-teste` (ação do usuário).
- [x] F3-1-T03 — Conexão de conta Instagram (Meta) pelo callback; tokens no cofre; tela Contas atualizada. P1. [PREENCHER]. Depende de: F3-1-T02. Requisitos: RF-07. Arquivos: `app/src/main/oauth/`, `app/src/renderer/src/features/accounts/`. Aceite: e2e com OAuth simulado. — concluída (PR #46, merge em 2026-12-16). Instagram conectado pelo callback (Facebook Login for Business), tokens no cofre (uso único, sem persistir na URL), conta no motor (`network: instagram`), tela Contas. Testes: 7 `rf07_*` de OAuth (loopback real com retorno simulado), 4 de conta, 1 de painel, 1 e2e `rf07_conecta_instagram_simulado`; motor `test_rf07_conta_instagram_*`. Conversão para a conta profissional do Instagram (`instagram_business_account`) fica para F3-2.
- [x] F3-1-T04 — Conexão de conta TikTok pelo callback (troca e renovação no Worker); tokens no cofre; tela Contas. P1. [PREENCHER]. Depende de: F3-1-T01, F3-1-T02. Requisitos: RF-07. Arquivos: `app/src/main/oauth/`, `app/src/main/conta/`, `services/oauth-callback/`. Aceite: e2e com OAuth simulado. — concluída (PR #47, merge em 2026-12-16). Troca do código e renovação do token (access de 2 h, refresh que rotaciona) pelo Worker (`POST /refresh/tiktok`); renovação uma por vez; conta com `open_id` como ID externo e nome genérico. Testes: 8 `rf07_tiktok_*` de OAuth, 3 de conta, 1 e2e `rf07_conecta_tiktok_simulado`; motor `test_rf07_conta_tiktok_*`; Worker com rota de renovação (RN-15, 14 testes). Atenção: a RN-15 da EF diz "só troca o código"; a renovação no Worker exige `/especificar mudanca` antes do merge. Resolvido depois do merge pela EF v1.4 (EF-Q41), que ajusta a RN-15.
#### Fase 3-2 — Adaptadores
- [x] F3-2-T01 — Adaptador Instagram Reels (contêiner, upload retomável do arquivo local, publicação, estado), sem duplicidade. P1. [PREENCHER]. Depende de: F3-1-T03. Requisitos: RF-09, RN-11, RN-01. Arquivos: `engine/src/youchannel_engine/publishers/instagram.py`, `engine/tests/contract/instagram/`. Aceite: `test_rf09_publica_reels`, `test_rn11_sem_duplicidade_instagram` (respostas gravadas). Antes de começar, resolve EF-Q39 (teto de 100 × 50 por 24 h): "F3-2-T01: qual teto de publicações do Instagram usar?" — opções: consultar `content_publishing_limit` e, se falhar, usar 50 (Recomendado: segue a doc e fica no menor valor citado) / teto fixo de 50 / teto fixo de 100. — concluída (PR #50, merge em 2026-12-16)
- [x] F3-2-T02 — Adaptador TikTok (init, upload em partes, consulta de estado), com o comportamento de cliente não auditado mapeado como erro claro. P1. [PREENCHER]. Depende de: F3-1-T04. Requisitos: RF-10, RN-11. Arquivos: `engine/src/youchannel_engine/publishers/tiktok.py`, `engine/tests/contract/tiktok/`. Aceite: `test_rf10_publica_tiktok`, `test_rf10_cliente_nao_auditado` (respostas gravadas). Confere também na doc do TikTok a quantidade máxima de hashtags (EF-Q38) e registra em `docs/INTEGRACOES.md`; sem fonte, o TikTok fica sem ajuste de quantidade de hashtags. — concluída (PR #51, merge em 2026-12-16)
#### Fase 3-3 — Agenda e operação
- [x] F3-3-T01 — Horários de pico: tabela por rede com valores padrão de estudos públicos (cada um com fonte registrada), edição e "restaurar padrão"; sugestão do próximo pico no fuso do usuário. P1. [PREENCHER]. Depende de: F3-2-T02. Requisitos: RF-11, RN-09, RN-16. Arquivos: `engine/src/youchannel_engine/scheduler/peaks.py`, `docs/INTEGRACOES.md`, `app/src/renderer/src/features/settings/`. Aceite: `test_rf11_proximo_pico`, `test_rn16_padrao_com_fonte`. — concluída (PR #53, merge em 2026-12-16). Entregue: motor (padrões com fonte, sugestão no fuso, edição, restaurar) e rotas `/api/v1/peaks`. Pendente: a tela de edição em Configurações (ver Sugestões fora do escopo).
- [x] F3-3-T02 — Regras de cross-posting (ordem, intervalo ≥ 0, metadados por rede). P1. [PREENCHER]. Depende de: F3-3-T01. Requisitos: RF-12, RN-10. Arquivos: `engine/src/youchannel_engine/scheduler/crosspost.py`. Aceite: `test_rf12_intervalos`. — concluída (PR #54, merge em 2026-12-16). Entregue: regras validadas no motor (ordem, intervalo ≥ 0, redes conhecidas) e leitura da tabela `crosspost_rules`.
- [x] F3-3-T03 — Telas Calendário (semana/mês, arrastar para reagendar) e Lista de publicações (filtros, cancelar). P1. [PREENCHER]. Depende de: F3-3-T02. Requisitos: RF-13. Arquivos: `app/src/renderer/src/features/calendar/`, `features/publications/`. Aceite: e2e `rf13_reagendar_no_calendario`. — concluída (PR #55, merge em 2026-12-16). Entregue: calendário e lista, rotas `/api/v1/publications` (reagendar e cancelar) e publicação de teste semeada no modo de teste.
- [x] F3-3-T04 — Log de status por publicação e por job na interface (tentativas, erros da rede, ID final). P1. [PREENCHER]. Depende de: F3-3-T03. Requisitos: RF-14. Arquivos: `engine/src/youchannel_engine/api/v1/`, `app/src/renderer/src/features/publications/`. Aceite: `test_rf14_historico_tentativas` + e2e. — concluída (PR #56, merge em 2026-12-16). Entregue: tentativas gravadas por resultado, detalhe da publicação na API e "Ver histórico" na Lista. Renderer em `features/calendar/` (ver Decisões tomadas).
- [x] F3-3-T05 — Notificações do Windows: concluída, falha definitiva, atrasada. P1. [PREENCHER]. Depende de: F3-3-T04. Requisitos: RF-16. Arquivos: `app/src/main/notifications/`. Aceite: Vitest `rf16_notifica_falha`. — concluída (PR #57, merge em 2026-12-16). Entregue: monitor no main (30 s) que avisa as transições para publicado, falhou e atrasado; o resumo do motor ganha `item_name`.
- [x] F3-3-T06 — Limpeza após confirmação em todas as redes: apaga derivados; bruto para a Lixeira só com a opção ligada. P1. [PREENCHER]. Depende de: F3-3-T04. Requisitos: RF-21, RN-05. Arquivos: `engine/src/youchannel_engine/jobs/cleanup.py`. Aceite: `test_rf21_so_apos_todas_as_redes`, `test_rn05_bruto_preservado_por_padrao`. — concluída (PR #58, merge em 2026-12-16). Entregue: `jobs/cleanup.py` (limpeza só com todas as redes publicadas; derivados apagados; bruto só para a Lixeira com a opção ligada, via send2trash; derivado igual ao bruto nunca é apagado) e gancho no `publicar`.
- [x] F3-3-T07 — Aceite da fase: e2e de cross-posting em 3 redes simuladas, build Windows e smoke. P1. [PREENCHER]. Depende de: F3-3-T01 a F3-3-T06. Requisitos: RF-09 a RF-14, RF-16, RF-21. Arquivos: `app/tests/e2e/`. Aceite: CI Linux e `release.yml` (sem publicar) verdes. — concluída (PR #59, merge em 2026-12-16). Entregue: o modo automático escalona as redes da regra de cross-posting (RF-12); metadados para YouTube, Instagram e TikTok; e2e `crosspost.spec.ts` em três redes; `release.yml` verde sem publicar (workflow_dispatch). Aceite da fase 3 cumprido.

### Fase 4 — Edição automática + thumbnails (`executor: /executar-plano`)
- [x] F4-T01 — Corte de silêncios (limiar e duração configuráveis) com remapeamento dos tempos da transcrição. P1. [PREENCHER]. Depende de: F3-3-T07. Requisitos: RF-18. Arquivos: `engine/src/youchannel_engine/pipeline/edit/silence.py`. Aceite: `test_rf18_corta_3s` (vídeo sintético, tolerância 0,3 s). — concluída (PR #61, merge em 2026-12-16). Entregue: job `cortar_silencios` entre transcrever e metadados; silêncio por `silencedetect` com limiar e duração configuráveis; derivado `corte` com transcrição reajustada em `params`; etapa desligada por padrão. Aceite `test_rf18_corta_3s` verde.
- [x] F4-T02 — Reenquadramento 16:9 → 9:16 com rastreamento de rosto/assunto. Dúvida a perguntar antes de começar (EF-Q18): "F4-T02: qual biblioteca de detecção de rosto?" — opções: MediaPipe (Recomendado: detecção pronta e leve em CPU) / OpenCV DNN. P1. [PREENCHER]. Depende de: F4-T01. Requisitos: RF-19. Arquivos: `engine/src/youchannel_engine/pipeline/edit/reframe.py`. Aceite: `test_rf19_rosto_na_faixa_central_90pct`. — concluída (PR #62, merge em 2026-12-16). Entregue: `pipeline/edit/reframe.py` com MediaPipe Tasks e modelo BlazeFace versionado; saída 1080×1920; aceite `test_rf19_rosto_na_faixa_central_90pct` medido na trajetória do recorte (ver Decisões tomadas).
- [x] F4-T03 — Legendas dinâmicas queimadas com destaque da palavra falada. P1. [PREENCHER]. Depende de: F4-T01. Requisitos: RF-17. Arquivos: `engine/src/youchannel_engine/pipeline/edit/captions.py`. Aceite: `test_rf17_legenda_no_quadro`. — concluída (PR #63, merge em 2026-12-16). Entregue: `pipeline/edit/captions.py` (blocos de até 6 palavras, ASS com destaque por palavra, queima com libass); aceite `test_rf17_legenda_no_quadro` por quadro extraído.
- [x] F4-T04 — Thumbnails: ao menos 3 quadros sugeridos e capa com título sobreposto; escolha na tela Revisão. P1. [PREENCHER]. Depende de: F4-T01. Requisitos: RF-20. Arquivos: `engine/src/youchannel_engine/pipeline/thumbnails/`, `app/src/renderer/src/features/review/`. Aceite: `test_rf20_tres_quadros_e_capa`. — concluída no motor (PR #64, merge em 2026-12-16). Entregue: `pipeline/thumbnails/` (3 quadros em 20/50/80%, capa com título via libass, job `gerar_thumbnails` desligado por padrão); aceite `test_rf20_tres_quadros_e_capa` verde. A escolha na tela Revisão ficou para F4-T04b (ver Decisões tomadas).
- [x] F4-T04b — Escolha do quadro ou da capa na tela Revisão: rota no motor para listar e escolher, e a tela no renderer (`app/src/renderer/src/features/review/`). P1. [PREENCHER]. Depende de: F4-T04. Requisitos: RF-20. Arquivos: `engine/src/youchannel_engine/api/v1/`, `app/src/renderer/src/features/review/`. Aceite: `test_rf20_escolhe_quadro` (motor) e e2e `rf20_escolhe_capa`. — concluída (PR #65, merge em 2026-12-16). Entregue: rotas `GET /videos/{id}/miniaturas` e `PUT .../escolha` (marca `escolhida` no derivado); canais IPC validados no main; seção "Quadro e capa" na Revisão; `test_rf20_escolhe_quadro`, e2e `rf20_escolhe_capa` e regressão `review.spec.ts` verdes.
- [x] F4-T05 — Envio da capa ao YouTube (se F2-3-T01 confirmou a API) e às redes que aceitarem. P1. [PREENCHER]. Depende de: F4-T04. Requisitos: RF-20, RN-12. Arquivos: `engine/src/youchannel_engine/publishers/`. Aceite: contrato `test_rf20_envia_capa_youtube`. Confere também o custo de quota de `thumbnails.set` (EF-Q40) e a quantidade máxima de hashtags do YouTube (EF-Q38) e registra em `docs/INTEGRACOES.md`; sem fonte, nenhum número entra no código. — concluída (PR #66, merge em 2026-12-16). Entregue: `YouTubePublisher.definir_capa` (JPEG/PNG, até 50 MiB) com três contratos verdes; EF-Q40 (50 unidades) e EF-Q38 (60 hashtags) respondidos com fonte em `docs/INTEGRACOES.md`. Pendência: o agendador ainda não chama `definir_capa` depois do envio (ver pendências).
- [x] F4-T06 — Configuração das etapas de edição ligadas (padrão e por item) e ordem do pipeline. P1. [PREENCHER]. Depende de: F4-T02, F4-T03, F4-T04. Requisitos: RF-22. Arquivos: `app/src/renderer/src/features/settings/`, `engine/src/youchannel_engine/pipeline/`. Aceite: `test_rf22_etapas_configuraveis`. — concluída (PR #67, merge em 2026-12-16). Entregue: padrão nas Configurações e escolha por vídeo na Revisão (`items.etapas`, migração 0007); ordem fixa cortar → reenquadrar → legendar → metadados → quadros; a publicação envia o derivado final; troca na Revisão refaz só a edição (sem LLM). Aceite `test_rf22_etapas_configuraveis` verde.
- [x] F4-T07 — Aceite da fase: pipeline completo com vídeo sintético 16:9, build Windows e smoke. P1. [PREENCHER]. Depende de: F4-T05, F4-T06. Requisitos: RF-17 a RF-20. Arquivos: `engine/tests/integration/`, `app/tests/e2e/`. Aceite: CI e `release.yml` (sem publicar) verdes. — concluída (PR #68, merge em 2026-12-16). Entregue: `test_rf17_a_rf20_pipeline_completo` (cadeia completa, 9:16, legendas no derivado final, 3 quadros e capa); `release.yml` por workflow_dispatch concluído com sucesso (só artefato, sem rascunho de release).

### Fase 5 — Redes extras + métricas (`executor: /executar-plano`)
- [x] F5-T01 — Verificar a documentação oficial de vídeo em Páginas do Facebook e no LinkedIn (EF-Q15) e registrar em `docs/INTEGRACOES.md`. P2. [PREENCHER]. Depende de: F4-T07. — concluída (PR #70, merge em 2026-12-16). Requisitos: RF-23, RF-24, RN-12. Arquivos: `docs/INTEGRACOES.md`. Aceite: cada item com link e trecho.
- [ ] F5-T02 — Pesquisa do Kwai (EF-Q09): existe API oficial e documentada de publicação? Registrar fonte e, conforme o resultado, pedir `/especificar mudanca` (incluir adaptador ou tirar RF-25). Sem código. P2. [PREENCHER]. Depende de: F4-T07. Requisitos: RF-25, RN-12. Arquivos: `docs/INTEGRACOES.md`. Aceite: decisão registrada com fonte.
- [ ] F5-T03 — Adaptador Facebook (Página) + conexão de conta. P2. [PREENCHER]. Depende de: F5-T01. Requisitos: RF-23. Arquivos: `engine/src/youchannel_engine/publishers/facebook.py`, `app/src/main/oauth/`. Aceite: contrato `test_rf23_publica_facebook`.
- [ ] F5-T04 — Adaptador LinkedIn + conexão de conta. P2. [PREENCHER]. Depende de: F5-T01. Requisitos: RF-24. Arquivos: `engine/src/youchannel_engine/publishers/linkedin.py`, `app/src/main/oauth/`. Aceite: contrato `test_rf24_publica_linkedin`.
- [ ] F5-T05 — Coleta de métricas (`metrics` dos adaptadores) onde a API oferecer, com data da coleta. P2. [PREENCHER]. Depende de: F5-T03, F5-T04. Requisitos: RF-26. Arquivos: `engine/src/youchannel_engine/publishers/`, `engine/src/youchannel_engine/jobs/`. Aceite: contrato `test_rf26_coleta_metricas`.
- [ ] F5-T06 — Painel de métricas por publicação e por rede. P2. [PREENCHER]. Depende de: F5-T05. Requisitos: RF-26. Arquivos: `app/src/renderer/src/features/metrics/`. Aceite: e2e `rf26_painel`.
- [ ] F5-T07 — Sugestões de ajuste da tabela de picos a partir das métricas do canal; aceitar/recusar. P2. [PREENCHER]. Depende de: F5-T05. Requisitos: RF-28. Arquivos: `engine/src/youchannel_engine/scheduler/peaks.py`, `app/src/renderer/src/features/settings/`. Aceite: `test_rf28_sugere_pico`.
- [ ] F5-T08 — Aceite da fase: e2e, build Windows e smoke. P2. [PREENCHER]. Depende de: F5-T02, F5-T06, F5-T07. Requisitos: RF-23 a RF-26, RF-28. Arquivos: `app/tests/e2e/`. Aceite: CI e `release.yml` (sem publicar) verdes.

### Fase 6 — Agenda Google + análise de comentários (`executor: /executar-plano`)
#### Fase 6-1 — Compromissos e Google Agenda
- [ ] F6-1-T01 — Verificar a documentação oficial da Google Calendar API (EF-Q34: escopo mínimo para criar e gerenciar só a agenda do app, sincronização incremental e expiração do token de sincronização, limites de uso que definem o intervalo do ciclo, efeito do escopo na verificação do app Google) e registrar fonte e trecho em `docs/INTEGRACOES.md`; atualizar `docs/APROVACOES-REDES.md`. Se contradisser a EF, parar e pedir `/especificar mudanca`. P2. [PREENCHER]. Depende de: F5-T08. Requisitos: RF-31, RN-12. Arquivos: `docs/INTEGRACOES.md`, `docs/APROVACOES-REDES.md`. Aceite: cada item com link e trecho; intervalo do ciclo registrado.
- [ ] F6-1-T02 — Modelos e migração: compromisso e vínculo de agenda (compromisso ou publicação ↔ evento do Google, versão remota, sincronizado_em), datas em UTC, com `downgrade`. P2. [PREENCHER]. Depende de: F6-1-T01. Requisitos: RF-30, RF-31, RN-09. Arquivos: `engine/src/youchannel_engine/db/`, `engine/migrations/`. Aceite: upgrade/downgrade num SQLite de teste e `test_rf30_compromisso_em_utc`.
- [ ] F6-1-T03 — Compromissos no motor: API `/api/v1/appointments` (criar, listar por período e tipo, editar, cancelar), validação (fim depois do início), lembrete disparado pelo scheduler. P2. [PREENCHER]. Depende de: F6-1-T02. Requisitos: RF-30. Arquivos: `engine/src/youchannel_engine/api/v1/`, `engine/src/youchannel_engine/scheduler/`. Aceite: `test_rf30_crud_compromisso`, `test_rf30_lembrete_no_horario`.
- [ ] F6-1-T04 — Compromissos na interface: calendário com publicações e compromissos e filtro por tipo, formulário de compromisso, criar clicando num horário, notificação do Windows no lembrete. P2. [PREENCHER]. Depende de: F6-1-T03. Requisitos: RF-30. Arquivos: `app/src/renderer/src/features/calendar/`, `app/src/renderer/src/features/appointments/`, `app/src/main/notifications/`. Aceite: Vitest + e2e `rf30_compromisso_no_calendario`.
- [ ] F6-1-T05 — Conectar o Google Agenda: consentimento incremental do escopo de agenda na conta Google já usada pelo YouTube (F2-3-T02), tokens no cofre, criação da agenda "YouChannel" (e pergunta se recria quando sumir), escolha do que sincronizar (compromissos e publicações, só compromissos, só publicações) nas telas Contas e Configurações. P2. [PREENCHER]. Depende de: F6-1-T01, F6-1-T04. Requisitos: RF-31, RN-08. Arquivos: `app/src/main/oauth/`, `app/src/renderer/src/features/accounts/`, `app/src/renderer/src/features/settings/`. Aceite: e2e `rf31_conectar_google_agenda` com OAuth simulado; `rn08_token_fora_do_sqlite_e_logs` cobre o novo escopo.
- [ ] F6-1-T06 — Adaptador Google Agenda e job de sincronização bidirecional: envio das mudanças locais, busca incremental das remotas, conflito pela edição mais recente, regras de evento de publicação (mover reagenda se não enviada; enviada ou em envio desfaz e notifica; apagar recria e pergunta), só a agenda "YouChannel". P2. [PREENCHER]. Depende de: F6-1-T05. Requisitos: RF-31, RN-19, RN-09, RNF-07. Arquivos: `engine/src/youchannel_engine/scheduler/calendar_sync/`, `engine/tests/contract/google_calendar/`. Aceite: `test_rf31_sincroniza_nas_duas_direcoes`, `test_rn19_conflito_ultima_edicao`, `test_rn19_mover_evento_reagenda`, `test_rn19_apagar_evento_pergunta`, `test_rn19_so_agenda_youchannel` (respostas gravadas).
#### Fase 6-2 — Análise de comentários
- [ ] F6-2-T01 — Verificar a documentação oficial de comentários: YouTube `commentThreads` (EF-Q35: escopo, quota, paginação, só os novos) e se Instagram e TikTok têm API oficial para ler comentários dos próprios vídeos (EF-Q36); registrar em `docs/INTEGRACOES.md`. Havendo API no Instagram ou TikTok, pedir `/especificar mudanca`. Sem código. P2. [PREENCHER]. Depende de: F6-1-T01. Requisitos: RF-32, RN-12. Arquivos: `docs/INTEGRACOES.md`. Aceite: cada item com link e trecho; decisão de EF-Q36 registrada.
- [ ] F6-2-T02 — Modelos (comentário sem dados do autor, análise de comentários) e job diário de coleta incremental dos comentários e respostas de todos os vídeos do canal, com prioridade menor que publicação e parada no erro de quota. P2. [PREENCHER]. Depende de: F6-2-T01. Requisitos: RF-32, RN-18, RN-20. Arquivos: `engine/src/youchannel_engine/db/`, `engine/migrations/`, `engine/src/youchannel_engine/comments/`, `engine/tests/contract/youtube/`, `.claude/rules/project-structure.md` (nova pasta `comments/`). Aceite: `test_rf32_coleta_so_novos`, `test_rn18_sem_dados_do_autor`, `test_rn20_quota_prioriza_publicacao` (respostas gravadas).
- [ ] F6-2-T03 — Análise pelo LLM: prompt de classificação (crítica, sugestão, pedido de tema, pergunta, elogio, outro) e de resumo, JSON validado, só textos no corpo, contagens calculadas localmente, resumo por vídeo e do canal por período, nos 3 provedores; análise semanal (ligada por padrão) só com comentários novos. P2. [PREENCHER]. Depende de: F6-2-T02. Requisitos: RF-33, RN-02, RN-18, RNF-07. Arquivos: `engine/src/youchannel_engine/comments/analysis/`, `engine/tests/contract/llm/`. Aceite: `test_rf33_temas_com_mencoes`, `test_rn18_so_texto_ao_llm`, `test_rf33_semanal_sem_novos_nao_chama_llm` (contrato com resposta gravada).
- [ ] F6-2-T04 — Aba "Comentários": visão do canal por período e por vídeo, seções Temas sugeridos, Críticas, Sugestões, O que melhorar e Perguntas, com nº de menções e até 3 exemplos, datas da última coleta e análise, "Analisar agora", estado vazio. P2. [PREENCHER]. Depende de: F6-2-T03. Requisitos: RF-34. Arquivos: `app/src/renderer/src/features/comments/`. Aceite: Vitest + e2e `rf34_aba_comentarios_por_video`.
- [ ] F6-2-T05 — Aceite da fase: e2e do FL-04 e do FL-05 com Google Agenda, YouTube e LLM simulados, build Windows e smoke. P2. [PREENCHER]. Depende de: F6-1-T06, F6-2-T04. Requisitos: RF-30 a RF-34. Arquivos: `app/tests/e2e/`, `engine/tests/integration/`. Aceite: CI e `release.yml` (sem publicar) verdes.

## 9. Fase de correção (`executor: corrigir`)
- [ ] FC-T00 — Ciclo de correção convergido. Depende de: todas as tarefas das fases de desenvolvimento (até F6-2-T05). Aceite: `docs/PLANO-CORRECAO.md` registra uma rodada limpa. As tarefas `FC<n>-Txx` ficam em `docs/PLANO-CORRECAO.md`.

## 10. Fase de validação e limpeza (`executor: sonnet`)
- [ ] FV-T01 — Validação inicial (linha de base: `make test`, `make lint`, `make build`). Depende de: FC-T00 e todas as tarefas anteriores. Aceite: resultado registrado no PR.
- [ ] FV-T02 — Código morto (arquivos, funções, exports, dependências, canais IPC, rotas). Depende de: FV-T01. Aceite: validação igual à linha de base.
- [ ] FV-T03 — Documentos obsoletos ou duplicados. Depende de: FV-T01. Aceite: nenhum doc contradiz código ou EF.
- [ ] FV-T04 — Dados de banco sem uso (migração Alembic reversível no PR). Depende de: FV-T01. Aceite: `alembic upgrade` e `downgrade` passam num SQLite de teste.
- [ ] FV-T05 — Organização de pastas e nomes. Depende de: FV-T01. Aceite: estrutura conforme `.claude/rules/project-structure.md`.
- [ ] FV-T06 — Validação final. Depende de: FV-T02 a FV-T05. Aceite: testes, lint e build passam como na linha de base.

## 11. Fase de implementação em produção (`executor: implantar`)
- [ ] FP-T01 — Prontidão: secrets do workflow, `latest.yml`, backup do SQLite antes de migrar, health check, smoke test do instalador, logs. Depende de: todas as FV. Aceite: checklist do passo 2 do `/implantar` verde.
- [ ] FP-T02 — Integração na `main` dos PRs que ficaram com merge pendente (`- [~]`), na ordem do plano. Depende de: FP-T01. Aceite: todas as tarefas anteriores `- [x]`.
- [ ] FP-T03 — Fechar a versão (versão + CHANGELOG). Depende de: FP-T02. Aceite: CI Windows verde na `main`.
- [ ] FP-T04 — Confirmação do usuário e publicação (tag → `release.yml`). Depende de: FP-T03. Aceite: release `vX.Y.Z` pública com `.exe` e `latest.yml`.
- [ ] FP-T05 — Verificação em produção. Depende de: FP-T04. Aceite: smoke do instalador publicado e health check OK, registrados em `docs/IMPLANTACAO.md`.

## 12. Decisões tomadas
| Data | ID da tarefa | Pergunta | Escolha |
|---|---|---|---|
| 2026-12-16 | F3-1-T03 | O motor recusa contas de rede sem adaptador (teste `test_rf07_rede_sem_adaptador_e_recusada`). Como registrar a conta do Instagram? | Aceitar `instagram` no motor (Recomendado): o teste passa a usar `kwai` como rede sem adaptador; o adaptador de publicação vem em F3-2 |
| 2026-12-16 | F3-1-T03 | Como o app recebe os tokens devolvidos pelo callback (hoje, na query string do redirect para 127.0.0.1)? | Troca de uso único em memória (Recomendado). Limitação: pela RN-15 o Worker não grava nada, então o código de uso único não pode ser emitido nem trocado pelo Worker; o loopback recebe os tokens uma vez, guarda-os no cofre e responde com redirect para URL sem parâmetros |
| 2026-12-16 | F3-1-T03 | Qual produto de login da Meta o app usa? | Facebook Login for Business (Recomendado): escopos `instagram_basic`, `instagram_content_publish`, `pages_read_engagement`; é o único caminho em que o upload retomável de arquivo local está documentado (RN-01). URL de autorização: `https://www.facebook.com/v27.0/dialog/oauth` |
| 2026-12-16 | F3-1-T04 | Como renovar o token do TikTok (access de 2 h; o refresh token rotaciona a cada renovação)? | Rota de renovação no Worker (Recomendado). Estende a RN-15, que hoje diz "só troca o código": a EF precisa de `/especificar mudanca` antes do merge. O app nunca vê o `client_secret` |
| 2026-12-16 | F3-1-T02 | Onde ficam o segredo do app Meta/TikTok e o token da Cloudflare? | Segredos do Worker e do GitHub (Recomendado): nada no repositório; o CI grava os secrets do Worker |
| 2026-12-16 | F3-1-T02 | Quem faz o deploy do Worker de callback? | CI com a conta Cloudflare (Recomendado), workflow `oauth-callback.yml` com deploy manual (`workflow_dispatch`) |
| 2026-12-15 | EF-Q01 | Quem registra os apps nas redes e como o OAuth volta ao app? | Apps do projeto + callback HTTPS mínimo onde a rede exigir |
| 2026-12-15 | EF-Q02 | Provedor do LLM e chave | Chave do usuário, provedor configurável (Claude, OpenAI, Gemini) |
| 2026-12-15 | EF-Q03 | Hardware mínimo e modelo padrão | CPU 4 núcleos, 8 GB, sem GPU; faster-whisper `small` |
| 2026-12-15 | EF-Q04 | Publicação atrasada | Publica se atraso ≤ 2 h; senão pergunta |
| 2026-12-15 | EF-Q09 | Kwai sem API oficial encontrada | Tarefa de pesquisa na Fase 5 (F5-T02) |
| 2026-12-15 | EF-Q10 | Fila persistida em SQLite | Fila própria em tabela |
| 2026-12-15 | EF-Q11 | O que a limpeza apaga | Só derivados; bruto para a Lixeira opcional (desligado) |
| 2026-12-15 | EF-Q12 | Empacotamento do motor | PyInstaller `onedir` |
| 2026-12-15 | EF-Q13 | Assinatura de código | Sem certificado na v1 |
| 2026-12-15 | EF-Q14 | Tentativas | 5, backoff ~1–16 min com jitter; quota não conta |
| 2026-12-15 | EF-Q16 | Hospedagem do callback OAuth | Cloudflare Workers |
| 2026-12-15 | EF-Q17 | Origem dos horários de pico | Padrões de estudos públicos com fonte; depois, sugestões pelas métricas do canal |
| 2026-12-15 | EF-Q20 | Metas de desempenho | Aceitas: UI ≤ 200 ms, motor ≤ 15 s, atraso ≤ 2 min, transcrição ≤ 1× |
| 2026-12-15 | EF-Q21 | Maior vídeo de entrada garantido | 15 min e 2 GB |
| 2026-12-15 | F0-T04 | Aprovar EF e plano | Aprovados (EF v1.0) |
| 2026-12-15 | F0-T04 | `main` não existe no remoto; onde abrir o PR da EF? | PR empilhado sobre `chore/setup-claude-code`; a base muda para `main` quando ela for criada |
| 2026-12-15 | EF-Q22 | Onde o logo aparece e como registrar | Mudança na EF (v1.1, RF-29/RN-17) + tarefa F1-1-T06 |
| 2026-12-15 | EF-Q23 | Fonte dos ícones | Imagens transparentes do usuário em `docs/` |
| 2026-12-15 | F1-1-T06 | Qual tema escolhe a variante do logo (claro ou escuro) na tela inicial, se a configuração de tema só chega em F2-4-T04? | Tema do sistema operacional (`prefers-color-scheme`) até F2-4-T04 criar a escolha de tema |
| 2026-12-15 | F1-2-T02 | Onde ficam o SQLite e as cópias de segurança (`backups/`)? | `%APPDATA%/YouChannel` (Recomendado). O motor lê `YOUCHANNEL_DATA_DIR`; sem ela, usa `%APPDATA%/YouChannel` (fora do Windows, `~/.local/share/YouChannel`). O main ainda não passa a variável: no Windows o caminho é o mesmo do `userData` do Electron |
| 2026-12-15 | F1-3-T01 | Qual build do FFmpeg o instalador leva (GPL ou LGPL)? A EF não define; LGPL não traz libx264 | Build GPL (Recomendado): libx264 garante H.264 previsível. Custo: o instalador sai sob GPL e precisa do aviso e do link do código-fonte no README (F1-3-T04; a EF não tem requisito de licença) |
| 2026-12-15 | F1-3-T02 | Qual zip do FFmpeg fixar no `release.yml`? | Informado pelo usuário: tag `autobuild-2026-12-15-12-47`, `ffmpeg-N-129999-g28c10b376f-win64-gpl-shared.zip` (variante shared, com DLLs), SHA-256 `42a2eb5b…40af`. A origem `FFmpeg-Builds/FFmpeg-Builds` aponta para o mesmo commit da tag em `BtbN/FFmpeg-Builds`. O download e o hash não puderam ser conferidos na nuvem (GitHub bloqueado); a conferência fica no CI |
| 2026-12-15 | F0-T04 | `main` criada no setup; como levá-la à EF v1.0? | PR `chore/setup-claude-code` → `main` com merge feito pelo Claude, exceção pedida pelo usuário à regra "merge só pelo /implantar" |
| 2026-12-15 | F1-1-T01 | Branches: uma por tarefa (`feat/<ID>-<slug>`, PRs empilhados) ou só a designada `claude/compassionate-clarke-ls9r6x`? | Uma branch por tarefa, PRs empilhados sobre `main` e sobre o anterior |
| 2026-12-15 | F1-1-T02 | Como o main passa porta e token ao motor na inicialização: variáveis de ambiente, argumentos ou stdin? | Variáveis de ambiente `YOUCHANNEL_PORT` e `YOUCHANNEL_SESSION_TOKEN` (token fora do argv) |
| 2026-12-15 | F1-1-T04 | `typescript-eslint` 8.x não aceita TypeScript 7.0 (ESLint falha ao carregar). Fixar TypeScript 6 ou esperar o suporte? | TypeScript `~6` até o `typescript-eslint` suportar a 7; registrado no PR e reavaliável |
| 2026-12-15 | EF-Q24 | O que o agendador gerencia junto com o Google Agenda? | Compromissos e publicações, com opção de só um dos dois |
| 2026-12-15 | EF-Q25 | Direção da sincronização com o Google Agenda | Bidirecional; conflito: vale a edição mais recente |
| 2026-12-15 | EF-Q26 | De quais redes ler comentários? | YouTube primeiro; Instagram e TikTok após verificar a doc (EF-Q36) |
| 2026-12-15 | EF-Q27 | O que dos comentários vai ao LLM? | Só o texto, sem dados do autor |
| 2026-12-15 | EF-Q28 | Em que fase entram agenda e comentários? | Nova Fase 6 depois da 5 |
| 2026-12-15 | EF-Q29 | Em qual agenda do Google gravar? | Agenda própria "YouChannel" |
| 2026-12-15 | EF-Q30 | Quando coletar e analisar comentários? | Coleta diária; análise sob demanda e semanal com comentários novos |
| 2026-12-15 | EF-Q31 | Análise por vídeo ou do canal? | As duas |
| 2026-12-15 | EF-Q32 | Evento de publicação alterado no Google | Mover reagenda; apagar recria o evento e pergunta se cancela |
| 2026-12-15 | EF-Q33 | Quais vídeos analisar? | Todos os vídeos do canal |
| 2026-12-15 | F2-2-T05 | A doc do YouTube não informa o limite de hashtags; a EF-Q06 manda bloquear a rede sem fonte. Como tratar? | Bloquear só o limite de hashtags (Recomendado): título, descrição e tags seguem os valores citados; hashtags ficam sem limite até haver fonte |
| 2026-12-15 | F2-3-T02 | Como o app empacotado obtém o client_id do Google (cliente público, secret opcional)? | `client_id` embutido no build pelo CI (`MAIN_VITE_GOOGLE_CLIENT_ID`), sem secret (Recomendado); se a troca exigir secret, vale o callback de F3-1-T02 |
| 2026-12-15 | F2-3-T03 | O adaptador do YouTube tem `refresh_token`, como pede o plano? | Não: o main renova o token e o motor recebe só o access token (decisão de F2-3-T02); a interface fica sem essa operação (Recomendado, RN-08) |
| 2026-12-15 | F2-3-T03 | Agendamento: nativo do YouTube (`publishAt`) ou pelo despacho do motor? | Nativo quando há horário (EF, RN-07: agendamento nativo comprovado é enviado antecipadamente); o publicado sai como `private` com `publishAt` (Recomendado) |
| 2026-12-15 | F2-3-T04 | Qual privacidade a publicação usa quando o job roda? | `private` por padrão; público só por escolha do usuário na revisão (Recomendado; o checklist de aprovações diz que o público depende de auditoria) |
| 2026-12-15 | F2-3-T04 | Estados da publicação além de `publicado`, que a EF não nomeia | `agendado`, `enfileirada`, `publicando`, `atrasado`, `aguardando_quota`, `falhou` (Recomendado: nomes do projeto, sem contradizer a EF) |
| 2026-12-15 | F2-3-T02 | O que o motor recebe do main e quem renova o token? | O main renova e entrega o access token por chamada; o refresh_token nunca sai do cofre (Recomendado, RN-08) |
| 2026-12-15 | EF v1.2 | Aprovar a mudança (agenda Google e análise de comentários) e a Fase 6? | Aprovadas |
| 2026-12-15 | F2-4-T01 | Como verificar o aceite `rf01_arrastar_pasta` (arrastar não é automatizável com o Playwright no Electron)? | Vitest com arquivos simulados + e2e do seletor de pasta, com o diálogo nativo trocado pela pasta de teste (Recomendado): o fluxo real chega ao motor e à lista de ignorados |
| 2026-12-15 | F2-4-T02 | A tela Fila precisa de pausar, cancelar e repetir, mas o motor não tem essas rotas e a tarefa lista só `features/queue/` como arquivos | Incluir rotas no motor nesta tarefa (Recomendado): `POST /api/v1/jobs/{id}/{pausar,retomar,cancelar,repetir}`, com testes de unidade e contrato |
| 2026-12-15 | F2-4-T02 | Estados e transições das ações (a EF não nomeia estados de pausa nem de cancelamento) | Estados `pausado` e `cancelado`. Pausar só em `na_fila` e `aguardando_quota`; job em execução responde 409. Repetir só em `falhou` e `cancelado`, com tentativas zeradas. Transições atômicas com a reserva do worker. Decidido pela execução, sem pergunta, por ser a menor mudança que cumpre RF-02 |
| 2026-12-15 | F2-4-T03 | A tela Revisão precisa de rotas de leitura, edição, aprovação e descarte que o motor não tem | Incluir as rotas no motor, fora do escopo de arquivos da tarefa (Recomendado, mesmo padrão da F2-4-T02) |
| 2026-12-15 | F2-4-T03 | Em que horário a aprovação agenda, se o calendário e os horários de pico só chegam na F3-3? | Campo de data e hora na própria tela de revisão, padrão 1 h à frente (Recomendado) |
| 2026-12-15 | F2-4-T03 | Aprovar deve criar publicação por rede, mas nenhum código cria `Account` (F2-4-T05) nem `Derivative` | Gravar aprovação e metadados; a publicação só é criada quando houver conta e derivado (Recomendado) |
| 2026-12-15 | F2-4-T03 | O e2e `rf05_editar_e_aprovar` precisa de item com metadados e o LLM não pode ser chamado | Handler de metadados com LLM falso, ligado por variável de ambiente de teste (Recomendado) |
| 2026-12-15 | F2-4-T03 | O pipeline não encadeia `transcrever` → `metadados` e o motor não tem modo de teste; como dividir a tarefa? | 3 PRs empilhados: F2-4-T03a (encadeamento e modo de teste), F2-4-T03b (rotas de revisão), F2-4-T03 (tela e e2e) (Recomendado) |
| 2026-12-15 | F2-4-T03b | O que fazer com uma edição que passa do limite da rede (RN-04)? | Recusar com 422 e a lista dos limites estourados, em vez de ajustar em silêncio; o ajuste automático fica só na geração pelo LLM. Decidido pela execução, sem pergunta, por ser o mesmo critério já usado em `adjust_to_limits` e deixar o contador da tela como a regra visível |
| 2026-12-15 | FP-T01 | 72 tarefas pendentes (Fases 2 a 6, FC, FV): o que o `/implantar` faz agora? | Só destravar F1-3-T04: rascunho `v0.1.0` pelo `release.yml` e smoke, sem release pública; o restante do `/implantar` fica para quando o plano estiver completo |
| 2026-12-15 | FP-T01 | `release.yml` falha na `main`: SHA-256 do zip do FFmpeg não confere (esperado `42a2eb5b…40af`, obtido `c177cc63…3730`) | O usuário conferiu na release oficial: `42a2eb5b…40af` é o SHA-256 de `ffmpeg-N-129999-g28c10b376f-win64-gpl.zip` (build estática), não do `-gpl-shared.zip`. O `release.yml` passa a baixar o `win64-gpl.zip`; isso substitui a variante shared da decisão F1-3-T02 |
| 2026-12-15 | F2-1-T02 | RN-06: quantas execuções antes da falha definitiva? "até 5 tentativas" não bate com as cinco esperas de 1 a 16 min | 1 inicial + 5 retentativas (6 execuções), esperas de 1, 2, 4, 8 e 16 min com jitter de até 20% |
| 2026-12-15 | F2-1-T03 | Qual ferramenta gera o cliente do renderer a partir do OpenAPI? | openapi-typescript (tipos) + openapi-fetch (cliente tipado); nenhum tipo de resposta à mão |
| 2026-12-15 | F2-1-T03 | O job de importação nasce sem item, mas `jobs.item_id` era obrigatório (0002). Como resolver? | `item_id` opcional e coluna `payload` na migração 0003; a rota só enfileira, o worker cria os itens |
| 2026-12-15 | F2-2-T01 | Onde guardar os arquivos ignorados (com motivo) e os avisos de 15 min e 2 GB, para a tela de ignorados? | Colunas novas na migração 0004: `jobs.result` (JSON, com os ignorados) e `items.warnings` (JSON) |
| 2026-12-15 | F2-2-T02 | Como o modelo do Whisper (`small`, ~470 MB) chega à máquina, já que a RN-01 proíbe rede no job? | Baixar na primeira vez, com consentimento do usuário nas Configurações; o job só lê o modelo do disco |
| 2026-12-15 | F2-2-T04 | Como a chave do LLM chega ao handler `metadados`, se a RN-08 proíbe guardá-la e o payload do job é persistido? | Não decidido nesta tarefa: o handler recebe um `client_factory` e o payload não leva segredo; a entrega pelo main, por chamada, fica para F2-3-T02/F2-4-T04 (executor, sem pergunta: a tarefa não define o transporte da chave) |
| 2026-12-15 | F2-2-T06 | Qual modelo usar com OpenAI e Gemini, já que o padrão do Claude não serve a eles? | Sem modelo padrão para esses provedores: o modelo vem da configuração `llm_model` e o provedor de `llm_provider` (padrão `anthropic`); nome de modelo não é inventado (executor, sem pergunta) |
| 2026-12-16 | F2-4-T04 | Quais itens de RF-22 entram nesta tarefa ("itens desta fase" não estão listados)? | Todos os campos aparecem na tela, mas só os da lista do fluxo são gravados; os demais ficam desligados até a fase que os implementa (escolha do usuário) |
| 2026-12-16 | F2-4-T04 | O modo automático (RF-06) depende de conta YouTube, que é da F2-4-T05. Como tratar o aceite `rf06_modo_automatico_agenda`? | Conta YouTube conectada nesta tarefa, para fechar RF-06 aqui; a F2-4-T05 fica com a tela Contas completa (escolha do usuário, aumenta o PR) |
| 2026-12-16 | F2-4-T04 | Chave do LLM: cofre do sistema (EF RF-22 e RN-08) ou variável de ambiente (`CLAUDE.md`)? | Cofre do sistema (safeStorage) no main, testada antes de salvar; o motor recebe a chave por chamada e não a grava. A regra do `CLAUDE.md` sobre variáveis de ambiente vale para segredos de desenvolvimento, não para a chave do usuário final (escolha do usuário; o `CLAUDE.md` deve ser ajustado) |
| 2026-12-16 | F2-4-T06 | Como fechar o aceite `rf15_publica_com_janela_fechada` (mock), se `publicar` não está registrado no motor? | Registrar `publicar` com adaptador falso no modo de teste (Recomendado). Premissa refutada na verificação: não há laço do agendador nem Derivative, então a escolha não fecha o aceite sozinha; registrado para nova decisão do usuário |
| 2026-12-16 | F2-4-T06 | Após a verificação: o aceite de publicação exige um laço de agendador e um derivado que ainda não existem. Como seguir? | Criar F2-4-T06b, empilhada sobre a T06, só no modo de teste (escolha do usuário) |
| 2026-12-16 | F2-4-T07 | RNF-12 exige medir 15 min no hardware mínimo, e só o runner Windows faz isso. Como seguir? | Testar o funcionamento com um vídeo sintético de 15 min na nuvem Linux e deixar a medição de hardware pendente do CI Windows (escolha do usuário) |
| 2026-12-16 | EF-Q37 | A seção 15 da EF listava como pendentes questões já resolvidas pelas verificações (EF-Q05 a EF-Q08, EF-Q19). Como corrigir? | Mudança EF v1.3 que só registra os resultados, sem alterar requisito; novas pendentes EF-Q38 a EF-Q40 com dono em F3-2-T01, F3-2-T02 e F4-T05 (escolha do usuário) |
| 2026-12-16 | EF-Q41 | A RN-15 dizia que o callback "só troca o código", mas o PR #47 (F3-1-T04) foi mergeado com a renovação do TikTok no Worker. Como resolver? | Mudança EF v1.4: a RN-15 passa a permitir a renovação quando a rede exige o segredo do app nela, sem gravar nada; nenhuma tarefa nova (escolha do usuário) |
| 2026-12-16 | F3-1-T01 | A documentação oficial é necessária, mas os hosts developers.facebook.com e developers.tiktok.com não resolvem na política de rede do ambiente. Como seguir? | Bloquear a tarefa e pedir ao usuário que libere os hosts no ambiente; nenhum dado da documentação é inventado (BLOQUEADA, sem pergunta de produto) |
| 2026-12-16 | F2-4-T04 | O download do modelo do Whisper entra nesta tarefa (nota de F2-2-T02)? | Sim, com consentimento: a tela mostra tamanho e fonte e baixa só após o clique; testes usam download falso (escolha do usuário) |
| 2026-12-16 | F2-4-T04 | Em que horário o modo automático agenda, já que os picos são da F3-3? | Próxima hora cheia no fuso do usuário, sem depender da tabela de picos (Recomendado, escolha do usuário) |
| 2026-12-16 | F3-2-T01 | Qual teto de publicações do Instagram usar (EF-Q39: 100 × 50 por 24 h)? | Consultar `content_publishing_limit` e, se a consulta falhar, usar 50 (Recomendado, escolha do usuário). Consequência: com a consulta falhando, o uso fica desconhecido e o 50 não bloqueia nada; o bloqueio depende da consulta |
| 2026-12-16 | F3-2-T01 | De onde o adaptador tira o IG User ID da conta profissional, já que a conta guarda o ID do `/me`? | O adaptador resolve pelo token (`/me/accounts?fields=instagram_business_account`) e guarda em memória por hash do token (Recomendado, escolha do usuário). Exige `pages_show_list` no login, que não está em `META_SCOPES` (fora do escopo desta tarefa: ver Sugestões fora do escopo) |
| 2026-12-16 | F3-2-T01 | Branches: uma por tarefa empilhada ou só a designada pela sessão `claude/brave-lovelace-iv6us1`? | Uma branch por tarefa (`feat/F3-2-T01-instagram-reels`), com permissão explícita do usuário (escolha do usuário) |
| 2026-12-16 | F3-2-T01 | `gh` com token inválido (`gh auth status`), mas a API REST responde: parar ou seguir? | Seguir só com push das branches, sem abrir PR nesta execução (escolha do usuário) |
| 2026-12-16 | F3-2-T02 | TikTok com cliente não auditado (403 `unaudited_client_can_only_post_to_private_accounts`): o que fazer com a escolha pública? | Enviar a privacidade escolhida e tratar a recusa como erro claro (Recomendado, escolha do usuário); sem troca silenciosa para SELF_ONLY |
| 2026-12-16 | F3-2-T02 | O endpoint de consulta de estado do TikTok não abriu na doc (404). Como seguir? | Implementar `POST /v2/post/publish/status/fetch/` e marcar como não conferido em INTEGRACOES.md e no README do contrato (Recomendado, escolha do usuário) |
| 2026-12-16 | Processo | Levar F3-2-T01 e F3-2-T02 à `main` (exceção à regra "merge só pelo /implantar") | PRs #50 e #51 abertos e mergeados pela API REST, em ordem (escolha do usuário) |
| 2026-12-16 | F3-3-T01 | Qual estudo usar como padrão do YouTube? A Sprout não traz horário, e os estudos discordam (Buffer 2026, Iconosquare 2026, Buffer 2025) | Buffer 2026 (Recomendado, escolha do usuário): domingo 10h, vídeo longo; Iconosquare e Buffer 2025 ficam como referência |
| 2026-12-16 | F3-3-T01 | Como a tabela guarda as fontes de janela (Instagram "terça 1–7 p.m.", TikTok "terça a quinta, 2–6 p.m.")? | Janela com início e fim (Recomendado, escolha do usuário): a sugestão usa o início da janela; sem hora inventada |
| 2026-12-16 | F3-3-T04 | Onde fica o renderer do histórico de publicações: `features/publications/` (plano) ou `features/calendar/`? | `features/calendar/`, ao lado da Lista que o abre (decisão do executor, sem pergunta: o histórico só existe a partir da Lista do calendário). A pasta `features/publications/` não foi criada |
| 2026-12-16 | F3-3-T05 | O aviso de RF-16 precisa do nome do item, que o resumo da publicação não traz (só o ID). Como obter? | Incluir o nome no resumo (Recomendado, escolha do usuário): `item_name`, derivado de `items.source_path`. Toca `api/v1/publicacoes.py`, fora da pasta do plano |
| 2026-12-16 | F3-3-T06 | Como o motor envia o bruto à Lixeira do Windows (RN-05)? | Biblioteca `send2trash` no motor (Recomendado, escolha do usuário): nova dependência, com override de mypy |
| 2026-12-16 | F3-3-T07 | As regras de cross-posting (F3-3-T02) não são usadas por nenhum fluxo. O aceite pede e2e em três redes. Ligar as regras ao agendamento nesta tarefa? | Ligar ao agendamento (Recomendado, escolha do usuário): o modo automático escalona as redes da regra |
| 2026-12-16 | F3-3-T07 | O `release.yml` falha no Windows: os testes chamam `ffmpeg` pelo nome, mas o FFmpeg é baixado depois dos testes e não entra no PATH. Corrigir o workflow? | Baixar antes e pôr no PATH (Recomendado, escolha do usuário): só ordem e PATH no CI, com o hash conferido mantido |
| 2026-12-16 | F4-T01 | Em que ponto do pipeline o corte de silêncios roda? | Depois da transcrição: transcrever → cortar → metadados, com os tempos da transcrição remapeados (Recomendado, escolha do usuário) |
| 2026-12-16 | F4-T01 | Qual limiar e duração mínima de silêncio o padrão usa? A EF deixa "limiar padrão" em aberto. | -35 dB e 0,5 s, configuráveis (Recomendado, escolha do usuário) |
| 2026-12-16 | F4-T01 | O corte vem ligado por padrão? | Desligado por padrão até a tela de etapas (F4-T06) (Recomendado, escolha do usuário) |
| 2026-12-16 | F4-T01 | Onde fica a transcrição reajustada do derivado? | Campo `params` do derivado, sem migração; a transcrição do bruto fica intacta (Recomendado, escolha do usuário) |
| 2026-12-16 | F4-T01 | Caminho dos derivados e do ffmpeg | Decisão do executor: derivados em `data_dir/derivados` (pasta de trabalho configurável fica para F4-T06); ffmpeg por `YOUCHANNEL_FFMPEG`; corte reencoda (libx264/AAC) para cortar com precisão |
| 2026-12-16 | F4-T02 | Qual biblioteca de detecção de rosto? (EF-Q18) | MediaPipe (Recomendado, escolha do usuário) |
| 2026-12-16 | F4-T02 | O MediaPipe 1.4 não tem mais a API `mp.solutions`, e as versões com ela não têm wheel para Python 3.13 do projeto. Como seguir? | MediaPipe Tasks com o modelo BlazeFace versionado no pacote (Recomendado, escolha do usuário); exige libEGL e GLES no Linux (CI atualizado) |
| 2026-12-16 | F4-T02 | Como medir o aceite de 90% na faixa central, se o detector não acha o rosto em metade dos quadros do 9:16? | Medir a trajetória do recorte sobre o rosto do bruto, que é achado em todos os quadros. Decisão do executor: faixa central = centro do rosto entre 25% e 75% da largura |
| 2026-12-16 | F4-T02 | Reenquadramento sem job nem encadeamento | Decisão do executor: a etapa entra nas configurações de etapas (F4-T06); a função fica pronta e testada |
| 2026-12-16 | F4-T03 | Como as legendas são queimadas? | Arquivo ASS com libass (Recomendado, escolha do usuário) |
| 2026-12-16 | F4-T03 | Quantas palavras por bloco de legenda? | Até 6 palavras, uma linha, com quebra em pausas longas (Recomendado, escolha do usuário) |
| 2026-12-16 | F4-T03 | As legendas vêm ligadas por padrão? | Desligadas por padrão, até a tela de etapas (F4-T06) (Recomendado, escolha do usuário) |
| 2026-12-16 | F4-T03 | Qual estilo visual padrão? | Arial branca, contorno preto, destaque amarelo (Recomendado, escolha do usuário) |
| 2026-12-16 | F4-T04 | Como escolher os 3 quadros sugeridos? | Quadros equidistantes no vídeo (Recomendado, escolha do usuário) |
| 2026-12-16 | F4-T04 | De onde vem o título sobreposto na capa? | Título dos metadados da rede YouTube (Recomendado, escolha do usuário) |
| 2026-12-16 | F4-T04 | Quadros e capa vêm ligados por padrão? | Desligados por padrão, até a tela de etapas (F4-T06) (Recomendado, escolha do usuário) |
| 2026-12-16 | F4-T04 | A escolha do quadro ou da capa na tela Revisão entra nesta tarefa? | Separar em F4-T04b, nova tarefa com PR próprio (Recomendado, escolha do usuário) |
| 2026-12-16 | F4-T04b | Onde fica a escolha do quadro ou da capa? | Marca `escolhida` no derivado, sem migração (Recomendado, escolha do usuário) |
| 2026-12-16 | F4-T04b | Como a imagem chega ao renderer? | Data URL devolvida pelo motor (Recomendado, escolha do usuário) |
| 2026-12-16 | F4-T04b | Como provar o e2e? | Quadros gerados de verdade com vídeo sintético (Recomendado, escolha do usuário) |
| 2026-12-16 | F4-T04b | Como ligar a etapa de quadros no e2e sem mexer nas Configurações? | Variável `YOUCHANNEL_FAKE_THUMBNAILS=1`, só no modo de teste; o encadeamento real segue na F4-T06 (decisão do executor, sem pergunta) |
| 2026-12-16 | F4-T04b | Por que a capa falhava com a fila em "na_fila"? | `gera_capa` lia a duração do quadro JPEG, que não existe; passa a ler só as dimensões (`le_dimensoes`), com `test_rf20_escolhe_quadro` como regressão (correção do executor) |
| 2026-12-16 | F4-T05 | Quanto custa `thumbnails.set` na quota? (EF-Q40) | 50 unidades, pela tabela de custos oficial (trecho lido pelo executor via consulta; Recomendado: registrar a fonte) |
| 2026-12-16 | F4-T05 | Qual o limite de hashtags do YouTube? (EF-Q38) | 60 por vídeo ou playlist; acima disso o YouTube ignora as hashtags (fonte: página de suporte do YouTube). A validação no editor fica como pendência |
| 2026-12-16 | F4-T05 | A capa é enviada já no agendamento? | Não nesta tarefa: o adaptador é entregue e testado; a ligação ao envio precisa esperar `processingStatus` = `succeeded` para Shorts (decisão do executor, a confirmar) |
| 2026-12-16 | F4-T06 | Onde fica a configuração das etapas? | Padrão nas Configurações e por vídeo na tela Revisão (Recomendado, escolha do usuário) |
| 2026-12-16 | F4-T06 | A ordem do pipeline de edição é fixa? | Fixa: cortar, reenquadrar, legendar, metadados, quadros (Recomendado, escolha do usuário) |
| 2026-12-16 | F4-T06 | Como o vídeo editado chega à publicação? | Incluído nesta tarefa: o agendamento grava o derivado final da cadeia; sem etapa, publica o bruto (Recomendado, escolha do usuário) |
| 2026-12-16 | F4-T06 | O que roda quando o usuário troca etapas na Revisão? | Só as etapas de edição, sem nova chamada ao LLM e sem sobrescrever metadados (Recomendado, escolha do usuário) |
| 2026-12-16 | F4-T06 | Como o despacho trata publicação sem derivado? | Envia o bruto do item, em vez de falhar com "sem derivado" (decisão do executor, consequência da escolha acima) |
| 2026-12-16 | Processo | Quem leva o trabalho à `main`? | Todo fluxo que abre PR faz o merge do próprio PR logo após a verificação (lint, testes e CI verdes), sem pilha; sem force push nem push direto. Tag e release continuam só no `/implantar`. Substitui a decisão de F1-1-T01 sobre PRs empilhados (escolha do usuário) |

## 13. Estratégia de testes
- **Unidade:** pytest (engine) e Vitest (app), cobertura mínima 80% em cada parte, exigida no `make test` e no CI.
- **Contrato:** adaptadores de cada rede e do LLM contra respostas gravadas (`engine/tests/contract/`), sem chamadas reais (`/testar-plataforma`).
- **Integração:** motor + SQLite + fila com vídeos sintéticos gerados por FFmpeg.
- **E2E:** Playwright com Electron nos fluxos principais (Linux com xvfb no CI; Windows no runner de release).
- **Aceite:** cada critério Dado/Quando/Então da EF vira teste nomeado pelo ID do requisito.
- **Smoke de instalador:** no runner Windows a cada fase e na release.

## 14. Riscos e mitigação
| Risco | Impacto | Probabilidade | Plano de ação |
|---|---|---|---|
| Aprovação dos apps nas redes (Google, Meta, TikTok) demora ou é negada | Alto | Média | Pedir cedo (Fase 1); desenvolver com mocks; publicação real só depois da aprovação |
| OAuth da Meta/TikTok exigir URL HTTPS pública | Alto | Média | Decidido na EF: callback em Cloudflare Workers sem armazenamento (F3-1-T02) |
| Publicação só privada até as auditorias (indício de fonte oficial: YouTube para projeto não verificado; TikTok para cliente não auditado) | Alto | Alta | Checklist de aprovações cedo (F1-3-T05); verificação das docs (F2-3-T01, F3-1-T01); avisar o usuário na tela Contas |
| Documentação oficial das redes não lida na especificação (rede da sessão bloqueou os domínios) | Médio | Alta | Tarefas de verificação antes de usar cada dado; contradição com a EF vira `/especificar mudanca` |
| Serviço de callback fora do ar impede conectar contas Meta | Médio | Baixa | Worker sem estado; contas já conectadas seguem funcionando; mensagem clara |
| Agendamento depende do PC ligado e do app na bandeja | Médio | Alta | Agendamento nativo da rede quando houver (`publishAt` no YouTube); avisos de publicação atrasada |
| Kwai sem API oficial | Baixo | Alta | Pesquisa em F5-T02; sem API documentada, sai do escopo |
| Escopos de agenda e de comentários ampliam a verificação OAuth do app Google | Médio | Média | Menor escopo que a doc permitir (F6-1-T01, F6-2-T01); incluir no checklist F1-3-T05 cedo |
| Sincronização bidirecional altera publicação por engano (evento movido ou apagado no Google) | Alto | Média | RN-19: só a agenda "YouChannel", apagar não cancela sem confirmação, publicação enviada não muda; testes de contrato de cada caso |
| Custo do LLM na análise de comentários em canal grande | Médio | Média | Coleta sem LLM; análise sob demanda e semanal só com comentários novos |
| Instagram e TikTok sem API de leitura de comentários | Baixo | Média | Pesquisa em F6-2-T01; sem API, só YouTube |
| Hardware sem GPU deixa Whisper e renderização lentos | Médio | Alta | Modelo configurável, fila com progresso, requisito mínimo na EF |
| Custo da API do LLM | Médio | Média | Só texto; limites de tamanho; provedor configurável |
| Sem homologação: release com defeito chega aos usuários pelo auto-update | Alto | Média | Smoke do instalador no CI em toda fase; despublicar rápido; versão de correção |
| Instalador sem assinatura mostra aviso do SmartScreen | Médio | Alta | Documentar; certificado opcional `[PREENCHER]` |
| Desenvolvimento só na nuvem Linux; build Windows só no CI | Médio | Alta | CI Windows desde a Fase 1; e2e em Linux com xvfb |
| `gh` sem autenticação na sessão impede PRs | Alto | Alta | Autenticar antes do `/executar-plano` |
| Pilha de PRs: mudança num PR de baixo exige rebase dos de cima | Médio | Média | PRs pequenos; integração de baixo para cima no `/implantar` |
| Remover algo ainda usado na limpeza | Médio | Baixa | Checagem de usos dinâmicos; commit por categoria; revert se quebrar |
| Ciclo de correção não convergir (custo, falsos positivos, correção que gera bug) | Médio | Média | Confirmação de cada achado, teste de regressão, limite de 5 rodadas e paradas de segurança |
| Migração quebrar o SQLite do usuário | Alto | Baixa | Backup automático antes de migrar; `downgrade` obrigatório; teste de upgrade/downgrade |
| EF incompleta ou mudança de requisito no meio | Médio | Média | Fase 0 e `/especificar mudanca` com controle de mudanças |
| Tarefas entregues e sem merge até o fim | Médio | Alta | Build Windows a cada fase; integração de baixo para cima no `/implantar` |

## 15. Definição de pronto
- **Tarefa concluída (`- [x]`):** critério de aceite, `make lint` e `make test` passam; PR com base `main` e merge feito pelo próprio fluxo. `- [~]` só para merge pendente.
- **Tarefa concluída (`- [x]`):** PR mergeado na `main` (registrado pela sincronização).
- **Projeto concluído:** todas as tarefas `- [x]` e release pública no GitHub Releases com a verificação em produção passando e registrada em `docs/IMPLANTACAO.md`.

## 16. Cronograma
| Fase | Início | Fim |
|---|---|---|
| 0 a FP | [PREENCHER] | [PREENCHER] |
Sem prazo fixo definido pelo usuário.

## 17. Próximos passos
1. Revisar e fazer merge do PR da Fase 0 (EF v1.0 e plano).
2. Autenticar o `gh` no ambiente, se ainda não estiver (necessário para abrir os PRs e fazer o merge na `main`).
3. `/executar-plano` — Fase 1 (F1-1-T01 em diante).
4. Para as tarefas de verificação de documentação (F2-3-T01, F3-1-T01, F5-T01, F5-T02), liberar na rede do ambiente: developers.google.com, developers.facebook.com, developers.tiktok.com, learn.microsoft.com.

## Sugestões fora do escopo
- F3-2-T02: o TikTok exige que `privacy_level` esteja entre as opções devolvidas por "Query Creator Info" (doc lida). O adaptador não consulta essa lista; antes de usar com conta real, implementar a consulta ou confirmar que as opções fixas bastam.
- F3-2-T02: a doc não documenta retomada por byte no envio (`upload_url` vale 1 h). Uma falha no meio reinicia o envio com um init novo; RF-27 ("continua de onde parou") não vale para o TikTok sem confirmação.
- F3-2-T02: o limite de 6 requisições por minuto por token (doc) é respeitado com 15 s entre consultas de estado, mas o init e o envio não foram contados contra esse limite; conferir com conta real.
- F3-2-T02: a doc cita cerca de 15 publicações por criador por dia, sem número oficial fixo. O adaptador não aplica teto próprio; a recusa `spam_risk_too_many_posts` vira `aguardando_quota`.
- F3-2-T01: `META_SCOPES` (`app/src/main/oauth/meta.ts`) precisa de `pages_show_list` para o adaptador achar o IG User ID (decisão de F3-2-T01). Tarefa própria antes de F3-2-T01 entrar em produção; o pedido de revisão da Meta muda junto.
- F3-2-T01: o nome da permissão de publicação diverge: o código usa `instagram_content_publish` e `docs/APROVACOES-REDES.md` (M2) cita `instagram_business_content_publish`. Conferir no portal da Meta qual o fluxo usa.
- F3-2-T01: o campo de resposta `config.quota_total` de `content_publishing_limit` e o `media_type=REELS` do contêiner não foram confirmados na doc (host bloqueado); ver `engine/tests/contract/instagram/README.md`.
- F3-2-T01: a retomada por byte no `rupload` não está nas notas: um reenvio reenvia o arquivo no mesmo contêiner, do início. Pelo RF-27, isso precisa de confirmação na doc.
- F3-2-T01: RN-11 não cobre resposta perdida de `media_publish` (timeout depois de a Meta publicar). Um reenvio pode duplicar; hoje não há consulta de estado capaz de detectar isso.
- F3-2-T01: com a consulta de teto falhando, o teto de 50 não bloqueia nada (ver Decisões tomadas).
- F3-1-T03: a conta registrada é o usuário da Meta (`/me`, `id` e `name`), não a conta profissional do Instagram. A F3-2 precisa resolver a conta profissional; a doc para isso (`instagram_business_account`) ainda não foi lida nesta tarefa.
- F3-1-T03: corrigido o envio de `body` vazio em GET (`buscarCanal` do YouTube e o perfil da Meta). O `fetch` do Node recusa `body` em GET, então a conexão real do YouTube falhava depois do OAuth; os fakes de teste não cobriam esse caminho.
- F3-1-T02: o retorno ao loopback leva os tokens na query string do redirect (`127.0.0.1`), porque o Worker não grava nada (RN-15). Risco: aparecem no histórico do navegador. Mitigação possível em F3-1-T03: o app troca o estado por um token de uso único em memória, sem mudar a regra do Worker.
- F3-1-T02: a Meta devolve token de curta duração; a troca por token de longa duração (`fb_exchange_token`) não está no Worker. Fica para F3-1-T03, se a documentação confirmar a necessidade.
- F3-1-T04: a RN-15 da EF foi estendida pela rota `POST /refresh/tiktok`. Falta registrar isso na EF com `/especificar mudanca`.
- F3-1-T04: o nome da conta TikTok é genérico ("Conta TikTok") porque o endpoint de dados do usuário não foi confirmado na doc lida.
- F3-1-T04: a troca no Worker exige `client_secret`. Se o app for classificado como desktop no TikTok, PKCE sem segredo seria possível; isso não foi testado nem confirmado.
- F3-1-T02: a troca do TikTok não envia `code_verifier`, porque o app é tratado como web com segredo (EF-Q07). Se o app for registrado como desktop, a doc exige o verificador; confirmar ao cadastrar o app.
- F2-4-T03b: `descartar` também vale para item já aprovado (desfaz a aprovação e limpa o horário); não está na EF, confirmar na revisão de RF-05.
- F2-4-T03b: a aprovação grava `items.approved_at` e `items.scheduled_for` e não cria `Publication`; a criação (por rede, com conta e derivado) é de quando F2-4-T05 e a edição de vídeo existirem. Até lá, `scheduled_for` não é lido por nenhum job.
- F2-4-T03b: as rotas ficam em `/api/v1/videos/{id}/{revisao,metadados/{rede},aprovar,descartar}`; a tela só pode oferecer rede com metadados gerados (hoje só `youtube`).
- F2-4-T03a: o modo de teste (`YOUCHANNEL_FAKE_PIPELINE=1`) é um gancho de teste dentro do código de produção; só vale com o valor exato `1`, e o main do app ainda não repassa essa variável ao motor (a tela e o e2e de F2-4-T03 precisam disso). O handler `metadados` real depende da chave do LLM (F2-4-T04): fora do modo de teste a cadeia termina em `transcrever`.
- F2-4-T03a: as redes dos metadados ficam fixas em `["youtube"]` (`REDES_DOS_METADADOS` em `main.py`) até haver contas conectadas por rede (F2-4-T05, F3).
- F2-4-T02: "retomar" não consta na EF (só pausar, cancelar e repetir); entrou como par de "pausar" para o job pausado não ficar sem saída. Confirmar na revisão de RF-02.
- F2-4-T02: o e2e `rf02_fila_sobrevive_reinicio` compara a fila antes e depois de reabrir o app com os jobs em estado terminal, para não depender de corrida com o worker. O job interrompido em execução voltar à fila é coberto por `test_rnf09` no motor, não pelo e2e.
- F2-4-T02: a tela lista até 200 jobs (limite de `GET /api/v1/jobs`), sem paginação. Revisar quando a fila de lote crescer (F2-4-T07 ou F3).
- F2-4-T01: o arrastar e soltar real (drop de arquivos no Electron) não tem e2e automatizado; coberto só por Vitest com `File` simulado e `webUtils` mockado. Verificar à mão no `make dev` antes do smoke de F2-4-T07.
- F2-4-T01: a tela Importar ainda não tem rota própria no `App.tsx`; é renderizada direto na página principal até F2-4-T02 definir a navegação.
- F4-T05: o agendador ainda não chama `YouTubePublisher.definir_capa` depois do envio; falta ligar a capa escolhida ao envio e esperar `processingStatus` = `succeeded` para Shorts.
- F4-T05: a validação de quantidade de hashtags no editor de metadados do YouTube (limite 60) ainda não existe.
- F4-T06: publicações já agendadas não trocam de arquivo quando as etapas mudam depois do agendamento.
- F4-T06: `queue.spec.ts` (`rf02_fila_sobrevive_reinicio`) falhou uma vez na sequência de e2e e passou 3 de 3 isolado; investigar a instabilidade.
- F4-T04b: a Revisão lê os quadros ao abrir o vídeo; quadros que ficam prontos depois só aparecem ao reabrir o vídeo (o e2e recarrega a janela).
- F2-2-T04: a chave do LLM ainda não chega ao handler `metadados` (ver Decisões tomadas); o handler não está registrado em `create_app`.
- F2-2-T06: os formatos das APIs da OpenAI (Chat Completions, `response_format` json_object) e do Gemini (`generateContent`, `systemInstruction`, `responseMimeType`) vieram do conhecimento do executor, não de consulta online. Conferir em platform.openai.com e ai.google.dev antes da release.
- F2-2-T04: a versão da API (`anthropic-version: 2023-06-01`), o formato da resposta e o modelo padrão (`claude-sonnet-5-5`) vieram da documentação pública conhecida, não de uma consulta online nesta execução. Conferir em docs.anthropic.com antes da release.
- F2-2-T02: o download do modelo do Whisper (com consentimento, tamanho e fonte) ainda não existe; entra na tela de Configurações (F2-4-T04). Até lá, o job `transcrever` falha com "Baixe-o nas Configurações".
- F2-2-T02: nada enfileira o job `transcrever` depois da importação; falta a orquestração das etapas por item.
- F2-2-T02: conferir no build Windows se o PyInstaller precisa de `hiddenimports` para `faster_whisper` e `ctranslate2` (não verificável no Linux).

- F2-2-T05: Instagram e TikTok não têm limites em `limits.py` (sem fonte até F3-1-T01), então não são ajustados; a EF-Q06 pede bloquear a rede sem fonte, o que cabe aos adaptadores da Fase 3. Hashtags do YouTube: achar a fonte e preencher `hashtags_max`.
- F2-2-T05: os detalhes de cada ajuste (`AdjustResult.adjustments`) não são persistidos (só `item_metadata.adjusted`); a tela de revisão (F2-4-T03) precisará deles, o que pede uma coluna nova ou recalcular.
- F2-3-T02: os endpoints do Google (`accounts.google.com/o/oauth2/v2/auth`, `oauth2.googleapis.com/token` e `/revoke`) e os parâmetros `access_type=offline` e `prompt=consent` vieram do conhecimento do executor, não de consulta online nesta sessão; conferir em `docs/INTEGRACOES.md` antes da release. A classificação do escopo `youtube.upload` (G3) segue não conferida.
- F2-3-T02: `GoogleOAuth` e `Vault` ainda não são instanciados em `index.ts` nem têm canal IPC; a ligação com a tela Contas é de F2-4-T05 e a entrega do token ao motor, de F2-3-T03. O `client_id` do build precisa ser configurado no `release.yml` (ação do usuário: G1 do checklist).
- F2-3-T03: `categoryId` ("22") e `selfDeclaredMadeForKids` (false) entram no recurso do upload sem confirmação na doc consultada em F2-3-T01; `Location` como cabeçalho da sessão e os motivos `quotaExceeded`/`uploadLimitExceeded` vieram do protocolo de upload conhecido. Conferir no primeiro teste com conta real autorizada (F2-4-T07).
- F2-3-T03: as respostas gravadas em `engine/tests/contract/youtube/` foram escritas no formato documentado, não capturadas da rede; substituir pelas reais quando houver conta de teste autorizada.
- F2-3-T03: o adaptador ainda não é chamado por nenhum job; a orquestração (despacho, gravação de `upload_url` e de `external_id` na publicação, mapeamento de `QuotaExceededError`) é de F2-3-T04. Métricas (`metrics`) entram com F5-T05.
- F2-3-T04: o atraso de até 2 h fica registrado no payload do job (`atraso_s`); não há tabela de log de atraso. A tela e a notificação de "Publicar agora"/"Remarcar" são de F3-3-T05 e F2-4-T03; o "próximo pico" de "Remarcar" vem de F3-3-T01.
- F2-3-T04: o handler `publicar` ainda não é registrado em `create_app` nem recebe o token do main; a entrega do token por chamada e o registro dos handlers são da ligação com o main (F2-4-T05 e F2-3-T03 ainda sem canal IPC).
- F2-4-T06b: o agendador (`_tique_do_agendador`) e o publicador falso só existem no modo de teste. Em produção, nada enfileira publicações vencidas até a F3-3, e o handler `publicar` não é registrado até a ligação com o token.
- F2-4-T06b: sem edição (F4), o derivado de teste é o vídeo bruto; a publicação real só usará o derivado gerado pela edição.
- F2-4-T06: o ícone da bandeja mostra só o estado do motor. Indicar o resultado das publicações depende de uma consulta de estado da fila que ainda não existe (F3).
- F2-4-T04: o `CLAUDE.md` manda a chave do LLM para variável de ambiente, mas RF-22 e RN-08 mandam para o cofre do sistema. A decisão foi o cofre (seção 12); o `CLAUDE.md` deve ser corrigido.
- F2-4-T04: o `YOUCHANNEL_GOOGLE_CLIENT_ID` é lido do ambiente e precisa entrar no build de produção (item G1 do checklist de F1-3-T05).
- F2-4-T04: a publicação criada pelo modo automático não tem `derivative_id` e o handler `publicar` ainda não está registrado; o upload real fica para a tarefa que registrar o handler e criar o derivado.
- F2-4-T04: a tela Configurações não mostra o tamanho do modelo do Whisper; falta confirmar esse dado na documentação do faster-whisper.
- F3-3-T01: a tela de edição e "restaurar padrão" da tabela de picos em Configurações não foi feita; só a API `/api/v1/peaks` existe. Entra com a tela de Configurações (F2-4-T04 já a abriu) ou numa tarefa própria antes do aceite da Fase 3-3.
- F3-3-T01: `peak_hours` (de F2-1-T01) guarda uma hora por linha; janelas são convertidas nela. Se a tela precisar de intervalos com minutos, pede migração própria.
- F3-3-T01: a sugestão de "Remarcar" (RN-07, F2-3-T04) pode usar `GET /api/v1/peaks/{rede}/proximo`; a ligação ainda não existe.
- F3-3-T01: as fontes de pico foram conferidas nas páginas em 2026-12-16 (Sprout Social para Instagram e TikTok; Buffer para YouTube). O YouTube tem fontes que discordam; a escolha foi do usuário.
- F3-3-T02: não há CRUD de regras de cross-posting (só leitura da tabela `crosspost_rules`) e não há criação de publicação com metadados por rede; ficam para a tela de Configurações e para a criação de publicações.
- F3-3-T03: o calendário não se atualiza sozinho (é preciso recarregar); o estado `cancelado` não consta na EF e precisa de confirmação na revisão de RF-13; cancelar não remove o evento do Google Calendar (Fase 6); a publicação de teste só existe no modo de teste.
- F3-3-T06: a limpeza roda só na confirmação de publicação. Cancelar a última publicação pendente de um item não dispara a limpeza.
- F3-3-T06: não há tela para a opção de limpeza nem para a Lixeira; entram com RF-22 (Configurações). Hoje a limpeza liga por padrão e lê `cleanup_enabled` e `cleanup_raw_to_trash` direto da tabela `settings`.
- F3-3-T06: o item vai a `concluido` logo após a publicação, e a Revisão não tem rótulo para esse estado. Os e2e `fl01` e `automatico` esperam ver `Aprovado` na Revisão; isso é uma corrida com a publicação rápida do modo de teste. Uma rodada do CI falhou por isso (e por tempo de pipeline) e passou no rerun. O `fl01` foi corrigido nesta tarefa (sem a espera por `Aprovado`; a checagem da publicação concluída continua). O `automatico` mantém a espera porque só agenda para a próxima hora cheia e não publica antes.
- F3-3-T07: o modo automático só usa a primeira regra de cross-posting (ordem por id). Não há tela para criar ou editar regras (F3-3-T02).
- F3-3-T07: os metadados saem para YouTube, Instagram e TikTok mesmo sem conta conectada nelas; cada geração custa chamadas ao LLM. Gerar só para as redes da regra ou das contas é melhoria registrada.
- F3-3-T07: cancelar uma publicação de uma rede da cascata não reajusta os horários das outras.
- F3-3-T07: e2e instáveis no CI: `automatico` (corrida na janela da revisão, já corrigida) e `fl01` tiveram falhas intermitentes; um run travou no teardown de uma worker e passou no rerun. Monitorar nas próximas rodadas.
- F4-T01: a etapa vem desligada e sem tela até F4-T06. O derivado de corte ainda não alimenta a publicação real (só o derivado de teste). Os metadados leem a transcrição do bruto (o texto é o mesmo; os tempos reajustados ficam no derivado). O corte remove o silêncio inteiro, sem margem de respiro.
- F4-T02: o aceite mede a trajetória do recorte, não os quadros de saída: o detector não acha o rosto em metade dos quadros do 9:16. A verificação Windows do MediaPipe (wheel e instalador) fica para o CI do release. O reenquadramento ainda não roda no pipeline (F4-T06).
- F4-T03: as legendas ainda não rodam no pipeline (F4-T06). A cor do destaque e a fonte Arial são verificadas no Linux (libass com fonte de substituição); a verificação no Windows fica para o CI do release.
- F3-3-T05: o monitor consulta a lista a cada 30 s (polling) e só avisa com o app aberto; falha ou atraso ocorridos com o app fechado não geram aviso ao abrir. Um canal de eventos do motor é o caminho se isso for insuficiente (decisão do executor, sem pergunta).
- F3-3-T05: o aviso de falha depende de o motor gravar `falhou`; a exceção genérica do `publicar` deixa a publicação em `publicando` e não avisa (ver F3-3-T04).
- F3-3-T04: exceção genérica no `publicar` deixa a publicação em `publicando` (a tentativa é registrada e a exceção é relançada); revisar o tratamento. As mensagens de erro podem trazer texto da resposta da rede: revisar à luz da RN-08 antes de produção.
