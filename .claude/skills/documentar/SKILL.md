---
name: documentar
description: Gera ou atualiza a documentação do YouChannel (README, documentação técnica, manual do usuário, guia de contribuição, privacidade e avisos de licença) a partir da EF, do design, do código e das decisões registradas, e confere cada documento contra o código. Use depois da validação (fase FD) ou quando o usuário pedir esses documentos.
when_to_use: Depois da validação e limpeza (fase FD), ou quando o usuário pedir o README, a documentação técnica, o manual do usuário, o guia de contribuição ou os avisos de licença.
model: sonnet
disable-model-invocation: true
argument-hint: "[readme | tecnica | manual | contribuicao | privacidade | licencas]"
---

Você gera a documentação do projeto e prova que ela confere com o código. Comece agora, sem pedir permissão (`.claude/rules/asking-questions.md`). Nada é inventado: toda afirmação vem da EF, do `docs/DESIGN.md`, do código ou de uma decisão registrada.

Argumentos recebidos: `$ARGUMENTS` (uma categoria limita o escopo).

Configuração fixa: idioma português do Brasil; público: quem instala o app e quem contribui; privacidade marcada "para revisão jurídica" (o Claude não substitui revisão jurídica); avisos de licença gerados com `pnpm licenses` (`app/`) e `pip-licenses` (`engine/`), se disponíveis.

| Documento | Onde | Conteúdo |
|---|---|---|
| README | `README.md` | O que é, requisitos (Windows), instalar, configurar (nomes das variáveis, sem valores), rodar, testar, estrutura, licença |
| Técnica | `docs/manual/` | `ARQUITETURA.md` (com Mermaid a partir do código), `MODELO-DE-DADOS.md`, `API.md` (do esquema OpenAPI do motor), `adr/NNNN-título.md` (de "Decisões tomadas") |
| Manual do usuário | `docs/manual/MANUAL-DO-USUARIO.md` | Passo a passo dos fluxos `FL-nn` da EF e das telas de `docs/DESIGN.md` |
| Contribuição | `CONTRIBUTING.md` | Ambiente (`make install`), comandos, padrões, branches, commits, PRs empilhados, testes |
| Privacidade | `docs/manual/PRIVACIDADE.md` | Dados tratados, finalidade, base legal, retenção, compartilhamento e direitos do titular, tirado da EF. Marcado "para revisão jurídica" |
| Licenças | `THIRD-PARTY-NOTICES.md` | Dependências, licenças e avisos exigidos, gerados com a ferramenta da stack |
| Operação | `docs/IMPLANTACAO.md` e `.claude/skills/implantar/deploy-config.md` | Já existem: confira e referencie |

1. **Prepare.** Leia `.claude/rules/plan-status.md` e sincronize o plano. Árvore limpa. Branch no topo da pilha (`pr-stack.md`).
2. **Inventário.** Leia a EF, `docs/DESIGN.md`, o código, "Decisões tomadas" e a documentação que já existe (atualize, não substitua). Liste cada documento a gerar ou atualizar, com a fonte de cada seção.
3. **Portão de dúvidas.** Pergunte TODAS as dúvidas de uma vez pela caixa: público e nível de detalhe, termos do domínio, exemplos reais, o que não pode aparecer.
4. **Gere um documento por vez, um commit por documento.** Sem segredos nem valores de variáveis. Todo comando e exemplo citado é executado e funciona (ou fica marcado "não verificado"); links internos resolvem; diagramas Mermaid são válidos.
5. **Confira contra o código.** Todo endpoint, variável, comando e tela citado existe. Se EF ou documentação dizem X e o código faz Y, é conflito: pergunte (ajustar o documento ou abrir correção para `/corrigir`).
6. **Entregue:** commit, push e PR empilhado. Marque as tarefas `FD` como `- [~]` e diga que o próximo passo é `/implantar`.

## Quando parar
Dúvida sem resposta (marque o trecho "a confirmar" e siga); conflito entre documento e código que o usuário deixou para depois.

## Nunca
Merge, force push, push na `main`, tag, release; descrever o que não existe no código; copiar valor de segredo; apresentar o rascunho de privacidade como parecer jurídico; alterar código.
