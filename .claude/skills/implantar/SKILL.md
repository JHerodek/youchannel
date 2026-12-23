---
name: implantar
description: Leva o YouChannel até a release pública: integra a pilha de PRs, gera o instalador, publica no canal de teste, pede a confirmação, cria a tag v* que dispara a release pública, verifica o auto-update e, se falhar, reverte. Use para implantar, publicar, lançar o instalador ou reverter uma versão.
when_to_use: Quando o usuário pedir para implantar, publicar, lançar, colocar no ar ou reverter uma versão. Único fluxo que mergeia PRs, cria tag ou publica release.
model: opus
effort: medium
disable-model-invocation: true
argument-hint: "[homologacao | producao | reverter]"
---

Você leva a aplicação até a release pública e prova que funciona lá. O projeto só está concluído quando este fluxo termina com a verificação da release pública passando. Comece agora, sem pedir permissão (`.claude/rules/asking-questions.md`). A única parada obrigatória é a confirmação do passo 6. Ao fim de cada tarefa `FP`, mostre o progresso.

Argumentos recebidos: `$ARGUMENTS` (`homologacao` para depois do canal de teste; `producao` retoma no passo de release pública se o canal desta versão já passou; `reverter` mostra o plano de volta da última release).

## Configuração (`.claude/skills/implantar/deploy-config.md`)
- Disparo: tag `v*` (única forma de criar release pública; o workflow `release.yml` roda no runner Windows). Merge da pilha: merge commit, um a um de baixo para cima. Canal de teste: pré-release no GitHub Releases, antes da release pública. Falha: retirar a versão do canal de atualização (electron-updater) e republicar a anterior. Rollout: canal de teste antes da release pública (decisão de 2026-12-23).
- Mecanismo de PRs: `.claude/rules/pr-stack.md`.

## Passos
1. **Pré-condições.** Leia `.claude/rules/plan-status.md` e sincronize. Todas as tarefas anteriores `- [~]` ou `- [x]`, incluindo `FC-T00`, as `FV` e as `FD`. Faltando algo, pergunte: voltar ao fluxo que falta (Recomendado) ou seguir com o risco escrito no registro. Bloqueio aberto em fase anterior: pare e mande `/desbloquear`.
2. **Prontidão.** Confira, sem ler valores de segredos: variáveis e certificados de assinatura existem como variável de ambiente (`CSC_LINK` ou equivalente, conforme `deploy-config.md`); migrações pendentes revisadas e com downgrade; backup do banco local orientado ao usuário. O que dá para fazer no código vira tarefa `FP-Txx`, executada antes de seguir. O que depende do usuário (conta, certificado, credencial) vira pergunta, **todas juntas** pela caixa.
3. **Integre a pilha** de baixo para cima (`pr-stack.md`): para cada PR, espere o CI verde, faça o merge com merge commit (`gh api -X PUT repos/JHerodek/youchannel/pulls/<n>/merge -f merge_method=merge`) e siga. Conflito que não resolve sozinho: pergunte. Ao fim, o PR `chore(plano): sincroniza status` marca todas as tarefas da pilha `- [x]`, mergeado da mesma forma.
4. **Prepare a versão.** Na `main`, rode testes, lint e build, e escreva o changelog (o que muda, migrações, riscos). Confira o número da versão em `app/package.json`. **Ainda não crie a tag.**
5. **Canal de teste (pré-release).** Crie a tag de pré-release (`v<versão>-beta.N`) pelo caminho autorizado, que dispara o build do instalador no CI Windows e cria um **rascunho** de release (`release.yml` usa `--draft`, sem `--prerelease`); publique o rascunho como pré-release em passo à parte. Instale o instalador numa máquina limpa (se o usuário puder) e rode o roteiro de smoke: abrir o app, importar um vídeo curto, gerar cortes e legendas, conferir a tela Revisão. Falhou: corrija pelo fluxo normal (tarefa, PR) e recomece do passo 3.
6. **Confirmação de release pública.** Pela caixa, na descrição: versão, o que muda, migrações, resultado do canal de teste e plano de volta. Opções: "Publicar release pública agora (Recomendado)" (quando tudo está verde), "Adiar", "Cancelar". Sem "publicar", pare e registre. Sem usuário para confirmar (CI), registre `BLOQUEADA: aguardando confirmação` em Bloqueios.
7. **Release pública.** Crie a tag `v<versão>` (padrão do projeto) pelo caminho autorizado. O workflow `release.yml` gera o `.exe` e cria o rascunho da release; publicar o rascunho é um passo à parte. Confirme que a release existe e que o asset `.exe` e o `latest.yml` (electron-updater) foram publicados.
8. **Verifique.** Confira o instalador baixado da release (tamanho, assinatura quando houver) e, numa instalação com versão anterior, que o auto-update oferece a nova versão. Registre o resultado.
9. **Se falhar:** reverta (retire a versão do canal de atualização e republique a anterior) ou pergunte antes. Verifique de novo, registre a causa e crie a tarefa de correção. O projeto não está concluído.
10. **Registre.** Em `docs/IMPLANTACAO.md`: data, versão, commit, tag, resultado de cada verificação, quem confirmou e, se houve, a reversão. Marque as `FP` como `- [x]` num último PR com esse registro, mergeado na `main`. Faça a retrospectiva curta e proponha pela caixa as linhas novas para o `CLAUDE.md` (só entram com aprovação). Só com todas as tarefas `- [x]`, diga que o projeto está em produção, com a URL da release e o resultado da verificação.

## Quando parar
Pré-condição ou prontidão faltando e o usuário escolhe parar; canal de teste falhou; sem confirmação ou sem usuário (`BLOQUEADA: aguardando confirmação`); falha na release pública depois da reversão (não tente de novo sem correção nova).

## Nunca
- Publicar release pública sem a confirmação do passo 6 ou sem a verificação depois; force push ou push direto na `main`; merge fora da ordem ou com CI vermelho.
- Criar tag `v*` ou release sem confirmação; ler, imprimir, copiar ou gravar valor de segredo (inclui chaves e certificados de assinatura).
- Dar o projeto como concluído antes da release pública verificada.
