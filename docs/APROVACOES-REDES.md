# Aprovações nas redes sociais

Checklist das aprovações que o YouChannel precisa junto a cada rede antes de publicar com contas reais (RF-07 a RF-10). Este documento só registra o que cada rede exige e o estado de cada item. **As ações são do usuário**, feitas nos painéis de desenvolvedor de cada rede; o projeto não faz nenhuma delas sozinho.

## Como ler

- **Fonte:** o endereço oficial de onde veio a informação.
- **Conferido:** `leitura` = a página foi lida inteira; `trecho` = a informação veio de um resumo de busca e precisa ser conferida na página antes de submeter.
- **Estado:** `não iniciado` até o usuário começar. Nenhum item foi iniciado até a data deste documento.

Data da última conferência: 2026-12-15.

## Google (YouTube Data API e OAuth)

| # | Item | O que exige | Fonte | Conferido |
|---|------|-------------|-------|-----------|
| G1 | Projeto e credenciais OAuth no Google Cloud | Criar o projeto e o cliente OAuth. Os segredos ficam só em variáveis de ambiente (RN-08). | Painel do Google Cloud | — |
| G2 | Verificação do app para escopos sensíveis | O app precisa passar pela verificação do Google antes de qualquer conta de fora do projeto conseguir conceder o acesso. A submissão exige justificativa por escopo, explicação de por que um escopo mais restrito não serve e um vídeo mostrando o fluxo OAuth e a tela de consentimento completa. O prazo costuma ser de 3 a 5 dias úteis. | [Sensitive scope verification](https://developers.google.com/identity/protocols/oauth2/production-readiness/sensitive-scope-verification) · [Verification requirements](https://support.google.com/cloud/answer/13464321) | trecho |
| G3 | Classificação do escopo de upload do YouTube | Não encontrei a classificação de `youtube.upload` (sensível ou restrito). Restrito exige avaliação de segurança e reverificação anual. **Conferir no painel de escopos do Google Cloud antes de planejar prazos.** | Lista de escopos OAuth do Google (a confirmar) | não conferido |
| G4 | Auditoria de conformidade da YouTube API | Sem a auditoria, o projeto fica com a cota padrão de 10.000 unidades por dia. Para cota maior, é preciso passar pela auditoria, que verifica a conformidade com os termos de serviço. Projetos auditados que precisam de mais cota usam um formulário mais curto. | [Quota and Compliance Audits](https://developers.google.com/youtube/v3/guides/quota_and_compliance_audits) · [Formulário de auditoria e extensão de cota](https://support.google.com/youtube/contact/yt_api_form) | trecho |
| G5 | Recurso de recurso (apelação) | Quem for reprovado na auditoria ou tiver a cota negada usa o formulário de apelação. | [Appeals Form](https://support.google.com/youtube/contact/yt_api_appeals) | trecho |
| G6 | Escopo mínimo da agenda do app | `https://www.googleapis.com/auth/calendar.app.created`: criar agendas secundárias e ver, criar, alterar e apagar eventos nelas. Não lê as outras agendas da conta. Usar este escopo no lugar de `calendar.events` (que dá acesso a todas as agendas). | [OAuth 2.0 Scopes](https://developers.google.com/identity/protocols/oauth2/scopes) · [Google Calendar: autorização](https://developers.google.com/workspace/calendar/api/auth) | trecho |
| G7 | Classificação de `calendar.app.created` na verificação | A página de escopos marca escopos sensíveis só por um indicador visual do Console, e o texto extraído não traz essa marca. **Conferir na tela de consentimento do Google Cloud antes de planejar a verificação (G2).** | [OAuth 2.0 Scopes](https://developers.google.com/identity/protocols/oauth2/scopes) | não conferido |
| G8 | Limites da Calendar API | 10.000 requisições por minuto por projeto e 600 por minuto por usuário e projeto (janela deslizante). Erros 429 exigem backoff exponencial truncado. A tabela da Calendar API não traz limite diário; o de 5.000 por dia é do Calendar MCP. | [Calendar API quotas](https://developers.google.com/workspace/calendar/api/guides/quotas) | trecho |
| G9 | Sincronização incremental | A busca incremental usa `syncToken`; o último resultado traz `nextSyncToken`. Se o servidor responder 410, o cliente apaga o cache local e faz sincronização completa. Os parâmetros de consulta têm de ser os mesmos em todas as chamadas incrementais. | [Synchronize resources efficiently](https://developers.google.com/workspace/calendar/api/guides/sync) | trecho |

**Aberto:** não encontrei se projetos sem auditoria podem publicar vídeos de contas reais, nem se há restrição de visibilidade como a do TikTok (item T2). O RF-08 depende disso. Conferir nos termos de serviço da YouTube API e com a equipe da API antes de planejar o lançamento.

## Meta (Instagram Graph API, Reels)

| # | Item | O que exige | Fonte | Conferido |
|---|------|-------------|-------|-----------|
| M1 | App Meta para Instagram | Criar o app com o caso de uso de Instagram, com o login para contas profissionais. | [Create a Meta App for Instagram Platform](https://developers.facebook.com/documentation/development/create-an-app/other-app-types/instagram-apis.md) | trecho |
| M2 | Permissão `instagram_business_content_publish` | Permite criar posts de foto e vídeo no feed de uma conta profissional. Os nomes antigos (`instagram_content_publish`) aparecem em outras páginas; conferir qual o fluxo de login usa. | [Permissions Reference](https://developers.facebook.com/docs/permissions) · [Content Publishing](https://developers.facebook.com/docs/instagram-platform/content-publishing/) | trecho |
| M3 | App Review | Exigido para acesso Advanced a dados de contas de terceiros. Apps que só servem a um negócio do próprio desenvolvedor ficam fora dessa regra. **Como o YouChannel publica em contas de clientes, deve-se contar com a revisão.** | [App Review for Instagram API](https://developers.facebook.com/docs/instagram-platform/app-review) | trecho |
| M4 | Verificação do negócio | Pelo menos um documento exige que o app esteja ligado a um negócio com verificação concluída antes de publicar. | [Instagram Platform](https://developers.facebook.com/documentation/instagram-platform/app-review) | trecho |
| M5 | Limite de publicação | Uma conta profissional pode publicar 50 posts em qualquer janela móvel de 24 horas. O motor precisa respeitar isso (RN-06). | [IG User Media Publish](https://developers.facebook.com/docs/instagram-platform/instagram-graph-api/reference/ig-user/media_publish) · [content_publishing_limit](https://developers.facebook.com/docs/instagram-platform/instagram-graph-api/reference/ig-user/content_publishing_limit) | trecho |

- [ ] **Instagram `instagram_manage_comments` (EF-Q43)**: a doc diz que App Review não é exigido para contas que o próprio app gerencia (Standard Access). Conferir no portal da Meta se o dono da conta precisa de role no app e se a permissão aparece como aprovada para o app. Ver `docs/INTEGRACOES.md`.

## TikTok (Content Posting API)

| # | Item | O que exige | Fonte | Conferido |
|---|------|-------------|-------|-----------|
| T1 | App de desenvolvedor e escopo `video.publish` | Registrar o app e pedir o escopo de publicação. A aprovação do app não basta sozinha para publicar. | [Content Posting API: get started](https://developers.tiktok.com/docs/en/content-posting-api-get-started) | trecho |
| T2 | Auditoria da Content Posting API | Clientes não auditados só postam em modo privado: a publicação é bloqueada na etapa de inicialização para visibilidade pública. A restrição sai com a auditoria de conformidade com os termos de serviço. | [Direct Post reference](https://developers.tiktok.com/docs/en/content-posting-api-reference-direct-post) | trecho |
| T3 | Limites antes da auditoria | Clientes não auditados: até 5 usuários postando em uma janela de 24 horas, e todas as contas precisam estar privadas no momento da publicação. | [Content Sharing Guidelines (zh-Hans)](https://developers.tiktok.com/docs/zh-Hans/content-sharing-guidelines) | trecho |
| T4 | Prazo da auditoria | Não encontrei um prazo oficial da auditoria da Content Posting API. Os prazos que aparecem em guias de terceiros se referem à revisão do app, não à auditoria. | — | não encontrado |

**Consequência para o projeto:** até a auditoria (T2) passar, o TikTok não consegue publicar em modo público, e a RF-10 fica limitada a contas privadas. O YouTube não tem mais essa restrição: a regra de privado para projeto não verificado foi revogada em 02/11/2026 (ver `docs/INTEGRACOES.md`, EF-Q08).

## Pendências de escopo e de reconexão (registro de 2026-12-22)

- **Meta:** a permissão `pages_show_list` depende de aprovação no App Review (R16-01). Usuários precisam reconectar o Instagram.
- **YouTube:** o escopo `yt-analytics.readonly` é pedido no login (R16-02). Usuários que conectaram antes precisam reconectar o YouTube para concedê-lo; quando o escopo é recusado, o app avisa (R16-02).

## Próximos passos (do usuário)

1. Criar o projeto no Google Cloud e conferir o escopo de upload (G1 e G3).
2. Criar o app na Meta com o caso de uso de Instagram e pedir a permissão de publicação (M1 e M2).
3. Verificar o negócio na Meta e no Google antes de submeter (M4 e G2).
4. Pedir a auditoria da YouTube API e a da Content Posting API do TikTok (G4 e T2).
5. Gravar o vídeo de demonstração do fluxo OAuth para a verificação do Google (G2).

Os itens marcados como `trecho` precisam ser conferidos na página oficial antes de submeter. Este documento não substitui a leitura dessas páginas.
