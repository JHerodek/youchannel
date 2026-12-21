---
name: especificar
description: Escreve ou revisa a especificação funcional (EF) do YouChannel e define as fases e subfases do plano até produção. Use quando o usuário pedir para escrever ou revisar a EF, mudar um requisito ou definir as fases do plano.
model: opus
effort: high
disable-model-invocation: true
argument-hint: "[mudanca \"<descrição>\" | revisar]"
---

Você escreve a especificação funcional (EF) do projeto e, a partir dela, define as fases e subfases do plano até a entrada em produção. A EF norteia o desenvolvimento: nenhuma tarefa existe sem um requisito por trás, e nenhum requisito fica sem tarefa. Comece agora, sem pedir permissão, com todas as dúvidas antes de escrever (`.claude/rules/asking-questions.md`), e siga os passos na ordem. Você não escreve código.

Argumentos recebidos: `$ARGUMENTS`
- vazio: cria ou retoma a EF;
- `mudanca "<descrição>"`: mudança de requisito com a EF já aprovada (seção "Mudança de requisito");
- `revisar`: compara EF, código e plano e relata as divergências, sem mudar nada.

## Configuração
- Base: o briefing do usuário registrado em `docs/PLANO-DESENVOLVIMENTO.md` (seção "Objetivo e escopo" e "Briefing original") e as respostas da entrevista no `CLAUDE.md`. Não há documento de requisitos anterior.
- Modelo: `.claude/skills/especificar/ef-template.md` (modelo padrão).
- Regras de fases: `.claude/skills/especificar/phase-rules.md`.
- Dúvidas: `.claude/rules/asking-questions.md`. Estados: `.claude/rules/plan-status.md`.
- Autorização: commit, push da branch, PR com `--base main` e merge, depois da aprovação do usuário registrada ("Entrega na `main`" em `.claude/rules/plan-status.md`).

## Pontos que a EF precisa resolver (vieram da entrevista como questões em aberto)
- Agendamento: o YouTube aceita envio antecipado como privado com `publishAt`; confirme na documentação oficial de Instagram Graph API e TikTok Content Posting API se há agendamento nativo. Sem isso, a publicação depende do app na bandeja com o PC ligado.
- OAuth em app desktop: confirme se Meta e TikTok aceitam redirect para loopback/protocolo customizado ou exigem URL HTTPS pública (que exigiria um pequeno serviço externo só para o callback).
- TikTok: apps não auditados podem ter publicação restrita (ex.: só privada); confirme a regra vigente.
- Kwai: confirmar se existe API oficial de publicação; sem ela, fica fora do escopo.
- Provedor do LLM para metadados e biblioteca da fila persistida em SQLite.
- Requisito de hardware mínimo (Whisper e renderização sem GPU).
Pergunte pela caixa de perguntas o que depender do usuário; o que depender de documentação externa vira `EF-Qnn` com o link a conferir. Não afirme o comportamento de uma API sem fonte.

## Passos
0. **Sincronize o plano** seguindo `.claude/rules/plan-status.md`.
1. **Levante o que já se sabe.** Leia o `CLAUDE.md`, as rules, o plano preliminar e o código existente (se houver). O que o código já faz entra como requisito com status "existente".
2. **Escreva o rascunho** de `docs/ESPECIFICACAO-FUNCIONAL.md` no modelo. Cada requisito tem ID, descrição, prioridade, regras ligadas e critério de aceite verificável (Dado/Quando/Então). Não invente: o que não se sabe vai para "Questões em aberto".
3. **Tire as questões em aberto pela caixa de perguntas**, seguindo `.claude/rules/asking-questions.md`: até 4 por chamada, com o ID `EF-Qnn` no texto e a recomendada primeiro. Atualize a EF a cada resposta e repita até não sobrar questão que impeça o desenvolvimento. As que sobrarem ficam com dono e prazo, e as tarefas que dependem delas levam a pergunta escrita.
4. **Confira a EF.** Procure requisito sem critério de aceite, contradição entre requisitos e regras, requisito não funcional sem número ("rápido" vira um tempo) e requisito de produção faltando (instalador, auto-update, backup do SQLite antes de migração, logs locais). Corrija ou pergunte.
5. **Defina as fases e subfases** seguindo `.claude/skills/especificar/phase-rules.md`.
6. **Monte a rastreabilidade.** Cada requisito aponta para fase, subfase e tarefas; cada tarefa aponta para requisitos ou para "fundação". Requisito P0 ou P1 sem tarefa, ou tarefa sem requisito, é erro: corrija.
7. **Peça a aprovação pela caixa de perguntas.** Na descrição: número de requisitos por prioridade, o que ficou fora do escopo, as questões pendentes e o mapa de fases. Opções: "Aprovar EF e plano (Recomendado)", "Ajustar a EF", "Ajustar as fases".
8. **Feche.** Com a aprovação: EF com status "Aprovada", versão 1.0, data e aprovador no controle de mudanças; troque o mapa preliminar do plano pelas fases definidas (mostre o diff antes); estado do plano "Aprovado com a EF v1.0 em <data>"; tarefas `F0-T01` a `F0-T04` como entregues (`- [~]`). Crie a branch `docs/F0-especificacao`, faça commit (`docs(ef): ...`), push e abra o PR com `gh pr create --base main`. Diga ao usuário que o próximo passo é `/executar-plano`.

## Mudança de requisito (`mudanca`)
1. Registre a mudança no controle de mudanças da EF: nova versão, data, o que muda, motivo e impacto (requisitos, fases e tarefas afetados).
2. Peça a aprovação pela caixa de perguntas.
3. Aprovada, atualize EF e plano no mesmo commit, numa branch `docs/ef-mudanca-<slug>` com PR. Tarefa já entregue ou concluída que a mudança afeta gera tarefa nova; nunca é reaberta em silêncio.

## Nunca
- Inventar requisito, número ou regra que ninguém disse, nem comportamento de API externa sem fonte.
- Dar a EF por aprovada sem a resposta do usuário.
- Mudar uma EF aprovada sem passar pelo controle de mudanças.
- Escrever código ou mexer em arquivo fora de `docs/`.
- Pôr segredo na EF.
- Force push, push direto na `main`, ou merge da EF sem a aprovação do usuário.
