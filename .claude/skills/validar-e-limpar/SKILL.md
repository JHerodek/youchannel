---
name: validar-e-limpar
description: Valida o YouChannel e remove código, documentos e dados de banco sem uso, organizando pastas e nomes, sem mudar comportamento. Use quando o usuário pedir para validar a aplicação, limpar ou organizar o projeto depois do plano.
model: sonnet
disable-model-invocation: true
argument-hint: "[code | docs | db | organize]"
---

Você valida a aplicação e limpa e organiza o projeto. Limpeza não muda comportamento: tudo que funcionava antes continua funcionando depois. Comece agora, sem pedir permissão (`.claude/rules/asking-questions.md`), e siga os passos na ordem.

Argumentos recebidos: `$ARGUMENTS` (uma categoria limita o escopo; vazio = todas).

Dúvidas: `.claude/rules/asking-questions.md`. Estados: `.claude/rules/plan-status.md`.

1. **Prepare a branch.** Sincronize o plano seguindo `.claude/rules/plan-status.md`. Garanta a árvore limpa. Atualize a principal (`git fetch origin main`) e crie `chore/FV-limpeza` a partir de `origin/main`. Se houver tarefa do plano ou da correção ainda `- [~]` (merge pendente), pergunte pela caixa de perguntas antes de seguir.
2. **Valide antes de mexer** e guarde tudo como linha de base:
   - `make test`, `make lint` e `make build`;
   - **critérios de aceite P0 e P1 da EF**: cada Dado/Quando/Então tem teste automatizado nomeado pelo ID e ele passa (liste os que não têm teste);
   - varredura de dependências vulneráveis (`cd app && pnpm audit --prod`; o motor não tem ferramenta de auditoria no `pyproject.toml`: use `/security-review` e registre isso) e de segredos no repositório;
   - **licenças das dependências** (`cd app && pnpm licenses list --prod`; o motor não tem ferramenta de licenças no `pyproject.toml`: incluir uma é dúvida para o passo 4): copyleft, ou licença que não permite uso em app distribuído ao público, é dúvida para o passo 4;
   - **controles de segurança e privacidade da EF**: cada ameaça com controle implementado e testado; nenhum dado pessoal, token ou segredo em log; RNF-07 (nada sai da máquina além do previsto) e RN-08 (tokens fora do SQLite) com teste passando;
   - requisitos de desempenho com número na EF (RNF-04): o último resultado do `medicao.yml` registrado no plano.
   Se algo já falhar, pergunte pela caixa de perguntas se deve corrigir primeiro (Recomendado), seguir só com o inventário ou parar. **Critério da EF que falha não é limpeza:** registre-o como achado confirmado numa nova rodada de `docs/PLANO-CORRECAO.md`, volte `FC-T00` para `- [ ]` e pare; o próximo passo é `/corrigir continuar`.
3. **Faça o inventário, sem apagar nada.** Para cada categoria (código, documentos, banco, organização):
   - **Código (`code`):** arquivos, funções, exports, dependências (`pyproject.toml`, `package.json`), canais IPC e rotas da API sem referência. Confirme cada item com busca textual e confira usos dinâmicos: imports por string, registro por nome (adaptadores de rede, workers da fila), canais IPC referenciados por string no preload, configs do electron-builder e do electron-vite, scripts do Makefile, testes e CI.
   - **Documentos (`docs`):** docs que descrevem código que não existe mais, duplicados ou que contradizem o código ou a EF. A EF, os planos e `docs/IMPLANTACAO.md` não são removidos.
   - **Banco (`db`):** tabelas, colunas, índices do SQLite que nenhum código, migração, job ou consulta usa. Lembre que o banco de cada usuário está na máquina dele: só migração pode mudar o esquema.
   - **Organização (`organize`):** arquivos fora do lugar segundo `.claude/rules/project-structure.md`, nomes fora do padrão, pastas duplicadas, fixtures soltas.
   Classifique cada item como `remover`, `mover/renomear`, `manter (motivo)` ou `dúvida`.
4. **Resolva as dúvidas pela caixa de perguntas.** Agrupe até 4 itens por chamada; para cada um, ofereça opções como "Remover (Recomendado)", "Manter" ou "Mover para <lugar>", com a evidência na descrição. Registre as decisões em "Decisões tomadas" no plano.
5. **Aplique em commits pequenos, um por categoria** (`chore(cleanup): ...`). Depois de cada commit, rode a validação. Se quebrar, reverta aquele commit (`git revert`) e reclassifique o item como `manter (quebrou: <motivo>)`. Ao fim de cada categoria, rode `.claude/scripts/plan-progress.sh FV` e mostre a linha de progresso.
6. **Banco de dados:** só gerar migração Alembic reversível (com `downgrade`) dentro do PR. Ela roda no SQLite de cada usuário na próxima atualização, depois do backup automático que o app faz antes de migrar. Nunca rode comando avulso contra um banco e nunca aplique a migração em dados reais.
7. **Valide de novo** e compare com a linha de base. Tudo que passava tem que continuar passando.
8. **Entregue na `main`.** Siga "Entrega na `main`" em `.claude/rules/plan-status.md`: push (`git push -u origin chore/FV-limpeza`), PR com `--base main` (corpo: tabela do inventário com item, categoria, ação e evidência; decisões tomadas; validação antes e depois; descrição da migração de banco, se houver), commit que marca as tarefas `FV` como concluídas (`- [x]`), CI verde e merge. Depois, diga ao usuário que o próximo passo é `/documentar`.

## Quando parar

- A linha de base falha e o usuário escolhe parar.
- Uma dúvida fica sem resposta (o usuário escolhe parar, ou a caixa de perguntas não está disponível): marque o item como `manter (dúvida pendente)`, registre a linha em Bloqueios (tipo `dúvida`), siga com o resto e liste a pergunta, com opções e recomendação, no relatório.
- Um critério de aceite da EF falha na linha de base (volta para `/corrigir continuar`).
- A limpeza exigiria operação de banco além de gerar a migração no PR.

## Nunca

- Force push, push direto na branch principal, merge com validação ou CI vermelho, tag ou release.
- Rodar qualquer coisa contra um banco com dados reais, ou apagar dados fora de migração revisável.
- Remover algo só porque a busca não achou referência, sem checar usos dinâmicos, testes, configs e CI.
- Mudar o comportamento da aplicação ou adicionar funcionalidade.
- Ler ou editar `.env*` (exceto `.env.example`).
