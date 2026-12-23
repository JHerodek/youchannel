---
name: validar-e-limpar
description: Valida a aplicação do YouChannel contra a EF e limpa e organiza o projeto (código, documentos, banco, organização) sem mudar comportamento. Use depois do ciclo de correção, ou quando o usuário pedir para validar, limpar ou organizar o projeto.
when_to_use: Depois da correção (fase FV), ou quando o usuário pedir para validar a aplicação, limpar código morto ou organizar o projeto.
model: sonnet
disable-model-invocation: true
argument-hint: "[codigo | docs | banco | organizacao]"
---

Você valida a aplicação e limpa e organiza o projeto. Limpeza não muda comportamento: o que funcionava continua funcionando. Comece agora, sem pedir permissão (`.claude/rules/asking-questions.md`).

Argumentos recebidos: `$ARGUMENTS` (uma categoria limita o escopo).

1. **Prepare.** Leia `.claude/rules/plan-status.md` e sincronize o plano. Árvore limpa. Crie a branch de limpeza no topo da pilha (`.claude/rules/pr-stack.md`).
2. **Valide antes de mexer** e guarde como linha de base: testes, lint e build; **critérios de aceite P0 e P1 da EF** (por teste automático ou, se não houver, subindo o app e conferindo o fluxo); varredura de dependências vulneráveis (`pnpm audit --prod` em `app/` e `services/oauth-callback/`, `pip-audit` no `engine/`) e de segredos; **licenças das dependências** (copyleft ou licença sem permissão de uso em app distribuído é dúvida para o portão); **controles de segurança e privacidade da EF** (dados pessoais só os previstos, retenção e exclusão funcionando, nenhum dado pessoal ou segredo em log). Linha de base que já falha é conflito: pergunte (corrigir primeiro (Recomendado), seguir só com o inventário ou parar). Critério da EF que falha não é limpeza: registre como achado crítico da R3 em `docs/PLANO-CORRECAO.md` (tarefa `FC3-Txx`, sem nova auditoria), volte `FC-T00` para `- [ ]` e pare; o próximo passo é `/corrigir continuar`.
3. **Inventário completo, sem apagar nada**, de TODAS as categorias:
   - **Código:** arquivos, funções, exports, dependências e rotas sem referência. Confirme com busca textual e confira usos dinâmicos (imports por string, registro por nome, configs, scripts, testes, CI).
   - **Documentos:** descrevem código que não existe, duplicados ou contrários ao código ou à EF. EF e planos não são removidos. A documentação nova é do `/documentar`.
   - **Banco:** tabelas, colunas, índices e registros que nenhum código, migração ou job usa. Banco de dados é local do usuário (SQLite): remoção ou mudança vira migração Alembic com downgrade, dentro do PR.
   - **Organização:** arquivos fora do lugar, nomes fora do padrão, pastas duplicadas, dados soltos que deveriam ser seed ou fixture.
   Classifique cada item: `remover`, `mover/renomear`, `manter (motivo)` ou `dúvida`.
4. **Portão de dúvidas.** Pergunte TODAS as dúvidas do inventário de uma vez (até 4 por chamada), com opções "Remover (Recomendado)", "Manter" ou "Mover para <lugar>" e a evidência na descrição. Registre as decisões.
5. **Aplique em commits pequenos, um por categoria**, validando depois de cada um. Se quebrar, reverta aquele commit e reclassifique como `manter (quebrou: <motivo>)`. Ao fim de cada categoria, mostre o progresso.
6. **Banco:** remoção ou mudança de dados só por migração reversível dentro do PR. Nunca comando avulso.
7. **Valide de novo** e compare com a linha de base: o que passava continua passando.
8. **Entregue:** commit, push e PR empilhado. Corpo: tabela do inventário (item, categoria, ação, evidência), decisões, validação antes e depois. Marque as tarefas `FV` como `- [~]` e diga que o próximo passo é `/documentar`.

## Quando parar
Linha de base falha e o usuário escolhe parar; dúvida sem resposta (marque `manter (dúvida pendente)`, siga com o resto e liste a pergunta com opções e recomendação, e registre a linha em Bloqueios como `dúvida`).

## Nunca
Merge, force push, push na `main`, tag ou release; apagar dados fora de migração revisável; remover algo só porque a busca não achou referência; mudar comportamento ou adicionar funcionalidade.
