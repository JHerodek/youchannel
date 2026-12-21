---
paths:
  - "docs/PLANO-*.md"
  - "docs/IMPLANTACAO.md"
---

# Estados das tarefas, sincronização, bloqueios e progresso

Vale para todas as skills do plano, em `docs/PLANO-DESENVOLVIMENTO.md` e em `docs/PLANO-CORRECAO.md`. Branch principal: `main`. Remoto: `origin` (`JHerodek/youchannel`). Como esta regra tem `paths:`, ela só carrega sozinha quando o plano é lido: toda skill do plano manda lê-la no primeiro passo.

## Estados
- `- [ ]` **pendente**.
- `- [~]` **entregue, merge pendente**: implementada, verificação passou e PR aberto, mas o merge não aconteceu (CI vermelho, conflito, branch protegida). É a exceção, não o caminho normal. Formato: `- [~] F2-1-T03 … — entregue (PR #42, merge pendente: <motivo>)`.
- `- [x]` **concluída**: o PR foi mergeado na `main`. Formato: `- [x] F2-1-T03 … — concluída (PR #42, merge em <data>)`. Merge numa branch que não seja a `main` não conta. Quem marca é o próprio fluxo, no PR da tarefa, logo antes do merge (ver "Entrega na `main`"), ou a sincronização, para PR mergeado por fora.
- **Bloqueada:** a tarefa continua `- [ ]`, com o sufixo `— BLOQUEADA: <tipo>: <motivo>` na linha, e ganha uma linha na tabela Bloqueios (abaixo).
- Para dependências e pré-condições dos fluxos, só `- [x]` vale como pronto: cada branch sai da `main`, então o código da dependência precisa estar nela. Para o projeto ser concluído, todas as tarefas precisam estar `- [x]`.
- Tarefa sem PR próprio, como `FC-T00`, é concluída quando todas as tarefas que a compõem estiverem concluídas.

## Sincronização (primeiro passo de toda skill do plano)
1. Atualize a referência da principal: `git fetch origin main`.
2. Para cada tarefa `- [~]`, ache o PR ou a branch dela (o ID está no nome) e confira se já está na `main`: PR com estado `MERGED` e base `main` (`gh pr view <n> --json state,baseRefName,mergedAt`, ou `gh api repos/JHerodek/youchannel/pulls/<n>`) ou o último commit da branch contido na principal (`git merge-base --is-ancestor <commit> origin/main`).
3. Marque essas tarefas `- [x]`, com o PR e a data do merge, no próximo commit do fluxo. Nunca faça commit direto na `main` só para isso.
4. PR fechado sem merge: volte a tarefa para `- [ ]` com a nota "PR #<n> fechado sem merge" e trate como conflito (caixa: refazer, descartar ou outro caminho).
5. No relatório do fluxo, diga quantas tarefas a sincronização concluiu.
6. **Triagem de bloqueios:** liste os bloqueios abertos da tabela Bloqueios, primeiro os que travam outras tarefas, depois os mais antigos. Se o fluxo não é `/desbloquear` e há bloqueio numa fase ou subfase anterior à que ele vai trabalhar, pare e diga que o próximo passo é `/desbloquear`.
7. **Ordem das fases:** o fluxo só começa com as fases anteriores à dele concluídas (`- [x]`): `/corrigir` exige as de desenvolvimento; `/validar-e-limpar`, `FC-T00`; `/documentar`, as `FV`; `/implantar`, as `FD`. Faltando, pare e diga qual fluxo rodar. (`/especificar`, `/desbloquear` e `/criar-agente` não têm essa exigência.)

## Entrega na `main` (todo fluxo que abre PR)
Quem abre o PR faz o merge, logo depois de verificar a tarefa. Não há pilha de PRs (decisão de 2026-12-21).
1. Crie a branch a partir da `main` atualizada (`git fetch origin main`, depois `origin/main`).
2. Rode a verificação do fluxo (critério de aceite, `make lint`, `make test` e o que mais o fluxo pedir). Só siga com tudo verde.
3. Dê push da branch e abra o PR com base `main` (`gh pr create --base main`; se o `gh` só tiver a API REST, `POST repos/{owner}/{repo}/pulls`).
4. Com o número do PR, faça na mesma branch o commit `docs(plano): ...` que marca a tarefa `- [x] … — concluída (PR #<n>, merge em <data>)`.
5. Se o repositório roda CI no PR, espere o resultado (`gh pr checks <n> --watch`, ou os check runs do último commit pela API REST). CI vermelho bloqueia o merge.
6. Faça o merge com merge commit (`gh pr merge <n> --merge`, ou `PUT repos/{owner}/{repo}/pulls/<n>/merge` com `merge_method=merge`).
7. Se o CI ficar vermelho ou o merge for recusado (conflito, proteção da branch), corrija na própria branch, no máximo 2 tentativas, sem force push (conflito: faça merge da `main` na branch). Se persistir, troque a marca para `- [~] … — entregue (PR #<n>, merge pendente: <motivo>)` com um commit na branch, avise no relatório e siga com a próxima tarefa independente; quem depende dela espera.

Nunca: force push, push direto na `main`, merge com verificação ou CI vermelho, merge de PR aberto por uma pessoa ou por outro fluxo (exceto o `/implantar`, que integra os PRs do plano com merge pendente). Tag e release continuam só pelo `/implantar`.

## Bloqueios
Toda tarefa bloqueada tem uma linha na tabela **Bloqueios** de `docs/PLANO-DESENVOLVIMENTO.md` (inclusive as do plano de correção): ID da tarefa; tipo (`dúvida`, `conflito`, `verificação`, `externo`, `terceiro`); causa em uma linha; o que desbloqueia; dono (`usuário`, `Claude` ou `terceiro`); desde (data); tentativas; acompanhar em (data, só para `terceiro`).
- **Bloqueio é resolvido, nunca esquecido nem descartado.** A linha só sai quando a tarefa volta a `- [ ]` ou é concluída, ou quando uma mudança de EF aprovada (`/especificar mudanca`) ou uma decisão registrada do usuário a encerra; a resolução vai para "Decisões tomadas".
- **A trava.** No `/executar-plano`, as tarefas independentes da mesma subfase seguem e as que dependem da bloqueada são puladas. Uma subfase (ou fase sem subfases) **só fecha com zero bloqueios nela**: se sobrou algum, o fluxo para ali e manda `/desbloquear`. A fase seguinte, e cada fluxo depois dela (`/corrigir`, `/validar-e-limpar`, `/documentar`, `/implantar`), só começa com zero bloqueios nas fases anteriores. Bloqueio da própria fase do fluxo não o impede de rodar. Com `estrito`, o `/executar-plano` para no primeiro bloqueio.
- **Tentativas.** `verificação`: o executor tenta 2 vezes antes de bloquear; depois do `/desbloquear`, tenta mais 2; se falhar de novo (tentativas = 4), o `/desbloquear` vai direto para a caixa (alterar a tarefa, mudar o requisito ou aceitar uma decisão do usuário). `dúvida`, `conflito` e `externo` não têm tentativas: vão direto para a caixa. `terceiro` espera, aberto e visível.
- **Sem usuário disponível** (CI): registre a linha e pare no fim da subfase; nunca chute.

## Progresso
Ao fim de cada tarefa e no relatório final, mostre uma linha **calculada pelo script**, nunca de memória, sem parar o fluxo:

```bash
.claude/scripts/plan-progress.sh [prefixo]
```

Exemplo de saída: `Progresso: 12/48 tarefas (25%): 9 concluídas, 3 entregues, 1 bloqueada (F3-1-T04) | Fase 3-2: 2/5 (40%)`.
- Total: todas as tarefas de `docs/PLANO-DESENVOLVIMENTO.md` mais as `FC<n>-Txx` já criadas em `docs/PLANO-CORRECAO.md`. Feita = `- [x]` ou `- [~]`; a linha separa concluídas (na `main`) de entregues (merge pendente).
- O prefixo opcional (`F3-2`, `FC2`, `FV`) mostra depois do `|` a fase, subfase ou rodada atual.
- Tarefas bloqueadas contam no total e a linha lista os IDs delas.
