# 0005. Callback OAuth em Cloudflare Workers

- **Situação:** aceita
- **Data:** Sem data registrada
- **Fonte:** `docs/PLANO-DESENVOLVIMENTO.md`

## Contexto

Meta e TikTok exigem redirect HTTPS e o segredo do app.

## Decisão

Worker mínimo, sem armazenamento, que troca o código e devolve ao `127.0.0.1` (RN-15). Google usa loopback com PKCE.

## Consequências

É a única parte do projeto fora da máquina do usuário.
