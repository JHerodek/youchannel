# Respostas gravadas do TikTok (contrato)

Estes JSON seguem o formato das páginas oficiais lidas em 2026-12-16 (Direct Post e Send a Video
File), sem chamada real. Os valores são de teste: IDs, URLs e `log_id` são inventados.

Confirmado na leitura da doc (resumo da página de referência, não cópia literal):
- `POST /v2/post/publish/video/init/` com `post_info`, `source_info` (`FILE_UPLOAD`, `video_size`,
  `chunk_size`, `total_chunk_count`); resposta com `data.publish_id` e `data.upload_url`;
- `privacy_level` (`SELF_ONLY`, `PUBLIC_TO_EVERYONE`, ...);
- código `unaudited_client_can_only_post_to_private_accounts` (403) e os demais códigos de erro
  citados no adaptador (`reached_active_user_cap`, `rate_limit_exceeded`, `access_token_invalid`,
  `scope_not_authorized`);
- envio em `PUT` com `Content-Range`, 206 nas partes intermediárias e 201 na última;
- limite de 6 requisições por minuto por token.

NÃO confirmado (a página de consulta de estado respondeu 404; decisão de F3-2-T02):
- endpoint `POST /v2/post/publish/status/fetch/` e o corpo `publish_id`;
- os valores de `data.status` (`PROCESSING_UPLOAD`, `PUBLISH_COMPLETE`, `FAILED`) e `fail_reason`;
- `data.uploaded_bytes` (a retomada usa para saber se o envio completou; sem ele, não reenvia);
- a exigência de `privacy_level` estar entre as opções de "Query Creator Info" (não implementada).

Antes de fechar F3-2 com conta de teste, conferir esses pontos e substituir pelas respostas reais,
sem dados pessoais, com confirmação do usuário.
