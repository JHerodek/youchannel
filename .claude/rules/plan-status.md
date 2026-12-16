# Estados das tarefas e sincronização

Vale para todas as skills do plano, em `docs/PLANO-DESENVOLVIMENTO.md` e em `docs/PLANO-CORRECAO.md`. Branch principal: `main`. Remoto: `origin` (`JHerodek/youchannel`).

## Estados
- `- [ ]` **pendente**.
- `- [~]` **entregue, merge pendente**: implementada, verificação passou e PR aberto, mas o merge não aconteceu (CI vermelho, conflito, branch protegida). É a exceção, não o caminho normal. Formato: `- [~] F2-1-T03 … — entregue (PR #42, merge pendente: <motivo>)`.
- `- [x]` **concluída**: o PR foi mergeado na `main`. Formato: `- [x] F2-1-T03 … — concluída (PR #42, merge em <data>)`. Merge numa branch que não seja a `main` não conta. Quem marca é o próprio fluxo, no PR da tarefa, logo antes do merge (ver "Entrega na `main`"), ou a sincronização, para PR mergeado por fora.
- `BLOQUEADA: <motivo>`: não pode seguir; o motivo diz o que falta.
- Para dependências e pré-condições dos fluxos, só `- [x]` vale como pronto: cada branch sai da `main`, então o código da dependência precisa estar nela. Para o projeto ser concluído, todas as tarefas precisam estar `- [x]`.
- Tarefa sem PR próprio, como `FC-T00`, é concluída quando todas as tarefas que a compõem estiverem concluídas.

## Sincronização (primeiro passo de toda skill do plano)
1. Atualize a referência da principal: `git fetch origin main`.
2. Para cada tarefa `- [~]`, ache o PR ou a branch dela (o ID está no nome) e confira se já está na `main`: PR com estado `MERGED` e base `main` (`gh pr view <n> --json state,baseRefName,mergedAt`) ou o último commit da branch contido na principal (`git merge-base --is-ancestor <commit> origin/main`).
3. Marque essas tarefas `- [x]`, com o PR e a data do merge, no próximo commit do fluxo. Nunca faça commit direto na `main` só para isso.
4. PR fechado sem merge: volte a tarefa para `- [ ]` com a nota "PR #<n> fechado sem merge" e pergunte pela caixa de perguntas se ela deve ser refeita.
5. No relatório do fluxo, diga quantas tarefas a sincronização concluiu.

## Entrega na `main` (todo fluxo que abre PR)
Quem abre o PR faz o merge, logo depois de verificar a tarefa. Não há pilha de PRs.
1. Crie a branch a partir da `main` atualizada (`git fetch origin main`, depois `origin/main`).
2. Rode a verificação do fluxo (critério de aceite, `make lint`, `make test` e o que mais o fluxo pedir). Só siga com tudo verde.
3. Dê push da branch e abra o PR com base `main` (`gh pr create --base main`; se o `gh` só tiver a API REST, `POST repos/{owner}/{repo}/pulls`).
4. Com o número do PR, faça na mesma branch o commit `docs(plano): ...` que marca a tarefa `- [x] … — concluída (PR #<n>, merge em <data>)`.
5. Se o repositório roda CI no PR, espere o resultado (`gh pr checks <n> --watch`, ou os check runs do último commit pela API REST). CI vermelho bloqueia o merge.
6. Faça o merge com merge commit (`gh pr merge <n> --merge`, ou `PUT repos/{owner}/{repo}/pulls/<n>/merge` com `merge_method=merge`).
7. Se o CI ficar vermelho ou o merge for recusado (conflito, proteção da branch), corrija na própria branch, no máximo 2 tentativas, sem force push (conflito: faça merge da `main` na branch). Se persistir, troque a marca para `- [~] … — entregue (PR #<n>, merge pendente: <motivo>)` com um commit na branch, avise no relatório e siga com a próxima tarefa independente; quem depende dela espera.

Nunca: force push, push direto na `main`, merge com verificação ou CI vermelho, merge de PR aberto por uma pessoa ou por outro fluxo (exceto o `/implantar`, que integra os PRs do plano com merge pendente). Tag e release continuam só pelo `/implantar`.
