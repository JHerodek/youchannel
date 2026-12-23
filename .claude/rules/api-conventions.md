---
paths:
  - "engine/src/youchannel_engine/api/**"
  - "app/src/renderer/src/lib/api/**"
---

# Convenções da API local do motor

- Só escuta em `127.0.0.1`, porta escolhida na inicialização e passada ao main do Electron. Toda requisição leva o token de sessão gerado pelo main (cabeçalho `Authorization: Bearer`); sem token, 401.
- Prefixo `/api/v1`. Recursos no plural (`/videos`, `/jobs`, `/publications`, `/accounts`). JSON em `snake_case`.
- Erros no formato **RFC 9457 Problem Details** (`application/problem+json`: `type`, `title`, `status`, `detail`, `instance`, mais `errors` para validação). Nunca devolva stack trace.
- Operações longas (processar, publicar) devolvem `202 Accepted` com o `job_id`; o progresso é consultado em `/jobs/{id}` (ou por evento, se a EF definir).
- Datas em ISO 8601 com fuso (UTC no banco; o fuso do usuário fica nas configurações).
- O cliente do renderer é gerado a partir do OpenAPI do FastAPI; não escreva tipos de resposta à mão.
