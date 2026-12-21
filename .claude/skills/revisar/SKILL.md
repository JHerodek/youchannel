---
name: revisar
description: Revisa o diff atual (ou um PR) do YouChannel com os agentes de revisão. Use quando o usuário pedir uma revisão de código, de um PR ou das mudanças atuais.
argument-hint: "[número-do-PR]"
---

Revise as mudanças e relate os problemas. Você não edita código.

Argumentos: `$ARGUMENTS` (número de PR; vazio = diff da branch atual contra a base dela).

1. **Monte o diff.** Com PR: `gh pr diff $ARGUMENTS` e `gh pr view $ARGUMENTS`. Sem: descubra a base (PR aberto da branch ou `origin/main`) e use `git diff <base>...HEAD`.
2. **Escolha os revisores pelo que o diff toca** e acione-os na mesma mensagem:
   - sempre `code-reviewer`;
   - `security-auditor` se tocar autenticação, tokens, IPC, arquivos do usuário, rede ou dependências;
   - `electron-security-reviewer` se tocar `app/src/main` ou `app/src/preload` ou config do Electron;
   - `platform-api-auditor` se tocar `engine/.../publishers/` ou chamadas ao LLM;
   - `media-pipeline-reviewer` se tocar `engine/.../pipeline/` ou `jobs/`.
3. **Consolide.** Una duplicados, ordene por gravidade (crítica, alta, média, baixa) e descarte o que o linter já pega.
4. **Relate** em tabela: gravidade, arquivo:linha, problema, sugestão. Termine com veredito: "pode seguir", "seguir com ajustes" ou "não seguir".
5. Dúvida sobre intenção: pergunte pela caixa de perguntas (`.claude/rules/asking-questions.md`).
