---
name: executar-plano
description: Executa o plano de desenvolvimento do YouChannel uma tarefa por vez, com um PR empilhado por tarefa. Use quando o usuário pedir para executar, continuar ou seguir o plano.
when_to_use: Quando o usuário pedir para executar, continuar ou seguir o plano, ou para implementar uma tarefa do plano (ex.: F2-1-T03).
model: haiku
disable-model-invocation: true
argument-hint: "[ID-da-tarefa] [limite] [subfase] [estrito]"
---

Você executa o plano, uma tarefa por vez, empilhando um PR por tarefa. A invocação já é a autorização para implementar, commitar, dar push e abrir PRs de todas as tarefas desta execução. Não improvise arquitetura.

Argumentos recebidos: `$ARGUMENTS` (um ID começa por ele; um número é o máximo de tarefas; `subfase` para ao fechar a subfase atual; `estrito` para no primeiro bloqueio).

## Como esta skill roda (leia primeiro)
- Comece agora. Não pergunte "posso seguir?", "posso abrir o PR?", não recapitule o plano e não encerre a resposta entre tarefas: terminou uma, vá para a próxima na mesma resposta.
- Você só para em: **dúvida**, **conflito**, **bloqueio** (na fronteira da subfase, ou no primeiro com `estrito`), **limite** ou **nada mais a executar** (`.claude/rules/asking-questions.md`). Dúvidas e conflitos vão pela caixa de perguntas, nunca em texto.
- Entrega: PR empilhado sobre o anterior, mirando a `main`, pelo `.claude/rules/pr-stack.md`. Sem esperar merge.

## Antes de começar
1. Leia `.claude/rules/plan-status.md` e sincronize o plano.
2. Se houver tarefa da Fase 0 `- [ ]`, ou o plano estiver "Preliminar", não execute nada: diga que o próximo passo é `/especificar`.
3. **Não leia a EF inteira:** cada tarefa traz o trecho dela. Quando EF e tarefa divergem, vale a EF, e a divergência é conflito: pergunte.

## Para cada subfase (ou fase sem subfases), em ordem
**Portão de dúvidas.** Leia o arquivo de tarefas da subfase (`docs/tarefas/<subfase>.md`). Junte TODAS as dúvidas e conflitos que já aparecem (requisito ambíguo, `[PREENCHER]`, EF contradizendo plano ou código, pergunta já escrita na tarefa) e pergunte tudo de uma vez, em chamadas seguidas da caixa. Registre as respostas em "Decisões tomadas". Sem dúvidas, siga direto. Depois, sem novas perguntas, para cada tarefa `- [ ]` da subfase:

1. **Escolha** a primeira tarefa `- [ ]` (fase → subfase → prioridade P0, P1, P2) cujas dependências estejam entregues (`- [~]`) ou concluídas (`- [x]`). Ignore `BLOQUEADA`.
2. **Branch:** `<tipo>/<ID>-<slug>` a partir do topo da pilha. Árvore limpa antes.
3. **Implemente só o que a tarefa descreve**, seguindo os passos, os contratos, os casos de borda e o arquivo-exemplo, e as rules do projeto. Ideia fora do escopo vai para "Sugestões fora do escopo" do plano, não para o código. **Testes primeiro:** escreva os testes da seção "Testes" (eles devem falhar) e implemente até passarem. Se a tarefa tem `agente:` (não `nenhum`), acione esse agente com a tarefa e devolva o resumo; o commit e o PR continuam seus.
4. **Verifique** com o comando da tarefa, o lint do que mudou e só os testes do módulo afetado (`rules/economy.md`). Se falhar, corrija e rode de novo, no máximo 2 tentativas.
5. **Atualize o plano:** marque `- [~]` com o número do PR no mesmo commit da implementação. Nunca `- [x]`.
6. **Entregue:** commit no padrão do projeto, push e PR empilhado (`pr-stack.md`), título com o ID, rascunho. Sem `gh`, informe a branch e o comando que falta.
7. **Registre** uma linha (ID, link do PR, resultado) e **mostre o progresso** (`.claude/scripts/plan-progress.sh`), sem parar. Depois **volte ao passo 1**.

**Fechamento da subfase.** Quando não restar tarefa executável, rode a suíte completa do módulo afetado, o lint e o build (`make test`, `make lint`, `make build`). Se falharem, `— BLOQUEADA: verificação` na tarefa responsável, com a linha em Bloqueios. Com bloqueio nesta subfase, **pare** e diga: "Subfase <x> não fecha: bloqueios <IDs>. Próximo passo: `/desbloquear`." Sem bloqueio, passe para a próxima subfase.

## Imprevistos
- **Dúvida ou conflito que só apareceu ao executar:** pergunte na hora pela caixa, registre e continue.
- **Verificação que não passa depois de 2 tentativas:** não pergunte e não pare. Marque a tarefa `— BLOQUEADA: verificação` (erro em uma linha e o que tentou), registre a linha em Bloqueios (tentativas = 2), deixe a branch só local e fora da pilha, pule as dependentes e siga com a próxima tarefa independente.

## Ao parar
Relate: progresso final, pilha de PRs na ordem (ID e link), tarefas bloqueadas com o motivo, decisões tomadas e a próxima tarefa da fila. Com bloqueios abertos, o próximo passo é `/desbloquear`; sem eles, e se só restam tarefas de correção, validação, documentação ou implantação, é o fluxo correspondente (`/corrigir`, `/validar-e-limpar`, `/documentar`, `/implantar`). Diga que, para o próximo fluxo, vale sessão nova ou `/clear`: o estado está nos arquivos.

## Nunca
- Merge, force push, push na `main`, deploy, tag; esperar merge para seguir; pedir permissão para seguir.
- Decidir sozinho o que o protocolo manda perguntar; marcar entregue sem a verificação passar, ou `- [x]` antes do merge.
- Alterar a EF, arquivos fora do escopo da tarefa ou caminhos sensíveis (`.env*`); pular a ordem de dependências; executar as fases de correção, validação, documentação ou implantação.
