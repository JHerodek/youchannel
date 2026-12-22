# Integrações — registro das APIs oficiais

Registro do que a documentação oficial de cada rede e de cada API diz, com fonte e trecho, para as tarefas de implementação. Quando a doc contradiz a EF, a tarefa para e pede `/especificar mudanca` (EF prevalece até a mudança).

Data da última conferência: 2026-12-16 (Instagram e TikTok, F3-1-T01).

## Como ler

- **Fonte:** endereço oficial consultado.
- **Conferido:** `trecho` = o texto foi lido por ferramenta de busca que resume a página; o trecho citado deve ser conferido na página antes de depender dele em produção. `leitura` = a página foi lida inteira.
- **Não encontrado:** a informação não está na página consultada. Não é preenchida por suposição (EF-Q06: sem fonte, bloquear a rede ou o campo).

---

## YouTube Data API v3

### Limites de metadados (EF-Q06, RN-04)

| Campo | Limite | Fonte | Conferido |
|---|---|---|---|
| `snippet.title` | 100 caracteres; UTF-8, sem `<` e `>` | https://developers.google.com/youtube/v3/docs/videos | trecho |
| `snippet.description` | 5.000 caracteres; UTF-8, sem `<` e `>` | https://developers.google.com/youtube/v3/docs/videos | trecho |
| `snippet.tags[]` | Total de 500 caracteres, verificado antes da filtragem. Tags acima de 100 caracteres e tags de um caractere ASCII ou Latin-1 são descartadas sem erro; duplicadas também. O separador de espaço entre tags conta no total, e tags com espaço contam 2 caracteres a mais (aspas). | https://developers.google.com/youtube/v3/docs/videos | trecho |
| Hashtags (quantidade) | **Não encontrado** nas páginas consultadas. RN-04 pede limite de hashtags; sem fonte, a regra fica bloqueada (EF-Q06) até a doc ser localizada. | — | não encontrado |

### Cota (EF-Q08)

| Item | Valor | Fonte | Conferido |
|---|---|---|---|
| Cota padrão do projeto | 10.000 unidades por dia para os demais endpoints | https://developers.google.com/youtube/v3/guides/quota_and_compliance_audits | trecho |
| `videos.insert` | Usa o bucket próprio de uploads: 1 unidade por chamada, com padrão de 100 uploads por dia e 100 por minuto por projeto | https://developers.google.com/youtube/v3/docs/videos/insert | trecho |
| Custo de `thumbnails.set` | 50 unidades (linha `thumbnails` / `set` da tabela de custos) | https://developers.google.com/youtube/v3/determine_quota_cost | trecho (F4-T05, consulta de páginas; ver EF-Q40) |

### Hashtags no YouTube (EF-Q38, RN-04)

Fonte: https://support.google.com/youtube/answer/6390658

- Limite: 60 hashtags por vídeo ou playlist. Acima disso, o YouTube ignora cada hashtag do conteúdo ("If a video or playlist has more than 60 hashtags, we'll ignore each hashtag on that content").
- Até três hashtags da descrição aparecem acima do título.
- Conferido em F4-T05 por consulta da página (trecho, não lido na íntegra pelo executor). Não há ajuste de quantidade no código ainda: a validação de hashtags por rede continua como pendência do editor de metadados.

### Agendamento: `status.publishAt` (EF-Q08, RN-07)

Fonte: https://developers.google.com/youtube/v3/docs/videos (`status.publishAt`).

- Formato: data e hora em ISO 8601.
- Só pode ser definido se `status.privacyStatus` for `private` e o vídeo nunca tiver sido publicado.
- Ao usar `videos.update` para definir `status.publishAt`, é preciso enviar também `status.privacyStatus` como `private`, mesmo que o vídeo já esteja privado.
- Agendar um horário no passado publica o vídeo imediatamente.

**Consequência para F2-3-T03:** o agendamento nativo do YouTube exige o vídeo em `private` no envio. Quando o agendamento nativo for usado, o adaptador envia o vídeo como privado com `publishAt` e o torna público no horário. Quando não for usado, o despacho do motor (F2-3-T04) publica no horário, sem `publishAt`. Decisão FC2-T12: o agendamento nativo só é usado com a visibilidade configurada `public`; com `unlisted` ou `private` o motor publica no horário, sem `publishAt`, com a visibilidade configurada.

### Visibilidade de projetos não verificados (EF-Q08)

- **Regra de 28/07/2020:** vídeos enviados por `videos.insert` de projetos de API não verificados criados após 28/07/2020 ficavam restritos a visualização privada até a auditoria.
- **Revogação em 02/11/2026:** o histórico de revisões da API informa que esses vídeos "are no longer restricted to private viewing mode" e que a mudança "reverses the policy announced on July 28, 2020". Projetos não verificados podem publicar vídeos públicos ou não listados dentro da cota padrão, sem auditoria.
- Fontes: https://developers.google.com/youtube/v3/revision_history ; https://developers.google.com/youtube/v3/guides/quota_and_compliance_audits
- Conferido: `trecho`, lido na página do histórico de revisões em 2026-12-16 (EF v1.3): "November 2, 2026 Videos uploaded through the videos.insert method from unverified API projects are no longer restricted to private viewing mode. This change reverses the policy announced on July 28, 2020 […]. If you don't specify a value for the status.privacyStatus property in a videos.insert request, the uploaded video's privacy status defaults to public."
- **Consequência para o adaptador:** enviar `status.privacyStatus` sempre explícito, para não publicar como público por padrão.
- **Efeito no checklist:** `docs/APROVACOES-REDES.md` ("Consequência") atualizado na EF v1.3.

### Thumbnail (`thumbnails.set`, EF-Q08, RF-20)

Fonte: https://developers.google.com/youtube/v3/docs/thumbnails/set

- Envia uma capa personalizada para o vídeo, inclusive Shorts.
- Escopos aceitos (um deles): `youtube`, `youtubepartner`, `youtube.force-ssl`, `youtube.upload`.
- Tipos aceitos: `image/jpeg` e `image/png`.
- Tamanho: máximo de 50 MiB; mínimo de 4 bytes. Acima de 50 MiB, HTTP 413 `uploadTooLarge`. Para vídeos da categoria "Movies", o limite é de 2 MiB (HTTP 400 `invalidImage`).
- Corpo da requisição vazio; o binário vai para a URI de `/upload`.
- `onBehalfOfContentOwner` é exclusivo de parceiros de conteúdo (CMS). O YouChannel não é parceiro de conteúdo, então não usa esse parâmetro.
- Para Shorts, chamar só depois de `processingDetails.processingStatus` = `succeeded`; antes disso a capa pode não ser aplicada.

### Upload retomável (EF-Q08, RF-08, RF-27)

Fontes: https://developers.google.com/youtube/v3/guides/using_resumable_upload_protocol ; https://developers.google.com/youtube/v3/guides/uploading_a_video

- Retomada: a rede responde HTTP `308` (`Resume Incomplete`); o cabeçalho `Range` informa quantos bytes já foram recebidos.
- Consulta de estado: PUT vazio na URL de upload com `Content-Range: bytes */TAMANHO`.
- Retomada: novo PUT na mesma URL de upload, a partir do byte confirmado.
- **Não encontrado:** a doc não diz que o upload retomável é o padrão. Ela o apresenta como opção ("You can upload videos more reliably by using the resumable upload protocol"). O adaptador deve pedir `uploadType=resumable` explicitamente.
- O guia de Python da doc usa pedaços de múltiplos de 256 KB em conexões instáveis.

---

## Google OAuth para app instalado (EF-Q08, RF-07, RN-08)

Fonte: https://developers.google.com/identity/protocols/oauth2/native-app

- Apps de desktop (Windows, macOS e Linux) são recomendados com redirecionamento por loopback em `127.0.0.1`, em porta aleatória livre.
- PKCE é obrigatório: "Always use PKCE" ; `code_challenge` = SHA-256 do `code_verifier`, codificado em Base64URL sem preenchimento (método S256).
- Apps de desktop são clientes públicos. Na troca de código por token, `client_secret` aparece como **opcional**; a doc não diz que ele é obrigatório. Mesmo assim, RN-08 vale: se o segredo for usado, fica só em variável de ambiente, nunca no SQLite nem em log.

---

## Pendências desta conferência

1. Hashtags: quantidade máxima por publicação do YouTube não encontrada. Bloqueia o ajuste automático de hashtags (F2-2-T05) até achar a fonte.
2. Custo de quota de `thumbnails.set` não encontrado.
3. Texto exato da revogação de 02/11/2026 e dos limites de tags: conferir na página antes de implementar (`trecho`).
4. Checklist `docs/APROVACOES-REDES.md`: atualizar a parte de visibilidade do YouTube (fora do escopo desta tarefa).

---

## Instagram (Content Publishing API)

Fonte principal: https://developers.facebook.com/docs/instagram-platform/content-publishing (lida em 2026-12-16; a página de container e a de limite de publicação são seções do mesmo conjunto de documentação, URLs exatas não registradas).
Referência de campos: página "IG User > Media" do Instagram Graph API (URL exata não registrada na sessão; conferir no portal da Meta antes de citar).

### Limites de metadados (EF-Q06, RN-04)

| Campo | Limite | Fonte | Conferido |
|---|---|---|---|
| `caption` | 2.200 caracteres, 30 hashtags e 20 menções `@` por legenda | página "IG User > Media" (ver nota acima) | leitura |
| Hashtags (quantidade) | Coberta pelo limite de 30 da legenda acima | página "IG User > Media" | leitura |
| Título | Não existe campo de título para Reels/vídeo na página lida | página "IG User > Media" | leitura |

### Agendamento nativo (EF-Q05, RN-07)

- **Resultado: não encontrado.** A página de Content Publishing e a referência de `ig-user/media` não descrevem parâmetro de data futura para publicação. A página só recomenda que o app ofereça agendamento próprio: "We recommend that your app also enforce the publishing rate limit, especially if your app allows app users to schedule posts to be published in the future."
- Tratamento (padrão da EF-Q05): "Não". O motor publica no horário pelo despacho próprio (RN-07, tolerância de 2 h). Nenhum envio antecipado.

### Cota de publicação (EF-Q06, RN-06)

- **Conflito na própria documentação, a confirmar antes da Fase 3-2:**
  - Página de Content Publishing: "Instagram accounts are limited to 100 API-published posts within a 24-hour moving period. Carousels count as a single post." Aplica-se a `POST /<IG_ID>/media_publish`.
  - Mesma página, seção de carrossel: "Accounts are limited to 50 published posts within a 24-hour period."
- Consulta de uso: `GET /<IG_ID>/content_publishing_limit` (campos `quota_usage` e `quota_duration`; a página indica `quota_duration` atual de 50).
- Ação: o adaptador consulta `content_publishing_limit` antes de publicar e não usa o número fixo da doc. A decisão de qual número usar como teto fixo fica para F3-2 (pergunta pela caixa de perguntas, se o conflito persistir).

### Upload de arquivo local (EF-Q19, RN-01)

- Suportado pelo upload retomável: `POST https://graph.facebook.com/<IG_USER_ID>/media?upload_type=resumable` cria o container; depois o binário vai para `rupload.facebook.com`.
- Trecho do guia "Upload Video to Meta Servers": "`rupload.facebook.com` – Upload the video to Meta servers" (URL exata não registrada na sessão). O guia diz que o upload retomável serve a arquivo local "and publicly hosted content" e exige "Facebook Login for Business".
- Trecho do envio por arquivo local: `curl -H "Authorization: OAuth <ACCESS_TOKEN>" -H "offset: 0" -H "file_size: ..." --data-binary "@<FILE>"` em `POST https://rupload.facebook.com/ig-api-upload/<API_VERSION>/<IG_MEDIA_CONTAINER_ID>`.
- Pela alternativa `file_url`, a página diz que a mídia "must be hosted on a publicly accessible server". Isso viola RN-01 (vídeo nunca sai da máquina). **Decisão: usar só o upload retomável por arquivo local.**
- Status do container (`status_code`): `EXPIRED` ("not published within 24 hours"), `ERROR`, `FINISHED`, `IN_PROGRESS`. Fonte: https://developers.facebook.com/docs/instagram-platform/content-publishing (seção de container).

### Redirect URI (EF-Q19, RN-15)

- A página "Login Security" do Facebook Login (URL exata não registrada na sessão) diz: "The full URI must be an exact match, including all parameters, with the exception of the optional state parameter". As URIs precisam estar cadastradas nas configurações do app.
- "Use HTTPS": a página diz que apps deveriam usar HTTPS e que "On October 6, 2018, all apps will be required to use HTTPS." Não encontrei frase que proíba explicitamente `http://` no redirect. **Não confirmado como regra** para redirect; o callback em HTTPS (RN-15) atende de qualquer forma.

---

## TikTok (Content Posting API e Login Kit)

Fontes (endereços `/doc/...` redirecionam para `/docs/en/...`, canônicos): https://developers.tiktok.com/doc/content-posting-api-reference-direct-post (`/docs/en/content-posting-api-reference-direct-post`) ; https://developers.tiktok.com/doc/content-sharing-guidelines (`/docs/en/content-sharing-guidelines`) ; https://developers.tiktok.com/doc/login-kit-desktop (`/docs/en/login-kit-desktop`) ; https://developers.tiktok.com/doc/oauth-user-access-token-management

### Limites de metadados (EF-Q06, RN-04)

| Campo | Limite | Fonte | Conferido |
|---|---|---|---|
| `post_info.title` (legenda) | "Maximum: 2,200 UTF-16 runes." Hashtags (`#`) e menções (`@`) são reconhecidas quando separadas por espaço ou quebra de linha. | https://developers.tiktok.com/doc/content-posting-api-reference-direct-post | leitura |
| Hashtags (quantidade) | **Não encontrado** na página. Sem fonte: a regra fica bloqueada para TikTok (EF-Q06) até achar a fonte. | — | não encontrado |

### Agendamento nativo (EF-Q05, RN-07)

- **Resultado: não encontrado.** A página Direct Post não tem parâmetro de data de publicação. Tratamento (padrão da EF-Q05): "Não". O motor publica no horário (RN-07).

### Upload de arquivo local (EF-Q19, RN-01)

- `post_info` + `source_info.source`: `PULL_FROM_URL` (TikTok baixa de `video_url`) ou `FILE_UPLOAD`.
- Trecho de `FILE_UPLOAD`: `upload_url` "Returned only when source is FILE_UPLOAD. Valid for 1 hour after it's issued, so the upload must finish in that time." O envio é feito em partes (`chunk_size`, `total_chunk_count`).
- `PULL_FROM_URL` exigiria URL pública do vídeo: **violaria RN-01. Decisão: usar só `FILE_UPLOAD`.**
- Acompanhamento: `publish_id` (máximo 64 caracteres) via endpoint "Get Post Status": "Pass it to Get Post Status to track the post."

### Cliente não auditado (EF-Q07, RN-12)

Fonte: https://developers.tiktok.com/doc/content-sharing-guidelines
- Limite de usuários: "Unaudited API Clients can allow up to 5 users to post in a 24 hour window. All user accounts using the API client to post must be set to private at the time of posting."
- Visibilidade: "Unaudited API Clients can only post contents in SELF_ONLY viewership. To make the contents publicly viewable later on, the account owner must first..."
- **Efeito:** antes da auditoria, o TikTok só recebe publicação privada (`SELF_ONLY`) e no máximo 5 contas por janela de 24 h. Isso precisa aparecer na tela Contas (checklist de aprovações).
- Limite de postagens por criador: a página cita um teto, mas o número não foi confirmado nesta leitura. Não usar valor sem conferir.

### Troca de código e segredo (EF-Q07, RN-08)

- Login Kit desktop (https://developers.tiktok.com/doc/login-kit-desktop): o app desktop cadastra redirect `localhost` ou `127.0.0.1` com porta; o app obtém `Client key` e `Client secret`. A autorização usa PKCE (`code_challenge_method=S256`).
- Página de tokens (https://developers.tiktok.com/doc/oauth-user-access-token-management): "Call the token endpoints from your server, not from client-side code. Each request includes your client secret, which must never be exposed to users."
- **Conclusão:** a troca do código exige `client_secret` nas chamadas ao endpoint de token. Pela regra da EF-Q07 ("Com segredo → callback"), **o TikTok usa o serviço de callback (F3-1-T02)**, não loopback. O segredo fica só no serviço (variável de ambiente), nunca no app nem no SQLite.
- Validade: access token de 2 h (`expires_in`); refresh token de 180 dias (`refresh_expires_in`). "A refresh request will return a different refresh_token from the one you sent. Replace your stored refresh token with the returned value every time you refresh."

---

## Resumo para as tarefas seguintes

| Item | Resultado | Tarefa afetada |
|---|---|---|
| Agendamento nativo (Instagram, TikTok) | Não encontrado: usar RN-07 | F3-2 |
| Título/legenda Instagram | 2.200 caracteres, 30 hashtags, 20 menções | F3-2, F2-2-T05 |
| Legenda TikTok | 2.200 UTF-16 runes | F3-2, F2-2-T05 |
| Hashtags TikTok e YouTube | Não encontrado | F2-2-T05 (bloqueado para essas redes) |
| Cota Instagram | Conflito 100 × 50 por 24 h; consultar `content_publishing_limit` | F3-2 |
| Upload Instagram e TikTok | Arquivo local (`rupload` e `FILE_UPLOAD`); URL pública fora | F3-2 |
| Troca de código TikTok | Exige `client_secret` → callback | F3-1-T02, F3-1-T04 |
| Redirect HTTPS da Meta | Não confirmado como regra explícita | F3-1-T02 (usa HTTPS de qualquer forma) |
| Cliente não auditado TikTok | 5 contas por 24 h; só `SELF_ONLY` | tela Contas, F3-3 |
| Facebook (Página): endpoint e permissões | `POST /{page-id}/videos`; `pages_show_list`, `pages_read_engagement`, `pages_manage_posts` | F5-T03 |
| Facebook: App Review e limite de tamanho/duração | Não encontrado nas páginas lidas | F5-T03 (verificar antes de depender) |
| LinkedIn: escopo e fluxo de vídeo | `w_member_social` (perfil) ou `w_organization_social` (página); Videos API `initializeUpload` / `finalizeUpload` | F5-T04 |
| LinkedIn: limite de tamanho e duração | Conflito: 5 GB (Videos API) × 500 MB (especificação de anúncios); duração 3 s a 30 min | F5-T04 (decidir antes de codar) |
| LinkedIn: agendamento nativo e aprovação de parceiro | Não encontrado nas páginas lidas | F5-T04 (RN-07 e RN-12) |
| Kwai: publicação de vídeo (EF-Q09) | API oficial existe: `POST /openapi/photo/publish`, escopo `user_video_publish`. Aprovação do escopo, limites e agendamento não encontrados | Mudança de RF-25 pendente (ver Kwai) |

---

## Meta: OAuth e identidade (F3-1-T03)

Fontes: https://developers.facebook.com/docs/facebook-login/guides/advanced/manual-flow ; https://developers.facebook.com/docs/graph-api/overview (lidas em 2026-12-16).

- **Autorização:** `https://www.facebook.com/v27.0/dialog/oauth?client_id={app-id}&redirect_uri={redirect-uri}&…`. Trecho do guia: "GET https://graph.facebook.com/v27.0/oauth/access_token?client_id={app-id}&redirect_uri={redirect-uri}&client_secret={app-secret}&code={code-parameter}" (troca de código, feita pelo Worker, F3-1-T02).
- **Escopos:** "A comma or space separated list of Permissions". O app usa vírgula.
- **Identidade:** "you could retrieve a User's name and ID by using: curl -i -X GET \"https://graph.facebook.com/me?access_token=ACCESS-TOKEN\"" (página Graph API overview). Campos `id` e `name` na referência de usuário (`https://developers.facebook.com/docs/graph-api/reference/user`).
- **Não confirmado nesta leitura:** o alias `/me` está no overview; o app usa `https://graph.facebook.com/v27.0/me?fields=id,name` e passa o token em `access_token`. A conta profissional do Instagram fica para F3-2.

## Meta: token de longa duração (F3-1-T05, EF-Q44)

Fonte: https://developers.facebook.com/docs/facebook-login/guides/access-tokens/get-long-lived ("Long-lived access tokens - Facebook Login"), conferida em 2026-12-22 (EF v1.6).

- **Troca:** "Query the `GET oauth/access_token` endpoint." Parâmetros do exemplo: `grant_type=fb_exchange_token`, `client_id`, `client_secret` e `fb_exchange_token` (o token de curta duração). O Worker faz a troca na mesma chamada do callback (RN-15), logo após a troca do código.
- **Validade:** "A long-lived token generally lasts about 60 days." O app grava `expires_in` no cofre como `expiresAt`.
- **Renovação:** o app não renova por conta própria. A página diz que, para apps de celular, "These tokens are refreshed once per day, when the person using your app makes a request to Facebook's servers", e para os SDKs, renovação automática se a pessoa usou o app nos últimos 90 dias. Essas regras são do SDK e do app nativo; o app do YouChannel não usa SDK, então não conta com renovação automática.
- **Novo consentimento:** "If the token has expired, your app must send the user through the login flow again to regenerate a new short-lived access token." e "You can not use an expired token to request a long-lived token." Logo, quando vence, a conta vai a `expirado` e o usuário reconecta (FL-02). Não há troca a partir de token vencido.
- **Conclusão para a RN-15:** a documentação não contradiz a RN-15 v1.6 (a troca usa o segredo do app, feita no Worker, sem gravação). Nenhuma mudança de requisito.

## TikTok: OAuth, renovação e identidade (F3-1-T04)

Fatos verificados na documentação do TikTok (Login Kit e Content Posting API):

- **Autorização:** `https://www.tiktok.com/v2/auth/authorize/` com `client_key`, `scope` (separado por vírgula), `response_type=code`, `redirect_uri` e `state`. Escopos usados: `user.info.basic` e `video.publish` (Direct Post).
- **Troca do código:** `POST https://open.tiktokapis.com/v2/oauth/token/`, corpo `application/x-www-form-urlencoded` com `client_key`, `client_secret`, `code`, `grant_type=authorization_code` e `redirect_uri`. O `client_secret` é exigido, por isso a troca roda no Worker (RN-15).
- **Renovação:** mesmo endpoint, com `grant_type=refresh_token`, `refresh_token` e `client_secret`.
- **Validade:** access token de 2 horas (`expires_in`); refresh token de 180 dias (`refresh_expires_in`).
- **Rotação:** cada renovação devolve um novo refresh token, e o anterior deixa de valer. O app guarda o par novo no cofre; duas renovações simultâneas com o mesmo refresh token fariam a segunda falhar, por isso o app renova uma vez por vez.
- **Resposta do token:** `access_token`, `refresh_token`, `expires_in`, `refresh_expires_in`, `open_id`, `scope`.
- **Identidade:** o `open_id` da resposta é o ID externo da conta. O endpoint de dados do usuário (nome de exibição) **não foi confirmado** na documentação lida (as páginas consultadas responderam 404); por isso a conta recebe o nome genérico "Conta TikTok" até a confirmação.

Rota do Worker (F3-1-T04, decisão registrada na seção 12 do plano):

- `GET /callback/tiktok`: troca o código e devolve ao loopback, como no Meta.
- `POST /refresh/tiktok`: formulário com `refresh_token`; responde o novo par em JSON com `Cache-Control: no-store`. Não grava nada. Refresh token recusado (`invalid_grant`) vira 401; falha de rede ou outra falha de troca vira 502. Ambos sem detalhe. O app só marca a conexão como expirada no 401.

Limite do cliente não auditado (EF-Q07, RN-12): até 5 usuários por 24 h e só visibilidade `SELF_ONLY`. Isso afeta a publicação (F3-2-T02), não a conexão.

## TikTok: implementação e verificação (F3-2-T02)

Leitura em 2026-12-16 pelo WebFetch (resumo das páginas, não cópia literal):

- Init: `POST https://open.tiktokapis.com/v2/post/publish/video/init/` com `post_info` (`title`, `privacy_level`) e `source_info` (`source`, `video_size`, `chunk_size`, `total_chunk_count`). Resposta: `data.publish_id`, `data.upload_url` (válida por 1 h).
- `privacy_level`: `PUBLIC_TO_EVERYONE`, `MUTUAL_FOLLOW_FRIENDS`, `FOLLOWER_OF_CREATOR`, `SELF_ONLY`. O valor deve estar entre as opções de "Query Creator Info" (não consultado ainda).
- Envio: `PUT` em `upload_url` com `Content-Type: video/mp4`, `Content-Length` e `Content-Range: bytes a-b/total`. Partes intermediárias: 206; última: 201. Partes de no mínimo 5 MB; a última absorve o resto. Vídeo menor que 5 MB: uma parte só.
- Erros citados: `unaudited_client_can_only_post_to_private_accounts` (403), `reached_active_user_cap` (403), `spam_risk_too_many_posts` (403), `spam_risk_user_banned_from_posting` (403), `privacy_level_option_mismatch` (403), `invalid_param` (400), `access_token_invalid` (401), `scope_not_authorized` (401), `rate_limit_exceeded` (429).
- Limite: 6 requisições por minuto por token de usuário.
- Página "Content Sharing Guidelines": cliente não auditado só publica `SELF_ONLY`, até 5 usuários em 24 h; a página não dá código de erro próprio; cerca de 15 publicações por criador por dia, sem número oficial fixo.

**Não confirmado:** a página de consulta de estado (`content-posting-api-reference-get-post-status`) respondeu 404 nos dois endereços. O adaptador usa `POST /v2/post/publish/status/fetch/` com `publish_id`, e os valores `PROCESSING_UPLOAD`, `PUBLISH_COMPLETE` e `FAILED` vêm do conhecimento do executor. Conferir antes de qualquer teste com conta real.


## Horários de pico (F3-3-T01, RF-11, RN-16)

Padrões de `engine/src/youchannel_engine/scheduler/peaks.py`. Cada valor vem de um trecho citado da fonte, conferido em 2026-12-16. Janelas são [início, fim) em horas locais; a sugestão usa o início da janela.

| Rede | Janela padrão | Fonte e trecho citado |
|---|---|---|
| Instagram | seg 14h–16h; ter 13h–19h; qua 12h–21h; qui 12h–14h | Sprout Social, [Best times to post on Instagram](https://sproutsocial.com/insights/best-times-to-post-on-instagram/), dados de 27/11/2025 a 27/02/2026: "The best times to post on Instagram are Mondays 2–4 p.m., Tuesdays 1–7 p.m., Wednesdays 12–9 p.m. and Thursdays 12–2 p.m." |
| TikTok | ter, qua e qui 14h–18h | Sprout Social, [Best times to post on TikTok](https://sproutsocial.com/insights/best-times-to-post-on-tiktok/), mesmo período: "The overall best times to post on TikTok are Tuesdays through Thursdays between 2 p.m. and 6 p.m. Local Time." |
| YouTube | dom 10h–11h (vídeo longo) | Buffer, [The Best Time to Post on YouTube](https://buffer.com/resources/best-time-to-post-on-youtube/), publicado em 24/07/2026, mediana de engajamento de 1,8 milhão de vídeos: "The best time to post long-form videos on YouTube is Sunday at 10 a.m." |

Observações:
- A Sprout Social não traz horário para o YouTube. Buffer 2025 e Iconosquare 2026 dão resultados diferentes; a escolha da Buffer 2026 foi do usuário (F3-3-T01, decisão de 2026-12-16).
- Os estudos medem engajamento, não alcance, e não se aplicam a todo público. A tabela é um ponto de partida, editável pelo usuário.
- Shorts (sexta 16h–19h, segundo a mesma Buffer) não entra no padrão: o padrão é por rede, e o vídeo longo é o formato da fase.

---

## Facebook (Páginas) e LinkedIn: publicação de vídeo (F5-T01, EF-Q15, RF-23, RF-24)

- **Data da conferência:** 2026-12-16.
- **Conferido:** `trecho` para todos os itens abaixo: as páginas foram lidas por ferramenta que resume o conteúdo; cada trecho deve ser conferido na página antes de virar código de produção.
- **Origem:** EF-Q15 pede o que a documentação diz antes de F5-T03 (Facebook) e F5-T04 (LinkedIn).

### Facebook (Página): publicação de vídeo

Fontes:
- Guia de publicação: https://developers.facebook.com/documentation/video-api/guides/publishing
- Referência Page Videos (Graph API): https://developers.facebook.com/docs/graph-api/reference/page/videos
- Referência geral do Video API: https://developers.facebook.com/documentation/video-api/reference

| Item | Resultado | Trecho citado (em inglês, como na fonte) |
|---|---|---|
| Endpoint | `POST /{page-id}/videos` (referência em v27.0) | Guia de publicação: exemplo `POST https://graph-video.facebook.com/v27.0/<PAGE_ID>/videos` com `access_token`, `title`, `description` e `fbuploader_video_file_chunk` |
| Permissões | `pages_show_list`, `pages_read_engagement`, `pages_manage_posts` | Guia de publicação (também citadas na referência Page Videos) |
| Token | Token de Página obtido por quem pode executar a tarefa de criar conteúdo na Página | "A Page access token requested by a person who can perform the CREATE_CONTENT task on the Page." |
| Upload do arquivo | Resumable Upload API: início em `POST /<APP_ID>/uploads`, envio em `POST /upload:<UPLOAD_SESSION_ID>`; a resposta traz um identificador `h` usado na publicação; esse passo exige token de usuário | Guia de publicação |
| Agendamento | Suportado pela referência Page Videos: `published` (padrão `true`) e `scheduled_publish_time` | "Time when the page post about this video should go live, this should be between 10 mins and 6 months from the time of publishing the video." |
| Formatos | Aspect ratio citado: 9x16 e 16x9 | Referência do Video API: "Aspect Ratio: 9x16, 16x9" |
| App Review / Advanced Access | Não encontrado nas páginas lidas | — |
| Tamanho máximo e duração | Não encontrado nas páginas lidas | — |

Pendências do Facebook:
- `publish_video` aparece em material antigo, mas não foi encontrada nas páginas lidas; não usar sem confirmar.
- Falta ler a visão geral do Video API (https://developers.facebook.com/documentation/video-api/overview) e a página de Reels (https://developers.facebook.com/documentation/video-api/guides/reels-publishing) para limites e App Review.
- Combinação `published=false` com `scheduled_publish_time` não aparece em exemplo explícito; confirmar em teste de contrato na F5-T03.

### LinkedIn: publicação de vídeo (Videos API)

Fonte principal: https://learn.microsoft.com/en-us/linkedin/marketing/community-management/shares/videos-api
Fonte secundária (API antiga, substituída): https://learn.microsoft.com/en-us/linkedin/marketing/community-management/shares/vector-asset-api

| Item | Resultado | Trecho citado (em inglês, como na fonte) |
|---|---|---|
| Fluxo | 1) `POST https://api.linkedin.com/rest/videos?action=initializeUpload`; 2) dividir o arquivo em partes de 4 MB; 3) `PUT` de cada parte na `uploadUrl`; 4) `POST https://api.linkedin.com/rest/videos?action=finalizeUpload` com `uploadToken` e `uploadedPartIds` (ETags, na mesma ordem) | "Split the file into 4 MB each (split -b 4194303)." |
| Headers obrigatórios | `Linkedin-Version: {YYYYMM}` e `X-Restli-Protocol-Version: 2.0.0` | "Linkedin-Version: {Version in YYYYMM format}" |
| Dono do vídeo | `owner` é `urn:li:person:<id>` ou `urn:li:organization:<id>` (obrigatório) | Campo `owner` da Videos API |
| Escopo: perfil | `w_member_social` | "Post, comment, and like posts on behalf of authenticated member" |
| Escopo: página | `w_organization_social`, restrito a administrador da empresa, DSC poster ou content admin | "Post, comment, and like posts on behalf of an organization. Restricted to the company admin, DSC poster, or content admin" |
| Tamanho | Conflito na própria página (ver abaixo) | — |
| Duração | 3 s a 30 min | "Length: Three seconds to 30 minutes." |
| Formato | MP4 | "File format: MP4." |
| Legenda | Um arquivo por vídeo, só em inglês | "Each video can include only one caption file, and only English-language captions are supported." |
| Versão da API | Marketing Version 202601 será descontinuada em 15/01/2027 | "The Marketing Version 202601 (Marketing January 2026) will be sunset on January 15, 2027." |
| Aprovação de parceiro (Community Management) | Não encontrado nas páginas lidas | — |
| Agendamento nativo de post | Não encontrado nas páginas lidas | — |

Conflito de tamanho (não decidido aqui):
- O campo `fileSizeBytes` do `initializeUpload` diz: "Maximum allowed Videos size is 5GB."
- A seção "Video File Size Specifications", que remete a especificações de anúncios em vídeo, diz: "File size: Between 75kb and 500MB."
- Para F5-T04: antes de fixar o limite no adaptador, perguntar pela caixa de perguntas (ou seguir o limite do `initializeUpload`, o mais específico da API, se o usuário autorizar).

Observações:
- A página de Assets API (`vector-asset-api`) diz que "The Videos API replaces the Assets API for uploading videos". Usar só a Videos API para vídeo novo.
- RN-12: nenhum agendamento nativo do LinkedIn foi encontrado. Sem agendamento nativo comprovado, vale RN-07 (o app publica no horário e aplica a regra de atraso), e nunca automação de navegador.

---

## Kwai: publicação de vídeo (F5-T02, EF-Q09, RF-25)

- **Data da conferência:** 2026-12-16.
- **Fontes oficiais (em chinês):**
  - Criar vídeo: https://open.kuaishou.com/platformDocs/openAbility/contentManagement/createAVideo.html (a própria página indica "更新时间：2025-05-23").
  - Servidor SDK Java (inclui `createVideo` e os passos de upload): https://open.kuaishou.com/platform/openApi?menu=55
- **Como foi lido:** as páginas são SPA. A leitura por ferramenta de busca não trouxe o conteúdo; a leitura foi refeita com navegador (Chromium) e o texto extraído foi conferido pelo executor. Continua valendo o `trecho`: conferir na página antes de implementar.
- **Não usar:** a página "达人开放平台批量上传任务接口" (https://open.kuaishou.com/docs/develop/server/openplatform/upload.html) diz que a interface de upload em lote "已于2025年10月31日关闭，请改用分销计划创建". Não é a publicação de vídeo.

| Item | Resultado | Trecho citado (em chinês, como na fonte) |
|---|---|---|
| Etapas | Três passos: iniciar upload, enviar vídeo, publicar | "创建一个视频需要执行 发起上传、上传视频、发布视频 三个步骤" |
| Escopo | `user_video_publish` (upload e publicação) | "scope : user_video_publish" |
| Iniciar upload | `POST https://open.kuaishou.com/openapi/photo/start_upload` com `access_token` e `app_id` na URL; resposta com `upload_token` e `endpoint` | "发起上传" (tabela de parâmetros) |
| Envio direto | Até 10 MB: `POST http://{endpoint}/api/upload` (corpo binário) ou `/api/upload/multipart` | "适合小于10M的文件" |
| Envio em partes | `POST .../api/upload/fragment`, retomada em `GET .../api/upload/resume`, fechamento em `POST .../api/upload/complete`; partes "不大于10M" | "建议分片大小 不大于10M" |
| Publicar | `POST https://open.kuaishou.com/openapi/photo/publish`; `multipart/form-data` com `cover` (arquivo, obrigatório), `caption` (obrigatório), `stereo_type` e `merchant_product_id` (opcionais) | Tabela "USER_VIDEO_PUBLISH" |
| Publicação assíncrona | Sim: a resposta não garante que o vídeo está no perfil; confirmar pela consulta por `photo_id` | "发布视频接口为异步发布，该接口返回结果后，不代表视频已经同步发布到用户P页" |
| Agendamento nativo | Não encontrado: os parâmetros de publicação não têm horário | — |
| Aprovação do escopo | Não encontrado. A página só diz que o token vem de autorização do usuário para o direito de upload | "需要通过用户授权视频上传权限来获取到合法的access_token" |
| Tamanho total, duração e formato | Não encontrado (só exemplo com `video/mp4`) | — |
| Capa | Conflito de leitura: "_10MB" (uma renderização) e "<10MB" (outra), para `cover` | Tabela de publicação |
| Cota | Código 100100402: "用户一天请求该接口超过1k次；app一天请求该接口超过10w次" (mais de 1 mil por usuário ou 100 mil por app, por dia); escopo exato da cota não está claro | Tabela de erros |
| Conta e conteúdo | "用户被封禁通常是因为发布非原创视频" (bloqueio costuma vir de vídeo não original) | Tabela de erros |
| Ambiente de teste | O exemplo usa `uploader.test.gifshow.com`; a página não explica sandbox nem processo de aprovação | — |

Pendências para a implementação (F5 e mudança de requisito):
- Confirmar a aprovação do escopo `user_video_publish` no painel de desenvolvedor antes de codar o adaptador.
- Ler a página de consulta de vídeo (`查询视频`) e as regras de sandbox, que não foram lidas com conteúdo.
- Sem agendamento nativo comprovado, vale RN-07 (publicação no horário pelo app).

**Decisão (2026-12-16, F5-T02): incluir o adaptador Kwai (Recomendado, escolha do usuário).** A API oficial e documentada de publicação existe. A mudança de requisito para o RF-25 deve ser aberta com `/especificar mudanca`; a EF não foi alterada por esta tarefa.

## Google Agenda: escopo, sincronização e limites (F6-1-T01, EF-Q34, RF-31, RN-12)

Fontes lidas em 2026-12-16 (páginas oficiais, sem cópia local):

- Escopos OAuth: https://developers.google.com/identity/protocols/oauth2/scopes
- Autorização da Calendar API: https://developers.google.com/workspace/calendar/api/auth
- Sincronização incremental: https://developers.google.com/workspace/calendar/api/guides/sync
- Quotas: https://developers.google.com/workspace/calendar/api/guides/quotas

### Escopo mínimo

- Trecho da página de autorização: "`https://www.googleapis.com/auth/calendar.app.created`: Make secondary Google calendars, and see, create, change, and delete events on them."
- Escolha: `calendar.app.created`. Ele cobre a criação da agenda "YouChannel" e os eventos dela, sem acesso às outras agendas da conta. `calendar.events` dá acesso a todas as agendas e fica de fora.
- A classificação (sensível ou não) não saiu do texto extraído da página; depende do indicador do Console. Pendência G7 em `APROVACOES-REDES.md`.

### Sincronização incremental

- Trecho: "To do this, you need to perform a list request with your most recent sync token specified in the syncToken field."
- Trecho: "...the server will respond to an incremental request with a response code 410. This should trigger a full wipe of the client's store and a new full sync."
- Trecho: "The set of query parameters that can be used on incremental syncs is restricted. Each list request should use the same set of query parameters, including the initial request."
- Consequência para o adaptador: guardar o `nextSyncToken` por agenda; em 410, limpar o cache local da agenda e refazer a sincronização completa.

### Limites e intervalo do ciclo

- Tabela de limites (página de quotas): "Per minute per project: 10,000 requests" e "Per minute per user per project: 600 requests".
- Trecho: "Use truncated exponential backoff to retry HTTP 429 per-minute rate-limit errors."
- A tabela da Calendar API não traz limite diário. O limite de 5.000 por dia citado na página é do Calendar MCP e não se aplica ao adaptador.
- **Intervalo do ciclo: 5 minutos** (decisão do usuário, 2026-12-16, F6-1-T01). Uma busca incremental e poucas escritas por ciclo ficam bem abaixo de 600 por minuto por usuário.
- A meta de atraso de 2 min (RNF-08, EF-Q20) vale para publicação no horário, não para a agenda. A sincronização de agenda não tem meta de atraso na EF.

### Resumo para F6-1-T05 e F6-1-T06

| Item | Valor | Fonte |
|------|-------|-------|
| Escopo | `calendar.app.created` | página de escopos |
| Busca incremental | `syncToken`, 410 faz sincronização completa | página de sincronização |
| Limite por usuário | 600 req/min | página de quotas |
| Limite por projeto | 10.000 req/min | página de quotas |
| Intervalo do ciclo | 5 min | decisão do usuário |
| Classificação do escopo | não conferida (G7) | Console do Google Cloud |


## Comentários: APIs oficiais de leitura (F6-2-T01, EF-Q35, EF-Q36, RF-32, RN-12)

Pesquisa feita em 2026-12-16 nas páginas oficiais abaixo. Trechos entre aspas são do texto da página.

### YouTube: `commentThreads.list` (EF-Q35)

Fonte: https://developers.google.com/youtube/v3/docs/commentThreads/list e https://developers.google.com/youtube/v3/determine_quota_cost

| Item | O que a doc diz |
|------|-----------------|
| Escopo OAuth | `https://www.googleapis.com/auth/youtube.force-ssl`, único escopo listado na página ("Requires the following OAuth scope"). |
| Custo de quota | 1 unidade por chamada (tabela de custo: "commentThreads | list | 1"). Cota diária padrão de 10.000 unidades. |
| Comentários de todos os vídeos do canal | `allThreadsRelatedToChannelId`: "Returns comment threads for all videos associated with the specified channel ID." Uma chamada por canal, paginada. |
| Paginação | `pageToken` e `maxResults` de 1 a 100 (padrão 20). |
| Ordem | `order=time` (padrão) ou `relevance`. `relevance` não é aceito com `allThreadsRelatedToChannelId`. |
| Só os novos | A página não tem parâmetro de data ou de "desde". Não confirmado: filtro por tempo. Caminho previsto: `order=time`, paginar do mais novo e parar ao encontrar um ID já guardado. |
| Comentários não publicados | `moderationStatus=heldForReview` exige OAuth. |
| Restrição | Threads de posts ficam de fora. A página informa que `commentThreads.list` está em piloto para comentários de posts, com GA previsto para 2027. Não usamos posts. |

Decisão EF-Q35: o escopo é `youtube.force-ssl`, separado do escopo de upload. Custo baixo (1 unidade por página). O job de F6-2-T02 usa `allThreadsRelatedToChannelId` com `order=time`, uma página após outra, parando no primeiro comentário já guardado, e para no erro de quota (RN-20).

### Instagram: comentários da mídia (EF-Q36)

Fontes: https://developers.facebook.com/docs/instagram-platform/instagram-graph-api/reference/ig-media/comments e https://developers.facebook.com/docs/instagram-platform/comment-moderation

| Item | O que a doc diz |
|------|-----------------|
| Endpoint | `GET /<IG_MEDIA_ID>/comments`: "Returns a list of IG Comments on an IG Media object." |
| Permissões (login pelo Facebook) | `instagram_basic` e `instagram_manage_comments`; o guia de moderação também cita `pages_read_engagement`. |
| Permissões (login pelo Instagram) | `instagram_business_basic` e `instagram_business_manage_comments`. |
| Quem gera o token | "An access token from a User who created the IG Media object." O token precisa ser do criador da mídia. |
| Respostas | Excluídas por padrão: "Replies to comments are not included unless you use field expansion." Vêm pelo campo `replies` ou pelo edge `/<IG_COMMENT_ID>/replies`. |
| Paginação | Não confirmada para `/comments` (a página não documenta cursor). |
| Só os novos | Não há filtro por data: "Comments cannot be filtered by timestamp." Ordem: "reverse chronological order by default", máximo de 50 comentários por consulta. |
| Limite e polling | "Meta strongly recommends using webhooks to prevent rate limiting." Campos de webhook: `comments` e `live_comments`. Número de limite não confirmado. |
| Comentários de outros usuários | Não declarado de forma explícita. Implícito pelo endpoint e pelo webhook, não confirmado. |

Decisão EF-Q36: **existe API oficial de leitura para os comentários dos próprios vídeos (Instagram)**. Pela regra da tarefa, isso pede `/especificar mudanca` antes de incluir a rede no código. Não há código de Instagram nesta tarefa. Pendência registrada no plano.

### TikTok: comentários (EF-Q36)

Fontes: https://developers.tiktok.com/doc/research-api-specs-query-video-comments , https://developers.tiktok.com/doc/about-research-api , https://developers.tiktok.com/doc/content-posting-api-get-started , https://developers.tiktok.com/doc/display-api-overview , https://developers.tiktok.com/doc/tiktok-api-scopes

| Item | O que a doc diz |
|------|-----------------|
| Endpoint de comentários | Só na Research API: `POST https://open.tiktokapis.com/v2/research/video/comment/list/`, escopo `research.data.basic`. |
| Quem pode usar | "allow independent and academic researchers who conduct research on a non-for-profit basis to access certain data." Exige aplicação aprovada. |
| Content Posting API / Login Kit / Display API | Sem leitura de comentários. A Display API tem só `video.list` e `user.info.basic`. |
| Escopo de comentários fora da Research API | Nenhum encontrado na lista de escopos. |

Decisão EF-Q36 (TikTok): **sem API oficial de leitura de comentários para o criador**. O único endpoint é de pesquisa, com aprovação. TikTok fica fora da coleta, como previsto na EF (sem API, só YouTube). Não confirmado: uma página não checada (Content Posting API reference, FAQ da Research API) pode citar algo a mais.

### Resumo para F6-2-T02 e F6-2-T03

- YouTube: coleta incremental com `commentThreads.list` (`allThreadsRelatedToChannelId`, `order=time`), 1 unidade por página, escopo `youtube.force-ssl`.
- Instagram: possível, mas exige `/especificar mudanca` (RF incluindo Instagram) e revisão de permissões de Meta. Fora do escopo de F6-2-T02.
- TikTok: fora. Sem endpoint para o criador.

## Instagram: leitura de comentários e mídias (EF-Q42, EF-Q43, F6-2-T02b)

Conferido em 2026-12-17 nas páginas da documentação oficial da Meta (Instagram Platform; a doc atual usa "Instagram Platform" em vez de "Graph API"). Trechos citados em inglês. Levantamento feito por um subagente de pesquisa e conferido pelo texto das páginas citadas; nada foi chamado na rede real.

**EF-Q42: listar mídias e campos**
- Mídias da conta: `GET /<IG_USER_ID>/media`, com paginação por tempo (`since`/`until`). "Returns a maximum of 10K of the most recently created media." Fonte: https://developers.facebook.com/documentation/instagram-platform/instagram-graph-api/reference/ig-user/media.md
- Reels não têm endpoint próprio: "Represents an Instagram album, photo, or video (uploaded video, live video, reel, or story)." Fonte: https://developers.facebook.com/documentation/instagram-platform/reference/instagram-media.md
- `like_count` do comentário: "Number of likes on the IG Comment." Confirmado. Fonte: https://developers.facebook.com/documentation/instagram-platform/instagram-graph-api/reference/ig-comment.md
- Paginação de `GET /<IG_MEDIA_ID>/comments`: **não confirmada** (a página não documenta cursor/limit). A doc diz "Returns a maximum of 50 comments per query" e "Returns only top-level comments... unless you use field expansion to request the replies field." Fonte: https://developers.facebook.com/documentation/instagram-platform/instagram-graph-api/reference/ig-media/comments.md
- **Não confirmado**: se mídias publicadas fora do app aparecem em `/media`. A página diz só que "This API returns only data for media owned by Instagram professional accounts."

**EF-Q43: permissão e limites**
- `instagram_manage_comments`: para contas que o próprio app gerencia, App Review "Not required" e Standard Access basta. Fontes: https://developers.facebook.com/documentation/instagram-platform/app-review.md e https://developers.facebook.com/documentation/instagram-platform/overview.md
- **Não confirmado**: se o dono da conta precisa de role no app para Standard Access nesse caso. Por isso fica como item a conferir em `docs/APROVACOES-REDES.md`.
- Aviso da doc de comentários: desde 2024-08-27 a permissão é exigida para ler o campo `username` do autor. O app não pede `username`.
- Limite: "Calls within 24 hours = 4800 * Number of Impressions", código 80002 para rate limit de Instagram. Não há número fixo para leitura de comentários. Fonte: https://developers.facebook.com/docs/graph-api/overview/rate-limiting

**Decisão de F6-2-T02b (pergunta EF-Q42, 2026-12-17):** seguir sem os pontos em aberto. Listagem por `/<IG_USER_ID>/media` filtrando `VIDEO`; paginação de `/comments` segue `paging.next` se vier (não confirmado); `like_count` pedido no campo e lido se vier.

## Medição da transcrição (F2-2-T03, RNF-04)

Medição com faster-whisper `small` em CPU, no runner `windows-latest` do GitHub, com fala sintética gerada pelo TTS do Windows. Execução manual do workflow `medicao.yml` na `main`: [run 50046498698](https://github.com/JHerodek/youchannel/actions/runs/50046498698).

| Item | Valor |
|---|---|
| Duração do áudio | 148,65 s |
| Primeiro passe (inclui carregar o modelo) | 210,29 s, 1,415× |
| Segundo passe (modelo carregado; base da meta) | 228,67 s, 1,538× |
| Palavras transcritas | 365 |
| Meta RNF-04 | ≤ 1× a duração |

**Resultado com o padrão (`compute_type=default`): meta não atingida**, 1,538× no segundo passe.

Repetição com `compute_type=int8` (mesmo modelo, mesma CPU): [run 50049619826](https://github.com/JHerodek/youchannel/actions/runs/50049619826).

| Item | int8 |
|---|---|
| Primeiro passe | 0,886× |
| Segundo passe (base da meta) | 133,58 s, **0,899×** |
| Palavras transcritas | 377 (padrão: 365) |

Decisão do usuário (F2-2-T03): adotar `int8` na produção (`pipeline/transcribe/whisper.py`), com teste de regressão. Meta cumprida nessa configuração. Pendência: a qualidade do `int8` (WER) não foi medida; a contagem de palavras é só um indício.

O pré-requisito de dependências (PyAV `<19`) está no PR #95.

Limites da medição: o áudio é WAV de fala gerada, não um MP4 com vídeo (o adaptador recebe o caminho e o faster-whisper decodifica o áudio); o runner não é o hardware do usuário final.

## Meta: token de longa duração (F3-1-T05, EF-Q44, RF-07, RN-15, RN-08)

Conferido em 2026-12-22 na documentação oficial "Long-lived access tokens - Facebook Login" (`https://developers.facebook.com/docs/facebook-login/guides/access-tokens/get-long-lived`, redirecionada pelo host; índice em `https://developers.facebook.com/documentation/facebook-login/llms.txt`).

- **Troca:** `GET https://graph.facebook.com/{versão}/oauth/access_token` com `grant_type=fb_exchange_token`, `client_id`, `client_secret` e `fb_exchange_token` (o token de curta duração). A doc diz que o segredo do app é necessário e que a chamada nunca deve ser feita do cliente. Implementado no Worker (`services/oauth-callback/src/index.ts`, `trocaMeta`), na mesma chamada do callback.
- **Validade:** "A long-lived token generally lasts about 60 days." O exemplo da doc traz `expires_in` de 5183944 s. O app guarda `expiresAt` no cofre a partir de `expires_in`.
- **Renovação:** a doc diz que o token expira após cerca de 60 dias sem uso e que "you can not use an expired token to request a long-lived token"; nesse caso o app precisa mandar o usuário pelo login de novo. Por isso não há refresh automático na Meta: o app pede reconexão quando o token vence (`getAccessToken`, código `expirado`).
- **Consentimento:** a doc diz que, em geral, a renovação exige novo login. Com SDKs móveis ou JavaScript o token pode ser renovado sozinho se o usuário usou o app nos últimos 90 dias; o YouChannel não usa esses SDKs, então não se aplica.
- **Conclusão para a RN-15:** a exigência de segredo na troca confirma o que a EF já diz (a troca fica no Worker). Não há contradição com a EF; nenhuma mudança de requisito.
- **Persistência:** o Worker não grava nada e não loga o token; falha na troca volta ao app como `troca_falhou`, sem detalhe da rede.
