# Fase de validação e limpeza (`executor: validar-e-limpar`)

> **Estado deste arquivo:** cada tarefa abaixo é a linha do índice de `docs/PLANO-DESENVOLVIMENTO.md`, copiada sem alteração. Ainda faltam os campos do modelo (`.claude/skills/especificar/task-template.md`: contratos, passos, testes, verificação, arquivos). Antes da execução, `/especificar` detalha cada tarefa; o `plan-reviewer` confere.

### FV-T01

FV-T01 — Validação inicial (linha de base: `make test`, `make lint`, `make build`; critérios de aceite P0 e P1 da EF; dependências vulneráveis e segredos; licenças das dependências; controles de segurança e privacidade da EF; RNF-04). Depende de: FC-T00 e todas as tarefas anteriores. Aceite: resultado registrado no PR; critério da EF que falha volta para `/corrigir`.

### FV-T02

FV-T02 — Código morto (arquivos, funções, exports, dependências, canais IPC, rotas). Depende de: FV-T01. Aceite: validação igual à linha de base.

### FV-T03

FV-T03 — Documentos obsoletos ou duplicados. Depende de: FV-T01. Aceite: nenhum doc contradiz código ou EF.

### FV-T04

FV-T04 — Dados de banco sem uso (migração Alembic reversível no PR). Depende de: FV-T01. Aceite: `alembic upgrade` e `downgrade` passam num SQLite de teste.

### FV-T05

FV-T05 — Organização de pastas e nomes. Depende de: FV-T01. Aceite: estrutura conforme `.claude/rules/project-structure.md`.

### FV-T06

FV-T06 — Validação final. Depende de: FV-T02 a FV-T05. Aceite: testes, lint e build passam como na linha de base.
