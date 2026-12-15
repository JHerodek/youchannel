# Plano de desenvolvimento — YouChannel

## 1. Estado do plano
**Preliminar (aguardando EF).** O `/executar-plano` não começa antes de o `/especificar` aprovar a EF e substituir o mapa preliminar de fases.

## 2. Objetivo e escopo
**Objetivo:** lançar o MVP de um app desktop (Windows) que recebe vídeos brutos, processa tudo localmente com IA e agenda a publicação multiplataforma, até uma release pública verificada no GitHub Releases.

**Dentro do escopo** (tudo entra, em fases por prioridade):
1. **Núcleo:** drag-and-drop de arquivos e pastas, fila em lote, transcrição local (Whisper), metadados por rede via LLM (títulos SEO, descrições, hashtags, palavras-chave), revisão ou modo 100% automático.
2. **Publicação:** YouTube (Data API v3), Instagram Reels (Graph API), TikTok (Content Posting API); calendário inteligente por horários de pico; regras de cross-posting (simultâneo ou com intervalos, descrição adaptada por rede); logs de status.
3. **Edição automática:** legendas dinâmicas queimadas, corte de silêncios, 16:9 → 9:16 com rastreamento de rosto/assunto, thumbnails (melhores frames ou capa com texto).
4. **Redes extras e métricas:** Facebook, LinkedIn, Kwai (API oficial a confirmar) e painel de visualizações, retenção e engajamento.

**Fora do escopo (explícito):** macOS e Linux; versão web e armazenamento em nuvem; multiusuário/equipes (um usuário por instalação).

### Briefing original (resumo fiel, base da EF)
Plataforma para gestão, automação e agendamento multiplataforma de vídeos curtos (Shorts, Reels, TikTok) e longos. O usuário só envia o vídeo bruto (ou arrasta a pasta) e o sistema processa, gera metadados com IA e agenda. Inclui fila em lote; transcrição; metadados por plataforma; legendas estilo retenção, corte de silêncio e reenquadramento 9:16 com rastreamento; thumbnails; integração por APIs oficiais; calendário com dias/horários de pico; cross-posting com intervalos; visão em calendário e lista; área de revisão (automático ou aprovar antes); logs e métricas básicas; limpeza automática de arquivos após a confirmação de postagem. Decisão posterior do usuário: **app Electron com os vídeos mantidos localmente.**

## 3. Estado atual
Não se aplica: repositório novo e vazio (`JHerodek/youchannel`, branch `main` sem commits).

## 4. Premissas e restrições
- **Prazo:** sem prazo fixo. **Equipe:** 1 desenvolvedor, com o Claude Code rodando na nuvem (Linux).
- **Stack:** Electron + React + Vite + TS + Tailwind (`app/`); motor Python local com FastAPI em `127.0.0.1`, fila persistida em SQLite, FFmpeg, Whisper local (`engine/`); SQLite + Alembic; LLM por API só para texto.
- **Privacidade:** o vídeo nunca sai da máquina, exceto no upload final para a rede escolhida.
- **Build Windows só no CI** (runner Windows do GitHub Actions); a nuvem de desenvolvimento é Linux.
- **Dependências externas:** aprovação dos apps nas redes (verificação OAuth do Google, App Review da Meta, auditoria do TikTok); custo da API do LLM; certificado de assinatura opcional.
- **Hardware do usuário:** Whisper e renderização ficam lentos sem GPU; requisito mínimo a definir na EF.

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

**Decisões em aberto (decide o `/especificar`, com o usuário):**
- Provedor e modelo do LLM.
- Biblioteca da fila persistida em SQLite.
- Como empacotar o motor Python (ex.: PyInstaller) e o FFmpeg no instalador.
- OAuth da Meta e do TikTok em app desktop: loopback/protocolo customizado ou serviço HTTPS mínimo para callback.
- Agendamento nativo em Instagram e TikTok (confirmar na documentação oficial).
- Kwai: existe API oficial de publicação?
- Requisito mínimo de hardware.

## 6. Mapa de fases até produção (preliminar)
| Fase | Nome | Objetivo | Requisitos da EF | Entregável | Onde roda ao terminar | Critério de aceite | Executor | Estimativa |
|---|---|---|---|---|---|---|---|---|
| 0 | Especificação | EF aprovada e fases definidas | todos | `docs/ESPECIFICACAO-FUNCIONAL.md` v1.0 + plano aprovado | — | EF "Aprovada", plano "Aprovado" | `especificar` | [PREENCHER] |
| 1 | Fundação de produção | Caminho até a release testado no início | fundação | Estrutura, Makefile, CI, release.yml Windows, motor empacotado, SQLite+Alembic com backup, health check, auto-update, release rascunho | CI Windows + release rascunho | Instalador gerado, instalado e com health check OK no runner | `/executar-plano` | [PREENCHER] |
| 2 | Núcleo (fluxo principal ponta a ponta) | Arrastar → transcrever → metadados → revisar → agendar/publicar no YouTube | a definir na EF | Fluxo principal utilizável | CI Windows | Critérios de aceite da EF da fase passando | `/executar-plano` | [PREENCHER] |
| 3 | Publicação multiplataforma + calendário | Instagram, TikTok, calendário inteligente, cross-posting, logs | a definir na EF | Agendamento completo | CI Windows | idem | `/executar-plano` | [PREENCHER] |
| 4 | Edição automática + thumbnails | Legendas, silêncio, 9:16 com rastreamento, capas | a definir na EF | Pipeline de edição | CI Windows | idem | `/executar-plano` | [PREENCHER] |
| 5 | Redes extras + métricas | Facebook, LinkedIn, Kwai (se houver API), painel de métricas | a definir na EF | Painel e adaptadores extras | CI Windows | idem | `/executar-plano` | [PREENCHER] |
| 6 (FC) | Correção | Ciclo de auditoria até rodada limpa | todos | `docs/PLANO-CORRECAO.md` convergido | CI Windows | Rodada limpa registrada | `corrigir` | [PREENCHER] |
| 7 (FV) | Validação e limpeza | Remover o que não é usado, organizar | todos | PR de limpeza | CI Windows | Testes, lint e build como na linha de base | `sonnet` | [PREENCHER] |
| 8 (FP) | Implementação em produção | Release pública verificada | RP-* | Release `v1.0.0` pública | Máquinas dos usuários | Smoke do instalador publicado OK, registrado em `docs/IMPLANTACAO.md` | `implantar` | [PREENCHER] |

```mermaid
flowchart LR
  F0[Fase 0: EF] --> F1[Fase 1: Fundação de produção]
  F1 --> F2[Fase 2: Núcleo]
  F2 --> F3[Fase 3: Publicação + calendário]
  F3 --> F4[Fase 4: Edição + thumbnails]
  F4 --> F5[Fase 5: Redes extras + métricas]
  F5 --> FC[Correção]
  FC --> FV[Validação e limpeza]
  FV --> FP[Produção: GitHub Release pública]
```
As fases 2 a 5 e suas subfases são preliminares; o `/especificar` as redefine a partir da EF.

## 7. Fase 0: Especificação (`executor: especificar`)
- [ ] F0-T01 — Levantar o que já se sabe e escrever o rascunho da EF. Requisitos: todos. Arquivos: `docs/ESPECIFICACAO-FUNCIONAL.md`. Aceite: EF no modelo de `.claude/skills/especificar/ef-template.md`, todo RF com critério Dado/Quando/Então.
- [ ] F0-T02 — Resolver as questões em aberto (incl. as decisões em aberto da seção 5). Depende de F0-T01. Aceite: nenhuma `EF-Qnn` sem resposta que impeça a Fase 1.
- [ ] F0-T03 — Definir fases, subfases e rastreabilidade. Depende de F0-T02. Aceite: todo RF P0/P1 com tarefa; toda tarefa com requisito ou "fundação".
- [ ] F0-T04 — Aprovar a EF e o plano. Depende de F0-T03. Aceite: EF "Aprovada" v1.0 e plano "Aprovado com a EF v1.0".

## 8. Backlog por fase e subfase
Preenchido pelo `/especificar` depois da EF aprovada (fases 1 a 5). Formato de cada tarefa: `- [ ] F<fase>[-<subfase>]-T<nn> — descrição. Prioridade. Estimativa. Depende de: <IDs>. Requisitos: <RF/RN/RNF/RP ou fundação>. Arquivos: <caminhos>. Aceite: <comando ou teste>.`

## 9. Fase de correção (`executor: corrigir`)
- [ ] FC-T00 — Ciclo de correção convergido. Depende de: todas as tarefas das fases de desenvolvimento. Aceite: `docs/PLANO-CORRECAO.md` registra uma rodada limpa. As tarefas `FC<n>-Txx` ficam em `docs/PLANO-CORRECAO.md`.

## 10. Fase de validação e limpeza (`executor: sonnet`)
- [ ] FV-T01 — Validação inicial (linha de base: `make test`, `make lint`, `make build`). Depende de: FC-T00 e todas as tarefas anteriores. Aceite: resultado registrado no PR.
- [ ] FV-T02 — Código morto (arquivos, funções, exports, dependências, canais IPC, rotas). Depende de: FV-T01. Aceite: validação igual à linha de base.
- [ ] FV-T03 — Documentos obsoletos ou duplicados. Depende de: FV-T01. Aceite: nenhum doc contradiz código ou EF.
- [ ] FV-T04 — Dados de banco sem uso (migração Alembic reversível no PR). Depende de: FV-T01. Aceite: `alembic upgrade` e `downgrade` passam num SQLite de teste.
- [ ] FV-T05 — Organização de pastas e nomes. Depende de: FV-T01. Aceite: estrutura conforme `.claude/rules/project-structure.md`.
- [ ] FV-T06 — Validação final. Depende de: FV-T02 a FV-T05. Aceite: testes, lint e build passam como na linha de base.

## 11. Fase de implementação em produção (`executor: implantar`)
- [ ] FP-T01 — Prontidão: secrets do workflow, `latest.yml`, backup do SQLite antes de migrar, health check, smoke test do instalador, logs. Depende de: todas as FV. Aceite: checklist do passo 2 do `/implantar` verde.
- [ ] FP-T02 — Integração da pilha de PRs na `main`, de baixo para cima. Depende de: FP-T01. Aceite: todas as tarefas anteriores `- [x]`.
- [ ] FP-T03 — Fechar a versão (versão + CHANGELOG). Depende de: FP-T02. Aceite: CI Windows verde na `main`.
- [ ] FP-T04 — Confirmação do usuário e publicação (tag → `release.yml`). Depende de: FP-T03. Aceite: release `vX.Y.Z` pública com `.exe` e `latest.yml`.
- [ ] FP-T05 — Verificação em produção. Depende de: FP-T04. Aceite: smoke do instalador publicado e health check OK, registrados em `docs/IMPLANTACAO.md`.

## 12. Decisões tomadas
| Data | ID da tarefa | Pergunta | Escolha |
|---|---|---|---|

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
| OAuth da Meta/TikTok exigir URL HTTPS pública | Alto | Média | Resolver na EF; se preciso, serviço mínimo só de callback |
| Agendamento depende do PC ligado e do app na bandeja | Médio | Alta | Agendamento nativo da rede quando houver (`publishAt` no YouTube); avisos de publicação atrasada |
| Kwai sem API oficial | Baixo | Média | Fica fora até haver API documentada |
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
- **Tarefa entregue (`- [~]`):** critério de aceite, `make lint` e `make test` passam; PR aberto, empilhado sobre o anterior.
- **Tarefa concluída (`- [x]`):** PR mergeado na `main` (registrado pela sincronização).
- **Projeto concluído:** todas as tarefas `- [x]` e release pública no GitHub Releases com a verificação em produção passando e registrada em `docs/IMPLANTACAO.md`.

## 16. Cronograma
| Fase | Início | Fim |
|---|---|---|
| 0 a FP | [PREENCHER] | [PREENCHER] |
Sem prazo fixo definido pelo usuário.

## 17. Próximos passos
1. Autenticar o `gh` nesta sessão/ambiente (necessário para PRs).
2. `/especificar` — F0-T01: rascunho da EF a partir do briefing.
3. F0-T02: resolver as questões em aberto (OAuth desktop, agendamento nativo, Kwai, LLM, fila, hardware).
4. F0-T03/F0-T04: fases definitivas e aprovação.
5. `/executar-plano` — Fase 1 (fundação de produção).

## Sugestões fora do escopo
(vazio)
