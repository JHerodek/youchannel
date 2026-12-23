# 0006. Tokens entregues à memória do motor

- **Situação:** aceita
- **Data:** 2026-12-21
- **Fonte:** `docs/PLANO-DESENVOLVIMENTO.md`

## Contexto

A publicação em segundo plano precisa do token, que fica no cofre.

## Decisão

O main envia o token ao motor por `PUT /api/v1/accounts/{id}/token`; o motor não grava (RN-08).

## Consequências

Sem o app aberto não há token; a publicação espera.
