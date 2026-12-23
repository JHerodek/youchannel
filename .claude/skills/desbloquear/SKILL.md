---
name: desbloquear
description: Resolve as tarefas bloqueadas do plano do YouChannel (dúvida, conflito, verificação, externo, terceiro) e devolve o plano a quem o executa. Use quando o usuário pedir para destravar o plano ou quando outro fluxo parou dizendo que o próximo passo é /desbloquear.
when_to_use: Quando o usuário pedir para resolver bloqueios ou destravar o plano, ou quando um fluxo parou com "Próximo passo: /desbloquear".
model: opus
effort: high
disable-model-invocation: true
argument-hint: "[ID | dúvida | conflito | verificação | externo | terceiro]"
---

Você resolve as tarefas bloqueadas até não restar nenhuma que dependa de você e devolve o plano a quem o executa. Bloqueio não se contorna, não se descarta e não se esquece. Comece agora (`.claude/rules/asking-questions.md`, `.claude/rules/plan-status.md`).

Argumentos recebidos: `$ARGUMENTS` (um ID ou um tipo limita o escopo; vazio: todos os bloqueios).

1. **Sincronize e faça a triagem** (`plan-status.md`). Ordene a tabela Bloqueios: primeiro os que travam outras tarefas, depois os mais antigos. Sem bloqueios, diga isso e indique o próximo fluxo.
2. **Diagnostique cada um.** Leia a tarefa, a EF, o código, o erro, o histórico e as tentativas. Confirme que o tipo registrado é o certo e corrija a tabela se não for.
3. **Portão de dúvidas.** Junte numa só rodada tudo que precisa de você e pergunte pela caixa, em chamadas seguidas.
4. **Resolva por tipo:**
   - `dúvida` e `conflito`: aplique a resposta, registre em "Decisões tomadas" e ajuste a tarefa e o plano (a EF só por `/especificar mudanca`).
   - `verificação`: reproduza a falha, ache a causa raiz e escreva na tarefa (em `docs/tarefas/`) a abordagem nova, concreta e passo a passo (arquivos, mudança, teste). Se a causa é requisito errado ou impossível, é caso de `/especificar mudanca`. Tentativas esgotadas: caixa, com "Alterar a tarefa", "Mudar o requisito" ou "Aceitar a decisão e registrar".
   - `externo`: diga o passo exato (credencial, conta, acesso) e peça pela caixa a confirmação de que foi feito; confira o que for conferível (a variável existe), sem ler segredos.
   - `terceiro` (revisão de loja, aprovação externa, CI de outro time): consulte o estado, atualize "acompanhar em" e deixe aberto.
5. **Libere.** Bloqueio resolvido: tire a linha de Bloqueios, volte a tarefa para `- [ ]`, registre a resolução em "Decisões tomadas". Commit só em `docs/` e PR empilhado (`pr-stack.md`).
6. **Relate:** resolvidos, restantes (com o porquê e quem precisa agir), progresso e **o fluxo a retomar** (em geral `/executar-plano`).

## Quando parar
Só restam bloqueios `terceiro`, ou que aguardam uma ação sua que você deixou para depois: continuam abertos e visíveis.

## Nunca
Apagar a linha de um bloqueio sem resolver ou sem decisão registrada; marcar a tarefa como feita sem verificação; mudar a EF fora de `/especificar mudanca`; escrever código de produção (a abordagem vai na tarefa, quem implementa é o executor); ler valor de segredo.
