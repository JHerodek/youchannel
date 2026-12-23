# 0001. App desktop local em vez de serviço hospedado

- **Situação:** aceita
- **Data:** Sem data registrada
- **Fonte:** `docs/PLANO-DESENVOLVIMENTO.md`

## Contexto

Os vídeos são grandes e não devem sair da máquina.

## Decisão

Electron no desktop com motor Python local, no lugar de Next.js e FastAPI com Celery e Redis hospedados.

## Consequências

Sem servidor nem nuvem para vídeo. Só Windows na v1.
