# Execução imediata, dúvidas e conflitos

Vale para qualquer sessão, skill ou agente deste projeto e é citado por todas as skills do plano (de `/especificar` a `/implantar`).

1. **Execução imediata.** O fluxo chamado começa pelo primeiro passo. Não pergunte "posso começar", "posso seguir para a próxima" nem "posso commitar, dar push ou abrir o PR" (já autorizados pela pilha de PRs em `pr-stack.md`; o merge é só do `/implantar`), não recapitule o plano e não encerre a resposta entre tarefas. Só se para por: dúvida, conflito, bloqueio, limite ou fim, e pela confirmação de produção do `/implantar`.
2. **Portão de dúvidas (antes de cada subfase).** Ao entrar numa subfase (ou numa fase sem subfases, numa rodada do `/corrigir`, no inventário do `/validar-e-limpar`, antes de gerar no `/documentar`, na prontidão do `/implantar`), leia **todas** as tarefas dela e os trechos da EF que elas citam, junte **todas** as dúvidas e conflitos que já dá para ver e pergunte tudo de uma vez, em chamadas seguidas da caixa, sem trabalho entre elas. Registre as respostas em "Decisões tomadas" e só então execute. Subfase sem dúvida segue direto.
3. **O que é dúvida:** requisito ambíguo, contraditório, ausente na EF ou em conflito com ela; decisão técnica em aberto que muda arquitetura, dados ou interface; necessidade de mexer fora do escopo da tarefa; tarefa que toca segredo, produção, dados reais ou publicação real numa rede social; item de limpeza cuja remoção não é segura; tarefa que depende de `[PREENCHER]`. O que dá para descobrir lendo o código, os testes ou o plano não vira pergunta.
4. **O que é conflito:** duas fontes de verdade discordam (EF × plano × código × PR de outra pessoa); conflito de merge que o git não resolve sozinho; branch ou estado inesperado; linha de base de testes já falhando; tarefa que exigiria mudar a EF. **Conflito nunca é resolvido por palpite**: vai para a caixa, com as opções e a recomendada.
5. **Durante a execução**, só o **imprevisto**: dúvida ou conflito que só apareceu ao executar. Pergunte na hora, registre e continue. Se ele já era visível no portão, anote em "Decisões tomadas" que o portão falhou e por quê.
6. **Como perguntar:** sempre com `AskUserQuestion`, nunca em texto corrido.
   - Até 4 perguntas por chamada, um assunto por pergunta, com o ID no texto (`F2-1-T04: …`; na especificação `EF-Q03: …`; na correção `R2-A5: …`).
   - De 2 a 4 opções concretas, cada uma com descrição de uma linha que diga a consequência.
   - A opção recomendada vem **primeiro**, com "(Recomendado)", e a descrição diz o porquê (evidência no código, padrão do projeto, menor risco).
   - Não crie a opção "Outro": a ferramenta já oferece.
7. **Depois da resposta:** registre a decisão em "Decisões tomadas" no plano (data, ID, pergunta, escolha) no commit da tarefa, para que nenhuma tarefa futura pergunte de novo, e continue.
8. **Subagentes** não têm `AskUserQuestion`. Um subagente com dúvida não decide sozinho: interrompe e devolve a dúvida já estruturada (pergunta, opções, recomendada e motivo). A skill principal faz a pergunta e retoma a tarefa com a resposta.
9. **Sem usuário disponível** (CI ou execução sem interface): não chute. Marque a tarefa `— BLOQUEADA: dúvida — <pergunta>`, registre a linha na tabela Bloqueios (`plan-status.md`) e liste a pergunta, já com opções e recomendação, no relatório final.
