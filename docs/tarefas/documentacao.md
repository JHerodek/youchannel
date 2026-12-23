# Fase de documentação (`executor: documentar`)

> **Estado deste arquivo:** cada tarefa abaixo é a linha do índice de `docs/PLANO-DESENVOLVIMENTO.md`, copiada sem alteração. Ainda faltam os campos do modelo (`.claude/skills/especificar/task-template.md`: contratos, passos, testes, verificação, arquivos). Antes da execução, `/especificar` detalha cada tarefa; o `plan-reviewer` confere.

### FD-T01

FD-T01 — README: atualizar `README.md` (o que é, requisitos, instalar, aviso do SmartScreen do RP-10, variáveis pelos nomes de `.env.example`, rodar, testar, estrutura, licença). Depende de: todas as FV. Arquivos: `README.md`. Aceite: todo comando citado executado (ou marcado "não verificado" com o motivo); todo link interno resolve.

### FD-T02

FD-T02 — Documentação técnica: `docs/manual/ARQUITETURA.md` (Mermaid a partir do código), `MODELO-DE-DADOS.md` (modelos e migrações), `API.md` (do OpenAPI do motor) e `adr/NNNN-*.md` (das "Decisões tomadas"). Depende de: todas as FV. Arquivos: `docs/manual/`. Aceite: todo endpoint, modelo e migração citado existe no código; Mermaid válido.

### FD-T03

FD-T03 — Manual do usuário: `docs/manual/MANUAL-DO-USUARIO.md` com os fluxos `FL-nn` da EF, as telas, conectar contas e as mensagens de erro. Depende de: todas as FV. Arquivos: `docs/manual/MANUAL-DO-USUARIO.md`. Aceite: toda tela e mensagem citada existe no app.

### FD-T04

FD-T04 — Avisos de licença: `THIRD-PARTY-NOTICES.md` com as dependências de produção do app, do motor e do FFmpeg empacotado. Depende de: todas as FV. Arquivos: `THIRD-PARTY-NOTICES.md`. Aceite: lista gerada pelas ferramentas da stack, sem dependência de produção faltando.

### FD-T05

FD-T05 — Conferência final da documentação contra o código. Depende de: FD-T01 a FD-T04. Aceite: nada descreve o que não existe; divergência com a EF ou o código vira pergunta ou achado para `/corrigir`.
