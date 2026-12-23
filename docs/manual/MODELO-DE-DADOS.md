# Modelo de dados

Gerado de `engine/src/youchannel_engine/db/models.py` (SQLAlchemy). Banco: SQLite por instalação.
Datas em UTC. Tokens OAuth e a chave do provedor de IA não entram no banco (RN-08).

## Relações

```mermaid
erDiagram
  comentarios ||--o{ classificacoes_de_comentario : comentario_id
  items ||--o{ derivatives : item_id
  items ||--o{ item_metadata : item_id
  items |o--o{ jobs : item_id
  items ||--o{ transcripts : item_id
  accounts ||--o{ publications : account_id
  derivatives |o--o{ publications : derivative_id
  items ||--o{ publications : item_id
  item_metadata |o--o{ publications : metadata_id
  appointments |o--o{ calendar_links : appointment_id
  publications |o--o{ calendar_links : publication_id
  publications ||--o{ metricas_publicacao : publication_id
  publications ||--o{ publication_attempts : publication_id
  crosspost_rules
  peak_hours
  settings
  sugestoes_pico
  temas_sugeridos
```

## Tabelas

### `accounts`

Conta conectada a uma rede. O token fica no cofre do sistema (RN-08).

| Coluna | Tipo | Nulo | Chave |
|---|---|---|---|
| `id` | INTEGER | não | PK |
| `network` | VARCHAR(32) | não |  |
| `display_name` | VARCHAR(255) | não |  |
| `external_id` | VARCHAR(255) | não |  |
| `state` | VARCHAR(32) | não |  |
| `created_at` | UtcDateTime | não |  |

### `appointments`

Compromisso do usuário que não é publicação (RF-30, F6-1-T02). Datas em UTC pelo `UtcDateTime` (RN-09). Para dia inteiro, `all_day` é verdadeiro e `starts_at`/`ends_at` marcam o início e o fim do dia no fuso do usuário, convertidos para UTC.

| Coluna | Tipo | Nulo | Chave |
|---|---|---|---|
| `id` | INTEGER | não | PK |
| `kind` | VARCHAR(16) | não |  |
| `title` | VARCHAR(200) | não |  |
| `all_day` | BOOLEAN | não |  |
| `starts_at` | UtcDateTime | não |  |
| `ends_at` | UtcDateTime | não |  |
| `location` | VARCHAR(500) | sim |  |
| `link` | TEXT | sim |  |
| `notes` | TEXT | sim |  |
| `reminder_minutes` | INTEGER | sim |  |
| `reminder_fired_at` | UtcDateTime | sim |  |
| `state` | VARCHAR(16) | não |  |
| `created_at` | UtcDateTime | não |  |
| `updated_at` | UtcDateTime | não |  |

### `comentarios`

Comentário de vídeo do canal (RF-32, F6-2-T02). Sem dados do autor (RN-18): nada de nome, ID de canal, foto ou link. Só texto, datas, curtidas e os IDs para ligar ao vídeo e ao pai.

| Coluna | Tipo | Nulo | Chave |
|---|---|---|---|
| `id` | INTEGER | não | PK |
| `rede` | VARCHAR(32) | não |  |
| `id_externo` | VARCHAR(255) | não |  |
| `id_video_externo` | VARCHAR(255) | não |  |
| `id_pai` | VARCHAR(255) | sim |  |
| `texto` | TEXT | não |  |
| `publicado_em` | UtcDateTime | não |  |
| `curtidas` | INTEGER | não |  |
| `coletado_em` | UtcDateTime | não |  |

### `crosspost_rules`

Regra de cross-posting: redes em ordem e intervalo entre elas (RF-12, RN-10).

| Coluna | Tipo | Nulo | Chave |
|---|---|---|---|
| `id` | INTEGER | não | PK |
| `name` | VARCHAR(128) | não |  |
| `networks` | JSON | não |  |
| `interval_minutes` | INTEGER | não |  |

### `items`

Vídeo bruto importado (RF-01).

| Coluna | Tipo | Nulo | Chave |
|---|---|---|---|
| `id` | INTEGER | não | PK |
| `source_path` | VARCHAR(1024) | não |  |
| `file_hash` | VARCHAR(64) | não |  |
| `duration_ms` | INTEGER | sim |  |
| `width` | INTEGER | sim |  |
| `height` | INTEGER | sim |  |
| `state` | VARCHAR(32) | não |  |
| `warnings` | JSON | não |  |
| `etapas` | JSON | sim |  |
| `created_at` | UtcDateTime | não |  |
| `approved_at` | UtcDateTime | sim |  |
| `scheduled_for` | UtcDateTime | sim |  |

### `peak_hours`

Horário de pico de uma rede por dia da semana (RF-11, RN-16).

| Coluna | Tipo | Nulo | Chave |
|---|---|---|---|
| `id` | INTEGER | não | PK |
| `network` | VARCHAR(32) | não |  |
| `weekday` | INTEGER | não |  |
| `hour` | INTEGER | não |  |

### `settings`

Configuração chave-valor da instalação (RF-22).

| Coluna | Tipo | Nulo | Chave |
|---|---|---|---|
| `key` | VARCHAR(64) | não | PK |
| `value` | TEXT | não |  |

### `sugestoes_pico`

Sugestão de horário de pico a partir das métricas do canal (RF-28, F5-T07). Uma linha por rede, dia e hora. O estado sai de `pendente` uma vez, para `aceita` ou `recusada`; a recusa não volta, para não repetir a mesma sugestão.

| Coluna | Tipo | Nulo | Chave |
|---|---|---|---|
| `id` | INTEGER | não | PK |
| `network` | VARCHAR(32) | não |  |
| `weekday` | INTEGER | não |  |
| `hour` | INTEGER | não |  |
| `state` | VARCHAR(16) | não |  |
| `media_slot` | FLOAT | não |  |
| `media_canal` | FLOAT | não |  |
| `amostras` | INTEGER | não |  |
| `criada_em` | UtcDateTime | não |  |
| `decidida_em` | UtcDateTime | sim |  |

### `temas_sugeridos`

Tema do canal com as menções contadas localmente e até 3 comentários de exemplo (RF-33).

| Coluna | Tipo | Nulo | Chave |
|---|---|---|---|
| `id` | INTEGER | não | PK |
| `tema` | VARCHAR(200) | não |  |
| `mencoes` | INTEGER | não |  |
| `exemplos` | JSON | não |  |
| `analisado_em` | UtcDateTime | não |  |

### `classificacoes_de_comentario`

Categoria de um comentário pelo LLM (RF-33, F6-2-T03). Uma por comentário.

| Coluna | Tipo | Nulo | Chave |
|---|---|---|---|
| `id` | INTEGER | não | PK |
| `comentario_id` | INTEGER | não | FK → comentarios.id |
| `categoria` | VARCHAR(32) | não |  |
| `analisado_em` | UtcDateTime | não |  |

### `derivatives`

Arquivo derivado do item: corte, 9:16, legendado, thumbnail ou capa.

| Coluna | Tipo | Nulo | Chave |
|---|---|---|---|
| `id` | INTEGER | não | PK |
| `item_id` | INTEGER | não | FK → items.id |
| `kind` | VARCHAR(32) | não |  |
| `path` | VARCHAR(1024) | não |  |
| `params` | JSON | sim |  |
| `created_at` | UtcDateTime | não |  |

### `item_metadata`

Metadados de SEO de um item para uma rede (RF-04). Chamada `item_metadata` na tabela porque `metadata` é atributo reservado do SQLAlchemy.

| Coluna | Tipo | Nulo | Chave |
|---|---|---|---|
| `id` | INTEGER | não | PK |
| `item_id` | INTEGER | não | FK → items.id |
| `network` | VARCHAR(32) | não |  |
| `title` | TEXT | não |  |
| `description` | TEXT | não |  |
| `hashtags` | JSON | não |  |
| `tags` | JSON | não |  |
| `adjusted` | BOOLEAN | não |  |
| `manual` | BOOLEAN | não |  |
| `created_at` | UtcDateTime | não |  |

### `jobs`

Job da fila persistida em SQLite (RF-02, RN-06). `item_id` fica nulo no job de importação, que nasce antes de existir item (F2-1-T03). `payload` guarda a entrada do job (por exemplo, os caminhos a importar).

| Coluna | Tipo | Nulo | Chave |
|---|---|---|---|
| `id` | INTEGER | não | PK |
| `item_id` | INTEGER | sim | FK → items.id |
| `kind` | VARCHAR(32) | não |  |
| `state` | VARCHAR(32) | não |  |
| `payload` | JSON | sim |  |
| `result` | JSON | sim |  |
| `progress` | INTEGER | não |  |
| `attempts` | INTEGER | não |  |
| `next_run_at` | UtcDateTime | sim |  |
| `error` | TEXT | sim |  |
| `created_at` | UtcDateTime | não |  |
| `updated_at` | UtcDateTime | não |  |

### `transcripts`

Transcrição de um item, com segmentos e palavras (RF-03).

| Coluna | Tipo | Nulo | Chave |
|---|---|---|---|
| `id` | INTEGER | não | PK |
| `item_id` | INTEGER | não | FK → items.id |
| `language` | VARCHAR(16) | não |  |
| `text` | TEXT | não |  |
| `segments` | JSON | não |  |
| `created_at` | UtcDateTime | não |  |

### `publications`

Publicação agendada de um item numa conta (RF-08 a RF-10).

| Coluna | Tipo | Nulo | Chave |
|---|---|---|---|
| `id` | INTEGER | não | PK |
| `item_id` | INTEGER | não | FK → items.id |
| `account_id` | INTEGER | não | FK → accounts.id |
| `derivative_id` | INTEGER | sim | FK → derivatives.id |
| `metadata_id` | INTEGER | sim | FK → item_metadata.id |
| `network` | VARCHAR(32) | não |  |
| `scheduled_for` | UtcDateTime | sim |  |
| `state` | VARCHAR(32) | não |  |
| `external_id` | VARCHAR(255) | sim |  |
| `url` | TEXT | sim |  |
| `upload_url` | TEXT | sim |  |
| `previous_upload_url` | TEXT | sim |  |
| `upload_size` | INTEGER | sim |  |
| `upload_public_at` | UtcDateTime | sim |  |
| `upload_visibility` | VARCHAR(16) | sim |  |
| `stale_visibility` | VARCHAR(16) | sim |  |
| `upload_text_hash` | VARCHAR(64) | sim |  |
| `stale_text` | BOOLEAN | sim |  |
| `created_at` | UtcDateTime | não |  |
| `updated_at` | UtcDateTime | não |  |

### `calendar_links`

Vínculo 1:1 entre um compromisso ou uma publicação e um evento do Google Agenda (RF-31). Exatamente um dos dois alvos é preenchido. `remote_etag` é a versão remota usada para resolver conflito pela edição mais recente (RN-19).

| Coluna | Tipo | Nulo | Chave |
|---|---|---|---|
| `id` | INTEGER | não | PK |
| `appointment_id` | INTEGER | sim | FK → appointments.id |
| `publication_id` | INTEGER | sim | FK → publications.id |
| `google_event_id` | VARCHAR(255) | não |  |
| `remote_etag` | VARCHAR(255) | sim |  |
| `synced_at` | UtcDateTime | sim |  |

### `metricas_publicacao`

Métricas de uma publicação num período, com a data da coleta (RF-26).

| Coluna | Tipo | Nulo | Chave |
|---|---|---|---|
| `id` | INTEGER | não | PK |
| `publication_id` | INTEGER | não | FK → publications.id |
| `inicio` | DATE | não |  |
| `fim` | DATE | não |  |
| `coletado_em` | UtcDateTime | não |  |
| `valores` | JSON | não |  |

### `publication_attempts`

Tentativa de envio de uma publicação (log de RF-14).

| Coluna | Tipo | Nulo | Chave |
|---|---|---|---|
| `id` | INTEGER | não | PK |
| `publication_id` | INTEGER | não | FK → publications.id |
| `started_at` | UtcDateTime | não |  |
| `finished_at` | UtcDateTime | sim |  |
| `result` | VARCHAR(32) | não |  |
| `error_code` | VARCHAR(64) | sim |  |
| `error_message` | TEXT | sim |  |

## Migrações

Alembic, em `engine/migrations/versions/`. O app copia o banco para `backups/` antes de migrar.

| Arquivo | O que faz |
|---|---|
| `0001_esquema_inicial.py` | Esquema inicial: tabela `meta` (metadados da instalação). |
| `0002_modelos_dados.py` | Modelos de dados: itens, transcrição, derivados, metadados, contas, publicações, tentativas, jobs, configurações, horários de pico e regras de cross-posting (EF seção 10). |
| `0003_jobs_importacao.py` | Jobs de importação: `jobs.item_id` opcional e `jobs.payload` (F2-1-T03). |
| `0004_resultado_e_avisos.py` | Resultado dos jobs e avisos dos itens (F2-2-T01). |
| `0005_sessao_upload.py` | Sessão de upload retomável guardada na publicação (F2-3-T03, RF-27). |
| `0006_aprovacao_do_item.py` | Aprovação do item na revisão (F2-4-T03b, RF-05, RN-03). |
| `0007_etapas_do_item.py` | Escolha de etapas de edição por vídeo (F4-T06, RF-22). |
| `0008_metricas_publicacao.py` | Métricas de publicação por coleta (F5-T05b, RF-26). |
| `0009_sugestoes_pico.py` | Sugestões de horário de pico a partir das métricas (F5-T07, RF-28). |
| `0010_compromissos_e_vinculos.py` | Compromissos e vínculos com o Google Agenda (F6-1-T02, RF-30, RF-31). |
| `0011_lembrete_do_compromisso.py` | Marca de disparo do lembrete do compromisso (F6-1-T03, RF-30). |
| `0012_comentarios.py` | Comentários dos vídeos do canal, sem dados do autor (F6-2-T02, RF-32, RN-18). |
| `0013_analise_de_comentarios.py` | Classificação dos comentários e temas do canal (F6-2-T03, RF-33). |
| `0014_sessao_anterior.py` | Sessão de upload anterior a um reagendamento (R7-1). |
| `0015_tamanho_da_sessao.py` | Tamanho do arquivo da sessão de upload (R8-1). |
| `0016_horario_publico_da_sessao.py` | Horário público da sessão de upload (R10-16). |
| `0017_visibilidade_da_sessao.py` | Visibilidade da sessão de upload (R11-1). |
| `0018_visibilidade_antiga.py` | Visibilidade antiga do vídeo recuperado (R12-4). |
| `0019_texto_antigo.py` | Texto antigo do vídeo recuperado (R12-36). |
| `0020_texto_manual.py` | Texto escrito à mão vence o LLM (R12-43). |
