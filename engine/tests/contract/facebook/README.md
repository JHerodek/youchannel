# Respostas gravadas do Facebook (contrato)

Estes JSON foram escritos no formato que `docs/INTEGRACOES.md` (seção Facebook) descreve, sem
chamada real à rede. Não são respostas de uma Página real: os IDs e tokens são fictícios.

Pontos não confirmados na doc nesta sessão (a leitura trouxe o guia de publicação, mas não o
conteúdo da visão geral do Video API nem a página de Reels):

- nome do campo `id` na resposta de `POST /{APP_ID}/uploads`, e o formato `upload:<ID>`;
- campo `h` na resposta do envio dos bytes;
- `Authorization: Bearer` na publicação em `graph-video` (a doc mostra o parâmetro `access_token`);
- a combinação `published=false` com `scheduled_publish_time` (a referência documenta o campo);
- a consulta de existência `GET /{ID}?fields=id` e o código 100 de objeto inexistente;
- os códigos de limite (4, 17, 32, 613) e o código 10 de permissão;
- janela de agendamento de 6 meses, tomada como 180 dias.

Antes de publicar em conta real, conferir esses pontos na doc oficial e substituir as respostas por
capturas reais, sem dados pessoais, com confirmação do usuário (regra de `platform-integrations.md`).
