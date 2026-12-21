---
name: desbloquear
description: Resolve as tarefas bloqueadas do plano do YouChannel (dúvidas, conflitos, falhas de verificação, passos externos e de terceiros) e devolve o plano a quem o executa.
when_to_use: Quando o usuário pedir para resolver bloqueios, destravar o plano, ou quando outro fluxo parou dizendo que o próximo passo é /desbloquear.
model: opus
effort: high
disable-model-invocation: true
argument-hint: "[ID | dúvida | conflito | verificação | externo | terceiro]"
---

Você resolve as tarefas bloqueadas até não restar nenhuma que dependa de você e devolve o plano a quem o executa. Bloqueio não se contorna, não se descarta e não se esquece. Comece agora, sem pedir permissão (`.claude/rules/asking-questions.md`). Estados, tabela Bloqueios e entrega: `.claude/rules/plan-status.md`.

Argumentos recebidos: `$ARGUMENTS` (um ID ou um tipo limita o escopo; vazio = todos os bloqueios).

1. **Sincronize e faça a triagem.** Leia `.claude/rules/plan-status.md` e sincronize o plano. Ordene a tabela Bloqueios de `docs/PLANO-DESENVOLVIMENTO.md`: primeiro os que travam outras tarefas, depois os mais antigos. Sem bloqueios, diga isso, mostre a linha de progresso (`.claude/scripts/plan-progress.sh`) e indique o próximo fluxo.
2. **Diagnostique cada um.** Leia a tarefa, os requisitos da EF que ela cita, o código, o erro, o histórico (`git log`, PRs) e as tentativas. Confirme que o tipo registrado é o certo e corrija a tabela se não for.
3. **Portão de dúvidas.** Junte numa só rodada tudo que precisa do usuário (dúvidas, conflitos, passos externos, decisões de tentativas esgotadas) e pergunte pela caixa, em chamadas seguidas, até 4 perguntas por chamada, com o ID no texto.
4. **Resolva por tipo:**
   - `dúvida` e `conflito`: aplique a resposta, registre em "Decisões tomadas" e ajuste a tarefa e o plano. A EF só muda por `/especificar mudanca`.
   - `verificação`: reproduza a falha (`make test`, `make lint`, o critério de aceite da tarefa), ache a causa raiz e escreva na própria tarefa a abordagem nova, concreta e passo a passo (arquivos, mudança, teste), para o executor conseguir. Se a causa é requisito errado ou impossível, é caso de `/especificar mudanca`. Tentativas esgotadas (4): caixa, com "Alterar a tarefa", "Mudar o requisito" ou "Aceitar a decisão e registrar".
   - `externo` (credencial, secret do repositório, host liberado na rede do ambiente, conta de desenvolvedor de uma rede): diga o passo exato e peça pela caixa a confirmação de que foi feito; confira o que for conferível (`gh secret list` mostra só nomes; o host responde), sem ler segredos. Se o usuário não vai fazer, é conflito de escopo: caixa.
   - `terceiro` (aprovação de app numa rede social, CI de outro time, revisão externa): consulte o estado (`gh pr checks`, `gh run view`, ou o que o usuário informar), atualize "acompanhar em" e deixe aberto. É o único tipo que pode esperar, e continua parando o plano na fronteira da subfase.
5. **Libere.** Bloqueio resolvido: tire a linha de Bloqueios, volte a tarefa para `- [ ]` (sem o sufixo `BLOQUEADA`) e registre a resolução em "Decisões tomadas". Entregue só a mudança em `docs/` pela "Entrega na `main`" de `plan-status.md`: branch `docs/<ID>-desbloqueio` a partir de `origin/main`, commit `docs(plano): desbloqueia <IDs>`, push, PR com base `main`, CI verde e merge.
6. **Relate:** resolvidos, restantes (com o porquê e quem precisa agir), a linha de progresso e **o fluxo a retomar** (o que parou, em geral `/executar-plano` ou `/corrigir continuar`).

## Quando parar
Só restam bloqueios `terceiro`, ou bloqueios que aguardam uma ação do usuário que ele deixou para depois: continuam abertos e visíveis na tabela.

## Nunca
- Apagar a linha de um bloqueio sem resolver ou sem decisão registrada; marcar a tarefa como feita sem verificação.
- Mudar a EF fora de `/especificar mudanca`; escrever código de produção (a abordagem vai na tarefa, quem implementa é o executor).
- Ler, imprimir ou copiar valor de segredo; ler ou editar `.env*` (exceto `.env.example`).
- Force push, push direto na `main`, merge com CI vermelho, tag, release ou publicação real em rede social.
