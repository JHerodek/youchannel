# Estados das tarefas e sincronização

Vale para todas as skills do plano, em `docs/PLANO-DESENVOLVIMENTO.md` e em `docs/PLANO-CORRECAO.md`. Branch principal: `main`. Remoto: `origin` (`JHerodek/youchannel`).

## Estados
- `- [ ]` **pendente**.
- `- [~]` **entregue**: implementada, verificação passou e PR aberto. Formato: `- [~] F2-1-T03 … — entregue (PR #42)`. Quem marca é a skill que entregou, no commit da própria tarefa.
- `- [x]` **concluída**: o PR foi mergeado na `main`. Formato: `- [x] F2-1-T03 … — concluída (PR #42, merge em <data>)`. Merge numa branch da pilha não conta. Quem marca é só a sincronização (e o último PR do `/implantar`).
- `BLOQUEADA: <motivo>`: não pode seguir; o motivo diz o que falta.
- Para dependências e pré-condições dos fluxos, `- [~]` vale como pronto, porque a pilha não espera merge. Para o projeto ser concluído, todas as tarefas precisam estar `- [x]`.
- Tarefa sem PR próprio, como `FC-T00`, é concluída quando todas as tarefas que a compõem estiverem concluídas.

## Sincronização (primeiro passo de toda skill do plano)
1. Atualize a referência da principal: `git fetch origin main`.
2. Para cada tarefa `- [~]`, ache o PR ou a branch dela (o ID está no nome) e confira se já está na `main`: PR com estado `MERGED` e base `main` (`gh pr view <n> --json state,baseRefName,mergedAt`) ou o último commit da branch contido na principal (`git merge-base --is-ancestor <commit> origin/main`).
3. Marque essas tarefas `- [x]`, com o PR e a data do merge, no próximo commit do fluxo. Nunca faça commit direto na `main` só para isso.
4. PR fechado sem merge: volte a tarefa para `- [ ]` com a nota "PR #<n> fechado sem merge" e pergunte pela caixa de perguntas se ela deve ser refeita.
5. No relatório do fluxo, diga quantas tarefas a sincronização concluiu.
