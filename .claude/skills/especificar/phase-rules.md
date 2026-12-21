# Regras de fases e subfases

Toda fase existe para levar o projeto até produção. O `/especificar` define as fases de desenvolvimento e as subfases a partir da EF, dentro deste esqueleto fixo:

| Fase | Nome | Executor |
|---|---|---|
| 0 | Especificação (EF) | `/especificar` (Opus) |
| 1 | Fundação de produção | `/executar-plano` (Haiku) |
| 2 a N | Desenvolvimento, com subfases | `/executar-plano` (Haiku) |
| N+1 | Correção (`FC`) | `/corrigir` (Opus e Sonnet) |
| N+2 | Validação e limpeza (`FV`) | `/validar-e-limpar` (Sonnet) |
| N+3 | Documentação (`FD`) | `/documentar` (Sonnet) |
| N+4 | Implementação em produção (`FP`) | `/implantar` (Opus) |

- **A Fase 1 testa o caminho para produção logo no início:** estrutura de pastas do `project-structure.md`, Makefile, CI (Linux), workflow de release (runner Windows, electron-builder, GitHub Releases), auto-update, motor Python empacotado e iniciado pelo app, SQLite + Alembic com backup antes de migrar, health check do motor, logs locais. Como não há homologação, a Fase 1 termina com uma release mínima publicada como **rascunho** (draft) no GitHub Releases e instalada pelo CI num runner Windows (smoke test).
- **Fases de desenvolvimento são entregas, não camadas.** Cada uma agrupa requisitos da EF que, juntos, entregam algo utilizável, em ordem de prioridade (P0 primeiro) e de dependência. A primeira cobre o fluxo principal de ponta a ponta, mesmo que mínimo (arrastar vídeo → transcrever → gerar metadados → revisar → agendar no YouTube). Não crie "fase do banco" ou "fase do front".
- **Subfases organizam o trabalho dentro de uma fase** com etapas distintas ou mais de ~6 tarefas. Exemplo: `3-1` modelo de dados e migrações, `3-2` regras e processamento no motor, `3-3` interface, `3-4` integrações, `3-5` testes de aceite. Profundidade máxima: fase → subfase → tarefa.
- **Numeração:** `Fase 3`, subfase `Fase 3-2`, tarefa `F3-2-T01` (ou `F3-T01` em fase sem subfase). As quatro fases finais mantêm os prefixos `FC`, `FV`, `FD` e `FP`. A `FD` tem uma tarefa por documento escolhido (README, documentação técnica, manual do usuário, avisos de licença) e uma final de conferência; cada `FD` depende das `FV`, e as `FP` dependem das `FD`.
- **Depois da produção:** evolução e correções vêm por `/especificar mudanca`, que abre um **novo ciclo**: novas fases de desenvolvimento e novas `FC`, `FV`, `FD`, `FP` com sufixo de ciclo (`FC2-T00`, `FV2-T01`, `FD2-T01`, `FP2-T01`), repetindo o mesmo caminho; a versão sobe (patch para correção, minor ou major para funcionalidade). Bug em produção entra como tarefa do ciclo, nunca como edição direta na `main`.
- **Toda fase e subfase declara:** objetivo, requisitos da EF que cobre, entregável, onde roda ao terminar (local, CI Windows, release rascunho ou produção), critério de aceite verificável, dependências e estimativa (ou `[PREENCHER]`).
- **Toda fase de desenvolvimento termina com um build Windows do CI passando** (instalador gerado e smoke test no runner), com os critérios de aceite da EF dos seus requisitos passando. Assim, a publicação em produção repete um caminho já testado.
- **Rastreabilidade completa:** toda tarefa aponta para requisitos da EF ou para "fundação"; todo requisito P0 e P1 tem tarefa.
- **Antes da EF aprovada,** o mapa de fases é preliminar e o `/executar-plano` não começa.

Regras do plano:
- Tarefas pequenas: cada uma cabe em ~1 dia ou 1 PR.
- O plano sempre termina em produção (release pública verificada). Infraestrutura que faltar vira tarefa da Fase 1.
- Estimativas e datas: o usuário não deu prazo; ficam `[PREENCHER]`.
- Nenhuma funcionalidade fora do escopo confirmado. Ideias vão para "Sugestões fora do escopo".
- Dependências só apontam para IDs que existem e nunca formam ciclo.
- Tarefa que depende de decisão em aberto traz a dúvida já escrita como pergunta com opções e recomendação.
- Tarefas que tocam APIs de redes sociais têm critério de aceite com testes de contrato (mocks), nunca publicação real.
