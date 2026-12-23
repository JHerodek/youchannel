# Fase de implementação em produção (`executor: implantar`)

> **Estado deste arquivo:** cada tarefa abaixo é a linha do índice de `docs/PLANO-DESENVOLVIMENTO.md`, copiada sem alteração. Ainda faltam os campos do modelo (`.claude/skills/especificar/task-template.md`: contratos, passos, testes, verificação, arquivos). Antes da execução, `/especificar` detalha cada tarefa; o `plan-reviewer` confere.

### FP-T01

FP-T01 — Prontidão: secrets do workflow, `latest.yml`, backup do SQLite antes de migrar, health check, smoke test do instalador, logs. Depende de: todas as FD. Aceite: checklist do passo 2 do `/implantar` verde. Condições registradas em 2026-12-23: (a) validar a licença: a `av` leva libx264 e libx265 (GPL) para dentro do processo do motor e o repositório não tem LICENSE; (b) rever `pillow` 13.0.0 (CVE-2026-137940), sem versão corrigida no `pip-audit` desta data; (c) atualizar a EF (linha "Sem homologação") por `/especificar mudanca`, porque vale o canal de teste. (d) reunir os textos integrais de licença no instalador, conferir a licença do modelo BlazeFace e submeter `docs/manual/PRIVACIDADE.md` à revisão jurídica.

### FP-T02

FP-T02 — Integração na `main` dos PRs que ficaram com merge pendente (`- [~]`), na ordem do plano. Depende de: FP-T01. Aceite: todas as tarefas anteriores `- [x]`.

### FP-T03

FP-T03 — Fechar a versão (versão + CHANGELOG). Depende de: FP-T02. Aceite: CI Windows verde na `main`.

### FP-T04

FP-T04 — Confirmação do usuário e publicação (tag → `release.yml`). Depende de: FP-T03. Aceite: release `vX.Y.Z` pública com `.exe` e `latest.yml`.

### FP-T05

FP-T05 — Verificação em produção, janela de observação e retrospectiva. Depende de: FP-T04. Aceite: smoke do instalador publicado e health check OK, observação concluída e retrospectiva registradas em `docs/IMPLANTACAO.md`.
