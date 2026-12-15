---
name: implantar
description: Leva o YouChannel a produção — integra a pilha de PRs, fecha a versão, dispara a release pelo CI (instalador Windows no GitHub Releases com auto-update), verifica e, se falhar, despublica. Use quando o usuário pedir para implantar, publicar, lançar uma versão, colocar no ar, fazer o deploy ou o go-live.
model: opus
disable-model-invocation: true
argument-hint: "[producao | reverter]"
---

Você leva a aplicação até produção e prova que ela funciona lá. Neste projeto, **produção é uma release pública no GitHub Releases** (`JHerodek/youchannel`), com o instalador Windows que o auto-update entrega aos usuários. O projeto só está concluído quando este fluxo termina com a verificação em produção passando. Siga os passos na ordem. Nada de produção acontece sem a confirmação do passo 6.

Argumentos recebidos: `$ARGUMENTS`
- vazio: fluxo completo;
- `producao`: retoma direto no passo 6, se os passos 1 a 4 desta versão já passaram;
- `reverter`: executa o plano de volta da última release (passo 9).

## Configuração
- Disparo: **pelo CI**. A tag `vX.Y.Z` enviada ao `origin` dispara `.github/workflows/release.yml` (runner Windows) que gera o `.exe` e publica a release; o Claude acompanha com `gh run watch`.
- Merge da pilha: **o Claude faz o merge, de baixo para cima**, com CI verde em cada PR e depois da confirmação do usuário.
- Homologação: **não há** (escolha do usuário: direto em produção). O build Windows do CI em cada fase substitui parcialmente esse teste; o risco está registrado no plano.
- Falha em produção: **despublicar e avisar** — a release volta a rascunho para o auto-update parar de entregá-la, e a correção vira tarefa.
- Plataforma, comandos, verificação e plano de volta: `.claude/skills/implantar/deploy-config.md`.
- Dúvidas: `.claude/rules/asking-questions.md`. Estados: `.claude/rules/plan-status.md`.

## Passos
1. **Confira as pré-condições.** Sincronize o plano. Em `docs/PLANO-DESENVOLVIMENTO.md`, todas as tarefas anteriores estão entregues (`- [~]`) ou concluídas (`- [x]`), incluindo `FC-T00` (correção convergida) e as `FV`. Se faltar algo, pergunte pela caixa de perguntas: voltar ao fluxo que falta (Recomendado) ou seguir mesmo assim, com o risco escrito no registro.
2. **Confira a prontidão.** Verifique, sem ler valores de segredos:
   - os secrets que o workflow de release usa existem no repositório (`gh secret list` mostra só nomes) — ver `deploy-config.md`;
   - `electron-builder.yml` publica no GitHub e gera `latest.yml` (necessário ao electron-updater);
   - as migrações Alembic pendentes têm `downgrade`, e o app faz **backup do SQLite do usuário antes de migrar** (teste automatizado que prova isso);
   - o motor tem health check (`GET /api/v1/health`) e há smoke test do instalador no runner Windows que não publica nada em rede social;
   - logs locais e relatório de erro do app estão ligados;
   - versão em `app/package.json` e `engine/pyproject.toml` coerente com a tag.
   O que faltar e der para fazer no código vira tarefa `FP-Txx` em "Fase de implementação em produção", executada antes de seguir. O que depende do usuário (secret no GitHub, conta de desenvolvedor das redes, certificado) vira pergunta pela caixa de perguntas, com o passo exato.
3. **Integre a pilha.** Faça o merge dos PRs **de baixo para cima**: antes de cada merge, aponte o PR para a `main` (`gh pr edit <n> --base main`), espere o CI verde (`gh pr checks <n> --watch`) e use `gh pr merge <n> --squash --delete-branch=false`. Se um PR de cima entrar em conflito, faça rebase sobre `origin/main` na branch dele, rode a validação, dê push normal (sem force; se o rebase exigir force, pergunte pela caixa de perguntas e ofereça um merge de `main` na branch como alternativa) e só então faça o merge. Depois, sincronize o plano: todas as tarefas da pilha devem ficar `- [x]`. Leve essa atualização num PR próprio (`chore(plano): sincroniza status`) e faça o merge dele da mesma forma.
4. **Feche a versão.** Na `main` atualizada, rode `make test`, `make lint` e `make build`. Atualize a versão e o `CHANGELOG.md` (o que muda, migrações e riscos) num PR `chore(release): vX.Y.Z` e faça o merge. Não crie a tag ainda.
5. **Homologação:** não há. Em vez dela, confirme que o último run do CI de build Windows na `main` passou (instalador gerado e smoke test).
6. **Peça a confirmação de produção.** Pela caixa de perguntas, mostre na descrição: a versão, o que muda, as migrações, o resultado do CI Windows e o plano de volta. Opções: "Publicar vX.Y.Z agora (Recomendado)", quando tudo está verde; "Adiar"; "Cancelar". Sem a resposta "publicar", pare e registre.
7. **Publique.** Crie a tag anotada `git tag -a vX.Y.Z -m "..."` na `main` e envie `git push origin vX.Y.Z` (ambos pedem aprovação). Acompanhe o workflow de release até o fim (`gh run watch`). O backup do banco acontece na máquina de cada usuário, pelo app, antes da migração.
8. **Verifique em produção.** Confirme: a release `vX.Y.Z` está pública e não é rascunho; tem o `.exe` e o `latest.yml`; o job de smoke do workflow baixou o instalador publicado, instalou num runner Windows limpo, abriu o app e o health check do motor respondeu; a atualização a partir da versão anterior funcionou (se houver versão anterior). Acompanhe issues abertas e relatos de erro pelo tempo definido em `deploy-config.md`.
9. **Se falhar:** despublique (`gh release edit vX.Y.Z --draft=true`) para o auto-update parar de entregar a versão, avise o usuário, registre a causa e crie a tarefa de correção. Lembre que quem já atualizou fica na versão com defeito: a volta para eles é uma nova versão `vX.Y.Z+1` com a correção ou com o código anterior. O projeto não está concluído.
10. **Registre.** Em `docs/IMPLANTACAO.md`, acrescente: data, versão, commit, run do CI, migrações, resultado de cada verificação, quem confirmou e, se houve, a despublicação. Marque as tarefas `FP` como concluídas (`- [x]`) num último PR com esse registro e faça o merge dele na `main`: é esse merge que as conclui; se ele não acontecer, elas ficam `- [~]`. Só então, com todas as tarefas do plano `- [x]`, diga ao usuário que o projeto está em produção, com a URL da release e o resultado da verificação.

## Quando parar
- Pré-condição ou prontidão faltando e o usuário escolhe parar.
- CI Windows falhou na `main`.
- Sem confirmação de produção, ou sem usuário para confirmar: `BLOQUEADA: aguardando confirmação`.
- Falha em produção depois da despublicação: relate e não tente de novo sem uma correção nova.

## Nunca
- Publicar release ou criar tag sem a confirmação do passo 6, ou sem a verificação em produção depois.
- Force push ou push direto na `main`; merge fora da ordem da pilha ou com CI vermelho.
- Publicar de verdade em rede social como parte da verificação.
- Ler, imprimir, copiar ou gravar o valor de um segredo.
- Dar o projeto como concluído antes de ele estar em produção e verificado, ou com alguma tarefa ainda fora da `main`.
- Mudar código para "fazer passar" a verificação de produção: falha vira tarefa de correção.
