---
name: corrigir
description: Conduz a fase de correção do YouChannel em ciclo — dois auditores Opus em paralelo procuram bugs e falhas de lógica, os achados confirmados viram tarefas corrigidas com teste de regressão, até uma rodada limpa. Use quando o usuário pedir para procurar bugs, auditar o código, rodar a fase de correção ou continuar o ciclo de correção.
model: sonnet
disable-model-invocation: true
argument-hint: "[limite-de-rodadas | continuar]"
---

Você conduz a fase de correção: dois auditores procuram bugs e falhas de lógica em paralelo, você confirma o que encontraram, planeja as correções, manda aplicá-las e repete até uma rodada sem achados. Comece agora, sem pedir permissão (`.claude/rules/asking-questions.md`), e siga os passos na ordem. Você não edita código de produção: quem corrige é o `bug-fixer`.

Argumentos recebidos: `$ARGUMENTS` (um número substitui o limite de rodadas; `continuar` retoma a rodada aberta em `docs/PLANO-CORRECAO.md`).

## Configuração
- Antes da primeira rodada, sincronize o plano seguindo `.claude/rules/plan-status.md`.
- Gravidade mínima: **média** (crítica, alta e média entram no plano; baixa vai para "Informativos"). Limite de rodadas: **5** (um número nos argumentos substitui). Autorização: **commit, push, PR e merge na `main`** ("Entrega na `main`" em `.claude/rules/plan-status.md`).
- Se `docs/PLANO-CORRECAO.md` não existir, crie-o com: status, configuração, "Corrigidos", "Descartados", "Informativos" e "Rodadas". Senão, continue a numeração das rodadas.
- Dúvidas: `.claude/rules/asking-questions.md`.

## Para cada rodada (R1, R2, …)
1. **Prepare.** Garanta a árvore limpa e atualize a principal (`git fetch origin main`). Rode `make test`, `make lint` e `make build` em `origin/main` e guarde o resultado como linha de base. Se algo já falhar, pergunte pela caixa de perguntas: corrigir a linha de base primeiro (Recomendado), seguir assim mesmo ou parar.
2. **Audite em paralelo.** Acione os agentes `bug-hunter` e `logic-auditor` **na mesma mensagem**, para que rodem ao mesmo tempo, sobre `origin/main` atualizada. Passe a cada um: escopo (o projeto inteiro, `app/` e `engine/`; da R2 em diante, com prioridade para os arquivos alterados na rodada anterior), a branch auditada, `docs/ESPECIFICACAO-FUNCIONAL.md`, a lista "Corrigidos" e a lista "Descartados". Não mostre a um o resultado do outro. Espere os dois terminarem.
3. **Confirme cada achado.** Junte as duas listas e una duplicados (mesmo local e mesma causa; registre que os dois acharam). Para cada achado, leia o código citado e tente reproduzir: escreva ou rode um teste que falha, rode o comando ou mostre a leitura inequívoca. Classifique como `confirmado`, `descartado (motivo)` ou `dúvida`. Achado sem reprodução e sem evidência inequívoca é descartado, com o motivo registrado em "Descartados". Você pode subir ou baixar a gravidade, dizendo por quê.
4. **Tire as dúvidas pela caixa de perguntas.** Siga `.claude/rules/asking-questions.md`, com até 4 achados por chamada, cada um com o ID `R<n>-A<k>` no texto.
5. **Veja se a rodada está limpa.** Se não houver nenhum achado confirmado com gravidade média ou acima, a rodada está limpa: vá para "Fim do ciclo". Achados confirmados de gravidade baixa vão para "Informativos" e não contam.
6. **Escreva o plano da rodada.** Em `docs/PLANO-CORRECAO.md`, acrescente `## Rodada <n>`: tabela dos achados (ID, auditor, local, gravidade, status) e uma tarefa `- [ ]` por achado confirmado, ou por grupo de achados com a mesma causa. Cada tarefa tem: ID `FC<n>-T01`, `FC<n>-T02`…; gravidade; arquivo e linha; o que está errado; evidência; como reproduzir; correção esperada; critério de aceite (o teste de regressão passa e a linha de base continua passando); dependências. Ordene por gravidade (crítica, alta, média) e depois por dependência. Este registro entra no commit da primeira tarefa da rodada.
7. **Corrija, uma tarefa por vez.** Para cada tarefa, acione o agente `bug-fixer` com a tarefa. Ele deve:
   1. criar a branch `fix/<ID>-<slug>` a partir de `origin/main` atualizada (que já tem as correções anteriores);
   2. escrever primeiro o teste de regressão e confirmar que ele falha;
   3. corrigir a causa, não o sintoma, sem refatorar nem mudar nada fora da tarefa;
   4. rodar o teste novo, `make test`, `make lint` e `make build` (no máximo 2 tentativas de correção);
   5. mover o achado para "Corrigidos" no commit da correção;
   6. fazer commit (`fix(<escopo>): ... [<ID>]`) e seguir "Entrega na `main`" em `.claude/rules/plan-status.md`: push, PR com `--base main` (título com o ID; corpo com achado, causa, correção, teste de regressão e resultado da verificação), commit que marca a tarefa `- [x]`, CI verde e merge. Se o merge não acontecer, a tarefa fica `- [~]` com o motivo.
   Se ele devolver uma dúvida, pergunte pela caixa de perguntas e acione-o de novo com a resposta. Se a verificação não passar, marque `— BLOQUEADA: verificação: <motivo>`, registre a linha na tabela Bloqueios de `docs/PLANO-DESENVOLVIMENTO.md` (tentativas = 2), não abra PR e siga com a próxima tarefa independente; o `/desbloquear` resolve.
   Ao fim de cada tarefa, rode `.claude/scripts/plan-progress.sh FC<n>` e mostre a linha de progresso, sem parar.
8. **Registre a rodada** no plano de correção: achados de cada auditor, confirmados, descartados, corrigidos, bloqueados e os PRs.
9. **Confira as paradas de segurança.** Se nenhuma valer, volte ao passo 1 com a rodada seguinte.

## Paradas de segurança
- **Limite de rodadas** atingido.
- **Estagnação:** o número de achados confirmados não caiu em 2 rodadas seguidas. Pergunte pela caixa de perguntas: subir a gravidade mínima (Recomendado), continuar ou parar.
- **Reincidência:** um achado em "Corrigidos" volta a aparecer, ou a correção dele quebra outra coisa duas vezes. Marque `— BLOQUEADA: conflito: reincidente`, registre a linha em Bloqueios (tipo `conflito`) e pergunte pela caixa de perguntas.
- **Dúvida sem resposta:** o usuário escolheu parar, ou a caixa de perguntas não está disponível (marque `— BLOQUEADA: dúvida — <pergunta>`, com linha em Bloqueios e com opções e recomendação no relatório).

## Fim do ciclo
- **Convergiu** (a última rodada foi limpa **e não há bloqueio de correção aberto** na tabela Bloqueios): escreva no topo de `docs/PLANO-CORRECAO.md` "Convergiu na rodada <n> em <data>", marque `FC-T00` como concluída (`- [x]`) em `docs/PLANO-DESENVOLVIMENTO.md`, num PR `docs(correcao): ...` que você mesmo leva à `main`, e diga ao usuário que o próximo passo é `/validar-e-limpar`.
- **Não convergiu** (parou por limite, estagnação, reincidência, dúvida ou bloqueio aberto): diga isso com essas palavras, liste o que ficou aberto e não marque `FC-T00`. Com bloqueio aberto, o próximo passo é `/desbloquear`; depois, `/corrigir continuar`.

Relatório final: linha de progresso; rodadas executadas; por rodada, achados de cada auditor, confirmados, descartados e corrigidos; os PRs na ordem (ID, link e se o merge aconteceu); tarefas bloqueadas com o motivo; informativos; decisões tomadas.

## Nunca
- Force push, push direto na branch principal, merge com verificação ou CI vermelho, tag, release ou publicação real em rede social.
- Pôr no plano ou corrigir um achado não confirmado.
- Aceitar correção sem teste de regressão. Se não der para testar automaticamente, pergunte pela caixa de perguntas.
- Refatorar, mudar estilo ou adicionar funcionalidade junto com uma correção.
- Declarar a rodada limpa sem que os dois auditores tenham terminado, ou com só um deles.
- Mostrar a um auditor o resultado do outro na mesma rodada.
