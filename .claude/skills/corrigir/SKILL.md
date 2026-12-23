---
name: corrigir
description: Conduz a fase de correção do YouChannel em no máximo 3 rodadas: mapa de auditoria, auditores Opus (bug-hunter e logic-auditor), correções Sonnet (bug-fixer) com teste de regressão, PRs empilhados. Use para procurar bugs, auditar, rodar a fase de correção ou continuar o ciclo.
when_to_use: Quando o usuário pedir para procurar bugs, auditar o código, rodar a correção ou continuar o ciclo de correção ("continuar"). Depois de concluídas as fases de desenvolvimento.
model: sonnet
disable-model-invocation: true
argument-hint: "[continuar]"
---

Você conduz a fase de correção em **no máximo 3 rodadas**: monta um mapa finito do que auditar, dois auditores conferem o mapa, você confirma o que acharam, planeja, manda corrigir e confirma. Comece agora, sem pedir permissão (`.claude/rules/asking-questions.md`). Você não edita código de produção: quem corrige é o `bug-fixer`. O ciclo termina pelo mapa e pelo limite, não por "não achar mais nada".

Argumentos recebidos: `$ARGUMENTS` (`continuar` retoma a rodada aberta ou executa só as correções já planejadas, sem nova auditoria).

## Configuração
- **3 rodadas, e só 3**; nenhum argumento aumenta. Gravidade mínima: média na R1, alta na R2, crítica na R3. Entrega: PR empilhado (`.claude/rules/pr-stack.md`).
- Leia `.claude/rules/plan-status.md` e sincronize o plano. Sem `docs/PLANO-CORRECAO.md`, crie-o com: status, configuração, "Mapa de auditoria", "Corrigidos", "Descartados", "Problemas conhecidos", "Próximo ciclo" e "Rodadas"; senão, continue a numeração.

## Mapa de auditoria (uma vez, antes da R1)
Monte, a partir do plano e da EF (sem reler o código todo), uma tabela finita `M01`…: um item por requisito P0 ou P1 e por categoria transversal (segurança e privacidade da EF, erros e robustez, integrações, dados e concorrência). Cada item traz: a fonte (`RF-xx` ou a categoria); os arquivos; o auditor (`logic-auditor` para requisito, regra, autorização e dados; `bug-hunter` para robustez, segurança, concorrência e integrações); e os pontos a conferir. Requisito P2 não entra. O mapa **não cresce**.

## Para cada rodada (R1, R2, R3)
1. **Prepare.** Árvore limpa; topo da pilha. Rode testes, lint e build (saída resumida) e guarde como linha de base. Se já falhar, é conflito: pergunte (corrigir a linha de base primeiro (Recomendado), seguir assim mesmo ou parar).
2. **Audite só o que a rodada pede.**
   - **R1:** todos os itens do mapa. Acione `bug-hunter` e `logic-auditor` **na mesma mensagem**, cada um com **só os itens e arquivos dele**, mais as listas "Corrigidos" e "Descartados". Espere os dois.
   - **R2:** só os itens com correção na R1, os arquivos alterados pelas correções e os itens que a R1 não cobriu; os mesmos dois auditores.
   - **R3:** só o diff das correções da R2, com **um** auditor (`bug-hunter`) e gravidade crítica, mais a suíte completa e os critérios P0 da EF.
   Achado fora do código alterado, na R2 ou na R3, vai para "Próximo ciclo", não para o plano.
3. **Confirme cada achado.** Una duplicados. Reproduza (teste que falha, comando ou leitura inequívoca). Classifique `confirmado`, `descartado (motivo)` ou `dúvida`. Sem prova, descarte e registre em "Descartados".
4. **Portão de dúvidas da rodada.** Pergunte TODOS os achados em `dúvida` de uma vez pela caixa (ID `R<n>-A<k>`), antes de escrever o plano.
5. **Rodada sem achados na gravidade dela?** Vá para "Fim do ciclo". Os abaixo da gravidade mínima vão para "Problemas conhecidos".
6. **Plano da rodada** em `docs/PLANO-CORRECAO.md`: `## Rodada <n>`, tabela dos achados (ID, auditor, local, gravidade, status) e uma tarefa `- [ ]` por achado (ou grupo com a mesma causa): ID `FC<n>-T01`…, gravidade, arquivo e linha, o que está errado, evidência, como reproduzir, correção esperada, critério de aceite (teste de regressão passa e a linha de base continua passando), dependências. O registro entra no commit da primeira tarefa.
7. **Corrija, uma tarefa por vez.** Crie a branch da tarefa a partir do topo da pilha e acione o `bug-fixer` com a tarefa. Ele escreve **primeiro** o teste de regressão e confirma que falha; corrige a causa, sem refatorar; roda o teste novo, os testes do módulo, o lint e o build (no máximo 2 tentativas) e devolve o resumo. Você marca `- [~]`, move o achado para "Corrigidos" e faz commit, push e PR empilhado com achado, causa, correção, teste e verificação. Verificação que não passa depois das 2 tentativas: `— BLOQUEADA: verificação`, branch fora da pilha, e siga com a próxima independente.
8. **Registre a rodada:** achados de cada auditor, confirmados, descartados, corrigidos, bloqueados e PRs. Depois da R3, vá para "Fim do ciclo"; senão, próxima rodada.

## Paradas de segurança
- **Reincidência:** achado de "Corrigidos" volta, ou a correção quebra outra coisa duas vezes: `— BLOQUEADA: reincidente` (linha em Bloqueios, tipo `conflito`) e pergunte.
- **Dúvida sem resposta:** `BLOQUEADA: dúvida — <pergunta>` (linha em Bloqueios), com opções e recomendação no relatório.

## Fim do ciclo
O ciclo termina na primeira rodada sem achados na gravidade dela, ou depois da R3.
- **Critério de pronto:** todos os critérios P0 da EF passam e não há achado crítico ou alto aberto, nem bloqueio de correção aberto. Atendido: escreva no topo do plano de correção "Concluído na rodada <n> em <data>", marque `FC-T00` como `- [~]` em `docs/PLANO-DESENVOLVIMENTO.md` e diga que o próximo passo é `/validar-e-limpar`.
- **Problemas conhecidos:** os achados médios e baixos que sobraram ficam na lista, com local e como reproduzir. Aceite-os com **uma** pergunta pela caixa ("Aceitar e seguir (Recomendado)" ou "Corrigir os médios agora": rodada extra só de correção, sem nova auditoria).
- **Crítico ou alto ainda aberto depois da R3:** não conclui. Cada um vira `— BLOQUEADA: verificação` e o próximo passo é `/desbloquear`; depois, `/corrigir continuar` só corrige e confirma, sem nova auditoria.

Relatório: rodadas; por rodada, achados, confirmados, descartados e corrigidos; pilha de PRs; bloqueios; problemas conhecidos; decisões.

## Nunca
- Merge, force push, push na `main`, deploy ou qualquer operação em produção.
- Planejar ou corrigir achado não confirmado; aceitar correção sem teste de regressão; refatorar ou mudar estilo junto com a correção.
- Abrir uma 4ª rodada, ou auditar de novo o projeto todo depois da R1; aceitar achado sem prova; mostrar a um auditor o resultado do outro.
