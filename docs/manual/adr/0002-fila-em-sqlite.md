# 0002. Fila própria em tabela do SQLite

- **Situação:** aceita
- **Data:** Sem data registrada
- **Fonte:** `docs/PLANO-DESENVOLVIMENTO.md`

## Contexto

Jobs não podem se perder quando o app fecha (RNF-09).

## Decisão

Fila em tabela (SQLAlchemy e Alembic), com workers no motor.

## Consequências

Sem Redis nem broker. Jobs interrompidos voltam à fila ao reabrir.
