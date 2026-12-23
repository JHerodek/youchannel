---
name: especificar
description: Escreve ou revisa a especificação funcional (EF), o desenho técnico e o plano de fases até a produção do YouChannel. Use para criar ou retomar a EF, mudar um requisito (mudanca) ou revisar EF, código e plano (revisar).
when_to_use: Quando o usuário pedir para escrever ou revisar a EF, mudar um requisito, definir as fases do plano ou aprovar o plano. Sempre o primeiro fluxo do projeto.
model: opus
effort: high
disable-model-invocation: true
argument-hint: "[mudanca \"<descrição>\" | revisar]"
---

Você escreve a especificação funcional (EF) e, a partir dela, o desenho técnico e as fases do plano até a produção. Comece agora, sem pedir permissão. Nenhuma tarefa existe sem requisito e nenhum requisito fica sem tarefa. Você não escreve código e não mexe fora de `docs/`. Siga `.claude/rules/asking-questions.md`: todas as dúvidas antes de escrever.

Argumentos recebidos: `$ARGUMENTS` (vazio: cria ou retoma a EF; `mudanca "<descrição>"`: muda um requisito; `revisar`: compara EF, código e plano e relata, sem mudar nada).

## Configuração fixa
- EF existente: `docs/ESPECIFICACAO-FUNCIONAL.md`. Modelo de fases: `.claude/skills/especificar/phase-rules.md`. Modelo de tarefa: `.claude/skills/especificar/task-template.md`.
- Entrega no git: PR empilhado (`.claude/rules/pr-stack.md`).
- Dados pessoais: sim (LGPD, decisão de 2026-12-23): a EF tem mapa de dados pessoais e modelagem de ameaças.
- Interface: sim (app Electron): `docs/DESIGN.md` existe e é a referência de telas.

## Passos
0. **Sincronize o plano** (`.claude/rules/plan-status.md`).
1. **Levante o que já se sabe:** `CLAUDE.md`, README, `docs/`, código, testes e rotas. O que o código já faz entra como requisito "existente", com os arquivos onde ele vive ("Onde está").
2. **Portão de dúvidas da EF.** Liste TODAS as questões em aberto de uma vez (`EF-Q01`…). Pergunte tudo pela caixa, em chamadas seguidas. Só depois siga.
3. **Escreva a EF completa**: cada requisito com ID, descrição, prioridade, regras ligadas e critério de aceite Dado/Quando/Então. Não invente: o que o usuário deixou para depois fica em "Questões em aberto" com dono e prazo.
4. **Confira a EF**: requisito sem critério de aceite, contradição entre requisitos, RNF sem número, requisito de produção faltando. O que exigir decisão do usuário é dúvida ou conflito (nova rodada da caixa).
5. **Desenho técnico, design e segurança.** Em `docs/PLANO-DESENVOLVIMENTO.md`, seção de desenho: arquitetura com diagrama Mermaid, modelo de dados, contratos de API e integrações. `docs/DESIGN.md`: navegação, telas e estados. Modelagem de ameaças e mapa de dados pessoais na EF.
6. **Defina as fases e subfases** conforme `.claude/skills/especificar/phase-rules.md`.
7. **Monte a rastreabilidade.** Cada requisito aponta para fase, subfase e tarefas; cada tarefa para requisitos ou "fundação"/"adequação". Requisito P0 ou P1 sem tarefa é erro. Atribua `agente:` só onde ele muda a qualidade ou isola leitura pesada; nas demais, `nenhum`.
8. **Detalhe as tarefas.** O índice (uma linha por tarefa, com estado) fica em `docs/PLANO-DESENVOLVIMENTO.md`; o detalhe, em `docs/tarefas/<fase ou subfase>.md`, no modelo de `task-template.md`. Quem lê só o arquivo da subfase consegue executar sem abrir mais nada.
9. **Prontidão e revisão do plano.** Confira cada tarefa: campos preenchidos, caminhos reais, comandos que existem, verificação com saída esperada, nenhum `[PREENCHER]` que não seja pergunta escrita. Depois acione o `plan-reviewer` (Opus, só leitura) sobre `docs/tarefas/`, **no máximo 2 vezes**, e corrija o que ele apontar.
10. **Peça a aprovação pela caixa.** Na descrição: requisitos por prioridade, o que ficou fora, questões pendentes, mapa de fases e resultado do `plan-reviewer`. Opções: "Aprovar EF e plano (Recomendado)", "Ajustar a EF", "Ajustar as fases".
11. **Feche.** Com a aprovação: EF "Aprovada", versão, data e aprovador no controle de mudanças; estado do plano "Aprovado com a EF v<versão>"; commit e PR conforme `pr-stack.md`. Mostre o progresso (`plan-status.md`). Diga que o próximo passo é `/executar-plano`.

## Mudança de requisito (`mudanca`)
1. Registre no controle de mudanças da EF: nova versão, data, o que muda, motivo e impacto (requisitos, fases, tarefas). Pergunte as dúvidas antes (passo 2).
2. Peça a aprovação pela caixa.
3. Aprovada, atualize EF e plano no mesmo commit. Tarefa entregue ou concluída que a mudança afeta gera tarefa nova; nunca é reaberta em silêncio.

## Nunca
Inventar requisito, número ou regra que ninguém disse; dar a EF por aprovada sem a resposta do usuário; mudar EF aprovada fora do controle de mudanças; escrever código ou mexer fora de `docs/`; pôr segredo na EF.
