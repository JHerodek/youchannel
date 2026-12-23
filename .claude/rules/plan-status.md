---
paths:
  - docs/PLANO-*.md
  - docs/IMPLANTACAO.md
---

# Estados das tarefas, sincronização, bloqueios e progresso

Vale para todas as skills do plano, em `docs/PLANO-DESENVOLVIMENTO.md` e `docs/PLANO-CORRECAO.md`. Como esta regra tem `paths:`, ela só carrega quando o plano é lido: toda skill do plano manda lê-la no primeiro passo.

O mecanismo de PRs (branches empilhadas, integração) está em `.claude/rules/pr-stack.md`.

## Estado da tarefa
O estado vive **só** no índice do plano (uma linha por tarefa). O detalhe em `docs/tarefas/<fase ou subfase>.md` não tem caixas.

- `- [ ]` **pendente**.
- `- [~]` **entregue**: implementada, verificação passou e PR aberto (empilhado, `pr-stack.md`). Formato: `- [~] F2-1-T03 … — entregue (PR #42)`. Marcada pelo executor no commit da própria tarefa.
- `- [x]` **concluída**: PR mergeado na `main`. Formato: `- [x] F2-1-T03 … — concluída (PR #42, merge em <data>)`. Merge numa branch da pilha não conta. Quem marca é a sincronização (PR já mergeado) ou o último PR do `/implantar`.
- **Bloqueada:** continua `- [ ]`, com o sufixo `— BLOQUEADA: <tipo>: <motivo>` na linha, e uma linha na tabela Bloqueios.
- Para dependências e pré-condições dos fluxos, `- [~]` vale como pronto, porque a pilha não espera merge. Para o projeto ser concluído, tudo precisa estar `- [x]`.
- Tarefa sem PR próprio (`FC-T00`) conclui quando as que a compõem concluírem.

## Sincronização (primeiro passo de toda skill do plano)
1. Atualize a referência da `main`: `git fetch origin main`.
2. Para cada tarefa `- [~]`, ache o PR (o ID está no nome da branch) e confira se já foi mergeado: `gh pr view <n> --json state,mergedAt,baseRefName`, ou `gh api repos/JHerodek/youchannel/pulls/<n>`. Conta como concluída quando o PR estiver `MERGED` com base `main` ou o último commit da branch estiver contido na `main` (`git merge-base --is-ancestor`).
3. Marque essas tarefas `- [x]`, com PR e data, no próximo commit do fluxo. Nunca faça commit direto na `main` só para isso.
4. PR fechado sem merge: volte a tarefa para `- [ ]` com a nota "PR #<n> fechado sem merge" e trate como conflito (caixa: refazer, descartar ou outro caminho).
5. Diga no relatório quantas tarefas a sincronização concluiu.
6. **Triagem de bloqueios:** liste os bloqueios abertos, primeiro os que travam outras tarefas e depois os mais antigos. Se o fluxo não é `/desbloquear` e há bloqueio em fase ou subfase anterior à que ele vai trabalhar, pare e diga que o próximo passo é `/desbloquear`.
7. **Ordem das fases:** o fluxo só começa com as fases anteriores à dele entregues (`- [~]` ou `- [x]`): `/corrigir` exige as de desenvolvimento; `/validar-e-limpar`, `FC-T00`; `/documentar`, as `FV`; `/implantar`, as `FD`. Faltando, pare e diga qual fluxo rodar. (`/especificar`, `/desbloquear` e `/criar-agente` não têm essa exigência.)

## Bloqueios
Toda tarefa `BLOQUEADA` tem uma linha na tabela **Bloqueios** de `docs/PLANO-DESENVOLVIMENTO.md` (inclusive as `FC<n>-T<nn>` do plano de correção): ID; tipo (`dúvida`, `conflito`, `verificação`, `externo`, `terceiro`); causa em uma linha; o que desbloqueia; dono (`usuário`, `Claude` ou `terceiro`); desde (data); tentativas; acompanhar em (data, para `terceiro`).
- **Bloqueio é resolvido, nunca esquecido nem descartado.** A linha só sai quando a tarefa volta a `- [ ]` ou é concluída, ou quando uma decisão registrada do usuário ou uma mudança de EF aprovada a encerra; a resolução vai para "Decisões tomadas".
- **A trava.** No `/executar-plano`, as tarefas independentes da mesma subfase seguem e as que dependem da bloqueada são puladas. Uma subfase (ou fase sem subfases) **só fecha com zero bloqueios nela**: se sobrou algum, o fluxo para ali e manda `/desbloquear`. A fase seguinte, e cada fluxo depois dela, só começa com zero bloqueios nas fases anteriores. Com `estrito`, o `/executar-plano` para no primeiro bloqueio.
- **Tentativas.** `verificação`: o executor tenta 2 vezes antes de bloquear; depois do `/desbloquear`, tenta mais 2; se falhar de novo (tentativas = 4), o `/desbloquear` vai direto para a caixa. `dúvida`, `conflito` e `externo` não têm tentativas: vão direto para a caixa. `terceiro` espera, aberto e visível.
- **Sem usuário disponível** (CI): registre a linha e pare no fim da subfase; nunca chute.

## Progresso
Ao fim de cada tarefa e no relatório final, mostre a linha calculada pelo script, nunca de memória, sem parar o fluxo:

```bash
.claude/scripts/plan-progress.sh [prefixo]
```

Exemplo: `Progresso: 12/48 tarefas (25%): 9 concluídas, 3 entregues, 1 bloqueada (F3-1-T04) | Fase 3-2: 2/5 (40%)`.
- Total: todas as tarefas de `docs/PLANO-DESENVOLVIMENTO.md` e as `FC<n>-T<nn>` já criadas em `docs/PLANO-CORRECAO.md`. Feita = `- [x]` ou `- [~]`; a linha separa concluídas (na `main`) de entregues (PR aberto).
- O prefixo opcional (`F3-2`, `FC1`, `FV`) mostra depois do `|` a fase, subfase ou rodada atual.
