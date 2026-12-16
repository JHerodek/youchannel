# Respostas gravadas do Instagram (contrato)

Estes JSON foram escritos no formato que `docs/INTEGRACOES.md` (seção Instagram) descreve, sem
chamada real à rede. Não são respostas de uma conta real.

Pontos não confirmados na doc nesta sessão (o host `developers.facebook.com` não resolveu na
política de rede, e a doc não foi lida):

- `media_type=REELS` no `POST /{IG_ID}/media`;
- `config.quota_total` em `content_publishing_limit` (a nota cita `quota_usage` e `quota_duration`);
- os códigos de limitação da Graph API (4, 17, 32, 613) e o código 100 de objeto inexistente;
- o envio em partes com `offset` no `rupload.facebook.com`;
- o nome do campo `is_transient` nos erros.

Antes de fechar F3-2 com conta de teste, conferir esses pontos na doc oficial e substituir pelas
respostas reais, sem dados pessoais, com confirmação do usuário (regra de `platform-integrations.md`).
