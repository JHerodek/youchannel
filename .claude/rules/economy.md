# Economia de sessão e de contexto

Vale em toda sessão. Curta de propósito.

1. **Uma sessão por fluxo.** Entre fluxos, `/clear` ou sessão nova: o estado está nos arquivos (plano, `docs/tarefas/`, `PLANO-CORRECAO.md`). Contexto antigo só encarece cada mensagem.
2. **Leia o mínimo:** `Grep` antes de `Read`, trechos em vez de arquivos inteiros, nunca releia o que já leu. Nunca leia `docs/` inteira nem a EF inteira para executar uma tarefa: a tarefa traz o trecho da EF dela.
3. **Saída de comandos enxuta:** flags silenciosas e `| tail -n 40`; em falha, só as linhas do erro.
4. **Testes proporcionais:** por tarefa, só o arquivo ou módulo afetado e o lint do que mudou. A suíte completa roda no fechamento da subfase, em cada rodada do `/corrigir`, no `/validar-e-limpar` e no `/implantar`.
5. **Script antes de modelo:** progresso (`.claude/scripts/plan-progress.sh`), contagem de tarefas e listas de dependências saem de ferramenta, não de leitura.
6. **Subagente só quando compensa:** leitura pesada ou isolamento (auditores, `plan-reviewer`, `test-writer` em P0). Tarefa pequena o executor faz sozinho, porque cada subagente recarrega o contexto.
7. **Pare quando terminou:** auditoria e revisão têm limite fixo de rodadas; não abra rodada extra.
