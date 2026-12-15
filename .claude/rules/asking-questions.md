# Protocolo de dúvidas

Vale para qualquer sessão, skill ou agente deste projeto.

1. **Quando perguntar:** requisito ambíguo, contraditório, ausente na EF ou em conflito com ela; decisão técnica em aberto que muda arquitetura, dados ou interface; necessidade de mexer fora do escopo da tarefa; tarefa que toca segredo, produção, dados reais ou publicação real numa rede social; item de limpeza cuja remoção não é segura. O que dá para descobrir lendo o código, os testes ou o plano não vira pergunta.
2. **Como perguntar:** sempre com `AskUserQuestion`, nunca em texto corrido.
   - Até 4 perguntas por chamada, um assunto por pergunta, com o ID da tarefa no texto (ex.: "F2-1-T04: qual formato de data a API deve devolver?"; na especificação, "EF-Q03: …").
   - De 2 a 4 opções concretas, cada uma com descrição de uma linha que diga a consequência.
   - A opção recomendada vem **primeiro**, com "(Recomendado)", e a descrição diz o porquê (evidência no código, padrão do projeto, menor risco).
   - Não crie a opção "Outro": a ferramenta já oferece.
3. **Depois da resposta:** registre a decisão em "Decisões tomadas" no plano (data, ID da tarefa, pergunta, escolha) no commit da tarefa, para que nenhuma tarefa futura pergunte de novo, e continue a execução.
4. **Sub-agentes:** sub-agentes não têm `AskUserQuestion`. Um sub-agente com dúvida não decide sozinho: interrompe e devolve a dúvida já estruturada (pergunta, opções, recomendada e motivo). A skill principal faz a pergunta e retoma a tarefa com a resposta.
5. **Sem usuário disponível** (CI ou execução sem interface): não chute. Marque a tarefa `BLOQUEADA: dúvida — <pergunta>` e liste a pergunta, já com opções e recomendação, no relatório final.
