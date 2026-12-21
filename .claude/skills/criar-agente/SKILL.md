---
name: criar-agente
description: Cria ou ajusta um subagente do YouChannel em .claude/agents/, no padrão dos agentes de execução, e o liga às tarefas pendentes do plano que combinam com ele.
when_to_use: Quando o usuário pedir para criar, adicionar ou ajustar um agente para um tipo de tarefa, ou quando /especificar apontar uma tarefa sem agente adequado.
model: opus
disable-model-invocation: true
argument-hint: "[nome ou descrição]"
---

Você cria um agente novo para o projeto, no padrão dos agentes de execução, e o deixa pronto para as tarefas. Comece agora, sem pedir permissão (`.claude/rules/asking-questions.md`). Você só escreve em `.claude/agents/` e, com aprovação, no campo `agente:` de tarefas pendentes do plano.

Argumentos recebidos: `$ARGUMENTS` (nome ou descrição do agente).

1. **Entenda o pedido.** Leia o `CLAUDE.md`, `.claude/rules/`, os agentes que já existem em `.claude/agents/` (para não duplicar nem sobrepor) e as tarefas pendentes de `docs/PLANO-DESENVOLVIMENTO.md` que o agente atenderia.
2. **Vale ser agente?** Agente serve para isolar contexto, restringir ferramentas, rodar em paralelo ou usar outro modelo. Se precisa perguntar ao usuário, vira skill (subagente não tem a caixa de perguntas); se é um roteiro repetível sem isolamento, vira skill ou rule. Diga a conclusão e, se não for agente, pare.
3. **Portão de dúvidas.** Pergunte tudo de uma vez pela caixa: papel e quando usar; pastas que pode e que não pode editar; só leitura ou edita; comandos de verificação; modelo (`haiku` para execução comum, `sonnet` para risco de dados ou raciocínio, `opus` só para auditoria); nome.
4. **Gere** `.claude/agents/<nome>.md` no template:
   - Frontmatter: `name` (igual ao arquivo, minúsculas e hífens), `description` curta dizendo **quando usar**, `tools` mínimas, `model`. Campos em camelCase (`disallowedTools`, `maxTurns`).
   - Corpo, nesta ordem: **Papel**; **Escopo** (pastas que pode e que não pode editar); **Regras do projeto** (aponte para `.claude/rules/`); **Como verificar** (comandos reais do `Makefile`, de `engine/` com `uv run` e de `app/` com `pnpm`); **Formato da resposta** (arquivos alterados, verificação e resultado, dúvidas estruturadas com pergunta, opções e recomendada, e o que não fez); **Não faz** (git e PR, que são da skill; mexer na EF; tocar `.env*`; perguntar ao usuário; chamar API real de rede social ou do LLM).
   - Modelo: `.claude/agents/test-writer.md`.
5. **Valide:** YAML válido e `name` igual ao arquivo (arquivo inválido é ignorado sem aviso); só campos conhecidos, em camelCase; `description` diz quando usar e não se sobrepõe à de outro agente (compare todas); `tools` mínimas (agente de leitura com `disallowedTools: Write, Edit`); os comandos do corpo existem; nome fora dos embutidos (`Explore`, `Plan`, `general-purpose`); nenhuma referência a `AskUserQuestion`.
6. **Integre, com aprovação pela caixa.** Mostre as tarefas pendentes que combinam e pergunte se recebem `agente: <nome>`. Entregue a mudança pela "Entrega na `main`" de `.claude/rules/plan-status.md` (branch `chore/agente-<nome>`, PR com base `main`, CI verde e merge).
7. **Avise** que a sessão precisa ser reiniciada para o agente carregar, e relate arquivo, modelo, ferramentas e tarefas ligadas.

## Nunca
Sobrescrever agente existente sem mostrar o diff e ter confirmação; dar `Bash` sem necessidade; pôr segredo no corpo; usar nome de agente embutido; criar agente que duplica outro.
