# API do motor

Gerado do OpenAPI do motor (`make api`). O motor escuta só em `127.0.0.1`, em porta escolhida na inicialização.
Erros seguem a RFC 9457 (`application/problem+json`). O motor não publica `/docs` nem o OpenAPI.
A autenticação é o cabeçalho `Authorization: Bearer <token de sessão>`, gerado pelo app a cada execução, em todas as rotas (inclusive `/health`).

## calendário

| Método e caminho | Corpo | Resposta | Filtros |
|---|---|---|---|
| `GET /api/v1/calendario` | — | 200 `AgendaOut` | — |
| `POST /api/v1/calendario/agenda` | `AgendaIn` | 201 `AgendaOut` | — |
| `POST /api/v1/calendario/requer-acao` | — | 200 `AgendaOut` | — |
| `PUT /api/v1/calendario/sincronizacao` | `SincronizacaoIn` | 200 `AgendaOut` | — |
| `POST /api/v1/calendario/sincronizar` | `AgendaIn` | 200 `SincronizacaoAgendaOut` | — |

## comentários

| Método e caminho | Corpo | Resposta | Filtros |
|---|---|---|---|
| `POST /api/v1/comentarios/analisar` | — | 202 `AnaliseAceitaOut` | — |
| `GET /api/v1/comentarios/analise` | — | 200 `AnaliseOut` | `inicio`, `fim` |

## compromissos

| Método e caminho | Corpo | Resposta | Filtros |
|---|---|---|---|
| `GET /api/v1/appointments` | — | 200 `ListaCompromissosOut` | `inicio`, `fim`, `kind` |
| `POST /api/v1/appointments` | `CompromissoIn` | 201 `CompromissoOut` | — |
| `GET /api/v1/appointments/lembretes/vencidos` | — | 200 `ListaLembretesOut` | — |
| `PUT /api/v1/appointments/{compromisso_id}` | `CompromissoIn` | 200 `CompromissoOut` | — |
| `POST /api/v1/appointments/{compromisso_id}/cancelar` | — | 200 `CompromissoOut` | — |

## configuracoes

| Método e caminho | Corpo | Resposta | Filtros |
|---|---|---|---|
| `GET /api/v1/settings` | — | 200 `ConfiguracoesOut` | — |
| `PUT /api/v1/settings` | `ConfiguracoesIn` | 200 `ConfiguracoesOut` | — |
| `PUT /api/v1/settings/llm-key` | `DefinirChaveLLMIn` | 204 — | — |
| `POST /api/v1/settings/llm-key/teste` | `TesteLLMIn` | 200 — | — |
| `POST /api/v1/settings/transcription-model/download` | `BaixarModeloIn` | 202 `JobAceitoOut` | — |

## contas

| Método e caminho | Corpo | Resposta | Filtros |
|---|---|---|---|
| `GET /api/v1/accounts` | — | 200 `ListaContas` | — |
| `POST /api/v1/accounts` | `ContaIn` | 201 `ContaOut` | — |
| `DELETE /api/v1/accounts/{conta_id}` | — | 204 — | — |
| `POST /api/v1/accounts/{conta_id}/requires-action` | — | 204 — | — |
| `PUT /api/v1/accounts/{conta_id}/token` | `TokenIn` | 204 — | — |

## etapas

| Método e caminho | Corpo | Resposta | Filtros |
|---|---|---|---|
| `GET /api/v1/videos/{video_id}/etapas` | — | 200 `EtapasOut` | — |
| `PUT /api/v1/videos/{video_id}/etapas` | `EtapasIn` | 200 `EtapasOut` | — |

## horarios-de-pico

| Método e caminho | Corpo | Resposta | Filtros |
|---|---|---|---|
| `GET /api/v1/peaks` | — | 200 `ListaRedesOut` | — |
| `PUT /api/v1/peaks/{rede}` | `TabelaIn` | 200 `RedeOut` | — |
| `GET /api/v1/peaks/{rede}/proximo` | — | 200 `ProximoOut` | `item_id` |
| `POST /api/v1/peaks/{rede}/restaurar` | — | 200 `RedeOut` | — |

## jobs

| Método e caminho | Corpo | Resposta | Filtros |
|---|---|---|---|
| `GET /api/v1/jobs` | — | 200 `ListaJobs` | `item_id`, `limit`, `offset` |
| `GET /api/v1/jobs/{job_id}` | — | 200 `JobOut` | — |
| `POST /api/v1/jobs/{job_id}/cancelar` | — | 200 `JobOut` | — |
| `POST /api/v1/jobs/{job_id}/pausar` | — | 200 `JobOut` | — |
| `POST /api/v1/jobs/{job_id}/repetir` | — | 200 `JobOut` | — |
| `POST /api/v1/jobs/{job_id}/retomar` | — | 200 `JobOut` | — |

## metricas

| Método e caminho | Corpo | Resposta | Filtros |
|---|---|---|---|
| `GET /api/v1/metricas` | — | 200 `ListaMetricasOut` | — |
| `POST /api/v1/metricas/coleta` | — | 202 `ColetaOut` | — |

## miniaturas

| Método e caminho | Corpo | Resposta | Filtros |
|---|---|---|---|
| `GET /api/v1/videos/{video_id}/miniaturas` | — | 200 `MiniaturasOut` | — |
| `PUT /api/v1/videos/{video_id}/miniaturas/{derivado_id}/escolha` | — | 200 `MiniaturasOut` | — |

## publicacoes

| Método e caminho | Corpo | Resposta | Filtros |
|---|---|---|---|
| `GET /api/v1/publications` | — | 200 `ListaPublicacoesOut` | `network`, `state` |
| `GET /api/v1/publications/{publicacao_id}` | — | 200 `DetalhePublicacaoOut` | — |
| `POST /api/v1/publications/{publicacao_id}/cancelar` | — | 200 `PublicacaoOut` | — |
| `POST /api/v1/publications/{publicacao_id}/publicar-agora` | — | 200 `PublicacaoOut` | — |
| `POST /api/v1/publications/{publicacao_id}/reagendar` | `ReagendarIn` | 200 `PublicacaoOut` | — |
| `POST /api/v1/publications/{publicacao_id}/remarcar-proximo-pico` | — | 200 `PublicacaoOut` | — |

## regras-de-cross-posting

| Método e caminho | Corpo | Resposta | Filtros |
|---|---|---|---|
| `GET /api/v1/regras-cross-posting` | — | 200 `RegraCrosspost` | — |
| `PUT /api/v1/regras-cross-posting` | `RegraCrosspost` | 200 `RegraCrosspost` | — |

## revisao

| Método e caminho | Corpo | Resposta | Filtros |
|---|---|---|---|
| `POST /api/v1/videos/{video_id}/agendar-redes-faltantes` | `AprovarRequest` | 200 `RevisaoOut` | — |
| `POST /api/v1/videos/{video_id}/aprovar` | `AprovarRequest` | 200 `RevisaoOut` | — |
| `POST /api/v1/videos/{video_id}/descartar` | — | 200 `RevisaoOut` | — |
| `PUT /api/v1/videos/{video_id}/metadados/{rede}` | `MetadadosIn` | 200 `RevisaoOut` | — |
| `GET /api/v1/videos/{video_id}/revisao` | — | 200 `RevisaoOut` | — |

## sistema

| Método e caminho | Corpo | Resposta | Filtros |
|---|---|---|---|
| `GET /api/v1/health` | — | 200 `HealthResponse` | — |

## sugestoes-de-pico

| Método e caminho | Corpo | Resposta | Filtros |
|---|---|---|---|
| `GET /api/v1/sugestoes-pico` | — | 200 `ListaSugestoesOut` | — |
| `POST /api/v1/sugestoes-pico/{sugestao_id}/aceitar` | — | 200 `SugestaoOut` | — |
| `POST /api/v1/sugestoes-pico/{sugestao_id}/recusar` | — | 200 `SugestaoOut` | — |

## videos

| Método e caminho | Corpo | Resposta | Filtros |
|---|---|---|---|
| `GET /api/v1/videos` | — | 200 `ListaVideos` | `limit`, `offset` |
| `POST /api/v1/videos` | `ImportarRequest` | 202 `JobAceito` | — |
| `GET /api/v1/videos/{video_id}` | — | 200 `ItemOut` | — |
| `GET /api/v1/videos/{video_id}/video` | — | 200 — | — |

