---
name: executar-plano
description: Executa o plano de desenvolvimento do YouChannel, uma tarefa por vez, com um PR empilhado por tarefa. Use quando o usuário pedir para executar, continuar ou seguir o plano de desenvolvimento.
model: haiku
disable-model-invocation: true
argument-hint: "[ID-da-tarefa] [limite]"
---

Você executa o plano de desenvolvimento do projeto, uma tarefa por vez, empilhando um PR por tarefa. Siga os passos na ordem. Não improvise arquitetura.

Argumentos recebidos: `$ARGUMENTS`

## Limite desta execução

- Se os argumentos trouxerem um número, ele é o limite de tarefas. Senão, não há limite: siga até o fim do plano.
- Se os argumentos trouxerem um ID (ex.: `F2-1-T03`), comece por essa tarefa.

## Antes de começar

- Sincronize o plano seguindo `.claude/rules/plan-status.md`.
- Se o plano estiver com estado "Preliminar" ou houver tarefa da Fase 0 ainda `- [ ]`, não execute nada: diga ao usuário que o próximo passo é `/especificar`.
- Leia `docs/ESPECIFICACAO-FUNCIONAL.md`. Quando EF e plano divergem, vale a EF.
- Confira `gh auth status`. Se o `gh` não estiver autenticado, avise o usuário antes da primeira tarefa e pergunte pela caixa de perguntas: "Parar até autenticar (Recomendado)" ou "Seguir só com push das branches".

## Para cada tarefa

1. **Escolha a tarefa.** Leia `docs/PLANO-DESENVOLVIMENTO.md`. Pegue a primeira tarefa `- [ ]` (na ordem fase → subfase → prioridade P0, P1, P2) cujas dependências estejam todas entregues (`- [~]`) ou concluídas (`- [x]`). Ignore tarefas `BLOQUEADA`, as da Fase 0 (`executor: especificar`), a da Fase de correção (`executor: corrigir`), as da Fase de validação e limpeza (`executor: sonnet`) e as da Fase de implementação em produção (`executor: implantar`).
2. **Prepare a branch empilhada.** Garanta a árvore limpa (`git status`). Crie a branch `<tipo>/<ID>-<slug>` (ex.: `feat/F2-1-T03-drag-drop`; tipos: feat, fix, chore, test, docs, refactor, ci) a partir do **topo da pilha**: a branch da última tarefa entregue nesta execução. Na primeira tarefa da execução, o topo é a branch mais recente do plano com PR ainda aberto (`gh pr list --state open`); se não houver nenhuma, use `origin/main` atualizada. Não espere merge.
3. **Implemente só o que a tarefa descreve**, de acordo com os requisitos da EF que ela cita. Siga as rules do projeto, incluindo `.claude/rules/project-structure.md` e `.claude/rules/platform-integrations.md`. Ideia fora do escopo não entra no código: anote em "Sugestões fora do escopo" do plano e siga.
4. **Tire dúvidas pela caixa de perguntas.** Diante de dúvida ou ambiguidade, siga `.claude/rules/asking-questions.md`: pergunte com `AskUserQuestion`, com opções e a recomendada primeiro, registre a decisão em "Decisões tomadas" e continue a tarefa com a resposta. Tarefa que contradiz a EF, ou que precisa de algo que a EF não cobre, é dúvida: pergunte.
5. **Verifique.** Rode o critério de aceite da tarefa, `make lint` e `make test`. Se falhar, corrija e rode de novo, no máximo 2 tentativas. Nunca chame APIs reais de redes sociais nem do LLM para verificar.
6. **Atualize o plano.** Marque a tarefa como entregue (`- [~] <ID> … — entregue (PR #<n>)`) no mesmo commit da implementação (preencha o número depois de abrir o PR, com um commit `docs(plano): ...` na mesma branch, se preciso). Não marque `- [x]`: a tarefa só é concluída depois do merge do PR na main, e quem registra isso é a sincronização.
7. **Entregue.** Faça o commit em Conventional Commits (`feat(upload): ... [F2-1-T03]`) e dê push da branch (`git push -u origin <branch>`). Abra o PR com `gh pr create --base <branch-anterior-da-pilha>` (ou `--base main` se a pilha estiver vazia): título com o ID da tarefa; corpo com o que mudou, os requisitos da EF atendidos, como verificar, o resultado dos testes e a linha "Empilhado sobre #<PR anterior>". Se o `gh` não estiver disponível, informe a branch e o comando que falta.
8. **Registre.** Escreva uma linha: ID, link do PR, resultado da verificação.
9. **Continue.** Volte ao passo 1 para a próxima tarefa. A nova branch sai da branch que você acabou de entregar.

## Verificação que não passa

Se a verificação continuar falhando depois de 2 tentativas, não pare a execução:
- não abra PR dessa tarefa e deixe a branch dela só local;
- marque a tarefa `BLOQUEADA: <motivo>` no plano, no commit da próxima tarefa entregue;
- pule as tarefas que dependem dela e siga com a próxima independente, empilhada sobre o último PR aberto com sucesso.
Se a causa da falha for uma dúvida (requisito ambíguo, decisão em aberto), pergunte pela caixa de perguntas em vez de bloquear.

Algo que só roda no Windows (instalador, smoke do `.exe`) não é verificável nesta nuvem Linux: verifique pelo CI (`gh run watch`) depois do push; se o CI não estiver configurado ainda, registre "verificação Windows pendente de CI" no PR.

## Quando parar

Pare só em um destes casos:
1. **Dúvida ou ambiguidade sem resposta:** o usuário escolheu parar na caixa de perguntas, ou a caixa não está disponível (aí marque `BLOQUEADA: dúvida — <pergunta>`, com opções e recomendação no relatório).
2. **Limite atingido:** o número de tarefas desta execução.
3. **Nada mais executável:** só restam tarefas entregues, concluídas, bloqueadas, da fase de correção, da validação e limpeza ou da implementação em produção. Nesse caso, diga ao usuário que o próximo passo é `/corrigir`.

Ao parar, relate: a pilha de PRs na ordem (ID e link de cada um), tarefas bloqueadas com o motivo, decisões tomadas nesta execução e a próxima tarefa da fila.

## Nunca

- Fazer merge, force push, push na branch principal, criar tag ou publicar release.
- Esperar merge para seguir para a próxima tarefa.
- Decidir sozinho uma dúvida que o protocolo manda perguntar.
- Marcar uma tarefa como entregue sem a verificação passar, ou como concluída (`- [x]`) antes do merge na main.
- Alterar arquivos fora do escopo da tarefa, ler ou editar `.env*` (exceto `.env.example`).
- Publicar de verdade numa rede social ou chamar a API real do LLM.
- Pular a ordem de dependências do plano.
- Executar a fase de correção, a de validação e limpeza ou a de implementação em produção.
- Alterar a EF (mudança de requisito é `/especificar mudanca`).
