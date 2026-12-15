---
name: fix-issue
description: Corrige uma issue do GitHub do YouChannel com teste de regressão e abre um PR. Use quando o usuário pedir para corrigir ou resolver uma issue pelo número.
disable-model-invocation: true
argument-hint: "<número-da-issue>"
---

Corrija a issue `$ARGUMENTS` com teste de regressão e abra um PR. Siga os passos na ordem.

1. **Leia a issue:** `gh issue view $ARGUMENTS --comments`. Se ela pedir funcionalidade nova ou mudar requisito, não corrija: diga que o caminho é `/especificar mudanca` e pare.
2. **Confira a EF** (`docs/ESPECIFICACAO-FUNCIONAL.md`): o comportamento esperado está lá? Se a issue contradiz a EF ou é ambígua, pergunte pela caixa de perguntas (`.claude/rules/asking-questions.md`).
3. **Branch:** árvore limpa, `git fetch origin main`, crie `fix/issue-$ARGUMENTS-<slug>` a partir de `origin/main` (ou do topo da pilha aberta, se a correção depender dela; pergunte se não estiver claro).
4. **Reproduza:** escreva primeiro o teste de regressão e confirme que ele falha.
5. **Corrija a causa**, sem refatorar nem mudar nada fora da issue.
6. **Verifique:** teste novo, `make test`, `make lint` (no máximo 2 tentativas).
7. **Entregue:** commit `fix(<escopo>): ... (closes #$ARGUMENTS)`, `git push -u origin <branch>`, `gh pr create --base <base>` com causa, correção, teste e resultado.

Nunca: merge, force push, push na `main`, publicação real em rede social, ler `.env*`.
