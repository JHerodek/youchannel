# Plano de correção — YouChannel

Em andamento. Gerado e conduzido pelo `/corrigir` (`.claude/skills/corrigir`).

## Configuração
- Gravidade mínima: média (crítica, alta e média entram no plano; baixa vai para "Informativos").
- Limite de rodadas: 5.
- Autorização: commit, push, PR e merge na `main` ("Entrega na `main`" em `.claude/rules/plan-status.md`).

## Linha de base (antes da R1)
Medida em `origin/main` (45fe388) em 2026-12-21.

- `make install`: passa.
- `make lint`: passa.
- `make test`: falhava por ambiente e por um teste (ver abaixo).
  - Motor: 2 testes falhavam por `libEGL.so.1` e `libGLESv2.so.2` ausentes no contêiner Linux. Resolvido instalando `libegl1`, `libgles2` e dependências do sistema (não é código do projeto). Depois: 445 passam.
  - App: `calendario-page.test.tsx > rf13_lista_cancela_publicacao_agendada` falhava de forma determinística. O teste não congelava o relógio, e a publicação de 17/12/2026 saía da semana exibida em 21/12/2026. Corrigido no PR #100 (`fix/FC1-T01-calendario-relogio`, rótulo LB-1 no plano), que congela o relógio como os testes vizinhos. Depois: 265 passam.
- CI em `main`: falhava no passo de cobertura mínima (causado pelo teste acima). O passo de e2e não rodava por isso.

### Achado de ambiente (informativo, não entra na R1)
- No PR #100, o CI falhou uma vez no passo "e2e do Electron sob xvfb": `miniaturas.spec.ts > rf20_escolhe_capa` não viu "Motor pronto" em 30 s. Local: o teste passa sozinho, e a suíte e2e inteira passa (20/20) com `xvfb-run`. Um re-run do job passou. Provável lentidão do runner. Monitorar: se voltar a falhar, vira achado de correção (teste de espera ou tempo de subida do motor).

## Corrigidos
- FC1-T25 (média): aprovar na Revisão uma rede da regra sem conta conectada agora avisa o usuário: a resposta de `POST /videos/{id}/aprovar` traz `networks_without_account` e a tela mostra, em `role="status"`, as redes sem agendamento e o caminho (painel Contas). A aprovação continua valendo e nenhuma `Publication` é criada (RN-03). Regressão: `test_fc1_t25_aprovar_sem_conta_avisa_a_rede` e `fc1_t25_aprovar_sem_conta_avisa_a_rede_e_o_caminho`.
- Nenhum achado de auditor ainda (linha de base).

## Descartados
- Nenhum.

## Informativos
- `miniaturas.spec.ts > rf20_escolhe_capa`: falha intermitente no CI (ver acima).

## Rodadas
- Linha de base (LB-1): PR #100 (correção de teste; a branch usou o rótulo `FC1-T01`, que colide com a tarefa real) — ver acima.

## Rodada 1

Auditores: `bug-hunter` (B1–B15) e `logic-auditor` (L1–L15), sobre `origin/main` ad57693. Duplicados unidos: B1 = L1; B7 (parte) cobre L3 e L5. Dúvidas respondidas na caixa em 2026-12-21: publicação em produção entra como correção na R1 (L1/L2); pendências declaradas no plano entram como achados; RN-07 vale também para quota e retentativas; RN-19 prevalece a edição mais recente.

Gravidade mínima média: baixas vão para "Informativos".

### Tabela de achados

| ID | Auditor | Local | Grav. | Status |
|---|---|---|---|---|
| R1-L1 = R1-B1 | lógico + execução | main.py (handler publicar, tique só no modo teste) | crítica | confirmado — FC1-T01 |
| R1-L2 | lógico | review.py / revisao.py (aprovar não cria Publication) | crítica | confirmado — FC1-T02 |
| R1-L3 (+B7) | lógico + execução | dispatch.py (falha definitiva não chega à publicação) | alta | confirmado — FC1-T03 |
| R1-B7 (exceção genérica, token fora do try) | execução | dispatch.py | média | confirmado — FC1-T03 |
| R1-L4 = R1-B5 | lógico + execução | dispatch.py / queue.py (publicando preso após queda) | alta | corrigido — FC1-T04 |
| R1-L5 (+B7 reagendar) | lógico + execução | publicacoes.py / dispatch.py (job de quota antigo) | alta | confirmado — FC1-T05 |
| R1-L6 = R1-B3 | lógico + execução | settings.py (ConfiguracoesIn sem as etapas) | alta | corrigido — FC1-T06 |
| R1-L14 | lógico | settings_store.py / cleanup.py (cleanup_enabled recusado) | média | corrigido — FC1-T06 |
| R1-L7 | lógico | metadata/limits.py (só YouTube; hashtags) | alta | corrigido — FC1-T07 |
| R1-L8 | lógico | main.py (comentários e métricas sem ligação) | alta | corrigido — FC1-T08 |
| R1-L9 | lógico | avisos.ts / monitor.ts (linha de base do monitor) | média | corrigido — FC1-T09 |
| R1-L10 | lógico | dispatch.py (publicar agora / remarcar sem rota) | média | corrigido — FC1-T10 |
| R1-L11 | lógico | automatico.py (agenda ignora picos) | média | corrigido — FC1-T11 |
| R1-L12 | lógico | calendar_sync/sync.py (mover atrasado no Google) | média | corrigido — FC1-T12 |
| R1-L13 | lógico | revisaoLogica.ts / ReviewPage.tsx (fuso) | média | corrigido — FC1-T13 |
| R1-B2 | execução | reframe.py (expressão aninhada > ~100 níveis) | alta | corrigido — FC1-T14 |
| R1-B4 | execução | captions.py (ASS compartilhado entre workers) | alta | corrigido — FC1-T15 |
| R1-B6 | execução | lifecycle.ts (motor morre depois de pronto) | alta | confirmado — FC1-T16 |
| R1-B8 | execução | etapas.py / handlers (revisão altera derivado) | média | corrigido — FC1-T17 |
| R1-B9 | execução | etapas.py (cadeias paralelas do mesmo item) | média | corrigido — FC1-T18 |
| R1-B10 | execução | calendar_sync/sync.py (lock do SQLite na rede) | média | corrigido — FC1-T19 |
| R1-B11 | execução | whisper.py (vídeo sem áudio) | média | corrigido — FC1-T20 |
| R1-B12 | execução | silence.py (limite de linha de comando no Windows) | média | corrigido — FC1-T21 |
| R1-B13 | execução | system.ts (FFmpeg órfão no Windows) | média | corrigido — FC1-T22 |
| R1-B14 | execução | sync.py (ID revertido após falha parcial) | média | corrigido — FC1-T23 |
| R1-L15 | lógico | main.py (work_folder não usado) | baixa | Informativo |
| R1-B15 | execução | importar.py (importação não idempotente) | baixa | Informativo |
| DST (instanteNoFuso) | execução | calendarioLogica.ts (mudança de horário) | baixa | Informativo |

### Tarefas

- [x] FC1-T01 — Publicação real em produção: handler `publicar` e tique do agendador fora do modo de teste; token entregue ao motor por chamada. Grav.: crítica. Arquivos: `engine/src/youchannel_engine/main.py`. Teste: `Publication` agendada no passado vira job `publicar` e chega ao adaptador. Depende de: nada. — concluída (PR #102, merge em 2026-12-21)
- [x] FC1-T02 — Aprovar na Revisão cria a Publication agendada com o título editado. Grav.: crítica. Arquivos: `review.py`, `api/v1/revisao.py`. Depende de: FC1-T01. — concluída (PR #103, merge em 2026-12-21)
- [x] FC1-T03 — Falha definitiva reflete na publicação (`falhou`, aviso RF-16), inclusive em exceção genérica e com o token dentro do `try`. Grav.: alta/média. Arquivos: `scheduler/dispatch.py`. Depende de: FC1-T01. — concluída (PR #104, merge em 2026-12-21)
- [x] FC1-T04 — Upload interrompido retomado após reinício (publicação `publicando` volta a ser processada com `upload_url`). Grav.: alta. Arquivos: `dispatch.py`, `jobs/queue.py`. Depende de: FC1-T03. — concluída (PR #105, merge em 2026-12-21)
- [x] FC1-T05 — Reagendar cancela os jobs antigos (quota) da publicação. Grav.: alta. Arquivos: `api/v1/publicacoes.py`, `dispatch.py`. Depende de: FC1-T03. — concluída (PR #106, merge em 2026-12-21)
- [x] FC1-T06 — Configurações aceitam as etapas de edição e a limpeza (`cleanup_enabled`, `cleanup_raw_to_trash`). Grav.: alta/média. Arquivos: `api/v1/settings.py`, `settings_store.py`. Depende de: nada. — concluída (PR #107, merge em 2026-12-21)
- [x] FC1-T07 — Limites de metadados por rede (Instagram, TikTok, hashtags do YouTube) e medição de descrição + hashtags. Grav.: alta. Arquivos: `pipeline/metadata/limits.py`, `scheduler/dispatch.py`. Depende de: nada. — concluída (PR #108, merge em 2026-12-21)
- [x] FC1-T08 — Ligar coleta diária de comentários, análise semanal e coleta de métricas fora do modo de teste. Grav.: alta. Arquivos: `main.py`, `comments/coleta.py`. Depende de: FC1-T01. — concluída (PR #109, merge em 2026-12-21)
- [x] FC1-T09 — Monitor de avisos não engole o primeiro estado `atrasado`. Grav.: média. Arquivos: `app/src/main/notifications/avisos.ts`, `monitor.ts`. Depende de: nada. — concluída (PR #110, merge em 2026-12-21)
- [x] FC1-T10 — "Publicar agora" e "Remarcar para o próximo pico" com rota e tela. Grav.: média. Arquivos: `dispatch.py`, rotas de publicações, Calendário. Depende de: FC1-T01. — concluída (PR #111, merge em 2026-12-21)
- [x] FC1-T11 — Modo automático agenda no próximo pico da tabela, não na hora cheia. Grav.: média. Arquivos: `pipeline/automatico.py`. Depende de: nada. — concluída (PR #112, merge em 2026-12-21)
- [x] FC1-T12 — Mover no Google uma publicação `atrasado` ou `aguardando_quota` volta a `agendado`; conflito resolvido pela edição mais recente (RN-19). Grav.: média. Arquivos: `scheduler/calendar_sync/sync.py`. Depende de: nada. — concluída (PR #115, merge em 2026-12-21)
- [x] FC1-T13 — Aprovação na Revisão usa o fuso das Configurações (ida e volta). Grav.: média. Arquivos: `app/src/renderer/src/features/review/revisaoLogica.ts`, `ReviewPage.tsx`. Depende de: nada. — concluída (PR #116, merge em 2026-12-21; merge manual às 15:12:35, antes do CI do head terminar às 15:14:30; CI do head e da `main` ficaram verdes depois)
- [x] FC1-T14 — Reenquadramento não falha em vídeos longos (expressão de trajetória com número limitado de níveis). Grav.: alta. Arquivos: `pipeline/edit/reframe.py`. Depende de: nada. — concluída (PR #118, merge em 2026-12-21)
- [x] FC1-T15 — Legendas: arquivo ASS por item, apagado no fim. Grav.: alta. Arquivos: `pipeline/edit/captions.py`. Depende de: nada. — concluída (PR #119, merge em 2026-12-21)
- [x] FC1-T16 — Motor que cai depois de pronto vira `failed` com aviso e reinício limitado. Grav.: alta. Arquivos: `app/src/main/engine/lifecycle.ts`, `index.ts`. Depende de: nada. — concluída (PR #120, merge em 2026-12-21)
- [x] FC1-T17 — Publicação envia o derivado final mesmo após mudança de etapas na Revisão. Grav.: média. Arquivos: `api/v1/etapas.py`, `scheduler/dispatch.py`. Depende de: FC1-T01. — concluída (PR #121, merge em 2026-12-21)
- [x] FC1-T18 — Uma cadeia de edição por item por vez (409 se já há job de edição pendente). Grav.: média. Arquivos: `api/v1/etapas.py`. Depende de: nada. — concluída (PR #122, merge em 2026-12-21)
- [x] FC1-T19 — Sincronização da agenda não segura transação de escrita durante chamadas de rede. Grav.: média. Arquivos: `scheduler/calendar_sync/sync.py`. Depende de: nada. — concluída (PR #123, merge em 2026-12-21)
- [x] FC1-T20 — Vídeo sem áudio gera transcrição vazia e a cadeia segue. Grav.: média. Arquivos: `pipeline/transcribe/whisper.py`, `handler.py`. Depende de: nada. — concluída (PR #124, merge em 2026-12-21)
- [x] FC1-T21 — Corte de silêncios usa grafo em arquivo (`-filter_complex_script`) e não passa do limite de linha de comando no Windows. Grav.: média. Arquivos: `pipeline/edit/silence.py`. Depende de: nada. — concluída (PR #125, merge em 2026-12-21)
- [x] FC1-T22 — Encerramento do motor não deixa FFmpeg órfão (encerramento gracioso e `taskkill /T` como último recurso). Grav.: média. Arquivos: `app/src/main/engine/system.ts`, `index.ts`, motor `main.py`. Depende de: nada. — concluída (PR #126, merge em 2026-12-21)
- [x] FC1-T23 — Falha parcial na sincronização não deixa eventos marcados com ID revertido. Grav.: média. Arquivos: `scheduler/calendar_sync/sync.py`, `api/v1/calendario.py`. Depende de: FC1-T19. — concluída (PR #127, merge em 2026-12-21)
- [x] FC1-T24 — Modo automático: com mais de uma rede com tabela de picos, o horário-base usa a média das redes (e não só a primeira). Grav.: média. Arquivos: `pipeline/automatico.py`. Origem: decisão do usuário em 2026-12-21 sobre o FC1-T11. Depende de: nada. — concluída (PR #128, merge em 2026-12-21)
- [x] FC1-T25 — Aprovar na Revisão uma rede sem conta conectada avisa o usuário (rede e caminho para conectar), sem perder a aprovação silenciosamente (RN-03). Grav.: média. Arquivos: `review.py`, `api/v1/revisao.py`, `ReviewPage.tsx`, `strings.ts`. Origem: decisão do usuário em 2026-12-21 sobre o FC1-T02. Depende de: nada. — concluída (PR #129, merge em 2026-12-21)
- [x] FC1-T26 — Testes que faltam: dois jobs `publicar` concorrentes na mesma publicação (sem envio duplicado) e 409 ao reagendar com job em execução. Grav.: média. Arquivos: `engine/tests/integration/`. Origem: lacunas dos FC1-T04 e FC1-T05, decisão do usuário em 2026-12-21. Depende de: nada. — concluída (PR #130, merge em 2026-12-21)

## Corrigidos
- R1-L1 = R1-B1 (crítica): handler `publicar` e tique do agendador agora também fora do modo de teste, com YouTube, Instagram e TikTok reais; o token chega por `PUT /accounts/{id}/token` (memória do motor, RN-08) e o main o entrega ao iniciar o motor, ao conectar e a cada 20 s. Sem token, o job volta à fila. FC1-T01.
- R1-L2 (crítica): aprovar na Revisão agora cria uma `Publication` agendada por conta conectada nas redes da regra, ligada aos metadados editados e com o horário escolhido; a criação é a mesma do modo automático (`pipeline/automatico.py`). Sem conta conectada, aprova sem agendar, como antes. FC1-T02.
- R1-L3 (alta) e R1-B7 (parte: exceção genérica e token fora do `try`): o handler `publicar` agora marca a publicação `falhou` em exceção genérica (inclusive erro de `token_de()`) e quando a tentativa esgota `MAX_RETRIES`; o aviso do app (RF-16) sai da transição da publicação para `falhou`. Token ausente continua `enfileirada` (contrato do FC1-T01). Regressão: `test_rn06_*` em `engine/tests/integration/test_despacho.py`.
- R1-L4 = R1-B5 (alta): o handler `publicar` agora retoma a publicação que ficou `publicando` após queda do motor (job recuperado por `recover_interrupted`), reaproveitando o `upload_url` guardado via `Retomada`; só não retoma se outro job da mesma publicação estiver em execução (RN-11). Regressão: `test_rf27_publicando_apos_queda_retoma_do_upload_url`. FC1-T04.
- R1-L5 (alta) e R1-B7 (parte: reagendamento): reagendar uma publicação em `aguardando_quota` agora cancela os jobs `publicar` pendentes dela (fila, quota, pausa) na mesma transação, antes de voltar a `agendado`; o envio só sai pelo job criado no novo horário. Job em execução não é cancelado: a rota devolve 409. Regressão: `test_rf13_reagendar_em_quota_cancela_o_job_antigo` (YouTube, Instagram, TikTok). FC1-T05.
- R1-L6 = R1-B3 (alta): `ConfiguracoesIn` agora declara `silence_cut_enabled`, `reframe_enabled`, `captions_enabled` e `thumbnails_enabled`; o PUT de Configurações não devolve mais 422 para as etapas. Regressão: `test_rf22_put_aceita_etapas_de_edicao`. FC1-T06.
- R1-L7 (alta): `LIMITS` ganha Instagram (legenda 2.200, 30 hashtags) e TikTok (2.200 unidades UTF-16), com fonte em `docs/INTEGRACOES.md`, e o YouTube passa a `hashtags_max=60` (EF-Q38). O ajuste mede descrição + hashtags juntas, como o envio de `dispatch.py`: corta hashtags acima do máximo e, se preciso, o fim da descrição; o ajuste aparece na revisão (RN-04). Regressão: `test_rn04_instagram_descricao_mais_hashtags_cabe_no_limite`, `test_rn04_youtube_descricao_4990_mais_hashtags_cabe_em_5000`, `test_rn04_tiktok_mede_utf16_com_hashtags`. FC1-T07.
- R1-L8 (alta): fora do modo de teste, o motor agora registra `coletar_metricas` (YouTube real), `coletar_comentarios` (YouTube e Instagram reais) e `analisar_comentarios_semanal`; o token vem da memória (`token_de`, erro temporário sem ele). O tique do agendador chama `jobs/rotinas.py`, que enfileira a coleta a cada 24 h e a análise a cada 7 dias, sem duplicar (conta o último job do tipo; a EF não fixa hora nem dia). Regressão: `engine/tests/integration/test_fc1_t08_comentarios_metricas_producao.py`. FC1-T08.
- R1-L9 (média): o monitor de avisos agora avisa `atrasado` também na primeira leitura de uma publicação (o motor marca o atraso logo que sobe, antes da primeira leitura de 30 s; RN-07); a deduplicação por estado continua. `falhou` antigo segue sem aviso na primeira leitura, para não repetir falhas antigas a cada abertura. Regressão: `rn07_atraso_na_primeira_leitura_avisa` em `app/tests/unit/notificacoes-publicacao.test.ts`. FC1-T09.
- R1-L10 (média): novas rotas `POST /publications/{id}/publicar-agora` (agenda para agora; o despacho enfileira no ciclo seguinte) e `POST /publications/{id}/remarcar-proximo-pico` (usa `peaks.proximo_pico` da rede e o fuso das configurações; 409 sem pico). Ambas reutilizam o reagendamento (estados agendado, atrasado e aguardando_quota; cancela o job pendente e devolve 409 com envio em andamento). O Calendário (lista) ganhou os botões "Publicar agora" e "Remarcar para o próximo pico", com canais IPC validados no main. Regressão: `test_fc1_t10_*` em `engine/tests/integration/test_api_publicacoes.py` e `fc1_t10_lista_publicar_agora_e_remarcar_para_o_proximo_pico` em `app/tests/unit/calendario-page.test.tsx`. FC1-T10.
- R1-L14 (média): `cleanup_enabled` (padrão `1`) e `cleanup_raw_to_trash` (padrão `0`) entram em `DEFAULTS`, em `valida()` (aceita `1/0/true/false`, grava `1/0`, formato que `jobs/cleanup.py` lê) e em `ConfiguracoesIn`. Regressão: `test_rf21_rn05_settings_store_aceita_chaves_de_limpeza`. FC1-T06.
- R1-L11 (média): o modo automático agora agenda no próximo pico da primeira rede da regra (`peaks.proximo_pico`, fuso das configurações), não na próxima hora cheia; sem pico cadastrado na rede, mantém a próxima hora cheia. Regressão: `test_rf11_modo_automatico_agenda_no_proximo_pico_da_rede`. FC1-T11.
- R1-L12 (média): mover no Google o evento de uma publicação `atrasado` ou `aguardando_quota` agora reagenda como a rota `reagendar`: cancela os jobs `publicar` pendentes (job em execução: aviso e horário volta), volta a `agendado` e atualiza `updated_at`. O Google só vence se o `updated` do evento for mais recente que o `updated_at` local da publicação (RN-19, decisão de 2026-12-21). Regressão: `test_rn19_mover_evento_de_atrasado_volta_a_agendado`, `test_rn19_mover_evento_de_aguardando_quota_cancela_o_job_pendente`, `test_rn19_edicao_local_mais_recente_vence_a_do_google_na_publicacao`. FC1-T12.
- R1-L13 (média): a Revisão agora lê o horário de aprovação no fuso das Configurações (`timezone`, padrão America/Sao_Paulo), não no do sistema, e mostra o horário agendado no mesmo fuso (RN-09); `horarioParaUtc` e `podeAprovar` recebem o fuso. Regressão: `fc1_t13_horario_usa_o_fuso_das_configuracoes_e_nao_o_do_sistema` em `app/tests/unit/review-logica.test.ts` e `fc1_t13_aprova_no_fuso_das_configuracoes` em `app/tests/unit/review-page.test.tsx`. FC1-T13.
- R1-B2 (alta): a expressão de `x` do recorte deixou de ser uma cadeia linear de `if` (uma chave por amostra, até 200 níveis, acima do limite do avaliador do FFmpeg em vídeos de ~50 s ou mais) e virou uma busca binária de `if`, de profundidade log2(n), com o mesmo resultado. Regressão: `test_fc1_t14_reframe_de_video_longo_nao_falha` e `test_fc1_t14_expressao_nao_cresce_em_profundidade_com_o_numero_de_chaves` em `engine/tests/unit/test_reframe.py`. FC1-T14.
- R1-B4 (alta): as legendas queimadas deixaram de compartilhar `legendas.ass` entre itens; o ASS temporário agora leva o nome do destino (um por item) e é apagado no fim, também em falha do FFmpeg. Regressão: `test_fc1_t15_ass_por_item_e_apagado_mesmo_com_falha`. FC1-T15.
- R1-B6 (alta): o main agora supervisiona o motor (`superviseEngine`): se ele cai depois de pronto, o estado volta a `starting`, o motor é reiniciado (até 3 vezes, nova porta e token, chave do LLM reentregue) e, esgotado o limite, vira `failed` com aviso ao usuário. Regressão: `fc1_t16_*` em `app/tests/unit/engine-lifecycle.test.ts`. FC1-T16.
- R1-B8 (média): o handler `publicar` não confia mais no `derivative_id` guardado quando ele é um derivado de edição (ou está vazio): a Revisão refaz as etapas apagando e recriando derivados (o ID some, `SET NULL`), e o envio caía no bruto ou em arquivo velho. Agora usa `derivado_final` no momento do envio (etapas ativas e arquivo mais recente), ou o bruto se nenhuma está ativa. Regressão: `test_fc1_t17_publicacao_envia_o_derivado_final_apos_mudar_etapas`. FC1-T17.
- R1-B9 (média): `PUT /videos/{id}/etapas` devolve 409 quando o item já tem job de edição (corte, reenquadramento, legendas ou quadros) na fila, em execução, aguardando quota ou pausado; não grava a escolha nem enfileira outra cadeia em paralelo. Regressão: `test_fc1_t18_uma_cadeia_de_edicao_por_item`. FC1-T18.
- R1-B10 (média): a sincronização da agenda deixou de segurar a transação de escrita do SQLite durante as chamadas ao Google. Agora lê (listar), grava de uma vez só o que veio do Google e o syncToken (transação única, sem rede), e só então envia: planeja com leitura, chama o Google sem transação aberta e grava cada retorno logo depois da chamada. O vínculo de compromisso criado pelo Google nasce pendente (`synced_at` nulo) e o envio do mesmo ciclo marca o evento com o ID do app. Regressão: `test_fc1_t19_chamadas_de_rede_nao_seguram_o_lock_de_escrita` em `engine/tests/integration/test_rf31_sincroniza_agenda.py`. FC1-T19.
- R1-B11 (média): o handler `transcrever` agora falha o job (definitivo, "vídeo sem fala detectável") quando a transcrição não tem texto (vídeo sem áudio ou silencioso), em vez de gravar transcrição vazia e encadear o corte; o item continua `importado` e nenhuma etapa seguinte é enfileirada. Regressão: `test_fc1_t20_video_sem_audio_falha_e_nao_segue_a_cadeia` em `engine/tests/integration/test_transcricao.py`. FC1-T20.
- R1-B12 (média): `cortar_silencios` agora grava o grafo de filtros num arquivo temporário (`-filter_complex_script`, removido ao fim) em vez de passá-lo na linha de comando, que no Windows tem limite de ~32 mil caracteres e estourava com muitos trechos de fala. Regressão: `test_fc1_t21_grafo_grande_vai_em_arquivo_e_nao_na_linha_de_comando` em `engine/tests/unit/test_silencio.py`. FC1-T21.
- R1-B13 (média): encerrar o motor no Windows (`child.kill()`) não alcançava o FFmpeg filho, que ficava órfão. Agora o main fecha o stdin do motor (pedido gracioso; o motor para o uvicorn e os workers e, no fim, roda `taskkill /PID <pid> /T /F` em si mesmo para levar os filhos) e espera até 8 s; só se ele não sair, o main usa `taskkill /T /F` (Windows) como último recurso. A saída do app (`will-quit`) espera esse encerramento. Regressão: `fc1_t22_*` em `app/tests/unit/engine-terminate.test.ts` e `test_fc1_t22_*` em `engine/tests/unit/test_encerramento.py`. FC1-T22.
- R1-B14 (média): numa falha parcial, o evento criado no Google ficava sem o ID do app (a marcação falhava) e o vínculo pendente; uma listagem completa seguinte (token expirado) devolvia o evento como novo e o ciclo tentava criar outro compromisso e outro vínculo com o mesmo `google_event_id`, quebrando a sincronização (violação de unicidade). Agora `_aplicar_remoto` reconhece o evento pelo vínculo existente e o trata como o compromisso (ou publicação) dele; a marcação é refeita pelo envio. Regressão: `test_fc1_t23_falha_ao_marcar_evento_do_google_nao_duplica_na_listagem_completa` em `engine/tests/integration/test_rf31_sincroniza_agenda.py`. FC1-T23.
- FC1-T24 (média, decisão do usuário em 2026-12-21 sobre o FC1-T11): com mais de uma rede com tabela de picos, o horário-base do modo automático agora é a média dos próximos picos de todas as redes da regra (e não só o da primeira); redes sem tabela ficam fora da média e, sem nenhum pico, vale a próxima hora cheia. Regressão: `test_rf11_fc1_t24_horario_base_e_a_media_dos_picos_das_redes` em `engine/tests/integration/test_crosspost_automatico.py`. FC1-T24.

## Descartados
- (nenhum)

## Informativos
- R1-L15: `work_folder` gravado e não usado; derivados sempre em `data_dir`. Baixa.
- R1-B15: importação não idempotente após queda do motor. Baixa.
- DST: `instanteNoFuso` erra 1 h perto da mudança de horário. Baixa.
- Também em `reframe.py:152-187`: `Popen` sem `try/finally` e leitura de `stdout` sem timeout (fora do top 15).

## Rodada 2

Auditores: `bug-hunter` (execução) e `logic-auditor` (regra de negócio), em paralelo, sobre `origin/main` = `feca2ad`. Achados duplicados (R2-A2 = R2-B1) foram unidos.

Decisões da caixa (2026-12-21):
- R2-A8: visibilidade do YouTube configurável nas Configurações, a mesma nos dois caminhos (agendado e envio imediato) (Recomendado, escolha do usuário).
- R2-B2: token por conta, não por rede (Recomendado, escolha do usuário).
- 2026-12-21, FC2-T11, "Visibilidade 'unlisted'/'private' no agendado": Desligar o agendamento nativo fora de 'public' (Recomendado, escolha do usuário). Com `unlisted` ou `private` o app publica no horário, sem `publishAt`; com `public` o agendamento nativo continua. Implementado em FC2-T12.
- 2026-12-21, FC2-T12, "Padrão de visibilidade do YouTube com agendamento nativo desligado": Padrão público (Recomendado, escolha do usuário). Com o padrão `private` e sem agendamento nativo, o vídeo agendado nunca ficaria público; `youtube_visibility` passa a ter padrão `public`.

### Tabela de achados

| ID | Auditor | Local | Gravidade | Status |
|---|---|---|---|---|
| R2-B1 = R2-A2 | execução + lógica | dispatch.py (token ausente esgotado) | alta | corrigido — FC2-T01 |
| R2-A1 | lógica | review.py `descarta` (publicações de item descartado) | alta | confirmado — FC2-T02 |
| R2-B1 = R2-A2 | execução + lógica | dispatch.py (token ausente esgotado) | alta | confirmado — FC2-T01 |
| R2-A1 | lógica | review.py `descarta` (publicações de item descartado) | alta | corrigido — FC2-T02 |
| R2-A3 | lógica | publicações `falhou` sem reagendar, cancelar ou repetir | média | corrigido — FC2-T03 |
| R2-A4 | lógica | publicacoes.py `cancelar` não dispara limpeza | média | corrigido — FC2-T04 |
| R2-A5 | lógica | ReviewPage sem sugestão de pico (RF-11) | média | corrigido — FC2-T05 |
| R2-A6 | lógica | etapas.py troca com publicação ativa | média | confirmado — FC2-T06 |
| R2-A7 | lógica | contador de metadados do renderer ≠ motor (hashtags) | média | corrigido — FC2-T07 |
| R2-B3 | execução | reagendar × tique do agendador (publica no horário antigo) | média | corrigido — FC2-T08 |
| R2-B4 | execução | vídeo sem áudio falha com IndexError | média | corrigido — FC2-T09 |
| R2-B2 | execução | token por rede, não por conta | alta | corrigido — FC2-T10 |
| R2-A8 | lógica | visibilidade do YouTube | alta | decidido (configurável) — FC2-T11 |
| R2-B2 | execução | token por rede, não por conta | alta | decidido (token por conta) — FC2-T10 |
| R2-A8 | lógica | visibilidade do YouTube | alta | corrigido — FC2-T11 |
| R2-A8b | lógica | YouTube agendado fora de `public` vira público no horário (`publishAt`) | alta | corrigido — FC2-T12 |

### Tarefas

- [x] FC2-T01 — Token ausente em todas as tentativas: a publicação vai a `falhou` com aviso (RF-16), e não fica `enfileirada` sem job. Grav.: alta. Arquivos: `engine/src/youchannel_engine/scheduler/dispatch.py`. Teste: ajustar `test_rn06_sem_token_a_publicacao_volta_a_enfileirada_mesmo_na_ultima_tentativa` ao contrato correto. Depende de: nada. — concluída (PR #134, merge em 2026-12-21)
- [ ] FC2-T02 — Descartar um item na Revisão cancela as publicações dele que ainda não saíram; 409 se houver envio em andamento (RN-03, RF-05). Grav.: alta. Arquivos: `engine/src/youchannel_engine/review.py`, `api/v1/revisao.py`. Depende de: nada.
- [ ] FC2-T01 — Token ausente em todas as tentativas: a publicação vai a `falhou` com aviso (RF-16), e não fica `enfileirada` sem job. Grav.: alta. Arquivos: `engine/src/youchannel_engine/scheduler/dispatch.py`. Teste: ajustar `test_rn06_sem_token_a_publicacao_volta_a_enfileirada_mesmo_na_ultima_tentativa` ao contrato correto. Depende de: nada.
- [x] FC2-T02 — Descartar um item na Revisão cancela as publicações dele que ainda não saíram; 409 se houver envio em andamento (RN-03, RF-05). Grav.: alta. Arquivos: `engine/src/youchannel_engine/review.py`, `api/v1/revisao.py`. Depende de: nada. — concluída (PR #133, merge em 2026-12-21)
- [x] FC2-T03 — Publicação `falhou` pode ser reagendada, cancelada e repetida pela Fila (o job volta a `enfileirada`). Grav.: média. Arquivos: `api/v1/publicacoes.py`, `dispatch.py`, `app/src/renderer/src/features/calendar/calendarioLogica.ts`, `features/queue/filaLogica.ts`. Depende de: FC2-T01. — concluída (PR #137, merge em 2026-12-21)
- [x] FC2-T04 — Cancelar a última publicação pendente de um item dispara `limpar_se_concluido` (RF-21, RN-05). Grav.: média. Arquivos: `api/v1/publicacoes.py`. Depende de: nada. — concluída (PR #132, merge em 2026-12-21)
- [x] FC2-T05 — Revisão sugere o próximo pico da primeira rede da regra no horário inicial, via IPC para `/peaks/{rede}/proximo` (RF-11). Grav.: média. Arquivos: `app/src/renderer/src/features/review/ReviewPage.tsx`, `app/src/main/`, `app/src/shared/ipc.ts`. Depende de: nada. — concluída (PR #139, merge em 2026-12-21)
- [x] FC2-T06 — `PUT /etapas` responde 409 se o item tem publicação `enfileirada` ou `publicando` (RF-22, RN-11). Grav.: média. Arquivos: `engine/src/youchannel_engine/api/v1/etapas.py`. Depende de: FC1-T18 (concluída). — concluída (PR #136, merge em 2026-12-21)
- [x] FC2-T07 — Contador de metadados do renderer mede descrição + hashtags e mostra o motivo do 422 (RN-04). Grav.: média. Arquivos: `api/v1/revisao.py` (`LimitesOut.hashtags_max`), `app/src/renderer/src/features/review/revisaoLogica.ts`, `ReviewPage.tsx`. Depende de: FC1-T07 (concluída). — concluída (PR #140, merge em 2026-12-21)
- [x] FC2-T08 — Reagendar não é sobrescrito pelo tique do agendador no instante do vencimento (UPDATE condicionado ao estado; 409 se nada for afetado). Grav.: média. Arquivos: `api/v1/publicacoes.py`, `scheduler/dispatch.py`, `scheduler/calendar_sync/sync.py`. Depende de: nada. — concluída (PR #138, merge em 2026-12-21)
- [x] FC2-T09 — Vídeo sem trilha de áudio falha com a mensagem "vídeo sem fala detectável" (FC1-T20), e não com IndexError. Grav.: média. Arquivos: `pipeline/transcribe/handler.py`, `whisper.py`. Depende de: FC1-T20 (concluída). — concluída (PR #135, merge em 2026-12-21)
- [x] FC2-T10 — Token por conta: cada publicação usa o token da sua conta (motor por `account_id`; cofre do app por conta). Grav.: alta. Arquivos: `engine/src/youchannel_engine/api/v1/accounts.py`, `core/segredos.py`, `scheduler/dispatch.py`, `app/src/main/conta/`. Depende de: FC1-T01 (concluída). Decisão: token por conta (Recomendado, escolha do usuário). — concluída (PR #142, merge em 2026-12-21)
- [ ] FC2-T11 — Visibilidade do YouTube configurável nas Configurações, a mesma no agendamento e no envio imediato. Grav.: alta. Arquivos: `engine/src/youchannel_engine/publishers/youtube.py`, `scheduler/dispatch.py`, `api/v1/settings.py`, `settings_store.py`. Depende de: FC1-T06 (concluída). Decisão: configurável, a mesma nos dois caminhos (Recomendado, escolha do usuário).
- [ ] FC2-T10 — Token por conta: cada publicação usa o token da sua conta (motor por `account_id`; cofre do app por conta). Grav.: alta. Arquivos: `engine/src/youchannel_engine/api/v1/accounts.py`, `core/segredos.py`, `scheduler/dispatch.py`, `app/src/main/conta/`. Depende de: FC1-T01 (concluída). Decisão: token por conta (Recomendado, escolha do usuário).
- [x] FC2-T11 — Visibilidade do YouTube configurável nas Configurações, a mesma no agendamento e no envio imediato. Grav.: alta. Arquivos: `engine/src/youchannel_engine/publishers/youtube.py`, `scheduler/dispatch.py`, `api/v1/settings.py`, `settings_store.py`. Depende de: FC1-T06 (concluída). Decisão: configurável, a mesma nos dois caminhos (Recomendado, escolha do usuário). — concluída (PR #141, merge em 2026-12-21)
- [x] FC2-T12 — Agendamento nativo do YouTube só com visibilidade `public`; com `unlisted` ou `private` publica no horário, sem `publishAt`. Grav.: alta. Arquivos: `engine/src/youchannel_engine/scheduler/dispatch.py`. Depende de: FC2-T11. Decisão: desligar o agendamento nativo fora de `public` (Recomendado, escolha do usuário). — concluída (PR #143, merge em 2026-12-21)

### Corrigidos (R2)
- R2-B3 (média): o tique do agendador (`enfileira_vencidas`) lia a publicação e gravava o estado depois, sem checar se o usuário reagendou no meio, e o job saía no horário antigo. Agora a gravação é um UPDATE condicionado ao estado e ao horário lidos; se não casar, o tique cancela o job recém-criado e o reagendamento prevalece. A rota de reagendar também grava com UPDATE condicionado ao estado e responde 409 se nada for afetado (envio em andamento já respondia 409). Regressão: `test_fc2_t08_reagendar_no_meio_do_tique_nao_e_sobrescrito`. FC2-T08.
- R2-A4 (média): `POST /publications/{id}/cancelar` agora chama `limpar_se_concluido` depois do cancelamento (falha na limpeza só é registrada em log); cancelar a última publicação pendente apaga os derivados e conclui o item (RF-21, RN-05). Regressão: `test_fc2_t04_cancelar_a_ultima_pendente_limpa_e_conclui_o_item`. FC2-T04.

- R2-B1 = R2-A2 (alta): o handler `publicar` agora trata o token ausente como o upload temporário: na última tentativa (`ctx.attempts + 1 > MAX_RETRIES`) a publicação vai a `falhou` (aviso RF-16 pela transição), e só antes disso volta a `enfileirada`; antes ficava `enfileirada` sem job vivo. Regressão: `test_fc2_t01_sem_token_na_ultima_tentativa_a_publicacao_falha` (o `test_rn06_*` antigo foi ajustado para "fora da última tentativa"). FC2-T01.
- R2-A1 (alta): descartar um item na Revisão agora cancela as publicações dele que ainda não saíram (agendado, enfileirada, aguardando_quota, atrasado, falhou) e os jobs `publicar` pendentes, pelo mesmo `cancela_jobs_pendentes` do reagendamento; com publicação `publicando` ou job em execução responde 409 e não muda nada. O estado `requer_acao` citado na tarefa não existe na máquina de estados de publicação. Regressão: `test_fc2_t02_descartar_cancela_publicacoes_nao_enviadas` e `test_fc2_t02_descartar_com_envio_em_andamento_responde_409`. FC2-T02.
- R2-A5 (média): a Revisão agora sugere o próximo pico da primeira rede da regra (`metadata[0]`) e o usa como horário inicial do agendamento: novo canal IPC tipado `review:next-peak` (renderer, preload, main com validação da rede) para `GET /peaks/{rede}/proximo`, com texto centralizado e conversão UTC para o fuso do motor; sem pico, o campo continua vazio (RF-11). O endpoint do motor já tinha teste. Regressão: `fc2_t05_sugere_o_proximo_pico_da_primeira_rede_da_regra` (Vitest), `fc2_t05_proximo_pico_valida_a_rede` e `fc2_t05_le_o_proximo_pico_da_rede`. FC2-T05.
- R2-A6 (média): `PUT /videos/{id}/etapas` agora devolve 409, sem gravar a escolha nem enfileirar a cadeia `so_edicao`, quando o item tem publicação `enfileirada` ou `publicando`; antes a cadeia podia regravar o derivado que o adaptador lia ou publicar um derivado diferente das etapas escolhidas (RF-22, RN-11). Regressão: `test_fc2_t06_etapas_com_publicacao_ativa_responde_409`. FC2-T06.
- R2-B4 (média): o transcritor Whisper agora lê o cabeçalho do vídeo antes de carregar o modelo e, sem trilha de áudio, levanta a mesma mensagem "vídeo sem fala detectável" do FC1-T20 (antes o `decode_audio` do faster-whisper quebrava com `IndexError`). Regressão: `test_fc2_t09_video_sem_trilha_de_audio_falha_com_mensagem_de_sem_fala`. FC2-T09.
- R2-A8 (alta): a visibilidade do YouTube estava fixa no despacho (`private`, sem leitura de configuração), então o envio imediato e o agendado não tinham escolha do usuário. Nova configuração `youtube_visibility` (`public`, `unlisted` ou `private`, padrão `private`, o que o código já usava) em `settings_store.py`, `api/v1/settings.py` e na tela Configurações (rádio "Visibilidade no YouTube"); `criar_handler_publicacao` lê o valor a cada envio e o usa nos dois caminhos (`upload` e `schedule`). Ressalva da API: `status.publishAt` exige `privacyStatus` `private` no envio e o YouTube torna o vídeo público no horário; o adaptador mantém essa exigência (doc em `docs/INTEGRACOES.md`). Teste: `test_fc2_t11_visibilidade_configurada_vale_no_agendado_e_no_imediato` (falhava antes) e Vitest da tela.
- R2-A8b (alta): o agendamento nativo do YouTube (`publishAt`) exige `private` no envio e torna o vídeo público no horário, o que contradizia `unlisted` ou `private` configurados. Agora o despacho (`_agendamento_nativo` em `scheduler/dispatch.py`) só usa o agendamento nativo com `youtube_visibility = public`; nos demais casos o motor publica no horário, sem `publishAt`, com a visibilidade configurada (o handler também faz `upload` em vez de `schedule`). `public` não muda e passa a ser o padrão de `youtube_visibility` (decisão do usuário). Regressão: `test_fc2_t12_fora_de_public_o_youtube_publica_no_horario_sem_publish_at` (falhava antes) e `test_fc2_t12_public_mantem_o_agendamento_nativo`; os testes antigos que supunham nativo com visibilidade padrão passaram a gravar `public`. FC2-T12.
- R2-A7 (média): o contador da Revisão contava só a descrição, enquanto o motor mede descrição + um espaço + hashtags (e as hashtags em quantidade); o usuário via "ok" e o motor recusava com 422 sem o motivo aparecer. `LimitesOut` passou a expor `hashtags_max` e `description_utf16`; o renderer mede como o motor (caracteres, ou UTF-16 no TikTok), mostra o contador de hashtags e exibe o motivo do 422 (mensagem do motor, texto centralizado). Regressão: `test_fc2_t07_revisao_expoe_limite_de_hashtags_e_medida_utf16` e `fc2_t07_*` (Vitest). FC2-T07.
- R2-A3 (média): `falhou` deixou de ser estado final. `reagendar`, `publicar-agora` e `cancelar` aceitam publicação `falhou` (motor e `podeReagendar`/`podeCancelar` do Calendário), e o handler `publicar` aceita `falhou` como origem, de modo que "Repetir" na Fila (job volta a `na_fila`) publica de novo; antes o handler ignorava a publicação e o job concluía sem enviar. `filaLogica.ts` já oferecia `repetir` para job `falhou`. Regressão: `test_fc2_t03_publicacao_falhou_pode_ser_reagendada`, `test_fc2_t03_publicacao_falhou_pode_ser_cancelada`, `test_fc2_t03_repetir_o_job_falho_publica_a_publicacao_falhou` e `fc2_t03_publicacao_falhou_pode_ser_reagendada_e_cancelada` (Vitest). FC2-T03.
- R2-B2 (alta): o token OAuth agora é por conta, não por rede. O motor guarda o token por `account_id` (`PUT /accounts/{id}/token`), o `publicar` usa o da conta da publicação, e as coletas de métricas e comentários usam o token da conta delas. No app, `conta/tokensPorConta.ts` guarda a sessão OAuth de cada conta no cofre (`conta.<id>.<chave>`) e entrega ao motor o token da conta; desconectar atua só na conta. Contas conectadas antes precisam ser reconectadas. Regressão: `test_fc2_t10_duas_contas_da_mesma_rede_cada_publicacao_usa_o_token_da_sua_conta` e `fc2_t10_*` em `app/tests/unit/tokens-por-conta.test.ts`. FC2-T10.

### Informativos (R2)
- Se o app fecha durante um reinício do motor, o processo novo depende do EOF do stdin para encerrar.
- `entregarTokensAgora` não entrega nada se já houver um ciclo em curso; atraso máximo de cerca de 20 s.

## Rodada 3

Auditoria R3 pela leitura do código sobre `origin/main`.

Decisões da caixa (2026-12-21):
- R3-D1: publicação no YouTube nativo (`public`) quando o computador ficou desligado além do horário. Aplicar a RN-07 também ao nativo (Recomendado, escolha do usuário): o envio antecipado não aconteceu, então o atraso maior que 2 h exige decisão.
- R3-D2: vídeo sem fala (só música ou B-roll) falha na transcrição (FC1-T20, FC2-T09) e o item fica `importado`. Manter e registrar a decisão (Recomendado, escolha do usuário); a EF não exige fala.

### Tabela de achados

| ID | Auditor | Local | Gravidade | Status |
|---|---|---|---|---|
| R3-A1 | lógica | dispatch.py (`publicar` aceita `agendado` sem conferir o horário; "Repetir" antecipa) | alta | corrigido — FC3-T01 |
| R3-A3 | lógica | review.py `descarta` (não chama `limpar_se_concluido`) | média | corrigido — FC3-T02 |
| R3-A2 | lógica | `jobs.py` cancelar job `publicar` deixa publicação `enfileirada` | média | corrigido — FC3-T07 |
| R3-A4 | lógica | ReviewPage `sugerirPico` usa `metadata[0]` (ordem alfabética) | média | corrigido — FC3-T03 |
| R3-B3 | execução | `jobs/metricas.py` monta tokens de todas as contas antes do laço | média | corrigido — FC3-T06 |
| R3-A5 | execução | `scheduler/dispatch.py` handler `publicar` com edição de etapas em andamento | média | corrigido — FC3-T08 |
| R3-B4 | execução | `scheduler/dispatch.py` handler `publicar` com envio antecipado e visibilidade não-pública | média | corrigido — FC3-T09 |
| R3-B5 | execução | `scheduler/calendar_sync/sync.py` `_remoto_da_publicacao` x tique do agendador | média | corrigido — FC3-T10 |
| R3-D1 | decisão | `scheduler/dispatch.py` YouTube nativo (`public`) vencido com o computador desligado | média | corrigido — FC3-T11 |

### Tarefas

- [x] FC3-T01 — O handler `publicar` não envia publicação `agendado` cujo horário ainda não chegou (job antigo reenfileirado por "Repetir" após reagendar). Grav.: alta. Arquivos: `engine/src/youchannel_engine/scheduler/dispatch.py`. Depende de: FC2-T03. — concluída (PR #144, merge em 2026-12-21)
- [x] FC3-T02 — Descartar um item com alguma rede já publicada também roda `limpar_se_concluido` (RF-21, RN-05). Grav.: média. Arquivos: `engine/src/youchannel_engine/review.py`, `jobs/cleanup.py`. Depende de: FC2-T04. — concluída (PR #149, merge em 2026-12-21)
- [x] FC3-T07 — Cancelar o job `publicar` na Fila cancela também a publicação `enfileirada`/`aguardando_quota` (R3-A2). Grav.: média. Arquivos: `engine/src/youchannel_engine/api/v1/jobs.py`. Depende de: nada. — concluída (PR #150, merge em 2026-12-21)
- [x] FC3-T03 — Sugestão de pico da Revisão usa a primeira rede da regra de cross-posting vigente, não `metadata[0]`. Grav.: média. Arquivos: `engine/src/youchannel_engine/api/v1/revisao.py`, `schemas.py`, `app/src/renderer/src/features/review/ReviewPage.tsx`. Depende de: FC2-T05. — concluída (PR #145, merge em 2026-12-21)
- [x] FC3-T05 — O app empacotado define `YOUCHANNEL_FFMPEG` e `YOUCHANNEL_FFPROBE` apontando para `<resources>/ffmpeg`. Grav.: alta. Arquivos: `app/src/main/engine/launch.ts`. Depende de: nada. — concluída (PR #148, merge em 2026-12-21)
- [x] FC3-T06 — Coleta de métricas busca o token por conta dentro do laço e pula a conta sem token (desconectada), sem derrubar o job (R3-B3, regressão da FC2-T10). Grav.: média. Arquivos: `engine/src/youchannel_engine/jobs/metricas.py`. Depende de: FC2-T10. — concluída (PR #146, merge em 2026-12-21)
- [x] FC3-T04 — Transcrição usa o ffmpeg configurado (`settings.ffmpeg`) na checagem de trilha de áudio. Grav.: alta. Arquivos: `engine/src/youchannel_engine/main.py`, `pipeline/transcribe/whisper.py`. Depende de: FC2-T09 (concluída). — concluída (PR #147, merge em 2026-12-21)
- [x] FC3-T08 — Etapas alteradas antes do horário não deixam a publicação enviar derivado parcial: o handler `publicar` espera a edição do item terminar. Grav.: média. Arquivos: `engine/src/youchannel_engine/scheduler/dispatch.py`. Depende de: FC1-T17. — concluída (PR #151, merge em 2026-12-21)
- [x] FC3-T09 — Com visibilidade não-pública do YouTube e envio antecipado já enfileirado, o handler `publicar` devolve a publicação a `agendado` e encerra o job sem publicar antes do horário (R3-B4). Grav.: média. Arquivos: `engine/src/youchannel_engine/scheduler/dispatch.py`. Depende de: FC3-T01. — concluída (PR #152, merge em 2026-12-21)
- [x] FC3-T10 — O sync do calendário não sobrescreve a transição do tique: grava o reagendamento com UPDATE condicional e nunca deixa publicação `enfileirada` sem job (R3-B5). Grav.: média. Arquivos: `engine/src/youchannel_engine/scheduler/calendar_sync/sync.py`. Depende de: FC2-T08. — concluída (PR #153, merge em 2026-12-21)
- [x] FC3-T11 — RN-07 também no agendamento nativo do YouTube: horário vencido há mais de 2 h vai a `atrasado` (R3-D1). Grav.: média. Arquivos: `engine/src/youchannel_engine/scheduler/dispatch.py`. Depende de: FC3-T09. — concluída (PR #154, merge em 2026-12-21)

### Corrigidos (R3)
- R3-A1 (alta): o handler `publicar` aceitava `agendado` como origem sem conferir `scheduled_for`; reagendar uma publicação `falhou` para 7 dias e usar "Repetir" no job antigo enviava na hora. Agora, antes de marcar `publicando`, o handler (`_antes_do_horario`) ignora o job se a publicação segue `agendado` com horário futuro (ou, na rede nativa, além da janela de 24 h); o despacho normal marca `enfileirada` antes do job rodar, e `falhou`/`enfileirada`/`aguardando_quota` não mudam. A publicação continua `agendado` e é enfileirada no horário. Regressão: `test_fc3_t01_repetir_job_antigo_nao_publica_antes_do_horario`. FC3-T01.
- R3-A3 (média): `descarta` cancelava as publicações não enviadas mas não chamava `limpar_se_concluido`; com YouTube `publicado` e TikTok `agendado`, descartar deixava o derivado `legendado` no disco para sempre (mesma causa do R2-A4, pelo caminho do descarte). Agora `descarta` roda a limpeza depois do commit (falha só é registrada em log). A EF (RF-21) só define `concluido` para a limpeza após publicação; para item descartado não define estado final, então o item continua `descartado` (`limpar_se_concluido(..., manter_estado=True)`). Regressão: `test_fc3_t02_descartar_com_rede_publicada_limpa_os_derivados`. FC3-T02.
- R3-A2 (média): `POST /jobs/{id}/cancelar` cancelava só o job; a publicação ficava `enfileirada` (ou `aguardando_quota`) sem job, presa e sem como sair. Agora, ao cancelar um job `publicar`, a rota marca a publicação como `cancelado` (como `POST /publications/{id}/cancelar`) e roda a limpeza do item (RF-21). Regressão: `test_fc3_t07_cancelar_o_job_publicar_cancela_a_publicacao` (falhava antes). FC3-T07.
- R3-A4 (média): a Revisão sugeria o pico da rede de `metadata[0]`, mas o motor ordena os metadados por rede e `instagram` vem antes de `youtube`, então a tela sugeria o pico do Instagram com a regra padrão (só YouTube), divergindo do modo automático. `RevisaoOut` passou a expor `rule_networks` (redes da regra vigente, via `regra_ativa`, na ordem da regra) e o renderer usa `redesDaRegra[0]`. Regressão: `test_fc3_t03_revisao_expoe_as_redes_da_regra_na_ordem_da_regra` e `fc3_t03_sugere_o_pico_da_rede_da_regra_e_nao_da_ordem_dos_metadados` (Vitest); ambos falhavam antes. FC3-T03.
- R3-B2 (alta): no ramo `isPackaged`, `engineLaunchSpec` não definia `YOUCHANNEL_FFMPEG` nem `YOUCHANNEL_FFPROBE`; o motor caía no PATH e, num Windows sem FFmpeg, falhavam importação, corte, reenquadramento, legendas e miniaturas (o `release.yml` colocava o FFmpeg no PATH e escondia o defeito). Agora as variáveis apontam, com `path.join`, para `<resourcesPath>/ffmpeg/ffmpeg(.exe)` e `ffprobe(.exe)`; valor já definido pelo usuário prevalece. Regressão: `FC3-T05: no app instalado aponta o motor para o FFmpeg dos recursos` em `app/tests/unit/engine-launch.test.ts` (falhava antes). FC3-T05.
- R3-B3 (média): `coletar_metricas` montava os tokens de todas as contas antes do laço; uma publicação de conta desconectada fazia `token_de` levantar `TemporaryJobError` e o job inteiro falhava, sem métricas de nenhuma conta. Agora o token é buscado por conta dentro do laço; conta sem token é pulada com aviso no log (`sem_token` no resultado do job). Regressão: `test_fc3_t06_metricas_pula_conta_desconectada_e_coleta_as_outras` (falhava antes). FC3-T06.
- R3-B1 (alta): a checagem de áudio da FC2-T09 chamava `le_cabecalho(video)` com o nome nu `ffmpeg`, então sem ffmpeg no `PATH` toda transcrição falhava com `FileNotFoundError`, mesmo com `YOUCHANNEL_FFMPEG` definido. `main.py` agora passa `settings.ffmpeg` a `make_whisper_transcriber(..., ffmpeg=...)`, que o repassa a `le_cabecalho(video, ffmpeg)`. Regressão: `test_fc3_t04_transcricao_usa_o_ffmpeg_configurado` (falhava antes). FC3-T04.
- R3-A5 (média): o `PUT /videos/{id}/etapas` só recusa com publicação `enfileirada`/`publicando`; com a publicação `agendado`, a edição era refeita e, se o horário chegasse no meio da cadeia, o handler `publicar` enviava `derivado_final` com derivados antigos ou só parte da cadeia. Agora o handler, antes de marcar `publicando`, confere se há job de edição do item pendente e, se houver, adia o job (`QuotaExceededError`, 1 min, sem gastar tentativa; a publicação segue `enfileirada`), enviando só depois da edição concluída. Nenhum estado novo. Regressão: `test_fc3_t08_edicao_em_andamento_adia_o_envio_sem_enviar_derivado_parcial`. FC3-T08.
- R3-B4 (média): com o envio antecipado (nativo, `public`) já enfileirado, se a visibilidade do YouTube mudava para `unlisted`/`private`, o handler `publicar` relia `_agendamento_nativo`, caía em `upload` e enviava antes do horário. Agora, com a publicação `enfileirada`, horário futuro e sem agendamento nativo, o handler a devolve a `agendado` e encerra o job sem publicar (decisão da caixa, 2026-12-21); o despacho normal publica no horário, com `upload` e sem `publishAt`. Nenhum estado novo (usa o mesmo mecanismo da R3-A1). Os testes `test_fc2_t11_...` e `test_fc2_t12_fora_de_public_...` tiveram só o setup ajustado (horário já chegado), sem mudar asserções. Regressão: `test_fc3_t09_visibilidade_nao_publica_devolve_envio_antecipado_a_agendado`. FC3-T09.- R3-B5 (média): `_remoto_da_publicacao` lia a publicação `agendado`, cancelava os jobs e atribuía `state = agendado` (mesmo valor lido, então o ORM não gravava o estado), alterando só o horário. Se o tique marcasse `enfileirada` e criasse o job entre a leitura e a gravação, o sync cancelava o job novo e mantinha `enfileirada`, sem job e sem como sair. Agora o sync grava estado e horário com UPDATE condicional ao estado e ao horário lidos (antes de cancelar os jobs); se o tique chegou primeiro, o estado dele vale, nada muda e o horário volta ao Google com aviso; se há job em execução, a gravação é desfeita. Nenhum estado novo. Regressão: `test_fc3_t10_tique_no_meio_do_sync_nao_deixa_enfileirada_sem_job` (falhava antes). FC3-T10.
- R3-D1 (média): no YouTube nativo (`public`) o tique enfileirava sem olhar o atraso e o handler caía em `upload`, então com o computador desligado a publicação saía horas depois, sem a RN-07. Agora, vencido há mais de 2 h, o tique marca `atrasado` e o handler (job já enfileirado) também; até 2 h publica na hora, como nas demais redes (decisão da caixa, 2026-12-21). Envio automático inalterado; nenhum estado novo. Os testes `test_rf15_rede_nativa_antecipa_ate_24h` (vencida há 1 h em vez de 5 h) e `test_rf15_publicacao_com_janela_fechada_chega_a_publicado` (horário relativo ao relógio real) tiveram só o setup ajustado, sem mudar asserções. Regressão: `test_fc3_t11_youtube_nativo_vencido_alem_de_2h_vai_a_atrasado` e `test_fc3_t11_handler_nativo_enfileirado_e_vencido_alem_de_2h_nao_publica`. FC3-T11.

## Rodada 4

Auditoria R4 (rodada 4 de 5) sobre `origin/main` 83cd24a: auditores de lógica (EF) e de execução. Achados R4-A* (lógica) e R4-B* (execução); tarefas FC4-Txx.

Decisões da caixa (2026-12-21):
- D4-1 (R4-A4): criar o estado `requer_acao` para publicação de conta desconectada; descartar o token ao desconectar; aviso ao usuário (Recomendado, escolha do usuário).
- D4-2 (R4-A12): ação "Agendar nas redes que faltam" no item aprovado, com os metadados já aprovados (Recomendado, escolha do usuário).
- D4-3 (escopo): pendências de funcionalidade já declaradas no plano (cross-posting sem tela de regras, capa não enviada, configurações "em breve", Facebook/LinkedIn, bandeja sem resultado) ficam nas fases delas, não nesta correção (Recomendado, escolha do usuário).

### Tabela de achados

| ID | Auditor | Local | Gravidade | Status |
|---|---|---|---|---|
| R4-A1 / R4-B1 | lógica + execução | dispatch.py `_atrasada_no_nativo` e handler `publicar` sem RN-07 em redes sem nativo | alta | FC4-T01 |
| R4-B2 | execução | main.py tique do agendador sem try: uma exceção mata a tarefa | alta | FC4-T02 |
| R4-B3 | execução | tiktok.py: FAILED no processamento nunca reenvia | média | FC4-T03 |
| R4-B4 | execução | youtube.py reaproveita sessão de upload após reagendar | média | FC4-T04 |
| R4-A4 | lógica | conta desconectada publica com token em memória; `requer_acao` inexistente | alta | FC4-T05 |
| R4-A12 | lógica | item aprovado sem conta não agenda as redes que faltam | média | FC4-T06 |
| R4-A8 / R4-A9 | lógica | calendar_sync: compromisso de dia inteiro no dia errado; mover evento `falhou` com mensagem falsa | média | FC4-T07 |
| R4-A10 | lógica | limites do Instagram: menções e hashtags incompletos | média | FC4-T08 |
| R4-B5 | execução | ffmpeg/ffprobe com text=True quebra com acentos no Windows | média | FC4-T09 |
| R4-B7 | execução | cancelar disputa com o handler (sem condição de estado) | baixa | FC4-T10 |
| R4-A3 | lógica | perguntas e avisos da sincronização do Google Agenda não chegam ao usuário | alta | FC4-T11 |
| R4-B6 | execução | contêiner do Instagram PUBLISHED vira falhou (suspeito, depende da doc da Meta) | média | FC4-T12 (verificação) |
| R4-A2, R4-A5, R4-A6, R4-A7, R4-A11 | lógica | pendências declaradas de fases futuras | - | fora desta correção (D4-3) |

### Tarefas (R4)

- [x] FC4-T01 — RN-07 vale para toda publicação pendente de rede (com ou sem nativo) e para quota/retentativas (R4-A1, R4-B1). Grav.: alta. — concluída (PR #160, merge em 2026-12-21)
- [x] FC4-T02 — O tique do agendador sobrevive a exceção e o app percebe a falha (R4-B2). Grav.: alta. — concluída (PR #157, merge em 2026-12-21)
- [x] FC4-T03 — TikTok com `FAILED` no processamento é reenviado ao repetir/reagendar/publicar agora (R4-B3). Grav.: média. — concluída (PR #163, merge em 2026-12-21)
- [x] FC4-T04 — YouTube reagendado não reaproveita sessão de upload antiga (R4-B4). Grav.: média. — concluída (PR #166, merge em 2026-12-21)
- [x] FC4-T05 — `requer_acao` e descarte de token ao desconectar conta (R4-A4, D4-1). Grav.: alta. — concluída (PR #168, merge em 2026-12-21)
- [x] FC4-T06 — Ação "Agendar nas redes que faltam" no item aprovado (R4-A12, D4-2). Grav.: média. — concluída (PR #164, merge em 2026-12-21)
- [x] FC4-T07 — Calendário: compromisso de dia inteiro na data certa e reagendamento de publicação `falhou` (R4-A8, R4-A9). Grav.: média. — concluída (PR #159, merge em 2026-12-21)
- [x] FC4-T08 — Limites do Instagram: menções e hashtags contadas na descrição (R4-A10). Grav.: média. — concluída (PR #161, merge em 2026-12-21)
- [x] FC4-T09 — FFmpeg/ffprobe com UTF-8 explícito (R4-B5). Grav.: média. — concluída (PR #158, merge em 2026-12-21)
- [x] FC4-T10 — Cancelar publicação respeita condição de estado (R4-B7). Grav.: baixa. — concluída (PR #167, merge em 2026-12-21)
- [x] FC4-T11 — Perguntas e avisos da sincronização do Google Agenda chegam ao usuário (R4-A3). Grav.: alta. — concluída (PR #165, merge em 2026-12-21)
- [x] FC4-T12 — Verificar na doc da Meta o estado PUBLISHED do contêiner e corrigir só se confirmado (R4-B6). Grav.: média. — verificada sem mudança de código (documentação consultada: https://developers.facebook.com/docs/instagram-api/reference/ig-container; PR #162, merge em 2026-12-21)

### Corrigidos (R4)
- R4-A4 (alta, FC4-T05, D4-1): desconectar a conta só mudava `state` e o token seguia na memória do motor, então publicação agendada de conta desconectada ainda publicava; o estado `requer_acao` (EF, RF-16) não existia. Agora `DELETE /accounts/{id}` apaga o token da memória (`descartar_token`), cancela os jobs pendentes e move as publicações `agendado`/`enfileirada`/`aguardando_quota`/`atrasado` da conta a `requer_acao`; o handler `publicar` também confere a conta e, se desconectada, marca `requer_acao` sem publicar. `requer_acao` pode ser reagendada ou cancelada (API, Revisão e sync do Google Agenda); o app avisa por notificação do sistema (inclusive na primeira leitura, como `atrasado`) e mostra "Requer ação". Estado é texto livre no SQLite: sem migração. Testes: `test_fc4_t05_*` (motor) e `fc4_t05_requer_acao` (app).
- R4-B7 (baixa, FC4-T10): a rota de cancelar checava o estado e depois gravava `cancelado` sem condição; se o tique do agendador movesse a publicação para `enfileirada`/`publicando` entre a leitura e a escrita, o cancelamento sobrescrevia o estado e disputava com o handler. Agora o cancelamento é um UPDATE condicionado ao estado lido (como o reagendar); se mudou, responde 409. A EF (RF-13, RN-19) só permite cancelar o que ainda não saiu (`agendado`, `atrasado`, `aguardando_quota`, `falhou`), conjunto já vigente. Teste: `test_fc4_t10_*`.
- R4-A12 (média, FC4-T06, D4-2): num item aprovado, quem conectava a conta depois da aprovação não tinha como agendar a rede que faltou (a aprovação só olha as contas do momento). Nova ação "Agendar nas redes que faltam" (`POST /videos/{id}/agendar-redes-faltantes`): cria publicações só para as redes da regra com metadados e conta conectada e sem publicação ativa, com os metadados já aprovados, sem duplicar as existentes; a Revisão mostra o botão quando `networks_to_schedule` não está vazio. Testes: `test_fc4_t06_*` (motor) e `fc4_t06_*` (app).
- R4-B4 (média, FC4-T04): a sessão de upload retomável do YouTube (`upload_url`) é criada com o `publishAt` do momento e ficava na publicação ao reagendar (API ou mover o evento no Google Agenda); se o envio falhara no meio, a retomada continuava a sessão antiga e o vídeo era publicado no horário velho. Agora reagendar apaga `upload_url` (a retomada cria outra sessão com o novo horário); o vídeo já recebido (`external_id`) segue valendo (RN-11). Testes: `test_fc4_t04_*`.
- R4-A3 (alta, FC4-T11): o motor devolvia `perguntas`, `avisos` e `agenda_ausente` no ciclo da agenda, mas o `SincronizadorDaAgenda` do main os descartava (só a agenda ausente ia ao log). Agora cada pergunta, aviso e a agenda apagada viram notificação do sistema, com textos centralizados em `TEXTOS_MAIN.agendaGoogle`. As perguntas são informativas: o motor já aplicou a decisão segura (RN-19). Teste: `test_fc4_t11_*`.
- R4-B3 (média, FC4-T03): o ID do envio ao TikTok (`external_id`) é guardado ao fim do upload (RN-11) e, se o processamento terminava em `FAILED`, ficava na publicação; "Repetir", reagendar e "publicar agora" só consultavam de novo o mesmo estado `FAILED` e nunca reenviavam o vídeo. Agora a recusa no processamento apaga o ID (novo callback `ao_descartar_video` em `Retomada`, ligado no despacho) e a próxima tentativa faz init e envio de novo. Testes: `test_fc4_t03_*`.
- R4-B6 (média, FC4-T12): suspeita não confirmada, sem mudança de código. A doc da Meta (IG Container, campo `status_code`) define `EXPIRED` (não publicado em 24 h), `ERROR` (falha no processo de publicação), `FINISHED` (pronto para publicar), `IN_PROGRESS` e `PUBLISHED` ("o objeto de mídia do contêiner foi publicado"). `ESTADOS_CONTEINER_PERDIDO` do adaptador contém só `ERROR` e `EXPIRED`, então `PUBLISHED` não vira falha (premissa do achado incorreta). Observação fora do escopo: `PUBLISHED` ao retomar cai no ramo "em andamento" e `_espera_processamento` esgota as tentativas com `TemporaryJobError`; caso não analisado a fundo, não tratado aqui por exigir decisão de comportamento (o que fazer com contêiner já publicado).
- R4-A8 (média): o sync gravava a data de evento de dia inteiro do Google como 00:00 UTC e enviava `_utc(inicio).date()`, enquanto o app agrupa pelo dia no fuso do usuário; o compromisso aparecia no dia anterior em fuso negativo e ia ao Google no dia anterior em fuso positivo. Agora o dia inteiro é data civil no fuso do usuário (configuração `timezone`), na leitura (início do dia local convertido a UTC) e no envio (data local). Teste: `test_fc4_t07_dia_inteiro_*`.
- R4-A9 (média): `ESTADOS_REAGENDAVEIS` do sync não incluía `falhou`, que a rota de reagendar aceita; mover no Google o evento de uma publicação `falhou` era desfeito com a mensagem falsa "já foi enviada ou está em envio". Agora `falhou` é reagendável pelo sync (volta a `agendado`) e a mensagem só diz "já foi enviada" em `publicando`/`publicado`. Teste: `test_fc4_t07_mover_evento_de_publicacao_falhou_reagenda`.
- R4-B5 (média): chamadas ao FFmpeg/ffprobe com `text=True` sem codificação decodificavam a saída em cp1252 no Windows e quebravam com acentos no nome do arquivo. Corrigido em FC4-T09: `encoding="utf-8"` e `errors="replace"` em todas as chamadas que leem texto (probe, silêncio, reenquadramento, legendas, capa).

- R4-B2 (alta, FC4-T02): o laço do tique do agendador captura a exceção da iteração, registra `scheduler tick failed` com traceback e segue no próximo intervalo; `CancelledError` continua propagando. Não há campo de erro no `/health` (é estático e o app não tem ponto para isso), então só log. Teste: `test_fc4_t02_tique_continua_apos_excecao`.
- R4-A10 (média, FC4-T08): o Instagram passa a limitar 20 menções (EF-Q06) e as hashtags escritas na descrição entram na contagem junto com a lista, sem contar duas vezes a mesma; o ajuste vale na Revisão e no envio. Teste: `test_fc4_t08_*`.


- R4-A1 / R4-B1 (alta): o handler `publicar` só aplicava a RN-07 no agendamento nativo e nos estados `agendado`/`enfileirada`; uma publicação de rede sem nativo (TikTok, Instagram) enfileirada ou em `aguardando_quota` publicava horas depois do horário. Agora `_atrasada_alem_da_tolerancia` vale para toda rede e todos os estados publicáveis (inclui quota e retentativa): vencida há mais de 2 h vai a `atrasado`, sem estado novo. Regressão: `test_fc4_t01_handler_sem_nativo_vencido_alem_de_2h_nao_publica`. FC4-T01.


## Rodadas 5 a 18 (registro em 2026-12-22)

Registro feito depois da R18, sem rodada limpa (ver "Decisões tomadas"). Cada item traz o PR e a data de merge (`merged_at` da API do GitHub, em UTC). A descrição é o título do PR; o detalhe do achado está no corpo de cada PR. Fora de rodada: PR #185 (`ci: guarda logs do app e do motor quando o e2e falha`, merge em 2026-12-21). PR #307 (FC2-T02 e FC2-T09) foi fechado sem merge, com os commits já cobertos pela `main`.

### Confirmação de CI da R18 (dados de check runs do head, 2026-12-22)
- Merge antes do fim do CI do próprio PR: #322 (merge 19:56:40Z; CI concluiu 20:01:15Z) e #330 (merge 20:12:57Z; CI concluiu 20:13:25Z).
- Sem check run registrado no head: #327 (merge 20:12:48Z) e #331 (merge 20:13:04Z). Não confirmados como verdes antes do merge.
- Confirmados verdes antes do merge: #323, #324, #325, #326, #328 e #329.
- A `main` em c69a195 (merge do #331) ficou com o check "Lint, testes e e2e (Linux)" em `failure` (20:16:59Z), por conflito semântico entre #323 (R18-10) e #329 (R18-09): o teste de ligação da chave do LLM recebia um mock do Electron sem `protocol`. Tratado como R18-11 e **resolvido pelo #333** (merge em 2026-12-22, 20:28:49Z; check do head em `success` às 20:28:34Z, antes do merge). A `main` em 2a2d94d ficou verde no check do head; o PR #334 (esta documentação) recebeu o merge da `main` e reexecuta o CI.

### Corrigidos (R5)
- R5-B4: evento do Google sem duração não trava a sincronização — PR #169, merge em 2026-12-21.
- R5-A5: apaga upload_url ao trocar etapas — PR #170, merge em 2026-12-21.
- R5-A1: contêiner já PUBLISHED ao retomar grava a mídia — PR #171, merge em 2026-12-21.
- R5-B2: não revogar token do Google com a Agenda conectada — PR #172, merge em 2026-12-21.
- R5-A4: contador mede hashtags da descrição e menções como o motor — PR #173, merge em 2026-12-21.
- R5-B1: publicando com conta desconectada vai a requer_acao — PR #174, merge em 2026-12-21.
- R5-B3: retomar a coleta na pagina que falhou — PR #175, merge em 2026-12-21.
- R5-B5: token expirado ou revogado leva a requer_acao — PR #176, merge em 2026-12-21.
- R5-A3: limpeza com rede faltando, parcial e clique duplo — PR #177, merge em 2026-12-21.

### Corrigidos (R6)
- R6-3: retomar a coleta do Instagram na página que falhou — PR #178, merge em 2026-12-21.
- R6-2: revalida o horário na transição para publicando — PR #179, merge em 2026-12-21.
- R6-4: mostrar contas em requer_acao na tela Contas — PR #180, merge em 2026-12-21.
- R6-1: condiciona descarte e desconexão ao estado lido — PR #181, merge em 2026-12-21.
- R6-flake: flake do e2e por fetch quebrado no processo main — PR #205, merge em 2026-12-22.

### Corrigidos (R7)
- R7-4: pageToken recusado do YouTube não trava a coleta — PR #182, merge em 2026-12-21.
- R7-3: publicação cancelada não bloqueia a limpeza — PR #183, merge em 2026-12-21.
- R7-2: não truncar o derivado nem enviar edição que falhou — PR #184, merge em 2026-12-21.
- R7-1: reagendar não duplica publicação após resposta perdida — PR #186, merge em 2026-12-21.

### Corrigidos (R8)
- R8-3: TikTok não reenvia vídeo já recebido numa retentativa — PR #187, merge em 2026-12-22.
- R8-5: apaga parciais órfãos de render na subida do motor — PR #188, merge em 2026-12-22.
- R8-2: trocar etapas ou recriar cancelada não publica duas vezes — PR #189, merge em 2026-12-22.
- R8-1: sessão do YouTube consultada com o tamanho original — PR #190, merge em 2026-12-22.
- R8-4: publicação não espera o lote na fila — PR #191, merge em 2026-12-22.

### Corrigidos (R9)
- R9-1: levar o tamanho da sessão ao republicar uma cancelada — PR #192, merge em 2026-12-22.
- R9-4: desconectar conta que requer ação — PR #193, merge em 2026-12-22.
- R9-2: TikTok não publica duas vezes ao trocar etapas ou recriar cancelada — PR #194, merge em 2026-12-22.
- R9-3: TikTok com publish_id recusado avisa o usuário, sem reenviar — PR #197, merge em 2026-12-22.

### Corrigidos (R10)
- R10-4: queda de conexão na leitura vira falha temporária — PR #195, merge em 2026-12-22.
- R10-1: isola mídia recusada e persiste a próxima página — PR #196, merge em 2026-12-22.
- R10-8: rotação do vídeo no reenquadramento 9:16 — PR #198, merge em 2026-12-22.
- R10-2: sem pergunta falsa ao cancelar e lembrete ao remarcar — PR #199, merge em 2026-12-22.
- R10-3: troca de modo não perde eventos do Google — PR #200, merge em 2026-12-22.
- R10-7: aprovar e descartar só valem no estado lido — PR #201, merge em 2026-12-22.
- R10-5: chave própria no cofre para o token da Agenda — PR #202, merge em 2026-12-22.
- R10-6: permite recriar a agenda apagada no Google — PR #203, merge em 2026-12-22.
- R10-9: retentar tempo esgotado do FFmpeg e apagar .ffgraph órfão — PR #204, merge em 2026-12-22.
- R10-10: conexão cortada no Google Agenda e rotação no importador — PR #206, merge em 2026-12-22.
- fix/R10-14-instagram-todas-recusadas-falha: [R10-14] fix(comments): falhar a coleta quando o Instagram recusa todas as mídias — PR #207, merge em 2026-12-22.
- R10-13: só o evento vinculado altera o original — PR #208, merge em 2026-12-22.
- R10-17: trocar etapas não descarta a sessão de envio em curso — PR #209, merge em 2026-12-22.
- R10-15: aplicar a RN-07 a publicando sem confirmação de envio — PR #210, merge em 2026-12-22.
- R10-16: avisa quando o YouTube ficou com o horário antigo — PR #211, merge em 2026-12-22.
- R10-11: mostra a janela quando o ready-to-show não dispara — PR #212, merge em 2026-12-22.

### Corrigidos (R11)
- fix/R11-6-aviso-tiktok-privado: [R11-6] Avisar que o TikTok publica como 'Só eu' — PR #213, merge em 2026-12-22.
- R11-4: recriada herda o horário público da sessão — PR #214, merge em 2026-12-22.
- R11-1: não retoma sessão aberta com outra visibilidade — PR #215, merge em 2026-12-22.
- R11-5: limites de tempo do FFmpeg e encerramento do processo — PR #216, merge em 2026-12-22.
- R11-7: recusa reagendar para horário já passado — PR #217, merge em 2026-12-22.
- R11-2: envio já recebido pela rede não vai a atrasado — PR #218, merge em 2026-12-22.
- R11-3: limpa a marca anterior ao recusar o publish_id do TikTok — PR #219, merge em 2026-12-22.
- R11-8: modo automático pula picos já ocupados na conta — PR #220, merge em 2026-12-22.

### Corrigidos (R12)
- R12-1: tique não atrasa publicação já recebida pela rede — PR #221, merge em 2026-12-22.
- R12-7: nome legível no aviso e texto do OAuth centralizado — PR #222, merge em 2026-12-22.
- R12-5: limite da detecção de silêncios proporcional à duração — PR #223, merge em 2026-12-22.
- R12-2: cancelada sem marca não herda a antiga e falhou ocupa o pico — PR #224, merge em 2026-12-22.
- R12-3: publicação em dia inteiro usa o fuso do usuário — PR #225, merge em 2026-12-22.
- R12-6: grava as etapas e enfileira o job na mesma transação — PR #226, merge em 2026-12-22.
- R12-4: aviso de visibilidade antiga no vídeo recuperado — PR #227, merge em 2026-12-22.
- R12-8: remarcar e sugestão da Revisão pulam picos ocupados — PR #228, merge em 2026-12-22.
- R12-9: anular o campo oposto de data no PATCH da agenda — PR #229, merge em 2026-12-22.
- R12-2c: média dos picos só cede à primeira rede quando ocupada — PR #230, merge em 2026-12-22.
- R12-10: pico da primeira rede parte da média — PR #231, merge em 2026-12-22.
- R12-11: sugestão pela média e sem contar o próprio item — PR #232, merge em 2026-12-22.
- R12-13: sugerir horário quando a semana inteira é pico — PR #233, merge em 2026-12-22.
- R12-12: agendar faltantes sem duplicar publicação por conta — PR #234, merge em 2026-12-22.
- R12-14: evento que sumiu do Google não trava o envio — PR #235, merge em 2026-12-22.
- R12-15: trocas simultâneas criam uma só cadeia de edição — PR #236, merge em 2026-12-22.
- R12-16: centraliza texto da página de retorno do callback — PR #237, merge em 2026-12-22.
- R12-17: contadores de título e tags medem como o motor — PR #238, merge em 2026-12-22.
- R12-19: coleta do Instagram usa o IG User ID — PR #239, merge em 2026-12-22.
- R12-20: só invalid_grant expira a conta do TikTok — PR #240, merge em 2026-12-22.
- R12-18: mantém o vínculo quando o Google responde 404/410 no envio — PR #241, merge em 2026-12-22.
- R12-21: pedir youtube.force-ssl na conexão do YouTube — PR #242, merge em 2026-12-22.
- R12-22: id determinístico na inserção evita evento duplicado — PR #243, merge em 2026-12-22.
- R12-23: 400 num envio não trava os envios seguintes — PR #244, merge em 2026-12-22.
- R12-25: renovação não sobrescreve reconexão nem desconexão — PR #245, merge em 2026-12-22.
- R12-24: resgata o vínculo de inserção sem resposta — PR #246, merge em 2026-12-22.
- R12-26: retomada não apaga os metadados de item que avançou — PR #247, merge em 2026-12-22.
- R12-28: falha da renovação antiga não expira conta do TikTok reconectada — PR #248, merge em 2026-12-22.
- R12-27: envio falho não descarta perguntas e avisos do ciclo — PR #249, merge em 2026-12-22.
- R12-29: erro da renovação do Google não expira conta reconectada — PR #250, merge em 2026-12-22.
- R12-30: "Repetir" em item aprovado volta à Revisão — PR #251, merge em 2026-12-22.
- R12-33: registra no log a falha de envio da agenda — PR #252, merge em 2026-12-22.
- R12-35: reconexão não deixa a conta em requer_acao — PR #253, merge em 2026-12-22.
- R12-36: avisa quando o vídeo adotado ficou com o texto antigo — PR #254, merge em 2026-12-22.
- R12-31: retentativa da análise refaz os temas que falharam — PR #255, merge em 2026-12-22.
- R12-32: sugestão de horário manda o item também em revisão — PR #256, merge em 2026-12-22.
- R12-34: pergunta de cancelar não se repete após listagem completa — PR #257, merge em 2026-12-22.
- R12-41: lembrete de compromisso no fuso do usuário — PR #258, merge em 2026-12-22.
- R12-39: permite escrever os metadados à mão quando o LLM falha — PR #259, merge em 2026-12-22.
- R12-38: Fila e Revisão leem todas as páginas do motor — PR #260, merge em 2026-12-22.
- R12-40: permite editar compromisso pelo app — PR #261, merge em 2026-12-22.
- R12-37: e2e rn03 espera o horário sugerido — PR #262, merge em 2026-12-22.
- R12-42: repetir mantém o texto das redes já publicadas — PR #263, merge em 2026-12-22.
- R12-43: texto manual vence o LLM e aprovação exige todas as redes — PR #264, merge em 2026-12-22.
- R12-44: lembrete só re-arma ao mudar o horário ou a antecedência — PR #265, merge em 2026-12-22.
- R12-45: cancelar compromisso no item — PR #266, merge em 2026-12-22.
- R12-46: consulta periódica como na fila — PR #267, merge em 2026-12-22.
- R12-47: sugestão, fuso e salvar antes de aprovar — PR #268, merge em 2026-12-22.
- R12-48: aprovação recusa texto que mudou desde a tela — PR #269, merge em 2026-12-22.
- R12-49: bloquear texto aprovado e refazer pico ao trocar fuso — PR #270, merge em 2026-12-22.
- R12-52: datas e período de comentários no fuso do usuário — PR #271, merge em 2026-12-22.
- R12-51: exibir compromisso em todos os dias do período — PR #272, merge em 2026-12-22.
- R12-50: fuso da edição e dia inteiro ao trocar fuso — PR #273, merge em 2026-12-22.
- R12-53: LLM tardio não desfaz aprovação sem texto a trocar — PR #274, merge em 2026-12-22.
- R12-54: salvar uma rede não apaga o digitado em outra — PR #275, merge em 2026-12-22.

### Corrigidos (R13)
- R13-04: compromisso já encerrado não dispara lembrete — PR #276, merge em 2026-12-22.
- R13-03: sincronização da agenda não mostra o padrão antes de ler — PR #277, merge em 2026-12-22.
- R13-01: painéis de métricas, pico e comentários releem o motor — PR #278, merge em 2026-12-22.
- R13-10: job cancelado encerra a espera na tela Importar — PR #279, merge em 2026-12-22.
- R13-09: áudio de entrada incompatível com MP4 vira AAC — PR #280, merge em 2026-12-22.
- R13-06: reenquadramento não deforma fonte mais estreita que 9:16 — PR #281, merge em 2026-12-22.
- R13-12: falha ao abrir o navegador não deixa rejeição órfã — PR #282, merge em 2026-12-22.
- R13-11: hora apagada mostra erro em vez de falhar em silêncio — PR #283, merge em 2026-12-22.
- R13-08: supervisor tenta de novo quando a subida do reinício falha — PR #284, merge em 2026-12-22.
- R13-07: quadro inexistente não é gravado como gerado — PR #285, merge em 2026-12-22.
- R13-05: vídeo sem duração no cabeçalho ainda é transcrito — PR #286, merge em 2026-12-22.
- R13-02: total por rede na tela de métricas — PR #287, merge em 2026-12-22.

### Corrigidos (R14)
- R14-06: seletores de sincronização da agenda refletem a mesma escolha — PR #288, merge em 2026-12-22.
- R14-03: painéis de Contas e Google Agenda releem o motor — PR #289, merge em 2026-12-22.
- R14-04: stop durante reinício não deixa processo novo vivo — PR #290, merge em 2026-12-22.
- R14-01: corte e legendas com dimensão ímpar não falham — PR #291, merge em 2026-12-22.
- R14-05: tela de revisão aberta acompanha o processamento — PR #292, merge em 2026-12-22.
- R14-02: vídeo sem duração no cabeçalho usa outra fonte de duração — PR #293, merge em 2026-12-22.

### Corrigidos (R15)
- R15-03: motivos de quota e limite de taxa viram aguardando_quota — PR #294, merge em 2026-12-22.
- R15-01: transição automática não desfaz horário alterado no Google — PR #295, merge em 2026-12-22.
- R15-05: hashtags seguem os limites da RN-04 — PR #296, merge em 2026-12-22.
- R15-06: link do compromisso vai ao Google Agenda — PR #297, merge em 2026-12-22.
- R15-04: token Meta revogado (190) leva a requer_acao — PR #298, merge em 2026-12-22.
- R15-02: repassa META_APP_ID e TIKTOK_CLIENT_KEY no deploy — PR #299, merge em 2026-12-22.
- R15-07: instalado abre com bandeja e motor — PR #300, merge em 2026-12-22.
- R15-08: reenquadramento funciona no motor empacotado — PR #301, merge em 2026-12-22.
- R15-09: IDs OAuth públicos entram no build de produção — PR #302, merge em 2026-12-22.

### Corrigidos (R16)
- R16-01: pede pages_show_list para achar a conta do Instagram — PR #303, merge em 2026-12-22.
- R16-05: horário de verão e texto do modo automático — PR #304, merge em 2026-12-22.
- R16-07: estado final do job não fica preso em em_execucao — PR #305, merge em 2026-12-22.
- R16-03: respostas novas, última coleta e rotina diária — PR #306, merge em 2026-12-22.
- R16-06: token revogado no Instagram marca a conta — PR #308, merge em 2026-12-22.
- R16-02: pede escopo do YouTube Analytics e avisa quando recusado — PR #309, merge em 2026-12-22.
- R16-04: etapas e descarte respeitam o estado do item — PR #310, merge em 2026-12-22.
- R16-08: modelo incompleto e fallback para CPU sem CUDA — PR #311, merge em 2026-12-22.
- R16-09: vídeo curto no 9:16 e stdin do FFmpeg isolado — PR #312, merge em 2026-12-22.

### Corrigidos (R17)
- R17-04: análise não roda duas vezes ao mesmo tempo — PR #313, merge em 2026-12-22.
- R17-01: retomada não duplica itens nem deixa órfãos — PR #314, merge em 2026-12-22.
- R17-02: edição pendente e bruto compartilhado não são apagados — PR #315, merge em 2026-12-22.
- R17-03: 401 força renovação antes de falhar a publicação — PR #316, merge em 2026-12-22.
- R17-06: só arquivo com vídeo real entra como item — PR #317, merge em 2026-12-22.
- R17-07: arquivos e pasta têm seletores separados — PR #318, merge em 2026-12-22.
- R17-08: saída em yuv420p e proporção de pixel no 9:16 — PR #319, merge em 2026-12-22.
- R17-09: derivado desligado é apagado do disco — PR #320, merge em 2026-12-22.
- R17-05: chave por provedor e resposta com markdown tolerada — PR #321, merge em 2026-12-22.

### Corrigidos (R18)
- R18-01: migração em transação, queda não deixa banco meio migrado — PR #322, merge em 2026-12-22.
- R18-10: player na revisão, filtro de período e miniatura na fila — PR #323, merge em 2026-12-22.
- R18-06: recorrência avisada e último ciclo visível — PR #324, merge em 2026-12-22.
- R18-07: pedidos de tema em lotes e contrato da recusa OpenAI — PR #325, merge em 2026-12-22.
- R18-08: desconexão ordenada, reinício com janela e entrega com limite — PR #326, merge em 2026-12-22.
- R18-04: miniatura desligada e descarte removem derivados do disco — PR #327, merge em 2026-12-22.
- R18-03: corte remove derivado, notação científica e órfãos — PR #328, merge em 2026-12-22.
- R18-09: ligação da chave do LLM e e2e isolado do perfil — PR #329, merge em 2026-12-22.
- R18-05: retentativa, teto e transcrição sem efeito colateral — PR #330, merge em 2026-12-22.
- R18-02: repetir respeita edição ativa e publicação cancelada — PR #331, merge em 2026-12-22.
- R18-11: mock do Electron com `protocol` no teste de ligação da chave do LLM (CI da `main` em c69a195 vermelho); resolve a CI vermelha de R18-09 e R18-10 — PR #333, merge em 2026-12-22.

### Decisões tomadas (R5 a R18)

Datas de 2026-12-22, salvo indicação. Escolhas do usuário, pela caixa de perguntas.

- **FC-T00 (fechamento):** o ciclo foi fechado sem rodada limpa, por decisão do usuário: "não quero a auditoria... considere aprovado". A última auditoria, sobre 1676ac8, achou 18 itens, tratados na R18. A `main` depois da R18 não foi auditada.
- **R17-03:** o motor sinaliza 401 e o main força a renovação do token antes de falhar a publicação.
- **R17-E2:** a importação recusa texto e imagens; só entra vídeo (RN-13, resolvida pela EF v1.6).
- **R17-E3:** a importação tem dois botões separados, um para arquivos e outro para pasta.
- **R16-A2 (Meta):** a troca do token de curta duração pelo de longa duração acontece no próprio callback do Worker. A RN-15 só permitia o segredo para o TikTok; a EF v1.6 (PR #332, merge 2180110) passou a permitir essa troca. O código está na tarefa F3-1-T05, **aberta** (questão EF-Q44).
- **R16-A3 (YouTube):** pedir o escopo `yt-analytics.readonly` e avisar o usuário quando ele for recusado.
- **FC2:** o PR #307 foi fechado sem merge, porque os commits já estão cobertos pela `main`.
- **R18 (LG-04 a LG-07):** implementar os quatro. O motor serve o vídeo do derivado e o main repassa ao player da Revisão (R18-10); filtro de período na lista, último ciclo da Agenda Google e miniatura na Fila também em R18-10 e R18-06.
- **R18-07:** falha parcial de lotes segue FL-05 (manter como está).
- **Pendência de recusa da OpenAI sem "json":** gravar a resposta 400 no contrato (R18-07).
- **D1 (recorrência no Google Agenda):** importa só a primeira ocorrência e avisa o usuário (R18-06; RN-19 na EF v1.6).
- **D2 (descarte):** descartar um item apaga os derivados e mantém o bruto (R18-04; RN-05 na EF v1.6).
- **D3 (contador de reinícios do motor):** zera após 1 h estável (R18-08).
- **D4 (entrega de tokens):** limite de 10 s por conta (R18-08).
- **Windows, arquivo em uso (player e FFmpeg):** abrir tarefa de correção (R18-12, **em aberto**).
- **Pendência 1 (e2e rf31):** abrir correção de isolamento do e2e (R18-09 cobre o perfil isolado; ver residuais).
- **Pendência 2 (reentrega da chave do LLM):** teste da ligação em `app/src/main/index.ts` (R18-09).
- **RN-13 (importação só de vídeo):** a EF foi atualizada para a v1.6 (PR #332, merge 2180110), sem mudança de código nesta rodada.
- **Atribuição:** os commits de R17 e R18 saíram com `Co-Authored-By: Claude Sonnet 5.6`, ou com Haiku 5.5 quando o ambiente permitiu. Reescrever o histórico da `main` não é permitido; o desvio foi aceito e fica registrado aqui.
- **Auditoria limpa da `main` depois da R18:** dispensada pelo usuário em 2026-12-22 ("considere aprovado").

### Residuais (em aberto em 2026-12-22)

- **CI da `main` vermelha em c69a195:** resolvida pelo R18-11 (#333, merge em 2026-12-22).
- **R18-12 (arquivo em uso no Windows):** sem PR no registro em 2026-12-22: **em aberto**.
- **Merges antes da CI verde do próprio PR:** #322 e #330 (ver "Confirmação de CI da R18"); #327 e #331 sem check run registrado. Conferir o estado desses commits na `main`.
- **e2e `rf31_conectar_google_agenda`:** timeout único no CI, causa não confirmada; localmente falha com dados antigos em `/root/.local/share/YouChannel`. O perfil isolado entrou no R18-09 (#329), mas a estabilidade no CI não foi confirmada.
- **e2e `rf05` com seletor `/^Aprovado/`:** sensível ao estado do `HOME`.
- **Meta:** `pages_show_list` depende de aprovação no App Review; usuários precisam reconectar o Instagram.
- **Meta, token de longa duração:** tarefa F3-1-T05 aberta (EF-Q44); hoje o login guarda o token de curta duração.
- **YouTube:** usuários precisam reconectar para conceder o escopo `yt-analytics.readonly`.
- **Google:** o `client_secret` ainda não foi enviado (decisão aberta).
- **H2 e H3/H4 da auditoria de execução:** não confirmados.
- **`chain.py`:** enfileira `cortar_silencios` para item descartado no meio da transcrição.
- **LG-02 e outros itens de limpeza:** sem teste de Windows.
- **Recusa da OpenAI sem "json":** a resposta 400 está gravada no contrato (R18-07), mas não foi obtida de chamada real.
- **Facebook e LinkedIn:** sem caminho de produção.
- **Recorrência (RN-19):** reenvio de eventos recorrentes antigos só ao mudar no Google; alteração da primeira ocorrência no Google é ignorada; o Google pode exigir `timeZone` em evento recorrente (400 não verificado).
- **Lotes do LLM:** tema equivalente com nomes diferentes não é unificado; a retentativa paga de novo lotes que já tinham passado.
- **Publicação:** falha na última tentativa do 401 vai a `falhou`.
- **Mídia:** mudança de rede real não testada; `yuv420p` não testado com conta real; HDR não tratado.
- **Player da Revisão:** vídeo que o Chromium não toca mostra erro. Miniatura trocada só atualiza na Fila ao remontar a tela.
- **Auditoria final:** a `main` depois da R18 não foi auditada (dispensada pelo usuário).


## Rodada 19

### Tabela de achados

| ID | Local | Gravidade | Status |
|---|---|---|---|
| R19-V1 | RF-12: nenhuma tela ou rota grava a regra de cross-posting; sem regra vale só YouTube, e RF-09/RF-10 não são criados no app real | grave | FC19-T01 |
| R19-V4 | RF-21/RN-05: a limpeza e a opção "bruto vai para a Lixeira" não são graváveis pelo app (`cleanup_*` fora de `CHAVES_DE_CONFIGURACAO`) | média | FC19-T02 |
| R19-V5 | RF-18: `silence_threshold_db` e `silence_min_duration_s` não são graváveis pelo app (fora de `ConfiguracoesIn` e da tela) | média | FC19-T03 |
| R19-V6 | RF-20: a capa escolhida na Revisão não é enviada ao YouTube (`definir_capa` só era chamada por testes) | média | FC19-T04 |

### Tarefas (R19)

- [x] FC19-T01 — Regra de cross-posting cadastrável no app: rota no motor e seção em Configurações (R19-V1). Grav.: grave. — concluída (PR #338, merge em 2026-12-23)
- [x] FC19-T02 — Configuração de limpeza gravável pelo app (R19-V4). Grav.: média. — concluída (PR #339, merge em 2026-12-23)
- [x] FC19-T03 — Limiar e duração mínima do silêncio configuráveis pelo app (R19-V5). Grav.: média. — concluída (PR #341, merge em 2026-12-23)
- [x] FC19-T04 — Capa escolhida na Revisão enviada ao YouTube na publicação (R19-V6). Grav.: média. — concluída (PR #342, merge em 2026-12-23)

### Corrigidos (R19)
- R19-V1 (grave, FC19-T01): só o modo de teste gravava `CrosspostRule`. Agora `GET`/`PUT /api/v1/regras-cross-posting` leem e substituem a regra (redes com adaptador, na ordem escolhida, e intervalo de 0 a 10080 minutos) e a seção "Regra de cross-posting" das Configurações a grava. Testes: `test_rf12_*` (motor) e `rf12_*` em `fc19-t01-regra-crosspost.test.tsx` (app).
- R19-V4 (média, FC19-T02): `cleanup_enabled` e `cleanup_raw_to_trash` não estavam na lista que o main aceita e a tela mostrava a limpeza como "Em breve". Agora as duas chaves passam pela validação (booleanas) e têm caixas em Configurações, grupo Publicação; o comportamento da limpeza não mudou. Testes: `rf21_*` e `rn05_*` em `fc19-t02-limpeza-configuracoes.test.tsx`.
- R19-V5 (média, FC19-T03): o handler do corte lia `silence_threshold_db` e `silence_min_duration_s`, mas a rota, o main e a tela não os aceitavam. Agora as duas chaves são gravadas pela rota e pelo app (faixas já validadas pelo motor: -90 a 0 dB e 0,1 a 60 s) e têm campos em Configurações, junto das etapas de edição. Testes: `test_rf18_*` (motor) e `rf18_*` em `fc19-t03-silencio-configuracoes.test.tsx` (app).
- R19-V6 (média, FC19-T04): o despacho não chamava `definir_capa`. Agora, depois do envio ao YouTube e antes da limpeza, a imagem marcada na Revisão é enviada com o ID do vídeo; sem escolha nada é enviado, e a falha da capa só gera aviso no log (a publicação continua `publicado`). A capa só é enviada depois de `processingStatus` = `succeeded` (até 12 consultas com 10 s; sem isso, aviso no log e capa não enviada). Testes: `test_rf20_*` em `test_fc19_t04_capa_youtube.py` e em `contract/youtube/test_youtube_contrato.py`.
- R19-V3 (alta, FC19-T05): `work_folder` era gravado e o motor usava sempre `data_dir/derivados`. Agora cada job lê a pasta e grava em `<pasta>/derivados` (sem pasta, em `data_dir/derivados`), sem reiniciar; os antigos ficam onde estão e continuam saindo na limpeza, no descarte e na reedição; a pasta precisa existir e ser gravável; a subida só apaga temporários com nomes gerados pelo app. Teste: `engine/tests/integration/test_rf22_pasta_de_trabalho.py`.
- R19-V8 (média, FC19-T06): a tabela de horários de pico só era editável pela API. Agora a seção "Horários de pico por rede" das Configurações mostra cada rede com a fonte (título, período e link), permite editar as janelas, salvar e restaurar o padrão, com validação no main; o grupo "Em breve" saiu. Testes: `rf11_*` em `fc19-t06-tabela-de-picos.test.tsx` e `settings-page.test.tsx`.
- R19-V7 (média, FC19-T07): o ícone da bandeja não mudava com o resultado da publicação. Agora publicação concluída ou falha definitiva troca o ícone (visto verde ou X vermelho) e a dica até a janela ser aberta. Teste: `rf15_*` em `fc19-t07-icone-da-bandeja.test.ts`.
- R19-V9 (baixa, FC19-T08): o app não tinha "Sobre". Agora a seção "Sobre", no fim da tela, mostra o logo completo na variante do tema, o nome do app e a versão. Teste: `test_rf29_*` em `fc19-t08-sobre.test.tsx`.

### Decisões tomadas (R19)
- 2026-12-23, R19-V1, como cadastrar a regra: tela em Configurações e rota no motor (Recomendado, escolha do usuário).
- 2026-12-23, R19-V6, capa em Shorts (processamento do YouTube pode não aplicar a capa): esperar o processamento dentro do envio, com limite de tentativas no adaptador (escolha do usuário, opção 1; a recomendação era job posterior).


## Rodadas
- R1: em andamento (registro em `docs/FC1-registro-r1`).
- R5 a R18: registradas acima em 2026-12-22. FC-T00 concluída sem rodada limpa, por decisão do usuário.
- R19 (validação FV-T01, 2026-12-23): registrada abaixo. FC-T00 reaberta.

## Rodada 19 (validação FV-T01, 2026-12-23)

Origem: `/validar-e-limpar`, linha de base sobre `origin/main` 82983c0 (`make test`, `make lint` e `make build` passam após instalar `libegl1` no contêiner). Leitura dos critérios P0 e P1 da EF (`docs/ESPECIFICACAO-FUNCIONAL.md`) contra testes e código. Decisão da caixa (2026-12-23): reabrir FC-T00 e seguir com `/corrigir continuar`.

### Tabela de achados

| ID | Tipo | Local | Gravidade | Status |
|---|---|---|---|---|
| R19-V1 | critério da EF (RF-12) | `publishers/falso.py:200` é o único lugar que grava `CrosspostRule`; `pipeline/automatico.py:25,163-166` usa `REGRA_PADRAO = ("youtube",)` sem regra | grave | confirmado (grep) |
| R19-V2 | critério da EF (RF-09, RF-10) | consequência de R19-V1: `review.py:101-103,287` e `automatico.py` usam `regra_ativa`; Instagram e TikTok não são criados no app real | grave | confirmado pelo caminho de código; `/corrigir` valida |
| R19-V3 | critério da EF (RF-22) | `SettingsPage.tsx` (~285-292) mostra limpeza, picos e regras como "em breve"; `work_folder` é gravado e não usado pelo motor | alta | relatado por leitura; `/corrigir` confirma |
| R19-V4 | critério da EF (RF-21, RN-05) | `cleanup_*` fora de `CHAVES_DE_CONFIGURACAO` (`shared/ipc.ts`); a opção de Lixeira não pode ser ligada no app | média | relatado por leitura; `/corrigir` confirma |
| R19-V5 | critério da EF (RF-18) | `silence_threshold_db` e `silence_min_duration_s` fora de `ConfiguracoesIn` (`api/v1/settings.py:26-45`) e da tela | média | relatado por leitura; `/corrigir` confirma |
| R19-V6 | critério da EF (RF-20) | `definir_capa` (`publishers/youtube.py:263`) só é chamada por testes; a capa escolhida não é enviada | média | relatado por leitura; `/corrigir` confirma |
| R19-V7 | critério da EF (RF-15) | ícone da bandeja não indica o resultado (`main/bandeja/bandeja.ts:22-27,80-82`) | média | relatado por leitura; `/corrigir` confirma |
| R19-V8 | critério da EF (RF-11) | tabela de picos editável só pela API (`api/v1/peaks.py:91-105`), sem IPC nem tela | média | relatado por leitura; `/corrigir` confirma |
| R19-V9 | critério da EF (RF-29) | sem tela "Sobre" com o logo em `app/src` (a conferir: pode ser o item de tela que falta, não o logo) | baixa | a confirmar pelo `/corrigir`; pode virar dúvida |

Parciais, sem tarefa própria por ora: RF-07 (token da Meta não é renovado automaticamente, `main/oauth/meta.ts:109-115`); RF-27 (TikTok reinicia o envio se cair antes da última parte, `publishers/tiktok.py:17-21`).

Lacunas só de teste, não bloqueiam: RNF-02 (sem teste com 1.000 publicações), RNF-12 (sem teste com vídeo de 2 GB), RN-14 (coberto por teste de outro nome), RNF-10 (gate de cobertura em `engine/pyproject.toml` e `vitest.config`).

Controles de segurança e privacidade: RNF-06, RN-08, RN-15 e os logs sem segredo têm implementação e teste. Divergências de texto, sem tarefa de código: RN-08 diz que o motor não guarda o token, mas ele fica em memória (`core/segredos.py`); logs não redigem token solto nem `code=`; RNF-07 (sem telemetria) não tem teste dedicado.

### Tarefas

A criar pelo `/corrigir continuar` como `FC19-Txx`, conforme a caixa acima. Nenhuma tarefa FC19 foi criada nesta validação.

### Confirmação dos achados restantes (`/corrigir`, 2026-12-23)

Linha de base sobre `origin/main` (f57cf24): motor 1175, app 615, Worker 30; `lint` e `build` passam (o contêiner precisa de `libegl1` e `libgles2`).

- R19-V2: resolvido pela FC19-T01 (a regra passou a ser gravável; sem código próprio).
- R19-V3: confirmado. `work_folder` é gravado e o motor usa sempre `data_dir/derivados`; o grupo "Em breve" está desatualizado.
- R19-V7, V8, V9: confirmados por leitura.
- R18-12: já estava na `main` (PR #335, merge 6695150); o registro "em aberto" estava desatualizado.

### Tarefas (R19, continuação)

- [~] FC19-T05 — Pasta de trabalho usada pelo motor (R19-V3). Grav.: alta. Onde: `engine/.../main.py` (handlers com `data_dir/derivados` fixo), `settings_store.py`, `jobs/cleanup.py`, `SettingsPage.tsx`. Correção: derivados novos vão para `<pasta>/derivados` (sem pasta, `data_dir/derivados`); os antigos ficam onde estão; a pasta é validada como gravável (EF §Telas); sai o item "Etapas de edição" de "Em breve". Reprodução: gravar `work_folder` e rodar um corte. Aceite: teste de regressão `rf22` falha antes e passa depois; linha de base passa. Depende de: nada. — entregue (PR #344)
- [~] FC19-T06 — Tabela de horários de pico editável no app (R19-V8). Grav.: média. Onde: `shared/ipc.ts`, `main/engine/http.ts`, preload, tela de Configurações; rotas já existem em `api/v1/peaks.py`. Correção: ver a tabela por rede com a fonte, editar e restaurar o padrão; sai o grupo "Em breve". Aceite: teste `rf11`; linha de base passa. Depende de: FC19-T05 (mesmo trecho da tela). — entregue (PR #345)
- [~] FC19-T07 — Ícone da bandeja indica o resultado da publicação (R19-V7). Grav.: média. Onde: `main/bandeja/bandeja.ts`, `main/index.ts`, `resources/`. Correção: ícone de sucesso ou falha e dica até a janela ser aberta. Aceite: teste `rf15`; linha de base passa. Depende de: nada. — entregue (PR #346)
- [~] FC19-T08 — Seção "Sobre" com o logo por tema e a versão (R19-V9). Grav.: baixa (incluída por decisão do usuário). Onde: `App.tsx`, `lib/strings.ts`. Aceite: teste `rf29`; linha de base passa. Depende de: nada. — entregue (PR #347)

### Problemas conhecidos (R19)

- RF-07 (P0): o token do Instagram (longa duração) não é renovado automaticamente; ao expirar, reconectar (`main/oauth/meta.ts`). Reproduzir: conta com `expiresAt` no passado. Aceito como conhecido pelo usuário (2026-12-23).
- RF-27: o TikTok reinicia o envio se cair antes da última parte (`publishers/tiktok.py`).

### Decisões tomadas (R19, continuação)

- 2026-12-23, R19-V3: usar a pasta de trabalho, derivados novos em `<pasta>/derivados` (Recomendado).
- 2026-12-23, R19-V7: trocar o ícone e a dica (Recomendado).
- 2026-12-23, FC19-T05 (pasta indisponível na hora do job): falhar e repetir, sem cair para a pasta de dados (Recomendado, escolha do usuário).
- 2026-12-23, FC19-T07 (conta que requer ação): marca falha no ícone (Recomendado, escolha do usuário).
- 2026-12-23, FC19-T07 (falha e sucesso antes de abrir a janela): falha prevalece até a janela abrir (Recomendado, escolha do usuário).
- 2026-12-23, FC19-T07 (resultado com janela visível): marca mesmo assim (Recomendado, escolha do usuário).
- 2026-12-23, FC19-T06 (fonte da tabela de picos): texto, não link clicável (Recomendado, escolha do usuário).
- 2026-12-23, FC19-T05 (pasta digitada inexistente): criar a pasta ao salvar, se o caminho for absoluto e puder ser criado (escolha do usuário; a recomendação era recusar).
- 2026-12-23, R19-V9: criar a seção "Sobre" agora (Recomendado).
- 2026-12-23, RF-07: token da Meta fica como problema conhecido (Recomendado).
- 2026-12-23, entrega: pilha de uma branch e um PR por tarefa (Recomendado), com autorização para as branches `fix/FC19-T05` a `T08`.

### Pendências da validação (FV-T01)

- Inventário de código morto e banco (FV-T02 e FV-T04): não concluído, o agente parou por limite de uso e não foi retomado a tempo.
- Inventário de documentos e organização: concluído, mas adiado. Os achados vão para a próxima rodada de limpeza, depois do `/corrigir`.
- Varredura de dependências: `pnpm audit --prod` do app tem 1 achado moderado (`semver` 7.8.x, via `electron-updater`); motor tem `pillow` 13.0.0 com CVE-2026-137940 pelo `pip-audit`; Worker sem achados.
- Licenças: pacotes do motor e do app sem copyleft forte; `certifi` e `tqdm` com MPL-2.0; FFmpeg GPL já decidido em 2026-12-15.


## Rodada 20 (`/corrigir`, R2 sobre o empilhamento R19, 2026-12-23)

Base: `fix/FC19-T08-sobre` (PR #344 a #347). Auditores: `logic-auditor` (cumprimento da EF) e `bug-hunter` (robustez). Gravidade mínima da R2: alta. Por decisão do usuário (2026-12-23), os médios também entram nesta rodada.

### Tabela de achados

| ID | Auditor | Local | Gravidade | Status |
|---|---|---|---|---|
| R2-B1 | bug-hunter | `pipeline/edit/handler.py:60-61`, `handler_reenquadrar.py:52-53`, `handler_legendas.py:65-66`, `thumbnails/handler.py:88-90`: apaga o derivado antigo comparando textos de caminho; caminhos que são o mesmo arquivo (link, `..`) apagam o resultado recém-gravado | alta | FC20-T01 |
| R2-B2 / R2-A1 | bug-hunter e logic-auditor | `jobs/chain.py:35` e `mkdir` das etapas: pasta indisponível vira falha definitiva; a decisão de 2026-12-23 é falhar e repetir | alta | FC20-T02 |
| R2-B3 | bug-hunter | `handler_reenquadrar.py:42-46`, `handler_legendas.py:55-59`, `handler.py:118-122`: se o destino é o próprio bruto, o `os.replace` o sobrescreve (RN-05) | média | FC20-T03 |
| R2-A2 / R2-B4 | logic-auditor e bug-hunter | `jobs/cleanup.py:105-109`, `pipeline/edit/etapas.py:126-132`: com o disco offline, `unlink(missing_ok=True)` apaga a linha e o arquivo nunca sai | média | FC20-T04 |
| R2-A3 | logic-auditor | `TabelaDePicoPanel.tsx:88-107` e `ReviewPage.tsx:180`: salvar a tabela não atualiza o horário de um vídeo já aberto na Revisão (RF-11) | média | FC20-T05 |

### Tarefas (R20)

- [~] FC20-T01 — Não apagar o arquivo recém-gerado quando o antigo e o novo são o mesmo arquivo (R2-B1). Grav.: alta. Correção: comparar por identidade (`os.path.samefile` ou `resolve()` nos dois lados) antes de apagar, nos quatro handlers. Aceite: teste de regressão `test_alias` (corte, 9:16, legendas e quadros, com `..` e symlink) falha antes e passa depois. Depende de: nada. — entregue (PR #348)
- [~] FC20-T02 — Pasta de trabalho indisponível vira erro temporário (R2-B2, R2-A1). Grav.: alta. Correção: converter `OSError` da preparação da pasta em `TemporaryJobError` (na `na_pasta_de_derivados` ou no `mkdir` dos handlers); o job volta à fila. Aceite: teste `test_rf22_pasta_indisponivel_volta_para_a_fila` falha antes (estado `falhou`) e passa depois (`na_fila`). Depende de: nada. — entregue (PR #349)
- [~] FC20-T03 — Não sobrescrever o vídeo bruto (R2-B3). Grav.: média. Correção: recusar a etapa, ou usar outro nome, quando o destino for o próprio `source_path`. Aceite: teste `test_c_bruto_nao_e_sobrescrito` (os bytes do bruto não mudam). Depende de: FC20-T01 (mesmos handlers). — entregue (PR #350)
- [~] FC20-T04 — Limpeza com disco offline mantém a linha (R2-A2, R2-B4). Grav.: média. Correção: só tratar o arquivo como já apagado quando a pasta-mãe existir; senão, registrar e manter a linha para `repetir_limpezas_pendentes`. Aceite: teste `test_rf21_disco_offline_mantem_a_linha` falha antes e passa depois. Depende de: nada. — entregue (PR #351)
- [~] FC20-T05 — Salvar ou restaurar a tabela de picos atualiza a Revisão (R2-A3). Grav.: média. Correção: disparar `EVENTO_PICOS_MUDARAM` após salvar ou restaurar; a Revisão reconsulta o próximo horário sem apagar o horário digitado. Aceite: teste no app em que o horário sugerido muda depois de salvar (falha antes, passa depois). Depende de: nada. — entregue (PR #352)

### Corrigidos (R20)

- R2-B1 (alta, FC20-T01): a remoção do derivado substituído comparava o texto do caminho, e um apelido da mesma pasta (`..` ou link) apagava o arquivo recém-gravado. Agora os quatro handlers comparam a identidade do arquivo ou da pasta (`mesmo_arquivo` em `pipeline/edit/etapas.py`). Teste: `test_fc20_t01_alias_nao_apaga_o_resultado_novo` em `engine/tests/integration/test_fc20_t01_alias.py`.
- R2-B2 / R2-A1 (alta, FC20-T02): a pasta de trabalho indisponível fazia o `mkdir` das etapas levantar `OSError`, que o worker tratava como falha definitiva. Agora os quatro handlers criam a pasta por `preparar_pasta` (`pipeline/edit/etapas.py`), que converte o erro em `TemporaryJobError` (`PermissionError` segue pelo tratamento anterior) e o job volta à fila. Teste: `test_fc20_t02_pasta_indisponivel_volta_para_a_fila` em `engine/tests/integration/test_fc20_t02_pasta_indisponivel.py`.
- R2-B3 (média, FC20-T03): se o destino de uma etapa era o próprio vídeo bruto (ex.: banco novo após reinstalar e importação de um derivado antigo), o `os.replace` o sobrescrevia. Agora corte, 9:16 e legendas recusam antes de gravar (`recusar_sobrescrever_bruto` em `pipeline/edit/etapas.py`) e o job vai a `falhou`; os quadros só gravam `.jpg` e não precisam da checagem. Teste: `test_fc20_t03_bruto_nao_e_sobrescrito` em `engine/tests/integration/test_fc20_t03_bruto.py`.
- R2-A2 / R2-B4 (média, FC20-T04): com o disco ou a pasta dos derivados indisponível, `unlink(missing_ok=True)` tratava o arquivo como já apagado e a linha saía, então ele nunca era removido. Agora a limpeza e `remove_derivados` mantêm a linha e registram o aviso quando a pasta do arquivo não existe; `repetir_limpezas_pendentes` apaga quando ela volta. Teste: `test_rf21_disco_offline_mantem_a_linha` em `engine/tests/integration/test_fc20_t04_disco_offline.py`.
- R2-A3 (média, FC20-T05): salvar ou restaurar a tabela de picos não avisava a Revisão, e um vídeo já aberto seguia com o horário do pico antigo. Agora a tabela dispara `EVENTO_PICOS_MUDARAM` e a Revisão pede o próximo horário de novo, mantendo o horário digitado. Teste: `rf11_salvar_tabela_atualiza_o_horario_sugerido_na_revisao` em `app/tests/unit/fc20-t05-picos-revisao.test.tsx`.

### Problemas conhecidos (R20, abaixo da gravidade mínima)

- R2-B5 (baixa): `etapas.py:99-108` e `:126`: com `derivados` como link para outra pasta, o caminho resolvido não bate com o nome; a linha some e o arquivo fica. Reproduzir: `test_c_derivados_symlink`.
- R2-B6 (baixa): `main.py:335-336`: a subida não varre a pasta de trabalho anterior; um `.parcial` gerado antes da troca fica órfão. Reproduzir: `test_orfao_pasta_anterior`.
- R2-B7 (baixa): `silence.py:102`: o glob `thumbnails-*/*` apaga um `capa.ass` do usuário em `thumbnails-minhas`. Reproduzir: `test_c_capa_ass_do_usuario`. Observação: toca arquivo do usuário; a correção é pequena (exigir `thumbnails-\d+`) e pode entrar na R3 se o usuário preferir.
- R2-B8 (baixa): `settings_store.py:66`: a pasta é criada mesmo quando a gravação dá 422. Reproduzir: `test_c_pasta_criada_com_422`.
- R2-B9 (baixa): `TabelaDePicoPanel.tsx:98-103`: edição feita durante o salvamento é descartada. Reproduzir: `race.test.tsx` (esperado "15", recebido "10").
- R2-C1 (dúvida da FC20-T02, decisão do usuário 2026-12-23): ponto de montagem no Linux, ou pasta apagada pelo usuário, é recriada e gravada no lugar errado em vez de repetir. Produto é Windows, onde a letra removida gera erro e o job repete.
- R2-A4 (baixa, decisão do usuário 2026-12-23): o ciclo de publicação com a janela fechada não tem teste do ícone da bandeja (a lógica está correta).

### Decisões tomadas (R20)

- 2026-12-23, R2-A2/A3: corrigir os médios agora, rodada extra só de correção (escolha do usuário, Recomendado).
- 2026-12-23, R2-A4: registrar como conhecido (escolha do usuário, Recomendado).
- 2026-12-23, FC20-T04 (regeração do corte com pasta antiga offline): aplicar a mesma regra de remover a linha só com a pasta presente (escolha do usuário, Recomendado).
- 2026-12-23, FC20-T04 (etapa desligada com disco offline): manter a linha, sem erro temporário (escolha do usuário, Recomendado). Efeito raro: se a etapa for religada antes da limpeza, o derivado antigo volta a ser o mais recente até ser regerado.
- 2026-12-23, FC20-T04 (pasta de derivados apagada à mão): registrar como conhecido (escolha do usuário, Recomendado).
- 2026-12-23, FC20-T03 (destino da etapa igual ao bruto de outro item): tratar agora, a recusa checa o bruto de todos os itens (escolha do usuário, Recomendado).
- 2026-12-23, FC20-T02 (pasta removida ou recriada): registrar como conhecido (escolha do usuário, Recomendado).


## Rodada 21 (`/corrigir`, R3 sobre o diff da R2, 2026-12-23)

Base: `fix/FC20-T05-picos-atualiza-revisao`. Auditor: `bug-hunter`, só gravidade crítica, só o diff da R2. Suíte completa no topo: motor 1208, app 637, Worker 30; cobertura 95,90%.

### Tabela de achados

| ID | Auditor | Local | Gravidade | Status |
|---|---|---|---|---|
| R3-A1 | bug-hunter | `jobs/cleanup.py` (`_apaga_derivados`), `pipeline/edit/etapas.py` (`remove_derivados`), `pipeline/edit/handler.py` (`_remove_derivados_de_corte`): apagar um derivado que é o vídeo bruto de outro item (importado como item 2) apaga o arquivo do item 2. Pré-existente à R2, mas é o caso que a FC20-T03 deixou de fora | crítica | FC21-T01 |

### Tarefas (R21)

- [~] FC21-T01 — (PR aberto) — Remoção de derivados não apaga o bruto de nenhum item (R3-A1). Grav.: crítica. Correção: nas três remoções, antes do `unlink`, não apagar o arquivo se ele for o `source_path` de qualquer item (`mesmo_arquivo`); remover só a linha. Aceite: teste `test_fc21_t01_bruto_de_outro_item_nao_e_apagado` (descarte e nova execução) falha antes e passa depois. Depende de: nada.

### Corrigidos (R21)

- R3-A1 (crítica, FC21-T01): as três remoções de derivados só protegiam, quando protegiam, o bruto do próprio item, e um derivado importado como outro item era apagado junto com o vídeo desse item. Agora `_apaga_derivados` (`jobs/cleanup.py`), `remove_derivados` e `_remove_derivados_de_corte` consultam `e_video_bruto` (`pipeline/edit/etapas.py`, compara com o `source_path` de todos os itens): o arquivo fica e só a linha sai. Teste: `test_fc21_t01_bruto_de_outro_item_nao_e_apagado` em `engine/tests/integration/test_fc21_t01_bruto_alheio.py`.

- [~] FC21-T02 — Corte antigo com pasta offline para o job com erro temporário (R3-B1, regressão da FC20-T04). Grav.: média. Correção: em `_remove_derivados_de_corte`, pasta-mãe ausente vira `TemporaryJobError` em vez de manter a linha e seguir. Aceite: `test_fc20_t04_regerar_corte_com_pasta_offline_mantem_a_linha` passa a exigir o erro temporário e a linha mantida. Depende de: FC21-T01. PR aberto.

### Rodada 4 (confirmação, FC-T00, 2026-12-23): rodada limpa

Auditoria: `bug-hunter`, só gravidade crítica, sobre o diff da R21 (`fix/FC20-T05-picos-atualiza-revisao...fix/FC21-T02-corte-antigo-offline`). Autorizada pelo usuário na caixa (2026-12-23), passando do limite de três rodadas. Resultado: **nenhum achado crítico**. Verificado: todo `unlink` de derivado passa por `e_video_bruto`; comparação de caminhos (symlink, relativo, `..`, `samefile`); `TemporaryJobError` do FC21-T02 esgota as 5 repetições e falha sem laço nem arquivo parcial; a checagem de pasta offline acontece antes de apagar o que o job lê. Windows: conclusão só por leitura de código, sem execução. Não alterou o repositório.

Ressalva registrada, não corrigida: com várias linhas de corte antigas, uma linha com a pasta online pode ter o arquivo apagado antes de a linha offline levantar o erro. Atinge só derivado antigo, que já seria removido; a repetição tolera a ausência. Baixa.

### Problemas conhecidos (R21, abaixo da gravidade mínima crítica)

- R3-B1 (média, regressão da FC20-T04): com a pasta antiga offline, a linha do corte antigo fica e continua valendo se a etapa de corte estiver ligada (`pipeline/edit/handler.py`, ramo sem silêncio). Aguarda decisão do usuário (ver Decisões).
- R3-B2 (baixa a média): a linha mantida é apagada logo depois em `handler_reenquadrar.py` (`_substitui`), `handler_legendas.py` e `thumbnails/handler.py`; o arquivo fica órfão no disco antigo. Reproduzir: `test_pointer_lost_reframe`.

### Decisões tomadas (R21)

- 2026-12-23, R3-B1 (corte antigo com pasta offline): erro temporário enquanto o disco estiver offline, para o job tentar de novo e nenhum corte antigo entrar na edição (escolha do usuário, Recomendado). Implementar em FC21-T02.

## Rodada 22 (validação FV-T01, 2026-12-23)

Origem: `/validar-e-limpar`, linha de base sobre `origin/main` 8b20e00 (`make test` 1211 motor, 637 app, 30 Worker; `make lint` e `make build` passam após instalar `libegl1` e `libgles2` no contêiner). Auditoria dos critérios P0 e P1 da EF e dos controles de privacidade (agente `logic-auditor`, só leitura). Sem nova auditoria, por regra: critério da EF que falha não é limpeza.

### Tabela de achados

| ID | Tipo | Local | Gravidade | Status |
|---|---|---|---|---|
| R22-V1 | critério P0 da EF (RF-01: aviso de vídeo acima de 15 min ou 2 GB) | o motor grava `Item.warnings` (`engine/src/youchannel_engine/pipeline/importer/importar.py:116`) e a API devolve o campo; nenhum código em `app/src` lê `warnings`, então o aviso não aparece na tela | crítica (P0) | confirmado (grep em `app/src`) |
| R22-V2 | critério P1 da EF (RF-17: legenda sem cortar nas laterais em 9:16) | `engine/src/youchannel_engine/pipeline/edit/captions.py:111` (`MAX_PALAVRAS = 6`, `TAMANHO_FONTE = 72`, `WrapStyle: 2`): frase comum passa da borda em 1080x1920, e o derivado perde começo e fim do texto. `test_rf17_legenda_no_quadro` só conta pixels amarelos e brancos | alta | reproduzido pelo auditor com script (quadro com "amos falar sobre planejamento fina"); não reproduzido por este fluxo |
| R22-V3 | critério P1 da EF (RF-17: destaque sincronizado com a fala) | `captions.py:126-128`: `\k` recebe só a duração da palavra e ignora a pausa até a próxima; pausas de até 0,8 s acumulam atraso dentro do bloco | média | reproduzido pelo auditor (ASS gerado); não reproduzido por este fluxo |
| R22-V4 | controle de privacidade da EF (nenhum dado pessoal em log) | `engine/src/youchannel_engine/db/session.py:21` sem `hide_parameters=True`; `jobs/worker.py:113` registra a exceção; em falha de gravação, o log traz o texto da transcrição (`[parameters: ... 'FALA PRIVADA DO USUARIO' ...]`). `Job.error` também recebe `{exc}`, exibido na tela Fila | média a baixa (frequência) | reproduzido pelo auditor com o `Worker` real e erro forçado; em uso real seria preciso outra falha de gravação |

Suspeitas, sem registro como falha (a confirmar em Windows real ou por decisão): RF-16, AppUserModelID não definido no processo (`app.setAppUserModelId`), pode suprimir avisos de notificação; RF-31 (P2), Agenda Google sem "desconectar" (dúvida de requisito: RN-19 × tela Contas da EF, linha 204); RF-07 sem `client_secret` do Google já em aberto (ver R18).

Verificado sem falha: RNF-04 (medição registrada em `docs/INTEGRACOES.md`: 0,899× com `int8`); correções R19-V1 a V9 ligadas no caminho real; vídeo só sai no upload final; ao LLM vai só texto; tokens só no cofre; Electron com `contextIsolation` e `sandbox`; motor só em `127.0.0.1`; Worker OAuth sem armazenamento.

Vulnerabilidades (`pnpm audit --prod` e `pip-audit`), sem correção nesta rodada: `semver` 7.8.x (moderada, `electron-updater`) e `pillow` 13.0.0 (CVE-2026-137940). Licenças: sem copyleft forte; `certifi`, `pathspec` e `tqdm` com MPL-2.0; `pyinstaller` GPLv2 (uso de build, a conferir na caixa); FFmpeg GPL já decidido em 2026-12-15.

### Tarefas (R22)

- [~] FC22-T01 — (PR aberto) — RF-01, aviso de vídeo longo na tela (R22-V1). Grav.: crítica. Correção: o app lê `warnings` do item e mostra o aviso na Revisão/Importação. Aceite: teste `test_rf01_aviso_de_video_longo_aparece` no app.
- [~] FC22-T02 — (PR aberto) — RF-17, legenda dentro da área segura em 9:16 (R22-V2). Grav.: alta. Correção: quebrar também pela largura estimada, ou reduzir a fonte. Decisão de `WrapStyle` (que muda "uma linha") vai para a caixa. Aceite: nenhum pixel de texto nas colunas da margem; teste com "Hoje vamos falar sobre planejamento financeiro" em 1080x1920.
- [~] FC22-T03 — (PR aberto) — RF-17, destaque por palavra até o início da próxima (R22-V3). Grav.: média. Aceite: teste com pausa de 0,5 a 0,8 s.
- [~] FC22-T04 — (PR aberto) — privacidade, nenhum texto do usuário em log nem em `Job.error` (R22-V4). Grav.: média. Correção: `hide_parameters=True` no `create_engine`; `Job.error` sem `{exc}` bruto. Aceite: teste de regressão no log.
- [~] FC22-T05 — (PR aberto) — RF-17, palavra de duração zero isolada sumia do vídeo (regressão da FC22-T02). Grav.: média. Correção: duração mínima de 1 cs, tirada do bloco vizinho. Aceite: todo `Dialogue` com fim maior que o início e nenhum texto perdido.
- [~] FC22-T06 — (PR aberto) — RF-17, legenda cortada em vídeo mais estreito que 9:16 sem reenquadramento (R2-2). Grav.: média. Correção: linha útil proporcional à proporção do vídeo. Aceite: nenhum pixel de texto nas colunas da margem em 1080x2400; 1080x1920 idêntico.
- [~] FC22-T07 — (PR aberto) — RF-17, a duração de 1 cs da FC22-T05 é menor que um quadro e a palavra não aparecia no vídeo. Grav.: média. Correção: duração mínima de 25 cs, tirada do silêncio e dos blocos vizinhos. Aceite: a palavra aparece em ao menos um quadro a 30 fps.

### Corrigidos (R22)

- R22-V1 (crítica, FC22-T01): o motor gravava `Item.warnings` e a API devolvia o campo, mas o main o descartava (`paraVideo`, `paraRevisao`) e nenhuma tela o mostrava. Agora o aviso aparece na Importação, para os itens recém-importados (ids em `result.item_ids` do job), e na Revisão do item, com textos em `TEXTOS.avisosDoItem`. Teste: `test_rf01_aviso_de_video_longo_aparece` em `app/tests/unit/fc22-t01-aviso-video-longo.test.tsx`.
- R22-V2 (alta, FC22-T02): a legenda só quebrava por contagem (6 palavras) e pausa, e com `WrapStyle: 2` a frase longa passava das bordas do 9:16. Agora o bloco quebra também pela largura estimada (Arial Bold, fonte 72, margens de 60 e contorno de 5), mantendo uma linha e o máximo de 6 palavras. Palavra sozinha mais larga que a linha ganha `\fs` menor só no evento dela, e segmento sem `words` é dividido em palavras com tempo proporcional ao número de caracteres. Testes: `test_fc22_t02_palavra_maior_que_a_linha_reduz_a_fonte_so_no_evento_dela`, `test_fc22_t02_segmento_sem_words_vira_palavras_com_tempo_proporcional`, `test_fc22_t02_legenda_normal_nao_muda_o_tamanho_da_fonte`, `test_fc22_t02_legenda_cabe_na_largura` em `engine/tests/unit/test_captions.py` e `test_fc22_t02_legenda_longa_nao_invade_as_margens` em `engine/tests/integration/test_rf17_legendas.py`.
- R22-V3 (média, FC22-T03): cada `\k` recebia só a duração da palavra e ignorava a pausa até a próxima, então o destaque se adiantava dentro do bloco. Agora cada `\k` vai do início da palavra ao da próxima (na última, ao fim do bloco), pela diferença entre instantes já em centésimos, e a soma bate com o tempo do evento. Testes: `test_fc22_t03_destaque_acompanha_a_pausa` e `test_fc22_t03_soma_dos_k_bate_com_o_tempo_do_bloco` em `engine/tests/unit/test_captions.py`.
- R22-V4 (média, FC22-T04): o engine não escondia os parâmetros, e o worker levava a exceção bruta ao `motor.log` e a `Job.error`, então uma falha de gravação expunha a transcrição. Agora o `create_engine` usa `hide_parameters=True` e, em exceções do SQLAlchemy, o log fica com tipo e pilha e `Job.error` com tipo e mensagem genérica; retentativa e estados não mudaram. Testes: `test_fc22_t04_*` em `engine/tests/integration/test_fc22_t04_log_sem_texto.py`.
- Regressão da FC22-T02 (média, FC22-T05): a quebra por largura podia isolar uma palavra com `start == end`, e o evento ASS com fim igual ao início nunca aparecia. Agora o evento dura ao menos 1 cs, tirado do bloco anterior (ou do seguinte, no começo do vídeo), e os `\k` acompanham os novos limites. Teste: `test_fc22_t05_palavra_de_duracao_zero_aparece` em `engine/tests/unit/test_captions.py`.
- R2-2 (média, FC22-T06): a quebra supunha um quadro 1080x1920, mas o libass amplia a fonte pela altura, e em vídeo mais estreito que 9:16 (ex.: 1080x2400) com reenquadramento desligado o texto era cortado. Agora a queima lê as dimensões do vídeo, encolhe a linha útil pela proporção, redivide o bloco em menos palavras e só reduz a fonte na palavra que sozinha não cabe; em 9:16 ou mais largo nada muda. Testes: `test_fc22_t06_video_mais_estreito_que_9_16_usa_largura_util_proporcional` e `test_fc22_t06_9_16_e_mais_largo_nao_mudam` em `engine/tests/unit/test_captions.py`; `test_fc22_t06_video_estreito_nao_invade_as_margens` em `engine/tests/integration/test_rf17_legendas.py`.
- Correção da FC22-T05 (média, FC22-T07): 1 cs é menor que um quadro (33 ms a 30 fps), então a palavra zerada continuava fora do vídeo. Agora o bloco recebe 25 cs, do silêncio ao redor e depois dos vizinhos (anterior primeiro), sem zerar nenhum; sem tempo suficiente, ganha o que couber. No último bloco recua antes de avançar além do fim. Testes: `test_fc22_t07_palavra_zerada_tem_25_cs` e `test_fc22_t07_nenhum_evento_fica_sem_duracao` em `engine/tests/unit/test_captions.py`; `test_fc22_t07_palavra_zerada_aparece_em_algum_quadro` em `engine/tests/integration/test_rf17_legendas.py`.

### Decisões tomadas (R22)

- 2026-12-23, registro: falha de critério P0/P1 da EF registrada como crítica/alta nesta rodada, sem nova auditoria, e FC-T00 voltou para pendente (regra de `/validar-e-limpar`). Próximo passo: `/corrigir continuar`.
- 2026-12-23, FC22-T02: legenda que passa da borda em 9:16 — menos palavras por bloco (quebra também pela largura estimada), sem mudar `WrapStyle` nem a fonte.
- 2026-12-23, FC22-T02: palavra sozinha ou segmento sem `words` mais largo que a linha — reduzir a fonte só nesse bloco (`\fs`), sem cortar texto; segmento sem `words` é dividido em palavras com tempo proporcional.
- 2026-12-23, FC22-T05: palavra de duração zero em bloco isolado (R2-1) — corrigir agora, com duração mínima de 1 cs tirada do bloco vizinho.
- 2026-12-23, FC22-T06: legenda cortada em vídeo mais estreito que 9:16 com reenquadramento desligado (R2-2) — ajustar pela proporção do vídeo.
- 2026-12-23, FC22-T07: duração mínima da palavra zerada — 25 cs (1 cs não ocupa nenhum quadro).

### Rodada 22: auditoria R2 e R3 (2026-12-23)

- R2 (`logic-auditor` e `bug-hunter`, gravidade alta): nenhum achado alto. Achados médios: R2-1 (regressão da T02, palavra zerada sumia; corrigida em FC22-T05 e FC22-T07) e R2-2 (vídeo mais estreito que 9:16; corrigido em FC22-T06).
- R3 (`bug-hunter`, só crítico, diff R2): nenhum achado crítico. Achado médio: T05 com 1 cs não aparecia no vídeo; corrigido em FC22-T07 (25 cs, decisão da caixa).

### Problemas conhecidos (R22, abaixo da gravidade mínima; aceitos pelo usuário em 2026-12-23)

- `fs0` (baixa): uma palavra com mais de mil caracteres sem espaço gera `\\fs0` em `_ajuste_de_fonte` (`captions.py`); o libass volta ao tamanho do estilo. Reproduzir: segmento sem `words` com 3000 `x`. Correção sugerida: `max(1, ...)`.
- Logs (média): o agendador (`main.py:313`) e a coleta de comentários ainda usam `logger.exception` com a mensagem do driver do SQLite; `hide_parameters` cobre os parâmetros, não a mensagem. Reproduzir: falha de gravação dentro desses caminhos.
- Dimensões ímpares e SAR não quebrado (não testado): a largura de quebra não considera pixel não quadrado.
- Windows e Arial real: a largura usa a tabela da Arial Bold, não medida no libass do Windows.

### Fim do ciclo (R22)

Concluído na rodada 22 em 2026-12-23: P0 da EF passam (RF-01 corrigido por FC22-T01; RF-12 pelas correções R19 já na `main`); nenhum achado crítico ou alto aberto; achados médios e baixos aceitos em Problemas conhecidos. Próximo passo: `/validar-e-limpar` (refazer FV-T01 com esta base).

### Decisões tomadas (R22, auditoria R2 e R3)

- 2026-12-23, R2-1 (palavra de duração zero): corrigir agora (escolha do usuário, Recomendado); FC22-T05.
- 2026-12-23, R2-2 (vídeo mais estreito que 9:16): ajustar pela proporção do vídeo (escolha do usuário, Recomendado); FC22-T06.
- 2026-12-23, R3-A1 (duração mínima da palavra zerada): 25 cs (escolha do usuário, Recomendado); FC22-T07.
- 2026-12-23, médios e baixos restantes: aceitar e seguir (escolha do usuário, Recomendado).

