# Respostas gravadas do LinkedIn (contrato)

Os JSON seguem os exemplos das páginas oficiais lidas em 2026-12-16:
Videos API (https://learn.microsoft.com/en-us/linkedin/marketing/community-management/shares/videos-api)
e Posts API (https://learn.microsoft.com/en-us/linkedin/marketing/community-management/shares/posts-api).
Não são respostas de uma conta real: URNs, URLs assinadas e erros são fictícios.

Pontos sem fonte confirmada (a doc lida não os mostra):

- **URN da pessoa.** O adaptador recebe `urn:li:person:<id>` da conexão. A doc lida não diz como
  obter esse ID só com `w_member_social`; o caminho provável é o OpenID (`openid`, `profile`), não
  pedido hoje. Conferir antes da conexão de conta.
- **Versão da API.** `Linkedin-Version` usa `202611` (moniker `li-lms-2026-11` citado na página).
  A versão `202601` sai em 15/01/2027. Confirmar `202611` na página de versionamento.
- **Visibilidade.** Só `PUBLIC` é suportada. Os valores para vídeo sem ser público não foram lidos.
- **Status do post** (`GET /rest/posts/{URN}`): o formato de resposta não foi lido.
- **Erros.** Os códigos 401, 403, 429 e os campos `status`/`code` são exemplos de forma, não
  de API lida para cada caso.
- **Intervalo de consulta do processamento** não foi encontrado na doc; o adaptador usa 10 s.
- **Limite de 5 GB** vem do campo `fileSizeBytes`. A especificação de anúncios diz 500 MB; a
  decisão do usuário (F5-T04) foi usar 5 GB.

Antes de publicar em conta real, conferir esses pontos e substituir por capturas reais, sem dados
pessoais, com confirmação do usuário (regra de `platform-integrations.md`).
