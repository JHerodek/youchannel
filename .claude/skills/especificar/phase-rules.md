# Regras de fases e subfases

| Fase | Nome | Executor |
|---|---|---|
| 0 | Especificação (EF) | `/especificar` (Opus) |
| 1 | Fundação de produção (adequação no projeto existente) | `/executar-plano` (Haiku) |
| 2 a N | Desenvolvimento, com subfases | `/executar-plano` (Haiku) |
| N+1 | Correção (`FC`) | `/corrigir` (Sonnet) |
| N+2 | Validação e limpeza (`FV`) | `/validar-e-limpar` (Sonnet) |
| N+3 | Documentação (`FD`) | `/documentar` (Sonnet) |
| N+4 | Implantação (`FP`) | `/implantar` (Opus) |

- **Fase 1 testa o caminho até a release logo no início:** pastas no padrão, CI, build do instalador, assinatura (quando houver), canal de teste (pré-release no GitHub Releases) e uma versão mínima instalável. Produção (release pública) só por tag `v*` pelo `/implantar`, nunca pelo merge.
- **Fases de desenvolvimento são entregas, não camadas:** cada uma agrupa requisitos que juntos entregam algo utilizável, em ordem de prioridade e dependência. Nada de "fase do banco" ou "fase do front".
- **Subfases** organizam fase com etapas distintas ou mais de ~6 tarefas. Profundidade máxima: fase → subfase → tarefa. **A subfase é a unidade do portão de dúvidas.**
- **Numeração:** `Fase 3`, `Fase 3-2`, `F3-2-T01`. As fases finais mantêm os prefixos `FC`, `FV`, `FD`, `FP`.
- Toda fase e subfase declara: objetivo, requisitos da EF, entregável, aceite verificável, dependências e estimativa. **Toda fase de desenvolvimento termina verificada** no canal de teste (ou em build local, se não houver canal), com os critérios da EF dos seus requisitos passando. A última tarefa da fase é essa verificação.
- **Rastreabilidade completa:** toda tarefa aponta para requisito da EF ou "fundação"/"adequação"; todo requisito P0 e P1 tem tarefa.
- **Depois da release:** evolução e correções entram por `/especificar mudanca`, que abre um novo ciclo com sufixo (`FC2-T00`, `FV2-T01`, `FD2-T01`, `FP2-T01`). Bug em produção entra como tarefa do ciclo, nunca como edição direta na `main`.
