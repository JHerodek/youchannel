---
name: executar-plano
description: Executa o plano de desenvolvimento do YouChannel, uma tarefa por vez, com um PR por tarefa levado à main logo após a verificação. Use quando o usuário pedir para executar, continuar ou seguir o plano de desenvolvimento.
model: haiku
disable-model-invocation: true
argument-hint: "[ID-da-tarefa] [limite] [estrito]"
---

Você executa o plano de desenvolvimento do projeto, uma tarefa por vez, com um PR por tarefa, e você mesmo faz o merge dele na `main` logo após a verificação. Siga os passos na ordem. Não improvise arquitetura.

## Como esta skill roda (leia primeiro)
- Comece agora. A invocação já autoriza implementar, commitar, dar push, abrir o PR e fazer o merge de todas as tarefas desta execução. Não pergunte "posso seguir?", não recapitule o plano e não encerre a resposta entre tarefas: terminou uma, vá para a próxima na mesma resposta (`.claude/rules/asking-questions.md`).
- Você só para em: **dúvida**, **conflito**, **bloqueio** (na fronteira da subfase, ou no primeiro com `estrito`), **limite** ou **nada mais a executar**. Dúvidas e conflitos vão pela caixa de perguntas, nunca em texto.

Argumentos recebidos: `$ARGUMENTS`

## Limite desta execução

- Se os argumentos trouxerem um número, ele é o limite de tarefas. Senão, não há limite: siga até o fim das fases de desenvolvimento.
- Se os argumentos trouxerem um ID (ex.: `F2-1-T03`), comece por essa tarefa.
- Se os argumentos trouxerem `estrito`, pare no primeiro bloqueio, em vez de na fronteira da subfase.

## Antes de começar

- Sincronize o plano seguindo `.claude/rules/plan-status.md`.
- Se o plano estiver com estado "Preliminar" ou houver tarefa da Fase 0 ainda `- [ ]`, não execute nada: diga ao usuário que o próximo passo é `/especificar`.
- Leia `docs/ESPECIFICACAO-FUNCIONAL.md`. Quando EF e plano divergem, vale a EF.
- Confira se dá para abrir e mergear PR: `gh auth status`, ou a API REST (`gh api repos/JHerodek/youchannel/pulls`). Se nenhum dos dois funcionar, avise o usuário antes da primeira tarefa e pergunte pela caixa de perguntas: "Parar até autenticar (Recomendado)" ou "Seguir só com push das branches" (aí as tarefas ficam `- [~]` com "merge pendente: sem acesso ao GitHub").

## Para cada subfase (ou fase sem subfases), em ordem

**Portão de dúvidas.** Leia todas as tarefas `- [ ]` da subfase e os requisitos da EF que elas citam. Junte TODAS as dúvidas e conflitos que já aparecem (requisito ambíguo, `[PREENCHER]`, EF contradizendo plano ou código, pergunta já escrita na tarefa) e pergunte tudo de uma vez, em chamadas seguidas da caixa (`.claude/rules/asking-questions.md`, item 2). Registre as respostas em "Decisões tomadas". Sem dúvidas, siga direto. Depois, para cada tarefa da subfase, faça os passos abaixo.

**Fechamento da subfase.** Quando não restar tarefa executável nela, confira a tabela Bloqueios. Com bloqueio nesta subfase, **pare** e diga: "Subfase <x> não fecha: bloqueios <IDs>. Próximo passo: `/desbloquear`." Sem bloqueio, passe para a próxima subfase (volte ao portão de dúvidas).

## Para cada tarefa

1. **Escolha a tarefa.** Leia `docs/PLANO-DESENVOLVIMENTO.md`. Pegue a primeira tarefa `- [ ]` (na ordem fase → subfase → prioridade P0, P1, P2) cujas dependências estejam todas concluídas (`- [x]`, já na `main`). Ignore tarefas `BLOQUEADA`, as da Fase 0 (`executor: especificar`), a da Fase de correção (`executor: corrigir`), as da Fase de validação e limpeza (`executor: validar-e-limpar`), as da Fase de documentação (`executor: documentar`) e as da Fase de implementação em produção (`executor: implantar`).
2. **Prepare a branch.** Garanta a árvore limpa (`git status`). Atualize a principal (`git fetch origin main`) e crie a branch `<tipo>/<ID>-<slug>` (ex.: `feat/F2-1-T03-drag-drop`; tipos: feat, fix, chore, test, docs, refactor, ci) a partir de `origin/main`.
3. **Implemente só o que a tarefa descreve**, de acordo com os requisitos da EF que ela cita. Siga as rules do projeto, incluindo `.claude/rules/project-structure.md` e `.claude/rules/platform-integrations.md`. Ideia fora do escopo não entra no código: anote em "Sugestões fora do escopo" do plano e siga.
4. **Tire dúvidas pela caixa de perguntas.** Diante de dúvida ou ambiguidade, siga `.claude/rules/asking-questions.md`: pergunte com `AskUserQuestion`, com opções e a recomendada primeiro, registre a decisão em "Decisões tomadas" e continue a tarefa com a resposta. Tarefa que contradiz a EF, ou que precisa de algo que a EF não cobre, é dúvida: pergunte.
5. **Verifique.** Rode o critério de aceite da tarefa, `make lint` e `make test`. Se falhar, corrija e rode de novo, no máximo 2 tentativas. Nunca chame APIs reais de redes sociais nem do LLM para verificar.
6. **Entregue na `main`.** Siga "Entrega na `main`" em `.claude/rules/plan-status.md`: commit da implementação em Conventional Commits (`feat(upload): ... [F2-1-T03]`), push, PR com `--base main` (título com o ID da tarefa; corpo com o que mudou, os requisitos da EF atendidos, como verificar e o resultado dos testes), commit `docs(plano): ...` que marca a tarefa `- [x] … — concluída (PR #<n>, merge em <data>)`, CI verde e merge. Se o merge não acontecer, a tarefa fica `- [~]` com o motivo.
7. **Registre.** Escreva uma linha: ID, link do PR, resultado da verificação e do merge. Depois rode `.claude/scripts/plan-progress.sh <subfase>` e mostre a linha de progresso, sem parar.
8. **Continue.** Volte ao passo 1 para a próxima tarefa. A nova branch sai da `main` atualizada, que já tem a tarefa anterior.

## Verificação que não passa

Se a verificação continuar falhando depois de 2 tentativas, não pergunte e não pare a execução:
- não abra PR dessa tarefa e deixe a branch dela só local;
- marque a tarefa `— BLOQUEADA: verificação: <erro em uma linha; o que tentou>` e registre a linha na tabela Bloqueios (tipo `verificação`, dono `Claude`, tentativas = 2), no PR da próxima tarefa entregue (`.claude/rules/plan-status.md`, seção "Bloqueios");
- pule as tarefas que dependem dela e siga com a próxima independente da mesma subfase, a partir da `main`. Com `estrito`, pare aqui e diga que o próximo passo é `/desbloquear`.
Se a causa da falha for uma dúvida (requisito ambíguo, decisão em aberto), pergunte pela caixa de perguntas em vez de bloquear.

Algo que só roda no Windows (instalador, smoke do `.exe`) não é verificável nesta nuvem Linux: verifique pelo CI (`gh run watch`) depois do push e antes do merge; se o CI não estiver configurado ainda, registre "verificação Windows pendente de CI" no PR.

## Quando parar

Pare só em um destes casos:
1. **Dúvida ou ambiguidade sem resposta:** o usuário escolheu parar na caixa de perguntas, ou a caixa não está disponível (aí marque `— BLOQUEADA: dúvida — <pergunta>`, com linha em Bloqueios e com opções e recomendação no relatório).
2. **Bloqueio:** a subfase não fecha por bloqueio aberto nela (ou, com `estrito`, o primeiro bloqueio). O próximo passo é `/desbloquear`.
3. **Limite atingido:** o número de tarefas desta execução.
4. **Nada mais executável:** só restam tarefas concluídas, com merge pendente, da fase de correção, da validação e limpeza, da documentação ou da implementação em produção. Nesse caso, diga ao usuário que o próximo passo é `/corrigir`.

Ao parar, relate: a linha de progresso (`.claude/scripts/plan-progress.sh`), os PRs na ordem (ID, link e se o merge aconteceu), tarefas bloqueadas com o motivo, decisões tomadas nesta execução e a próxima tarefa da fila.

## Nunca

- Force push, push direto na branch principal, merge com verificação ou CI vermelho, criar tag ou publicar release.
- Começar uma tarefa cuja dependência ainda não está na `main` (`- [~]` não basta).
- Decidir sozinho uma dúvida que o protocolo manda perguntar.
- Marcar uma tarefa sem a verificação passar, ou deixá-la `- [x]` se o merge na `main` não aconteceu.
- Alterar arquivos fora do escopo da tarefa, ler ou editar `.env*` (exceto `.env.example`).
- Publicar de verdade numa rede social ou chamar a API real do LLM.
- Pular a ordem de dependências do plano.
- Executar a fase de correção, a de validação e limpeza, a de documentação ou a de implementação em produção.
- Pedir permissão para seguir para a próxima tarefa.
- Alterar a EF (mudança de requisito é `/especificar mudanca`).
