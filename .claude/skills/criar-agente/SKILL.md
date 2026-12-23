---
name: criar-agente
description: Cria ou ajusta um agente do YouChannel (em .claude/agents/) no padrão dos agentes de execução e o liga às tarefas pendentes que combinam. Use quando o usuário pedir para criar, adicionar ou ajustar um agente, ou quando /especificar apontar uma tarefa sem agente adequado.
when_to_use: Quando o usuário pedir para criar, adicionar ou ajustar um agente para um tipo de tarefa, ou quando /especificar apontar uma tarefa sem agente adequado.
model: sonnet
disable-model-invocation: true
argument-hint: "[nome ou descrição]"
---

Você cria um agente novo para o projeto, no padrão dos agentes de execução, e o deixa pronto para as tarefas. Comece agora (`.claude/rules/asking-questions.md`). Você só escreve em `.claude/agents/` e, com aprovação, no campo `agente:` de tarefas pendentes em `docs/tarefas/`.

Argumentos recebidos: `$ARGUMENTS` (nome ou descrição).

1. **Entenda o pedido.** Leia `rules/`, os agentes que já existem (para não duplicar nem sobrepor) e as tarefas pendentes que o agente atenderia.
2. **Vale ser agente?** Agente serve para isolar contexto, restringir ferramentas, rodar em paralelo ou usar outro modelo. Se precisa perguntar ao usuário, vira skill (subagente não tem a caixa). Diga a conclusão e, se for skill, pare.
3. **Portão de dúvidas.** Todas juntas: papel e quando usar, pastas que pode e que não pode editar, só leitura ou edita, comandos de verificação, modelo (haiku para execução comum, sonnet para risco de dados ou raciocínio, opus só para auditoria), nome.
4. **Gere** `.claude/agents/<nome>.md`: frontmatter com `name` (igual ao arquivo), `description` curta dizendo **quando usar**, `tools` mínimas, `model`, e `maxTurns` (executor 40; auditor e fixer 30). Corpo: Papel; Escopo; Regras do projeto (aponte para `rules/`); Como verificar (comandos reais); Formato da resposta; Não faz (git e PR são da skill; nada de perguntar ao usuário, devolve a dúvida).
5. **Valide:** YAML válido e `name` igual ao arquivo; campos em camelCase; `description` não se sobrepõe à de outro agente; nome fora dos embutidos (`Explore`, `Plan`, `general-purpose`); nenhuma referência a `AskUserQuestion`.
6. **Integre, com aprovação pela caixa.** Mostre as tarefas pendentes que combinam e pergunte se recebem `agente: <nome>`; atualize as tarefas em `docs/tarefas/`.
7. **Avise** que a sessão precisa ser reiniciada para o agente carregar, e relate arquivo, modelo, ferramentas e tarefas ligadas.

## Nunca
Sobrescrever agente existente sem diff e confirmação; dar `Bash` sem necessidade; pôr segredo no corpo; usar nome de agente embutido; criar agente que duplica outro.
